"""Check the unmodified task package. This does not evaluate the candidate."""
from pathlib import Path
import csv,hashlib,json,re,sys
P=Path(__file__).resolve().parent

def need(ok, msg):
    if not ok: raise ValueError(msg)

def table(name):
    with (P/name).open('r',encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

def check():
    lines=(P/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines()
    seen=set()
    for line in lines:
        digest,name=line.split('  ',1)
        p=P/name
        need(name not in seen and p.resolve().is_relative_to(P) and p.is_file() and not p.is_symlink(),name)
        need(hashlib.sha256(p.read_bytes()).hexdigest()==digest,'file changed: '+name)
        seen.add(name)
    need('verify_kit.py' in seen and 'README.md' in seen and len(seen)>=20,'kit inventory')
    base=table('reference/original_requirements.csv')
    delta=table('templates/acceptance_delta.csv')
    tracks=table('reference/tracks.csv')
    ids={r['id'] for r in base}
    need(len(ids)==len(base)==64 and sum(k.startswith('J') for k in ids)==16,'prior requirements')
    need(all(r['status']=='NOT_RUN' for r in base+delta),'status of blank plans')
    doc=next(P.glob('Codex*.md')).read_text(encoding='utf-8')
    items=re.findall(r'^\| ((?:PAR|REC|EVD|REG)-\d\d) \| ([^|]+) \|$',doc,re.M)
    pairs=[(r['id'],r['criterion']) for r in delta]
    need(items==pairs and len(items)==len(dict(items))==30,'taskbook vs new requirements')
    need(all(set(r['original_refs'].split())<=ids for r in delta),'unknown prior requirement')
    refs=json.loads((P/'reference/baseline_metrics.json').read_bytes())['tracks']
    need(len(tracks)==len(refs)==16 and set(refs)=={r['case']+'/'+r['track'] for r in tracks},'tracks')
    windows=0
    for r in tracks:
        k=r['case']+'/'+r['track']
        need(int(r['hours'])==refs[k]['hours'] and int(r['hours'])*4==refs[k]['quarters'],k)
        windows+=refs[k]['quarters']
    need(windows==422208 and sum(r['execution']=='resume' for r in tracks)==4,'coverage')
    return dict(status='PASS',mode='task_package_only',files=len(seen),old=len(base),delta=len(delta),tracks=len(tracks),quarter_rows=windows)

if __name__=='__main__':
    try:print(json.dumps(check()))
    except Exception as e:
        print(json.dumps(dict(status='FAIL',reason=str(e))),file=sys.stderr)
        sys.exit(1)

