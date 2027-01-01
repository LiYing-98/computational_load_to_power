"""Verify this task package only. Does not import the stage or judge any forecast."""
from pathlib import Path
import re,hashlib,json,sys,csv
P=Path(__file__).resolve().parent
def need(ok,reason):
    if not ok:raise ValueError(reason)
def table(f):
    with (P/f).open(encoding='utf-8-sig',newline='')as h:return list(csv.DictReader(h))
def run():
    entries=(P/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines()
    files=set()
    for ln in entries:
        expected,k=ln.split('  ',1);path=P/k
        need(k not in files and path.resolve().is_relative_to(P) and path.is_file() and not path.is_symlink(),k)
        need(hashlib.sha256(path.read_bytes()).hexdigest()==expected,'digest mismatch: '+k)
        files.add(k)
    need({'verify_kit.py','README.md','controls/cli23.py','controls/roles.py','controls/roles.md','controls/compare16.py','prior/SHA256SUMS.txt','templates/acceptance_delta.csv','reference/tracks.csv'}<=files,'missing task materials')
    doc=next(P.glob('Codex*.md'))
    need(doc.name in files,'taskbook missing')
    old=table('reference/requirements_1_1.csv')
    new=table('templates/acceptance_delta.csv')
    prior={row['id'] for row in old}
    pairs=re.findall(r'^\| ((?:DEP|CMD|SER|LOG|CHK)-\d\d) \| ([^|]+) \|$',doc.read_text(encoding='utf8'),re.M)
    need(len(old)==len(prior)==94 and len(new)==len(dict(pairs))==23,'requirement count')
    need(pairs==[(r['id'],r['criterion'])for r in new],'document/table mismatch')
    need(all(set(r['previous_refs'].split())<=prior for r in new),'unknown requirement')
    need(all(r['status']=='NOT_RUN'for r in old+new),'template has results')
    tracks=table('reference/tracks.csv')
    expected={f"{r['case']}/{r['track']}":int(r['hours']) for r in tracks}
    frozen=json.loads((P/'prior/evidence/numeric.json').read_bytes())
    need(len(tracks)==len(expected)==16 and expected=={r['track']:r['hours'] for r in frozen['rows']},'scenarios')
    need(sum(x['execution']=='resume'for x in tracks)==4 and sum(expected.values())==105552,'duration')
    return dict(status='PASS',scope='task_package_only',verified_files=len(files),previous=94,new=23,tracks=16)
if __name__=='__main__':
    try:print(json.dumps(run()))
    except Exception as e:
        print(json.dumps(dict(status='FAIL',reason=str(e)),ensure_ascii=False),file=sys.stderr)
        sys.exit(1)
