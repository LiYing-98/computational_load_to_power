"""Standalone audit of complete C/B/A planning exports only. Does not verify professional calls.
Usage: python -B controls/check_results.py --case C --export RESULTS --audit WORKLOAD_AUDIT_DIR
"""
import csv,math,sys,json,argparse
from pathlib import Path
from datetime import timedelta
from itertools import zip_longest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from check_inputs import HERE,need,stamp,get,scan

TIME=['active_node_s','active_gpu_s','unused_gpu_s','inference_gpu_s']
E=['infer_gpu','train_gpu','bare','cpu_split','residual_split','direct','whole',
   'server','shared','it','cooling','aux','loss','center']
ENERGY=[x+'_kWh' for x in E]
FIELDS=['start','end','center_valid_s']+TIME+ENERGY
def close(a,b,msg,ratio=False):
    need(math.isfinite(a) and math.isfinite(b) and math.isclose(a,b,
         rel_tol=1e-10 if ratio else 1e-9,abs_tol=1e-10 if ratio else 1e-6),f'{msg}: {a} vs {b}')
def number(z,tag):
    need(type(z) in (int,float,str) and str(z).strip()!='',tag+' numeric value missing')
    x=float(z)
    need(math.isfinite(x) and x>=0,tag+' must be finite and nonnegative')
    return x
def integer(z,tag):
    need(type(z) is int or (type(z) is str and z.isascii() and z.isdigit()),tag+' integer')
    need(int(z)>=0,tag+' negative')
    return int(z)
def energy(r,tag):
    v={k:number(r[k+'_kWh'],tag+' '+k) for k in E}
    close(v['server'],math.fsum(v[k] for k in E[:7]),tag+' server')
    close(v['it'],v['server']+v['shared'],tag+' IT')
    close(v['center'],math.fsum(v[k] for k in ('it','cooling','aux','loss')),tag+' center')
    return v
def row(z,t,ds):
    need(stamp(z['start'])==t and stamp(z['end'])==t+timedelta(seconds=ds),'clock '+str(t))
    close(number(z['center_valid_s'],'coverage'),ds,'incomplete '+str(t))
    w=[integer(z[k],k) for k in TIME]
    x=energy(z,str(t))
    if w[1]==0: close(x['train_gpu'],0,str(t)+' phantom training')
    if w[2]==0: close(x['bare'],0,str(t)+' phantom bare')
    if w[1]>0: need(x['train_gpu']>0,str(t)+' zero active training power in planning run')
    need(x['infer_gpu']>0 and x['it']>0,str(t)+' expected energized baseline')
    return w,x
def run(case,folder,audit):
    s=get(HERE/'reference.json')['scenarios'][case]
    t=stamp(s['manifest']['start'])
    stop=stamp(s['manifest']['end'])
    storage={k:[] for k in E}
    phys=[0]*4
    block=[]
    peak=-1
    hrows=scan(folder/'hour.csv')
    ha=scan(audit/'physical_hourly.csv')
    n=0
    for i,(r,a) in enumerate(zip_longest(scan(folder/'quarter.csv'),scan(audit/'physical_quarters.csv'))):
        need(None not in (r,a),'quarter or reference count')
        ti=t+timedelta(seconds=900*i)
        need(int(a['window_index'])==i and stamp(a['start'])==ti,'reference quarter')
        w,x=row(r,ti,900)
        need(w[:2]==[int(a[k]) for k in TIME[:2]],'training intersection '+str(ti))
        need(w[3]==s['inference_slot_count']*900,'deployed cards '+str(ti))
        expected=w[0]*s['gpus_per_host']-w[1]+(4*900 if case=='B' else 0)
        need(w[2]==expected,'unused cards '+str(ti))
        if case=='C' and i in (116,236):
            need(w[:2]==({116:[1800,5323],236:[1072,3216]}[i]),'C physical change')
        phys=[a+b for a,b in zip(phys,w)]
        block.append((w,x))
        for k in E:storage[k].append(x[k])
        peak=max(peak,4*x['center'])
        n+=1
        if len(block)==4:
            h=next(hrows,None)
            b=next(ha,None)
            need(h is not None and b is not None and int(b['hour_index'])==i//4,'hour missing')
            wh,xh=row(h,ti-timedelta(seconds=2700),3600)
            need(wh[:2]==[int(b[k]) for k in TIME[:2]],'reference hour')
            need(wh==[sum(z[0][j] for z in block) for j in range(4)],'physical hour')
            for k in E:close(xh[k],math.fsum(z[1][k] for z in block),'hour '+str(i//4)+' '+k)
            block=[]
    need(not block and n==s['windows'] and t+timedelta(seconds=n*900)==stop,'window count')
    need(next(hrows,None) is None and next(ha,None) is None,'surplus hour')
    need(phys==[s[k] for k in ('executed_node_s','executed_gpu_s','unused_gpu_s','inference_gpu_s')],'physical totals')
    z=get(folder/'summary.json')
    need(z['scenario_id']==s['scenario_id'] and z['business_version']==s['business_version'],'case identity')
    need(z['formal'] is False and z['scope']=='planning' and z['energy_complete'] is True,'summary scope')
    w,vs=row(z,t,n*900)
    need(w==phys,'summary time')
    sums={k:math.fsum(v) for k,v in storage.items()}
    for k in E:close(vs[k],sums[k],'period '+k)
    pue=sums['center']/sums['it']
    close(number(z['pue'],'pue'),pue,'pue',True)
    close(number(z['peak_15m_kW'],'peak'),peak,'peak')
    return dict(status='PASS',case=case,quarters=n,hours=n//4,calendar_s=n*900,
                center_kWh=sums['center'],pue=pue,peak_15m_kW=peak,
                scope='complete export arithmetic, time and reference occupancy only')
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--case',choices=['C','B','A'],required=True)
    a.add_argument('--export',type=Path,required=True)
    a.add_argument('--audit',type=Path,required=True)
    opt=a.parse_args()
    print(json.dumps(run(opt.case,opt.export,opt.audit),ensure_ascii=False,indent=2))
