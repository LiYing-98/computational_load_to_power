"""Canonical equivalence independent of model installation."""
from pathlib import Path
import sys,io
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from verify import *
def stream_sha(p):
    with gzip.open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def equivalent(c):
    base=N/'results'/c/'base';other=base.parent/'restart'
    first=get(base/'seal.json');second=get(other/'seal.json')
    same={}
    for name in ('segments.csv.gz','quarter.csv','hour.csv','day.csv','month.csv','training.json','weather.csv.gz','inference.csv.gz','training.csv.gz','deployments.json.gz','selection.json.gz'):
        if name.endswith('.gz'):
            sums=[stream_sha(p/name) for p in (base,other)]
        else:sums=[sha(p/name) for p in (base,other)]
        need(sums[0]==sums[1],name);same[name]=sums[0]
    a=get(base/'summary.json');b=get(other/'summary.json')
    need(a.pop('run')=='base' and b.pop('run')=='restart' and a==b,'report')
    ch=[]
    for f in sorted((base/'checkpoints').glob('*.json'),key=lambda p:int(p.stem)):
        tt=[]
        for p in (base,other):
            cp=get(p/'checkpoints'/f.name);need(cp.pop('checksum')==sig(cp),'signature')
            need(cp.pop('binding_hash')==sha(p/'binding.json'),'binding')
            cp['lock'].pop('run')
            for part in cp['parts']:
                blk=p/'blocks'/part['quarters']
                need(sha(blk)==part.pop('quarter_sha256'),'quarter receipt')
                part['canonical']=stream_sha(blk)
            tt.append(cp)
        need(tt[0]==tt[1],'recovery '+f.name)
        ch.append(dict(time=cp['time'],sha=sig(cp),running=len(cp['running'])))
    perf=sorted([get(p) for p in other.glob('timing_*.json')],key=lambda v:v['start'])
    ids=[v['pid'] for v in perf]
    need(len(set(ids))==len(ids)>1,'process')
    need([v['start'] for v in perf]==([0,5097600,5184000] if c=='B' else [0,15724800]),'restart cuts')
    return dict(status='PASS',signatures=same,checkpoints=ch,pids=ids,elapsed_s=sum(v.get('total_s',v['progress'][-1]['elapsed_s']) for v in perf),max_kWh=0,summary_equal=True)
def cross():
    d=N/'audit/cross'
    x=get(d/'whole.json.gz')
    valid=get(d/'restarts.json')
    need(len(x['segments'])==290 and len(x['quarter'])==288 and len(x['hour'])==72,'C calendar')
    for name,facts in valid.items():
        assert facts['strict_final']
        ref=get(d/name/'continuous.json.gz');n=0
        for j,v in enumerate(facts['trace']):
            z=get(d/name/f'part{j}.json.gz')
            need(z['previous_segments']==n,'prefix')
            for item in z['segments']:
                orig=ref['segments'][n]
                for r in [orig,item]:
                    for inf in r['inference']:inf.pop('cache_hit')
                need(orig==item,'physical C '+str(n));n+=1
        need(n==len(ref['segments']),'length')
        for k in ('checkpoint','training_stats','quarter','hour','summary'):need(z[k]==ref[k],k)
    p=get(N/'audit/state/proof.json');need(len(p['rejections'])==14 and p['future_updated'],'mutations')
    for f in ('quarter.csv','hour.csv','segments.csv.gz'):
        need(sha(N/'audit/state/full'/f)==sha(N/'audit/state/resume'/f),'JP2 partial')
    return dict(status='PASS',matches=[w['matched'] for w in valid.values()],expected_rejections=len(p['rejections']))
def peaks(c):
    d=N/'results'/c/'base'
    rec=[]
    for x in rows(d/'quarter.csv'):
        rec.append((float(x['center_kWh']),x['start'],int(x['switches'])))
    selected={v[1]:f'peak{i+1}' for i,v in enumerate(sorted(rec,key=lambda z:-z[0])[:5])}
    selected[min(rec)[1]]='minimum'
    for v in rec:
        if v[2]>0:
            selected.setdefault(v[1],'first_switch');break
    loads={(x['start'],x['group']):x for x in rows(d/'inference.csv.gz') if x['start'] in {t[:13]+':00:00+08:00' for t in selected}}
    raw=N/'audit/business'/get(d/'summary.json')['scenario_id']
    jobs=defaultdict(list)
    for j in rows(raw/'job_placement.csv.gz'):
        for t in selected:
            if j['start']<(datetime.fromisoformat(t)+timedelta(minutes=15)).isoformat() and j['end']>t:jobs[t].append(j)
    samples=[]
    for x in rows(d/'segments.csv.gz'):
        at=x['start'];t=at[:14]+str(int(at[14:16])//15*15).zfill(2)+':00+08:00'
        if t not in selected:continue
        j=[z for z in jobs[t] if z['start']<=at<z['end']]
        need(sig(sorted(k['job_id'] for k in j))==x['jobs_sha256'],'trace')
        m=loads[at[:13]+':00:00+08:00','G01']
        samples.append(dict(label=selected[t],quarter=t,job_ids='|'.join(k['job_id'] for k in j),cards='|'.join(k['allocated_gpus'] for k in j),
            rho_live=m['rho_online_exec'],rho_batch=m['rho_batch_exec'],rho=m['rho_exec'],instance_W=m['used_W'],instances=m['instances'],**x))
    return samples
if __name__=='__main__':
    for c in sys.argv[1:] or ['C','A','B']:
        p=N/'audit'/f'equal_{c}.json'
        proof=cross() if c=='C' else equivalent(c)
        if c!='C':
            rs=peaks(c)
            with (N/'reports'/f'{c}_trace.csv').open('w',encoding='utf8',newline='') as f:
                w=csv.DictWriter(f,list(rs[0]));w.writeheader();w.writerows(rs)
        p.write_text(json.dumps(proof,indent=1),'utf8');print(c,proof['status'])

