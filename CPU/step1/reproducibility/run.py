"""Verify the public CPU/step1 package, or request replay from the original archive."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def hashes():
    manifest=json.loads((ROOT/'reproducibility/artifact_manifest.json').read_bytes())
    for name,item in manifest['files'].items():
        path=(ROOT/name).resolve()
        if not path.is_relative_to(ROOT) or not path.is_file():
            raise RuntimeError('Missing file: '+name)
        with path.open('rb') as fp:
            if hashlib.file_digest(fp,'sha256').hexdigest()!=item['sha256']:
                raise RuntimeError('SHA-256 mismatch: '+name)
    print('Public SHA-256 checks passed:',len(manifest['files']),flush=True)
    return manifest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',nargs='?',choices=['hashes','verify','replay'],default='verify')
    p.add_argument('--with-views',action='store_true')
    a=p.parse_args()
    manifest=hashes()
    py=[sys.executable,'-B','-X','utf8']
    if a.action=='hashes':
        return
    subprocess.run([*py, ROOT/'reproducibility/review.py'],check=True)
    if a.action=='replay':
        if 'CPU_SOURCE_REPO' not in os.environ:
            p.error('Full replay requires the original research archive. See reproducibility/README.md.')
        base=Path(os.environ['CPU_SOURCE_REPO']).resolve()/'CPU_step1'
        original=base/'reproducibility/artifact_manifest.json'
        if not original.is_file() or hashlib.sha256(original.read_bytes()).hexdigest()!=manifest['original_manifest_sha256']:
            p.error('Original archive missing or fingerprint mismatch.')
        subprocess.run([*py,base/'reproducibility/run.py','replay']+(['--with-views'] if a.with_views else []),cwd=base,check=True)


if __name__=='__main__':
    main()
