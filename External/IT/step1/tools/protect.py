"""Read-only fingerprint of upstream inputs and tracked Git state. Run before and after."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[2]


def digest(b):
    return hashlib.sha256(b).hexdigest()


def git(*args):
    return subprocess.check_output(['git', '--no-optional-locks', *args], cwd=ROOT)


def snapshot():
    files = {}
    for folder in ('cluster/step1', 'prediction_code/step1', 'Node/step6'):
        # Skip transient caches, publication copies and development environments.
        for parent, dirs, names in os.walk(ROOT / folder):
            dirs[:] = [d for d in dirs if d not in {'.runtime', '.git', 'node_modules', '__pycache__', '.venv'}]
            for name in names:
                p = Path(parent) / name
                files[p.relative_to(ROOT).as_posix()] = digest(p.read_bytes())
    for folder in ['CPU', 'Node', 'Training', *['step'+str(x) for x in range(1,9)],
                   'step8_exp_1', 'step8_exp_1_2']:
        for name in ('README.md', 'reports/completion_handoff.md', 'reproducibility/manifest.csv'):
            p = ROOT / folder / name
            if p.is_file():
                files[p.relative_to(ROOT).as_posix()] = digest(p.read_bytes())
    return {'head':git('rev-parse','HEAD').decode().strip(),
            'branch':git('branch','--show-current').decode().strip(),
            'tracked_status_sha256':digest(git('status','--porcelain=v1','-z','-uno')),
            'upstream_file_count':len(files), 'sha256':files}


if __name__ == '__main__':
    name = sys.argv[1]
    if name not in ('before','after'):
        raise SystemExit('before | after')
    obj = snapshot()
    before = HERE / 'audit/before.json'
    if name == 'after':
        prev = json.loads(before.read_text(encoding='utf8'))
        obj = {'match':prev == obj,
               'different_files':[p for p in sorted(set(prev['sha256']) | set(obj['sha256']))
                                  if prev['sha256'].get(p) != obj['sha256'].get(p)],
               **{k:v for k,v in obj.items() if k != 'sha256'}}
    with (HERE/'audit'/(name+'.json')).open('x',encoding='utf8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, sort_keys=True)
    print({k:v for k,v in obj.items() if k != 'sha256'})
    if obj.get('match') is False:
        raise SystemExit(1)
