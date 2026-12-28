"""Check paired coverage and compare an independently generated, clean history directory."""
import argparse,csv,hashlib,json
from pathlib import Path
from decimal import Decimal
from collections import Counter
p=argparse.ArgumentParser()
p.add_argument('--fresh',type=Path,required=True)
p.add_argument('--reference',type=Path,default=Path(__file__).resolve().parents[1])
p.add_argument('--receipt',type=Path)
a=p.parse_args()
assert __debug__ and a.fresh.resolve()!=a.reference.resolve()
def read(name):
    with (a.fresh/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def counts(v):
    return [len({t['run_id'] for t in v}),len(v)]
obs=read('results/hist_observations.csv')
assert counts([t for t in obs if t['status']=='candidate'])==[46,334]
assert counts([t for t in obs if t['status']=='short_tail'])==[46,46]
maxres=Decimal(0)
for file,total,completed,cancelled in [('windows',[22,118],[19,103],[3,15]),('hist_hours',[10,20],[7,17],[3,3])]:
    v=read('results/'+file+'.csv')
    base=[r for r in v if r['branch']=='F+C1']
    assert counts(base)==total
    assert counts([r for r in base if r['cohort']=='completed'])==completed
    assert counts([r for r in base if r['cohort']=='cancelled'])==cancelled
    z=Counter((r['run_id'],r['start_us'],r['end_us'],r['valid_us'],r['mask_sha256'],r['configuration']) for r in v)
    assert len(z)==len(base) and all(n==(4 if k[-1].startswith('LoRA') else 3) for k,n in z.items())
    maxres=max(maxres,max(abs(Decimal(r['error_K_W'])-Decimal(r['error_G_W'])-Decimal(r['error_Cp_W'])) for r in v))
assert maxres<Decimal('1e-9')
out={}
for sub in ['audit','results','figures']:
    artefacts=[f for f in (a.reference/sub).glob('hist*') if f.is_file()]
    if sub=='results':artefacts.extend(a.reference/sub/t for t in ['windows.csv','coverage.csv','scores.csv'])
    for f in sorted(artefacts):
        name=f.relative_to(a.reference)
        assert sha(f)==sha(a.fresh/name),name
        out[name.as_posix()]=sha(f)
assert len(out)>=25
receipt=dict(status='PASS',files_identical=len(out),max_hour_or_quarter_identity_residual_W=str(maxres),sha256=out)
if a.receipt:a.receipt.write_bytes((json.dumps(receipt,indent=2)+'\n').encode())
print(receipt['status'],len(out),'history files identical, maximum residual',maxres,'W')
