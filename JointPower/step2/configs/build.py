"""Extract pre-run observations only. Never read power labels."""
from pathlib import Path
import csv,json,hashlib
import pandas as pd
D=Path(__file__).resolve().parent; R=D.parents[2]
ref='step8_exp_1_2/01_data/reference_features.parquet'
v=pd.read_parquet(R/ref).set_index('paper_row_id')
def save(name,d):(D/name).write_text(json.dumps(d,ensure_ascii=False,indent=1,allow_nan=False)+'\n','utf8')
save('precision.json',dict(version='JP2-precision-1',source=ref,vocabulary=sorted(v.x_model_benchmark_weight_precision.unique()),aliases={'bf16':'bfloat16','bfloat16':'bfloat16'}))
for c,name,id in [('C','C_crossday','P0399'),('D','custom_example','P0399'),('A','A_baseline_2025','P0016'),('B','B_leap_2040','P0010')]:
    p=R/'Workload/step2/results'/name/'business'
    m=json.loads((p/'manifest.json').read_bytes())
    row=json.loads(v.loc[id].to_json(double_precision=15))
    # Only original measurements of task structure, not derived features or post-run data.
    fields={k:v.loc[id,k].item() if hasattr(v.loc[id,k],'item') else v.loc[id,k] for k,x in row.items() if x is not None and k.startswith(('x_deployment_','diag_','x_model_','x_workload_')) and k.split('_')[-1] not in ['rms','moment','cv']}
    groups={g['group_id']:dict(profile=id,L='L1' if c in 'CD' else 'L3',B='B3',**{k:g[k] for k in ['features_key','ref_id','deployment_id','service_id','pool_mode']}) for g in csv.DictReader((p/'inference_groups.csv').open(encoding='utf-8-sig'))}
    save(c+'.json',dict(scenario_id=name,version='JP2.0-planning-1',business_version=m['business_version'],layout_version=m['layout_version'],site='site_'+c+'.json',hardware='hosts_'+c+'.json',source=ref,sha256=hashlib.sha256((R/ref).read_bytes()).hexdigest(),groups=groups,
        profiles={id:dict(features=fields,gpu_profile_id='nvidia_b200_sxm6_180gb_reference_proxy',cards=int(row['x_hardware_num_gpus']))},basis='Same profile, parallelism, nominal service and concurrency for every instance in group. Synthetic capacity reference.'))
save('stress.json',dict(low=0.90,high=1.10,only_above=64,method='upper only'))

