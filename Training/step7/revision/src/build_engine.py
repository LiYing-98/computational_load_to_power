"""Build an isolated runtime from the immutable baseline and the four revision modules.

Usage: python -B src/build_engine.py --base <work/base> --out <empty-new-path>
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parents[1]
CHANGED = {f'prototype/{name}.py' for name in ('flow', 'run', 'ledger', 'gpu_limits')}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    base = args.base.resolve(strict=True)
    out = args.out.resolve()
    if out.exists() or out.is_relative_to(ROOT) or out.is_relative_to(base):
        parser.error('choose a new directory outside the source and deliverable')
    with (ROOT/'audit/base_index.csv').open(encoding='utf-8-sig', newline='') as f:
        expected = {row['path']:row['sha256'] for row in csv.DictReader(f)}
    if len(expected) != 272 or any(not (base/path).resolve().is_relative_to(base)
                                   or sha(base/path) != digest for path, digest in expected.items()):
        raise ValueError('unverified Step7 baseline')
    files = {k for k in expected if k.startswith(('prototype/', 'parameters/'))} | CHANGED
    out.mkdir(parents=True)
    report=[]
    for name in sorted(files):
        revised = name in CHANGED
        source = (ROOT if revised else base) / name
        target = out / name
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(source,target)
        digest=sha(target)
        if digest != sha(ROOT / name):
            raise ValueError('unexpected runtime difference: '+name)
        report.append(dict(path=name, origin='revision' if revised else 'base',
                           previous_sha256=expected.get(name), sha256=digest))
    version=json.loads((out/'parameters/version.json').read_bytes())
    for file,digest in version['tables'].items():
        if sha(out/'parameters'/file)!=digest:
            raise ValueError('unexpected parameter digest: '+file)
    with (out/'runtime_files.csv').open('x',encoding='utf-8-sig',newline='')as f:
        writer=csv.DictWriter(f,fieldnames=list(report[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(report)
    print('Validated',len(report),'runtime files.',version['version'])


if __name__=='__main__':
    main()
