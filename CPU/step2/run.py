"""Read-only verification of a delivered CPU_step2 tree. No model fitting or network access."""
from pathlib import Path
import hashlib,json,sys,argparse
ROOT=Path(__file__).resolve().parent
def verify():
    manifest=json.loads((ROOT/'reproducibility/artifact_manifest.json').read_bytes())
    errors=[]
    for name,r in manifest['files'].items():
        p=(ROOT/name).resolve()
        if not p.is_relative_to(ROOT) or not p.is_file() or p.stat().st_size!=r['bytes']:
            errors.append(name);continue
        with p.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=r['sha256']:errors.append(name)
    if errors:raise SystemExit('Missing or changed files: '+', '.join(errors))
    acceptance=json.loads((ROOT/'reproducibility/acceptance_receipt.json').read_bytes())
    print(len(manifest['files']),'artifacts verified;',acceptance['status'],'; engineering approval:',acceptance['engineering_approval'])
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['verify'])
    parser.parse_args()
    verify()
