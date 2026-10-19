import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from step8.scripts.context import Context
from step8.scripts.sources import sha256


class ReproductionCLITests(unittest.TestCase):
    def test_bootstrap_rejects_unregistered_results_and_tampered_code(self):
        from step8.scripts.reproduce import verify_bootstrap_package
        entry=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(dir=entry/'.runtime') as tmp:
            root=Path(tmp);work=root/'step8';(work/'scripts').mkdir(parents=True)
            code=work/'scripts/example.py';code.write_text('x=1\n',encoding='utf-8')
            (work/'12_reproducibility').mkdir()
            manifest=work/'12_reproducibility/bootstrap_package_manifest.json'
            manifest.write_text(json.dumps({'files':{'scripts/example.py':sha256(code)}}),encoding='utf-8')
            ctx=Context(root,work)
            verify_bootstrap_package(ctx)
            code.write_text('x=2\n',encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'hash mismatch'):verify_bootstrap_package(ctx)
            code.write_text('x=1\n',encoding='utf-8')
            (work/'old_result.csv').write_text('stale',encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'unknown existing'):verify_bootstrap_package(ctx)

    def test_registered_bootstrap_does_not_accept_result_path_as_code(self):
        from step8.scripts.reproduce import verify_bootstrap_package
        entry=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(dir=entry/'.runtime') as tmp:
            root=Path(tmp);work=root/'step8';(work/'12_reproducibility').mkdir(parents=True)
            result=work/'12_reproducibility/fake_result.json';result.write_text('{}',encoding='utf-8')
            (work/'12_reproducibility/bootstrap_package_manifest.json').write_text(
                json.dumps({'files':{'12_reproducibility/fake_result.json':sha256(result)}}),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'code/asset'):
                verify_bootstrap_package(Context(root,work))

    def test_fresh_synthetic_cli_and_zero_fit_resume_are_real_subprocesses(self):
        entry=Path(__file__).resolve().parents[1]/'12_reproducibility/run_all.py'
        self.assertTrue(entry.exists(),'canonical staged reproducibility entry missing')
        with tempfile.TemporaryDirectory(dir=entry.parents[1]/'.runtime') as tmp:
            root=Path(tmp);(root/'step8').mkdir()
            result=subprocess.run([sys.executable,'-B',str(entry),'--repo-root',str(root),'--synthetic-smoke'],
                                  capture_output=True,text=True,encoding='utf-8')
            self.assertEqual(result.returncode,0,result.stdout[-1000:]+result.stderr[-2000:])
            receipt=json.loads((root/'step8/reports/synthetic_forward_smoke.json').read_text(encoding='utf-8'))
            self.assertEqual(receipt['status'],'PASS')
            self.assertEqual(receipt['first_new_fit_count'],42)
            self.assertEqual(receipt['resume_new_fit_count'],0)
            self.assertTrue(receipt['checkpoint_bytes_unchanged'])

    def test_verify_only_missing_real_artifacts_never_creates_fit_attempts(self):
        entry=Path(__file__).resolve().parents[1]/'12_reproducibility/run_all.py'
        self.assertTrue(entry.exists(),'canonical staged reproducibility entry missing')
        with tempfile.TemporaryDirectory(dir=entry.parents[1]/'.runtime') as tmp:
            root=Path(tmp);(root/'step8').mkdir()
            result=subprocess.run([sys.executable,'-B',str(entry),'--repo-root',str(root),'--resume','--verify-only'],
                                  capture_output=True,text=True,encoding='utf-8')
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(list((root/'step8').rglob('fit_attempts.jsonl')),[])


if __name__=='__main__':
    unittest.main()
