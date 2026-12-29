"""Check package contents, the arithmetic oracle and (optionally) published input hashes."""
from pathlib import Path
import hashlib,argparse,json,sys
from cold_reference import report
def check(root,manifest):
    names=set()
    failed=[]
    for line in manifest.read_text(encoding='utf-8-sig').splitlines():
        value,rel=line.split('  ',1)
        path=(root/rel).resolve()
        if root not in path.parents or rel in names:raise ValueError('unsafe or duplicate path')
        names.add(rel)
        if not path.is_file():
            failed.append((rel,'missing'))
        elif hashlib.sha256(path.read_bytes()).hexdigest()!=value:
            data=path.read_bytes().replace(b'\r\n',b'\n')
            kind='line endings only' if any(hashlib.sha256(z).hexdigest()==value for z in (data,data.replace(b'\n',b'\r\n'))) else 'content differs'
            failed.append((rel,kind))
    print('matched',len(names)-len(failed),'/',len(names),manifest.name)
    for path,why in failed:print(path,why)
    if failed or not names: raise SystemExit(1)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline',type=Path)
    a=p.parse_args()
    base=Path(__file__).resolve().parents[1]
    check(base,base/'SHA256SUMS.txt')
    if json.loads((base/'reference/cold.json').read_text(encoding='utf-8'))!=report():
        sys.exit('cold reference differs; inspect numerical platform and Python before use')
    print('Checked arithmetic references, not candidate outputs.')
    if a.baseline: check(a.baseline.resolve(),base/'reference/baseline_sha256.txt')
