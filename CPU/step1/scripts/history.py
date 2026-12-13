"""Record source hashes and compare the read-only historical tree without touching its index."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]
REPO = Path(os.environ.get('CPU_SOURCE_REPO', ROOT.parent)).resolve()
REP = ROOT / 'reproducibility'
REF = '65c416960b74a5515bcb0ebee896e96945ec8d45'
CONCEPT = 'AI算力任务到功率曲线建模_阶段性课题认知.md'


def git(*args):
    return subprocess.check_output(['git', '--no-optional-locks', '-c', 'core.quotepath=false', *args], cwd=REPO)


def load(path):
    return Path(path).read_text(encoding='utf-8-sig')


def read(path):
    return json.loads(load(path))


def save(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + '\n', encoding='utf8')


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def sources():
    paths = """step1/analysis/source_manifest.json step1/data/runs/llm.parquet step1/reports/phase1_5_audit_summary.md
step2/analysis/cpu_dram_audit.json step2/analysis/cpu_dram_coverage.csv step2/analysis/cpu_dram_run_audit.parquet
step2/analysis/result_metadata_manifest.json step2/docs/cpu_dram_measurement_boundary.md step2/reports/phase1_6_audit_summary.md
step2/data/zeus-0.13.1/zeus/device/cpu/rapl.py step2/data/zeus-0.13.1/zeus/monitor/energy.py
step2/data/official_source/benchmark.py step2/data/official_source/source_receipt.json step2/data/official_source/uv.lock
step3/reports/rapl_zone_identity_check.md step3/analysis/rapl_zone_identity_evidence.json
step3/analysis/master_feature_table.parquet step3/docs/master_feature_dictionary.md
step8/09_final_evaluation/final_research_report.md step8/01_data/02_master/paper_master_all_features.parquet
step8/03_splits/development_confirmatory_split.csv step8/03_splits/development_models.json step8/03_splits/confirmatory_models.json
step8_exp_1/01_data/run_master.parquet step8_exp_1/01_data/stable_run_master.parquet step8_exp_1/01_data/run_group_membership.csv
step8_exp_1/01_data/scan_group_manifest.csv step8_exp_1/01_data/within_group_config_audit.csv
step8_exp_1/reports/data_and_comparability.md step8_exp_1/00_protocol/source_versions.json step8_exp_1/reproducibility/history_before.json
step8_exp_1_2/00_protocol/study_scope.md step8_exp_1_2/reports/final_research_report.md step8_exp_1_2/00_protocol/frozen_sources.json""".split()
    for pattern in ['step8/00_protocol/*', 'step8/03_splits/outer_folds/*.csv']:
        paths.extend(f.relative_to(REPO).as_posix() for f in REPO.glob(pattern) if f.is_file())
    paths.extend(row['local_path'] for row in read(REPO / paths[6])['records'])
    previous = read(REPO / 'step8_exp_1/reproducibility/history_before.json')
    previous.update({v['path']:v['sha256'] for v in read(REPO / 'step8_exp_1_2/00_protocol/frozen_sources.json').values()})
    tree = {}
    for record in git('ls-tree','-r','-z',REF).decode().split('\0'):
        if record:
            info, name = record.split('\t',1)
            tree[name] = info.split()[-1]
    checks = {}
    for name in sorted(set(paths + [CONCEPT])):
        local = REPO / name
        data = local.read_bytes() if local.exists() else git('show', f'{REF}:{name}')
        digest = hashlib.sha256(data).hexdigest()
        obj = hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()
        match = 'not_in_snapshot' if name not in tree else ('same' if obj == tree[name] else 'different')
        if match == 'different':
            frozen = git('show', f'{REF}:{name}')
            if frozen.replace(b'\r\n', b'\n') == data.replace(b'\r\n', b'\n'):
                match = 'line_endings_only'
        checks[name] = dict(sha256=digest, bytes=len(data), source='local' if local.exists() else REF,
                            reference_blob=tree.get(name), snapshot_comparison=match,
                            previous_hash_match=(digest == previous[name]) if name in previous else None)
    return checks


def snapshot_tree():
    # Hash raw bytes for integrity only. The modeling pipeline never parses GPU predictors or outputs.
    def fingerprint(folder):
        digest = hashlib.sha256()
        count = size = 0
        for p, children, files in os.walk(folder, onerror=lambda err: (_ for _ in ()).throw(err)):
            children[:] = sorted(d for d in children if d not in ('.git', '.venv', '__pycache__', 'node_modules'))
            for name in sorted(files):
                file = Path(p, name)
                length = file.stat().st_size
                digest.update(file.relative_to(REPO).as_posix().encode() + b'\0' + bytes.fromhex(sha(file)))
                count += 1
                size += length
        return dict(path=folder.name, files=count, bytes=size, tree_sha256=digest.hexdigest())
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        return list(pool.map(fingerprint, sorted(d for d in REPO.glob('step*') if d.is_dir())))


def main(mode):
    before = REP / 'history_before.json'
    if mode == 'before' and not before.exists():
        save(before, git_state())
    if mode == 'before':
        src = sources()
        target = ROOT / '01_data/source_manifest.json'
        if target.exists():
            assert read(target)['files'] == src, 'source drift'
        else:
            save(target, dict(reference=REF, files=src))
        print('sources', len(src), flush=True)
        original = read(before)
        if 'tree' not in original:
            original['tree'] = snapshot_tree()
            save(before, original)
        print('historical files', sum(x['files'] for x in original['tree']))
    elif mode == 'after':
        original = read(before)
        now = git_state()
        now['tree'] = snapshot_tree()
        now['matches'] = {k:now[k] == original[k] for k in ('head','status','tree')}
        now['matches']['sources'] = sources() == read(ROOT/'01_data/source_manifest.json')['files']
        save(REP/'history_after.json', now)
        print(now['matches'])
        assert all(now['matches'].values())
    else:
        raise ValueError(mode)


def git_state():
    status = git('status','--porcelain=v1','-uall').decode().splitlines()
    return dict(head=git('rev-parse','HEAD').decode().strip(),
                status=[s for s in status if not s.startswith('?? CPU_step1/')],
                time=datetime.now().astimezone().isoformat())


if __name__ == '__main__':
    main(sys.argv[1])
