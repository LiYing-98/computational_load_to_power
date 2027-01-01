"""Read-only JointPower/step2 component audit for 0b2cb4ff163979c298953dc20aeaaf4a1bf87b3c.
Usage: python -B independent_gpu.py /path/to/full/checkout
Workload large files must already be restored. Uses published L/B receipts, not model weights.
"""
import argparse,math,hashlib,csv,gzip,json,statistics
from collections import Counter
from decimal import Decimal,localcontext
from datetime import datetime
from pathlib import Path
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('repo',type=Path)
ap.add_argument('--local',action='store_true',help='use audit staging layout')
a=ap.parse_args()
def src(p,short):return a.repo/(short if a.local else p)
def jp(p,short):return src('JointPower/step2/'+p,short)
def read(f):return json.loads(f.read_bytes())
def tab(f):
    with (gzip.open(f,'rt',encoding='utf-8-sig') if f.suffix=='.gz' else f.open(encoding='utf-8-sig')) as h:
        yield from csv.DictReader(h)
def require(flag,*msg):
    if not flag: raise ValueError(msg)
def stamp(s):return int(datetime.fromisoformat(s).timestamp())
def choice(v):return float(v['value'])
gpu=src('Training/step4/revision/registry/parameters.csv','params.csv')
cpu=src('Training/step5/revision/registry/candidates.csv','cpu.csv')
for f,d in [(gpu,'a5fdedf0753bd77d68b1f62e68d875126e1c3bbde15b9e23ad2339d408ee8110'),(cpu,'36c4bc1f5197489801584d1b16ba5d2922f4aa0e7bd30bc2a022b93533952d0c')]:
    require(hashlib.sha256(f.read_bytes()).hexdigest()==d,f)
f={int(z['cards']):choice(z) for z in tab(gpu) if z['registry_id'].startswith('S01_B0_') and z['registry_id'].endswith('_full')}
cp,=[choice(z) for z in tab(cpu) if z['params_id']=='candidate.C0.pooled.all']
def base(n):
    lo=max((x for x in f if x<=n),default=min(f));hi=min((x for x in f if x>=n),default=max(f))
    return f[lo] if lo==hi else (f[lo]*(hi-n)+f[hi]*(n-lo))/(hi-lo)
def audit(k):
    cases={}
    s=read(jp('results/'+k+'/base/summary.json',k+'_s.json'))
    hd=read(jp('configs/hosts_'+k+'.json','hosts_'+k+'.json'))
    tm=hd['training'];begin=stamp(s['start']);end=stamp(s['end'])
    ratio=hd['gpu_tdp_W']/tm['source_gpu_tdp_W']
    cp_w=cp*sum(hd['cpu_tdps_W'])/sum(tm['source_cpu_tdps_W'])
    lim=hd['limit_W'];tdp=hd['gpu_tdp_W'];sizes=Counter()
    src0='Workload/step2/results/'+s['scenario_id']+'/business/'
    train=src(src0+'training_jobs.csv',k+'_jobs.csv')
    for row in tab(train):
        n=int(row['allocated_gpus']);dt=min(end,stamp(row['end']))-max(begin,stamp(row['start']))
        if dt>0:sizes[n]+=n*dt
    tcard=sum(sizes.values());thost=sum(math.ceil(n/hd['cards'])*z//n for n,z in sizes.items())
    require(tcard==s['active_gpu_s'] and thost==s['active_node_s'],k,'training time')
    inf=[];hit=0;ic=0;sub=[];zero=[]
    path=src(src0+'inference_load.csv',f'../qa/{k}/inference_load.csv')
    by_time={(r['group_id'],r['start']):r for r in tab(path) if begin<=stamp(r['start'])<end}
    with localcontext() as ctx:
        ctx.prec=128
        for r in tab(jp('results/'+k+'/base/inference.csv.gz',k+'_inf.csv.gz')):
            orig=by_time.pop((r['group_id'],r['start']))
            for field in ('rho_online_exec','rho_batch_exec','rho_exec','duration_s'):
                require(Decimal(r[field])==Decimal(orig[field]),k,field)
            rho=Decimal(r['rho_exec'])
            require(rho==Decimal(orig['rho_online_exec'])+Decimal(orig['rho_batch_exec']),k,'rho')
            m,c=int(r['instances']),int(r['cards']);secs=int(orig['duration_s'])
            ref=float(r['ref_W']);w=ref*(1 if rho==1 else float(r['k_raw']))/c;used=min(w,lim)
            require(math.isclose(used*c,float(r['used_W']),abs_tol=1e-6),k,'inference cap')
            if rho==0:zero.append(dict(hour=r['start'],g=r['group'],pre_W=w,used_W=used))
            sub.append((w,used,m*c*secs)); hit+=int(w>lim)
            ic+=m*c*secs
    require(not by_time and ic==s['inference_gpu_s'],k,'inference schedule')
    def integrate(f):return math.fsum(f(w,u)*z for w,u,z in sub)/3_600_000
    iv=integrate(lambda w,u:u)
    i_s=len({r['host_id'] for r in tab(src(src0+'inference_slots.csv',k+'_slots.csv'))})*(end-begin)
    stats=dict(infer_rows=len(sub),infer_capped_rows=hit,infer_min_pre_W=min(w for w,u,z in sub),infer_max_pre_W=max(w for w,u,z in sub),infer_card_used_W=iv*3_600_000/ic,
        infer_tdp_instead_kWh=integrate(lambda w,u:min(w,tdp)),infer_used_kWh=iv,zero=zero,train_card_s=tcard,cp_per_active_host_W=cp_w,
        train_min_cards=min(sizes),train_max_cards=max(sizes),over64_card_s=sum(v for n,v in sizes.items() if n>64),
        train_base_tdp_instead_kWh=sum(min(tdp,base(n)*ratio)*v for n,v in sizes.items())/3_600_000)
    for name,mult in ([('base',1),('low',.9),('high',1.1)] if k in 'AB' else [('base',1)]):
        ss=s if name=='base' else read(jp('results/'+k+'/'+name+'/summary.json',k+'_'+name+'.json'))
        pre={n:base(n)*ratio*(mult if n>64 else 1)for n in sizes}
        train=math.fsum(min(lim,pre[n])*v for n,v in sizes.items())/3_600_000
        tc=thost*cp_w/3_600_000;tr=thost*hd['inference']['R_W']/3_600_000
        icpu=hd['inference']['C_W']*i_s/3_600_000;ir=hd['inference']['R_W']*i_s/3_600_000
        whole=math.fsum(s[x+'_s']*hd['states_W'][x] for x in ('idle','standby','off'))/3_600_000
        bare=s['unused_gpu_s']*hd['states_W']['bare']/3_600_000
        srv=train+tc+tr+icpu+ir+iv+whole+bare
        audit=dict(train_gpu=train,infer_gpu=iv,train_cpu=tc,train_residual=tr,infer_cpu=icpu,infer_residual=ir,whole=whole,bare=bare,server=srv)
        diff={kk:vv-ss[kk+'_kWh'] for kk,vv in audit.items()}
        require(max(map(abs,diff.values()))<1e-6,k,name,diff)
        cases[name]=dict(max_error_kWh=max(map(abs,diff.values())),inference_kWh=iv,training_kWh=train,server_kWh=srv,train_ave_W=train*3_600_000/tcard,training_N_above64_kWh=sum(min(lim,pre[n])*v for n,v in sizes.items() if n>64)/3_600_000)
    return dict(stats=stats,cases=cases)
print(json.dumps(dict(source='0b2cb4ff163979c298953dc20aeaaf4a1bf87b3c',scope='Direct S01/C0 and Workload job rows. Inference uses archived L/B values, checked against Workload execution ratios. Whole-host and bare seconds taken from published totals. No facility model rerun.',results={k:audit(k) for k in 'ABCD'}),indent=2))
