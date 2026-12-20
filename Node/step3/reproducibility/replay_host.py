"""Repeat the grouped host comparisons from the audited table without changing the release."""
import csv,hashlib,sys,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'src'))
import host_model as model
import host_data as data
rows=data.read('audit/host_rows.csv')
for r in rows:
 for f in ('cpu_replacement_char','rack','positive','integrated','topology_conflict','eligible','H_by_rule','psu_bad','ram_bad'):
  assert r[f] in ('False','True')
  r[f]=r[f]=='True'
 r['point_W']=float(r['point_W'] or '0') if r['positive'] else None
assert sum(r['eligible']for r in rows)==969
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);data.ROOT=model.ROOT=d
 model.run(rows)
 for k in ('host_folds','host_train','host_inner'):
  p=Path('validation',k+'.csv')
  assert (d/p).read_bytes()==(root/p).read_bytes(),k
 p=Path('validation/host_metrics.csv')
 z=data.read(p)
 with (root/p).open(encoding='utf-8-sig',newline='')as f:ref=list(csv.DictReader(f))
 assert len(z)==len(ref)
 for x,y in zip(z,ref,strict=True):
  for col in ('pool','split','features','method','weighting','subset','n'):assert x[col]==y[col],col
  for col in ('MAE_W','MedAE_W','P90_W','bias_W','MAPE_pct'):
   if x[col] or y[col]:assert abs(float(x[col])-float(y[col]))<1e-4,(col,x[col],y[col])
 print('PASS',len(z),'metric rows and all grouping tables')
