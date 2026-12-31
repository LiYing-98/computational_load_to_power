"""Read-only model audit, LiYing-98/computational_load_to_power 0b2cb4ff163979c298953dc20aeaaf4a1bf87b3c.
Run python -B independent_models.py /path/to/checkout with sklearn 1.7.2, numpy, pandas and pyarrow.
Executes original B3 on all published inference rows, compares L with archive when present.
For context only, compares unmodified L × B with source load-scan observations, prior to any
scenario-specific 750 W cap. These are not validation against the synthetic center.
"""
import argparse, csv, gzip, hashlib, json, math, sys
from decimal import Decimal
from pathlib import Path
import pandas as pd

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("repo", type=Path)
p.add_argument("--local", action="store_true", help="use audit staging layout")
a = p.parse_args()
root = a.repo.resolve()

def require(flag,*message):
    if not flag:
        raise ValueError(message)
def check(path, fingerprint):
    require(hashlib.sha256(path.read_bytes()).hexdigest()==fingerprint,'SHA-256 mismatch',path)
    return path
def source(path, short):
    return root/(short if a.local else path)
def jp(path, short):
    return source('JointPower/step2/'+path, short)

stage = root/'step8_exp_1_2/revision_2'
check(stage/'raw_ratio_v2.py','8ca9f6d8f1bdd6fc9ece8c4a3aaf46d0d7e77eebed0f32872180956ea8a3ec48')
check(stage/'standard.py','dfadea5894e684ad925b69c631f813dd64ada0d76ab255f81891cbb7ccec5eba')
sys.path.insert(0, str(root))
from step8_exp_1_2.revision_2 import raw_ratio_v2 as direct
require(Path(direct.__file__).resolve() == stage/'raw_ratio_v2.py','imported another version')
data='step8_exp_1_2/01_data/'
features_path = source(data+'reference_features.parquet','ref.parquet')
features = pd.read_parquet(features_path).set_index("paper_row_id",verify_integrity=True)
anchors = pd.read_parquet(source(data+'reference_anchors.parquet','reference_anchors.parquet')).set_index('ref_paper_row_id',verify_integrity=True)
pairs = pd.read_parquet(source(data+'pair_master.parquet','pair_master.parquet'))
levels={}
for key,sha in [('L1','e181fa4870fd50f28ab5f5527c1c0d4161dee7a5183aa2e78b193ba713c81800'),('L3','e04312f90e5de3a99541a42e1b022167078014c2af343d76d35fa7b8684f3a9a')]:
    path=check(source('step8/revision_2/evidence/replay/new/'+key+'.parquet',key+'.parquet'),sha)
    levels[key]=pd.read_parquet(path).set_index('paper_row_id',verify_integrity=True)

def context(pid, ref, group):
    anchor=anchors.loc[pid]
    d=pairs.loc[pairs.ref_paper_row_id==pid]
    out=direct.predict_many('B3',d.rho_request.tolist(),group['inputs_B'])
    scan=[]
    for row,res in zip(d.itertuples(),out,strict=True):
        pred=ref['total_w']*res['k']
        scan.append(dict(id=row.point_paper_row_id,rho=row.rho_request,observed_W=row.P_point_total_W,
            precap_L_times_B_W=pred,error_pct=100*(pred/row.P_point_total_W-1)))
    return dict(split=anchor['split'],anchor_observed_W=float(anchor.P_ref_total_W),
                anchor_L_error_pct=100*(ref['total_w']/float(anchor.P_ref_total_W)-1),scan=scan)

def audit(key):
    cfg=json.loads(jp('configs/'+key+'.json',key+'.json').read_bytes())
    check(features_path,cfg['sha256'])
    with gzip.open(jp(f'results/{key}/base/deployments.json.gz',key+'_dep.json.gz')) as fh:
        dep=json.load(fh)
    with gzip.open(jp(f'results/{key}/base/inference.csv.gz',key+'_inf.csv.gz'),'rt',encoding='utf-8-sig') as fh:
        rows=list(csv.DictReader(fh))
    require(set(dep)==set(cfg['groups'])=={r['group_id'] for r in rows},key,'group mismatch')
    report={}
    for g,group in dep.items():
        choice=cfg['groups'][g]
        pid,level=choice['profile'],choice['L']
        require(group['B']==choice['B']=='B3' and group['L']==level,key,g,'level')
        for vector in [cfg['profiles'][pid]['features'],group['inputs_L'],group['inputs_B']]:
            for f,v in vector.items():
                require(features.loc[pid,f]==v,key,g,f,v,features.loc[pid,f])
        ref=group['reference']
        require(levels[level].fit_id.unique().tolist()==[ref['fit_id']],key,'unknown fit_id')
        in_replay=pid in levels[level].index
        if in_replay:
            for f,v in ref.items():
                require(levels[level].loc[pid,f]==v,key,g,'reference',f)
        part=[r for r in rows if r['group_id']==g]
        rhos=[Decimal(r['rho_exec']) for r in part]
        pred=direct.predict_many('B3',rhos,group['inputs_B'])
        errors=[]
        for r,rho,b in zip(part,rhos,pred,strict=True):
            require(r['L']==level and r['fit_id']==ref['fit_id'] and r['B']==b['level']=='B3',key,g,'fit')
            require(b['sha256']==group['ratio_model']['sha256'] and b['candidate_id']==group['ratio_model']['candidate_id']==r['ratio_id'],key,g,'B3')
            require(b['prediction_available'] and float(rho)==b['rho_request'],key,g,'rho')
            require(float(r['ref_W'])==ref['total_w'] and int(r['cards'])==features.loc[pid,'x_hardware_num_gpus'],key,g,'ref')
            require(r['endpoint']==str(rho==1),key,g,'endpoint')
            used=1. if rho==1 else b['k']
            errors.append(abs(b['k']-float(r['k_raw'])))
            require(abs(used-float(r['k_used']))<1e-12 and abs(ref['total_w']*b['k']-float(r['model_W']))<1e-8 and abs(ref['total_w']*used-float(r['precap_W']))<1e-8,key,g,'meter')
        require(max(errors)<1e-12,key,g,'k')
        report[g]=dict(id=pid,L=level,fit=ref['fit_id'],L_total_W=ref['total_w'],L_replay_row_verified=in_replay,
            model_input_fields_matched=dict(L=len(group['inputs_L']),B=len(group['inputs_B'])),
            B3_rows=len(pred),max_k_error=max(errors),rho_zero=rhos.count(0),rho_full=rhos.count(1),
            k_raw_min=min(b['k'] for b in pred),k_raw_max=max(b['k'] for b in pred),
            over_1_excluding_full=sum(b['k']>1 and r!=1 for b,r in zip(pred,rhos)),source_context=context(pid,ref,group))
    return report

out={k:audit(k) for k in 'ABCD'}
all_groups=[g for groups in out.values() for g in groups.values()]
print(json.dumps(dict(commit='0b2cb4ff163979c298953dc20aeaaf4a1bf87b3c',scope=__doc__,B3_total=sum(g['B3_rows'] for g in all_groups),
                      max_k_error=max(g['max_k_error'] for g in all_groups),L_archived_rows=sum(g['B3_rows'] for g in all_groups if g['L_replay_row_verified']),results=out),
                 indent=2,ensure_ascii=False,allow_nan=False))
