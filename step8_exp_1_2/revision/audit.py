"""Read-only inventory of the original research. Never refresh the baseline implicitly."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / 'evidence'
BEFORE = OUT / 'before.json'
AFTER = OUT / 'after.json'
PUBLISHED = '65c41696'
WEIGHT = 'step8_exp_1_2/03_modeling/artifacts/full__B3_extra_trees.joblib'
EXPECTED = 'fbfd35a01abad386b84e9adb02633919e898ce01a86b4bf3e60d2ae2d8352c75'


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def inventory():
    paths = set()
    for base in ('step8_exp_1_2', 'Node/step6/src', 'cluster/step1/src', 'JointPower/step1/revision'):
        for p in (ROOT / base).rglob('*'):
            if p.is_relative_to(HERE) or any(x in p.parts for x in ('.runtime', '_runtime', '__pycache__', '.pytest_cache')):
                continue
            if p.is_file() and p.suffix != '.pyc':
                paths.add(p.relative_to(ROOT).as_posix())
    pins = json.loads((ROOT / 'cluster/step1/src/live_pins.json').read_bytes())
    paths.update(k for k in pins if (ROOT/k).is_file())
    observed = {k:sha(ROOT/k) for k in sorted(paths)}
    if observed[WEIGHT] != EXPECTED:
        raise ValueError('B3 SHA-256 mismatch')
    lock = json.loads((ROOT/'step8_exp_1_2/03_modeling/candidate_lock.json').read_bytes())
    if lock['primary'] != 'B3_extra_trees' or lock['artifact_hashes'][Path(WEIGHT).name] != EXPECTED:
        raise ValueError('candidate lock mismatch')
    return dict(files=observed, live_pins_unavailable_or_changed=[k for k,v in pins.items() if observed.get(k)!=v])


def save(path, obj, mode='w'):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open(mode, encoding='utf8',newline='\n') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)
        f.write('\n')


def git(*args):
    return subprocess.check_output(['git', *args],cwd=ROOT).decode().strip()


def verify():
    before = json.loads(BEFORE.read_bytes())
    after = inventory()
    changes = [k for k in sorted(set(after['files']) | set(before['files']))
               if after['files'].get(k) != before['files'].get(k)]
    save(AFTER,dict(**after, changes=changes, baseline_sha256=sha(BEFORE)))
    if changes:
        raise RuntimeError('Frozen research differs: '+repr(changes[:10]))
    return len(after['files'])


if __name__ == '__main__':
    if sys.argv[1:] == ['--record-original']:
        snap = inventory()
        save(BEFORE, dict(**snap, local_head=git('rev-parse','HEAD'),
                         branch=git('branch','--show-current'), published=git('rev-parse', PUBLISHED)), 'x')
        print(len(snap['files']),snap['live_pins_unavailable_or_changed'])
    else:
        print('unchanged:', verify())
