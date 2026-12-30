"""Isolated v2.1.1 cross-domain reconstruction (no candidate imports)."""
from pathlib import Path
import sys,json,os,gzip,hashlib
root=Path(__file__).resolve().parents[1]
os.chdir(root)
old=Path('../revision_2').resolve()
sys.path.insert(0,str(old/'src'))
import cooling21 as m
assert m.VERSION=='cooling21/2.1.1' and Path(m.__file__).parent==old/'src'
out=Path(sys.argv[1])
out.mkdir(parents=True)
summary={}
with gzip.open(out/'trace.jsonl.gz','xt',encoding='utf8') as f:
 for policy in ['fixed','capacity']:
  b=json.loads((old/'configs/C.json').read_text('utf-8-sig'))
  c=m.Config(b,policy)
  st=None;ys=[]
  for n in range(60):
   x=dict(start=st['start'] if st else b['start'],duration_s=60,site_id=c.site,boundary='site_IT_AC_input',
          it_kW=620,T_out_C=15.01 if n%2 else 14.99,solar_W_m2=0.,source='controlled')
   y=m.step(st,x,{},60,c)
   assert y['complete'] and y['mode_end']==('DX' if n%2 else 'FC')
   st=y['next_state'];ys.append(y)
   f.write(json.dumps([policy,n+1,x,y],allow_nan=False,separators=(',',':'))+'\n')
  summary[policy]={k:sum(y[k] for y in ys) for k in ['switches','protections','fc_limited_takeovers','E_cool_kWh','valid_s','unmet_s']}
  assert summary[policy]['switches']==59
print(summary)
summary.update(version=m.VERSION,sha256=hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest())
(out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf8')