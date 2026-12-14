from pathlib import Path
import os,hashlib,json
from datetime import datetime,timezone
from zipfile import ZipFile
import pandas as pd
import numpy as np
R=Path(__file__).resolve().parents[1]
P=R/'00_protocol';A=R/'01_data';B=R/'02_state_power';C=R/'03_mean_power_association'
D=R/'04_temporal_analysis';E=R/'05_simplification';REP=R/'reproducibility';OUT=R/'reports'
ZIP=Path(os.environ.get('NLR_ARCHIVE', A/'raw/dataset.zip'))
FAMS={'rate':'inference_online_rate_llama3_70b','finite':'inference_online_finite_llama3_70b','offline':'inference_offline_llama3_70b'}
def raw(f):return '00_raw_datasets/'+FAMS[f]+'/'
def agg(f):return '01_aggregated_datasets/'+FAMS[f]+'/'
def sha(p):
    with Path(p).open('rb') as io:return hashlib.file_digest(io,'sha256').hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
def read(p):return json.loads(Path(p).read_bytes())
def save(p,obj,freeze=False):
    s=json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False,default=lambda v:v.item() if isinstance(v,np.generic) else str(v))+'\n'
    if freeze and p.exists():
        if read(p)!=json.loads(s):raise ValueError(f'Frozen dependency changed: {p}')
    else:p.write_text(s,encoding='utf8')
def csv(df,p):
    df.to_csv(p,index=False,encoding='utf-8-sig',lineterminator='\n')
def check_archive():
    assert ZIP.is_file() and sha(ZIP)==read(A/'archive_receipt.json')['sha256']
def archive(preview=False):
    return ZipFile(A/'raw/dataset.part' if preview and not ZIP.exists() else ZIP)
def clock(s,origin):
    return (pd.Timestamp(str(s).replace('_',' '))-pd.Timestamp(origin)).total_seconds()
def host_code(s):return 'K'+hashlib.sha256(s.encode()).hexdigest()[:9]
def member(z,f,k):
    (x,)=[i for i in z.namelist() if i.startswith(raw(f)+k+'_wattameter_') and i.endswith('.log')]
    return x
def head(z,n):
    with z.open(n) as f:return [f.readline().decode().strip() for i in range(3)]
def identity(z,f):
    j=json.loads(z.read(raw(f)+'config.json')); sl=j.get('slurm',j)
    nm=sl['SLURM_NODELIST']
    x,y=member(z,f,'rapl'),member(z,f,'nvml')
    h,g=head(z,x),head(z,y)
    assert nm in x and nm in y and h[:2]==g[:2] and 'Tracking started' in h[1] and sl['SLURM_GPUS_ON_NODE']=='4'
    return dict(family=f,session_id='S_'+f,host_id=host_code(nm),job_id=h[0].split()[-1],origin=h[0].split()[1].replace('_',' '),
                model=sl['model'].split('/')[-1],slurm_cpus=int(sl['SLURM_CPUS_ON_NODE']),num_gpus=4,rapl_member=x,nvml_member=y,
                measurement_scope='single_host_local_observed',source_dataset_version='NLR_312_v2')
