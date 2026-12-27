"""Replay archived requests. Pass a separate empty directory as working directory. No package needed."""
import sys,csv,json,subprocess,hashlib,os
from pathlib import Path
base=Path(__file__).resolve().parents[1]
wd=Path(sys.argv[1]).resolve()
if not wd.is_dir()or wd.is_relative_to(base)or list(wd.iterdir()):raise ValueError('supply an empty external working directory')
def sha(b):return hashlib.sha256(b).hexdigest()
with (base/'examples/index.csv').open(encoding='utf-8-sig',newline='')as f:items=list(csv.DictReader(f))
rows=[]
for i in items:
    b=(base/i['request']).read_bytes();wanted=(base/i['response']).read_bytes()
    a=subprocess.run([sys.executable,'-I','-B','-c',
        'import sys,runpy;sys.path.insert(0,sys.argv[1]);sys.argv=sys.argv[2:];runpy.run_path(sys.argv[0],run_name="__main__")',
        str(base/'prototype'),str(base/'prototype/run.py'),'-'],cwd=wd,input=b,capture_output=True,timeout=60)
    # -I ignores user packages and environment search path, -B disables bytecode writes.
    rec=dict(case_id=i['case_id'],exit_code=a.returncode,stderr_bytes=len(a.stderr),
        same_input=sha(b)==i['request_sha256'],byte_equal=a.stdout==wanted,
        digest_equal=sha(a.stdout)==i['response_sha256'],no_local_outputs=not list(wd.iterdir()))
    rec['passed']=a.returncode==0 and not a.stderr and all(rec[k] for k in ['same_input','byte_equal','digest_equal','no_local_outputs'])
    rows.append(rec)
print('replayed',len(rows),'passed',sum(v['passed']for v in rows),flush=True)
if not all(r['passed']for r in rows):raise SystemExit([r for r in rows if not r['passed']][:2])
if '--write' in sys.argv[2:]:
    with (base/'tests/replay.csv').open('x',encoding='utf-8-sig',newline='')as f:
        cw=csv.DictWriter(f,list(rows[0]),lineterminator='\n');cw.writeheader();cw.writerows(rows)
