"""Guard failures must be detected before any canonical data can be built."""
import hashlib
import importlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
import subprocess

WORK = Path(__file__).resolve().parents[1]


class SourceIntegrityTests(unittest.TestCase):
    def setUp(self):
        # All transient fixtures stay in newstep8, never touch real upstream data.
        scratch = WORK / '.runtime' / 'tests'
        scratch.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.work = self.repo / 'step8'
        self.work.mkdir()

    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.context'),
                             'Context implementation is not present yet')
        return importlib.import_module('step8.scripts.context').Context

    def test_unknown_existing_result_refused(self):
        Context = self.api()
        (self.work / 'README.md').write_text('owned planning', encoding='utf-8')
        (self.work / 'mystery_model.joblib').write_bytes(b'unknown result')
        ctx = Context(self.repo, self.work)
        with self.assertRaisesRegex(ValueError, 'unknown'):
            ctx.validate_initial_files({'README.md'})

    def test_read_role_cannot_open_step8_old_or_step7_results(self):
        Context = self.api()
        ctx = Context(self.repo, self.work)
        for name in ('step8_old/master.parquet', 'step7/analysis/oof.parquet',
                     'step7/config/development_candidates_lock.json'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                ctx.source_path(name, role='method_reference')
        self.assertEqual(ctx.source_path('step3/analysis/master_feature_table.parquet',
                                         role='raw_data'),
                         self.repo / 'step3/analysis/master_feature_table.parquet')
        self.assertEqual(ctx.source_path('step7/config/sampled_hyperparameter_candidates.json',
                                         role='method_reference'),
                         self.repo / 'step7/config/sampled_hyperparameter_candidates.json')
        with self.assertRaises(ValueError):
            ctx.source_path('step7/config/sampled_hyperparameter_candidates.json', role='raw_data')

    def test_write_escape_and_old_stage_refused(self):
        Context = self.api()
        ctx = Context(self.repo, self.work)
        for name in ('../step6/wrong.txt', self.repo / 'step7/wrong.txt',
                     '../step8_old/wrong.txt'):
            with self.subTest(name=str(name)), self.assertRaises(ValueError):
                ctx.output_path(name)
        self.assertEqual(ctx.output_path('01_data/a.json'), self.work / '01_data/a.json')

    def test_source_byte_change_refused(self):
        Context = self.api()
        sources = importlib.import_module('step8.scripts.sources')
        src = self.repo / 'step3' / 'raw.json'
        src.parent.mkdir()
        src.write_bytes(b'{"x":1}\r\n')
        ctx = Context(self.repo, self.work)
        manifest = sources.snapshot_sources(ctx, [
            {'id': 'toy', 'path': 'step3/raw.json', 'role': 'raw_data', 'policy': 'copied'}])
        entry = manifest['sources'][0]
        self.assertEqual(entry['sha256'], hashlib.sha256(b'{"x":1}\r\n').hexdigest())
        copy = self.work / entry['snapshot_path']
        self.assertEqual(copy.read_bytes(), b'{"x":1}\r\n')
        sources.verify_sources(ctx, manifest)
        copy.write_bytes(b'{"x":2}')
        with self.assertRaisesRegex(ValueError, 'hash'):
            sources.verify_sources(ctx, manifest)
        copy.write_bytes(b'{"x":1}\r\n')
        src.write_bytes(b'{"x":1}\n')
        with self.assertRaisesRegex(ValueError, 'hash'):
            sources.verify_sources(ctx, manifest)

    def test_readonly_baseline_detects_changed_and_deleted_files(self):
        self.api()
        sources = importlib.import_module('step8.scripts.sources')
        self.assertTrue(hasattr(sources, 'freeze_readonly'), 'readonly baseline is not implemented')
        upstream = self.repo / 'step1' / 'data.json'
        upstream.parent.mkdir()
        upstream.write_bytes(b'unchanged')
        ctx = self.api()(self.repo, self.work)
        receipt = sources.freeze_readonly(ctx, ['step1/data.json'])
        sources.verify_readonly(ctx, receipt)
        upstream.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'readonly'):
            sources.verify_readonly(ctx, receipt)
        upstream.unlink()
        with self.assertRaisesRegex(ValueError, 'readonly'):
            sources.verify_readonly(ctx, receipt)

    def test_git_object_source_is_pinned_and_extra_manifest_does_not_replace_primary(self):
        self.api()
        sources = importlib.import_module('step8.scripts.sources')
        self.assertTrue(hasattr(sources, 'snapshot_evidence'), 'additional evidence snapshot missing')
        bare = self.repo / 'step3' / 'benchmark'
        bare.mkdir(parents=True)
        subprocess.run(['git', 'init', '--quiet', str(bare)], check=True, capture_output=True)
        path = bare / 'settings.yaml'
        path.write_bytes(b'dtype: bfloat16\n')
        subprocess.run(['git', '-C', str(bare), 'add', '--', 'settings.yaml'], check=True)
        subprocess.run(['git', '-C', str(bare), '-c', 'user.name=Fixture', '-c',
                        'user.email=fixture@example.invalid', '-c', 'commit.gpgsign=false',
                        'commit', '--quiet', '-m', 'fixture'], check=True)
        revision = subprocess.check_output(['git', '-C', str(bare), 'rev-parse', 'HEAD']).decode().strip()
        ctx = self.api()(self.repo, self.work)
        manifest = sources.snapshot_evidence(ctx, [dict(
            id='settings', path='step3/benchmark', role='static_deployment',
            revision=revision, git_object='settings.yaml')])
        self.assertFalse(ctx.output_path('01_data/06_manifests/source_manifest.json').exists())
        copied = ctx.output_path(manifest['sources'][0]['snapshot_path'])
        self.assertEqual(copied.read_bytes(), b'dtype: bfloat16\n')
        path.write_bytes(b'dtype: wrong\n')  # working tree is irrelevant to pinned object
        sources.verify_evidence(ctx, manifest)
        copied.write_bytes(b'dtype: wrong\n')
        with self.assertRaisesRegex(ValueError, 'hash'):
            sources.verify_evidence(ctx, manifest)


if __name__ == '__main__':
    unittest.main()
