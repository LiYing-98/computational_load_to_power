"""Two-deployment interface tests. Requires the project's verified frozen environment.
Does not fit a model, modify the host project, or infer annual demand.
"""
import argparse, csv, math, sys, json, hashlib, tempfile, functools, platform
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('--root',type=Path,required=True,help='Root containing cluster/step1, Node/step6, step8, step8_exp_1_2')
p.add_argument('--out',type=Path,required=True,help='New output directory')
p.add_argument('--lib',type=Path,help='Optional verified Python dependency directory')
a=p.parse_args()
a.out.mkdir(parents=True,exist_ok=False)
if a.lib: sys.path.insert(0,str(a.lib.resolve()))
sys.path.insert(0,str(a.root.resolve()/'cluster/step1'))
from src import live
import sklearn
if sklearn.__version__!='1.7.2':raise ValueError('This fixture pins scikit-learn 1.7.2. Use the matching environment.')
tmp=tempfile.TemporaryDirectory()
live.WORK=Path(tmp.name)
L=live.Live()
if L.error: raise ValueError(L.error)
@functools.lru_cache(None)
def original(ref,rho):
    v=L('frozen',ref,rho)
    if v['support_status'] not in ('outside_observed_rho_range','sparse_rho_neighbourhood','observed_neighbourhood','defined_reference_anchor'):
        raise ValueError((ref,rho,v['reason']))
    if v['support_status'] in ('observed_neighbourhood','defined_reference_anchor'):
        if not (v['G_group_W'] and v['G_group_W']>0 and math.isfinite(v['G_group_W'])): raise ValueError(v)
    return v
def W(ref,x):return original(ref,x)['G_group_W']
def certified(ref,x,toward):
    for _ in range(8):
        if W(ref,x) is not None:return x
        x=math.nextafter(x,toward)
    raise ValueError('Unable to verify boundary through the native provider')
def write(name,rows):
    with (a.out/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def ranges(ref):
    if W(ref,.501) is None or W(ref,1.) is None:raise ValueError(ref)
    import predict_power_ratio as api
    lock=api.read_json(api.LOCK)
    f='full__'+lock['primary']+'.joblib'
    dom=api._load(f,lock['artifact_hashes'][f])['domain']
    row=L.session.anchor.design('L1')[0].loc[ref]
    obs=list(map(float,dom.ranges[tuple(row[c] for c in dom.keys)]))
    assert obs and 0<min(obs)<=max(obs)<1
    sect=[]
    for x in obs:
        left=certified(ref,max(obs[0],x-.05),x)
        right=certified(ref,min(obs[-1],x+.05),x)
        if sect and left<=sect[-1][1]:sect[-1][1]=max(sect[-1][1],right)
        else:sect.append([left,right])
    return sect
def evaluate(ref,rho,sect):
    if not math.isfinite(rho) or not 0<=rho<=1:raise ValueError('Invalid execution ratio')
    raw=original(ref,rho) if rho>0 else {}
    native=raw.get('support_status','not_called_zero')
    b=None
    if raw.get('G_group_W') is not None:
        l=rho;method='reference' if rho==1 else 'direct'
    elif rho<sect[0][0]:
        l=sect[0][0];method='zero_proxy' if rho==0 else 'low_proxy'
    elif rho>sect[-1][1]:
        l=sect[-1][1];b=1.;method='high_interpolation'
    else:
        pair=next((i for i in range(len(sect)-1) if sect[i][1]<rho<sect[i+1][0]),None)
        if pair is None:raise ValueError('Not an approved gap')
        l=sect[pair][1];b=sect[pair+1][0];method='gap_interpolation'
    wl=W(ref,l);wr=W(ref,b) if b is not None else None
    y=wl if wr is None else wl+(rho-l)/(b-l)*(wr-wl)
    return dict(ref_id=ref,rho=rho,original_status=native,original_group_W=raw.get('G_group_W'),
                planning_method=method,rho_left=l,left_group_W=wl,rho_right=b,right_group_W=wr,
                planning_group_W=y,reference_W=W(ref,1.),raw_request_sha256=raw.get('request_sha256'),
                left_request_sha256=original(ref,l)['request_sha256'],right_request_sha256=original(ref,b)['request_sha256'] if b else None)
results=[];sections=[]
for ref in ['P0010','P0123']:
    seg=ranges(ref)
    for u,v in seg:
        sections.append(dict(ref_id=ref,rho_min=u,rho_max=v,lower_W=W(ref,u),upper_W=W(ref,v)))
    for r in [0.,.03,.10,.20,.23,.473,.501,.57,.71,.90,.99,1.]:
        results.append(evaluate(ref,r,seg))
write('frozen_points.csv',results)
write('support_intervals.csv',sections)
grid_path=a.root.resolve()/'JointPower/step1/sources/execution/JointPower_step1/data/profile_grid.csv'
if grid_path.is_file():
    with grid_path.open(encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            v=original(row['ref_id'],float(row['rho']))
            assert v['support_status']==row['support_status']
            if row['G_group_W']: assert abs(v['G_group_W']-float(row['G_group_W']))<1e-6
            else: assert v['G_group_W'] is None
meta=dict(python=platform.python_version(),sklearn=sklearn.__version__,mode='frozen',model_version=L.session.version,sources=L.session.sources,
          grid12_check=grid_path.is_file(),count=len(results),native_calls=len(L.trace))
(a.out/'frozen_run.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
print(len(results),'rows,',len(sections),'intervals;',len(L.trace),'native queries')
