"""Read-only inventory of the canonical inputs, locks, executable code and outputs."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REPO = ROOT.parent
LEVELS = ('L0', 'L0A', 'L1', 'L2', 'L3', 'L4')


def digest(path):
    with path.open('rb') as stream:
        import hashlib
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n',
                    encoding='utf-8', newline='\n')


def git(*args):
    return subprocess.check_output(['git', '-c', 'core.quotepath=false', *args], cwd=REPO).decode('utf-8')


def inventory():
    status = git('status', '--porcelain=v1', '-unormal', '--', '.', ':(exclude)step8/revision').splitlines()
    paths = set()
    for folder in ('00_protocol', '02_feature_engineering', '06_candidate_lock', 'scripts', 'tests',
                   '01_data/04_model_inputs', '01_data/03_targets', '08_confirmatory/predictions'):
        paths.update((ROOT / folder).rglob('*'))
    paths.update((ROOT / '07_final_fit').glob('*.json'))
    for entry in (ROOT / '07_final_fit/unique_fits').glob('F_*'):
        paths.update(entry.glob('*.json'))
        paths.update((entry / 'full_fit').glob('*'))
    for pattern in ('01_data/02_master/*.parquet', '08_confirmatory/*.json',
                    '08_confirmatory/metrics/*.csv', '09_final_evaluation/final_research_report.md',
                    '08_confirmatory/confirmatory_results.xlsx', 'reports/github_publish_manifest.json',
                    '12_reproducibility/modeling_package_versions.json', 'reports/whole_task_completion_receipt.json'):
        paths.update(ROOT.glob(pattern))
    hashes = {p.relative_to(ROOT).as_posix(): digest(p) for p in sorted(paths)
              if p.is_file() and '__pycache__' not in p.parts}
    return dict(branch=git('branch', '--show-current').strip(), head=git('rev-parse','HEAD').strip(),
                git_status_count=dict(Counter(row[:2] for row in status)),
                status_sha256=sha256('\n'.join(status).encode()).hexdigest(),
                tracked_modifications=[row for row in status if row[:2].strip() == 'M'],
                status_scope='git status --porcelain=v1 -unormal, excluding step8/revision',
                hashes=hashes)


def environment():
    from step8.scripts.engine import _backend_packages
    _backend_packages()
    import numpy, pandas, sklearn, scipy, pyarrow, joblib, threadpoolctl, xgboost, catboost
    packages = {m.__name__.replace('sklearn', 'scikit-learn'):m for m in
                (numpy, pandas, sklearn, scipy, pyarrow, joblib, threadpoolctl, xgboost, catboost)}
    return dict(python=sys.version, executable=sys.executable, platform=platform.platform(),
                versions={name:m.__version__ for name,m in packages.items()},
                module_paths={name:m.__file__ for name,m in packages.items()},
                expected=read(ROOT/'12_reproducibility/modeling_package_versions.json'))


if __name__ == '__main__':
    before = HERE/'baseline/originals.json'
    if before.exists():
        raise SystemExit('Preserve the initial inventory')
    save(before, inventory())
    save(HERE/'baseline/environment.json', environment())
