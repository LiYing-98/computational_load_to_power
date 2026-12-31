from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
from JointPower.step2.src.trace import *
cache=N/'local/business/cache'
result={}
for c in 'CABD':
    p=N/'results'/c/'base'
    groups=read(p/'deployments.json.gz')
    first=next(iter(groups.values()))
    i=next(iter(first['instances']))
    h,k=first['instances'][i][0]
    s=read(p/'summary.json')
    start=s['peak_15m_at']
    left=s['start'] if c=='C' else start
    src=W/s['scenario_id']
    sample=query_window(src,c,p,left,host=h,slot=k,instance=i,version=s['business_version'],cache=cache)
    assert sum(r['overlap_s'] for r in sample['segments'])==900
    assert all(r['host']['slots'][k]['owner']==i for r in sample['segments'])
    data0=sample['segments'][0]
    j=next(iter(data0['active_jobs']),None)
    if j is None:
        with gzip.open(p/'training.csv.gz','rt') as f:
            x=next(csv.DictReader(f));j=x['job_id'];left=max(s['start'],x['start'])
    job=query_window(src,c,p,left,job=j,cache=cache)
    assert job['segments'] and job['segments'][0]['training']['row']['job_id']==j
    result[c]=dict(inference=sample,training=job)
    print(c,i,j,len(sample['segments']),flush=True)
save(N/'audit/traces.json.gz',result)

