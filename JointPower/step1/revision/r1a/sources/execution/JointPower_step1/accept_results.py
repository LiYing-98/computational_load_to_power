"""Audit the specified complete JointPower pilot only. Never import into the model."""
import argparse
import csv
from datetime import datetime, timedelta
import json
import math
from pathlib import Path
import sys

KIT=Path(__file__).resolve().parent
DATA=KIT/'data'
ORIGIN=datetime.fromisoformat('2026-01-01T00:00:00+08:00')
CASES=('E1','E2','E3','E4','E5L','E5H','E6')
ENERGY=('train','server','shared','it','cooling','other_aux','supply_loss','center')
Q='case_id slot start duration_s hosts active_train_hosts infer_gpu_kW infer_cpu_kW infer_residual_kW infer_kW train_gpu_kW train_cp_kW train_rp_kW train_kW server_kW shared_kW it_kW T_out_C solar_W_m2 T_end_C cooling_kW other_aux_kW supply_loss_kW center_kW center_kWh status'.split()
D=['case_id','valid_s']+[k+'_kWh' for k in ENERGY]+['mean_kW','peak_kW','peak_start','min_kW','load_factor','pue']
P='slot start it_kW center_kW fixed_kW matched_kW'.split()
TOL=1e-6

def need(ok,info):
    if not ok:raise ValueError(info)

def read(path,keys=()):
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        names=reader.fieldnames or []
        need(names and len(names)==len(set(names)),f'{path}: empty or duplicate header')
        need(set(keys)<=set(names),f'{path}: missing {set(keys)-set(names)}')
        rows=list(reader)
        need(all(None not in x and None not in x.values() for x in rows),f'{path}: malformed CSV')
        return rows

def compare(row,ref,where,strict=False):
    for k,v in ref.items():
        w=row[k]
        if isinstance(v,str):
            need(w==v,f'{where} {k}: text or timestamp mismatch')
        elif type(v) is int:
            need(str(w)==str(v),f'{where} {k}: integer mismatch')
        else:
            a,b=float(w),float(v)
            tol=1e-9 if strict or k in ('load_factor','pue') else TOL
            need(math.isfinite(a) and math.isfinite(b) and abs(a-b)<=tol,
                 f'{where} {k}: deviation exceeds {tol}')

def indexed(path,fields,keys):
    rows=read(path,fields)
    out={tuple(x[k] for k in keys):x for x in rows}
    need(len(out)==len(rows),f'{path}: duplicate key')
    return out

def tables(run):
    spec=[('windows.csv',Q,['case_id','slot']),('daily.csv',D,['case_id']),('pue.csv',P,['slot'])]
    w,d,p=[indexed(run/name,cols,keys) for name,cols,keys in spec]
    need(set(w)=={(c,str(i)) for c in CASES for i in range(96)},'unexpected cases or windows')
    need(set(d)=={(c,) for c in CASES} and set(p)=={(str(i),) for i in range(96)},'missing/extra daily or E7 results')
    return w,d,p

def check(run):
    w,d,p=tables(run)
    demand=read(DATA/'demand.csv')
    grid={(r['ref_id'],float(r['rho'])):float(r['G_group_W']) for r in read(DATA/'profile_grid.csv') if r['G_group_W']}
    weather=read(DATA/'weather.csv')
    summaries={}
    # Separate algebraic cross-check using the fixed scenario records, not project code.
    for case in CASES:
        infer=case!='E2'
        train=case!='E1'
        host=100*infer+8*train
        prev_q=None
        offset={'E5H':3,'E5L':-3}.get(case,0)
        clocks=[32,36,8 if case=='E4' else 48,11 if case=='E4' else 51]
        for i in range(96):
            start=(ORIGIN+timedelta(seconds=i*900)).isoformat()
            sd=bool(train and any(x<=i<x+8 for x in clocks[::2]))
            lo=bool(train and any(x<=i<x+8 for x in clocks[1::2]))
            active=4*(sd+lo)
            row=demand[i]
            g=0.0
            if infer:
                g=28.0+sum(n*grid[key,float(row[col])] for n,key,col in
                          [(80,'P0010','A'),(30,'P0010','B'),(60,'P0123','C'),(120,'P0123','D')])/1000
            c=28.15*infer
            r=25.35*infer
            tg=(8611.186761864544*sd+9254.260444710272*lo)/1000
            tc=4*(241.561901349092*sd+260.29702855576187*lo)/1000
            tr=0.2*active if case=='E6' else 0.0
            a,b=g+c+r,tg+tc+tr
            shared=math.ceil(host/32)*2.85866
            it=a+b+shared
            t=float(weather[i]['T_out_C'])+offset
            sun=float(weather[i]['solar_W_m2'])
            # Only valid at the balanced 24 C setpoint when no limit has bound.
            # The full transient model and actual module provenance must be checked separately.
            q=it+4.0+1.185*(t-24)+0.02*sun
            need(0<q<800 and (prev_q is None or abs(q-prev_q)<150),'steady cross-check out of domain')
            prev_q=q
            cool=q*(t-2)/132
            total=it/.95+(cool+4.0)/.98
            ref=dict(case_id=case,slot=i,start=start,duration_s=900,hosts=host,active_train_hosts=active,
                     infer_gpu_kW=g,infer_cpu_kW=c,infer_residual_kW=r,infer_kW=a,train_gpu_kW=tg,
                     train_cp_kW=tc,train_rp_kW=tr,train_kW=b,server_kW=a+b,shared_kW=shared,it_kW=it,
                     T_out_C=t,solar_W_m2=sun,T_end_C=24.,cooling_kW=cool,other_aux_kW=4.,
                     supply_loss_kW=total-it-cool-4.,center_kW=total,center_kWh=total/4,status='scenario')
            compare(w[case,str(i)],ref,f'{case} slot={i}')
        series=[w[case,str(j)] for j in range(96)]
        energies={k+'_kWh':math.fsum(float(x[k+'_kW']) for x in series)/4 for k in ENERGY}
        peak=max(float(x['center_kW']) for x in series)
        low=min(float(x['center_kW']) for x in series)
        first=next(x['start'] for x in series if peak-float(x['center_kW'])<=1e-8)
        mean=energies['center_kWh']/24
        ref=dict(case_id=case,valid_s=86400,**energies,mean_kW=mean,peak_kW=peak,peak_start=first,
                 min_kW=low,load_factor=mean/peak,pue=energies['center_kWh']/energies['it_kWh'])
        compare(d[case,],ref,case+' daily')
        summaries[case]=ref
    for i in range(96):
        row=w['E3',str(i)]
        it=float(row['it_kW'])
        compare(p[str(i),],dict(slot=i,start=row['start'],it_kW=it,center_kW=float(row['center_kW']),
             fixed_kW=it*1.30,matched_kW=it*summaries['E3']['pue']),f'E7 slot={i}')
    need(abs(math.fsum(float(x['matched_kW']) for x in p.values())/4-summaries['E3']['center_kWh'])<=1e-6,'E7 energy')
    need(abs(summaries['E6']['train_kWh']-summaries['E3']['train_kWh']-6.4)<=1e-6,'E6 increment')
    need(abs(summaries['E3']['train_kWh']-summaries['E4']['train_kWh'])<=1e-6,'E4 duration or energy')
    return w,d,p

def verify(first,second):
    need(first.resolve()!=second.resolve(),'use different output directories')
    a=check(first)
    b=check(second)
    text={'case_id','start','peak_start','status','duration_s','hosts','active_train_hosts','slot','valid_s'}
    for left,right,fields in zip(a,b,(Q,D,P)):
        for key,row in left.items():
            ref={k:(row[k] if k in text else float(row[k])) for k in fields}
            compare(right[key],ref,'repeat '+str(key),strict=True)
    return dict(ok=True,batches=2,windows_per_batch=len(a[0]),daily_per_batch=len(a[1]),pue_per_batch=len(a[2]),
                scope='Fixed cases and repeat agreement only. Audit module calls, failures and scientific claims separately.')

def main():
    arg=argparse.ArgumentParser()
    arg.add_argument('--run',required=True,type=Path)
    arg.add_argument('--repeat',required=True,type=Path)
    arg.add_argument('--out',type=Path)
    args=arg.parse_args()
    try:result=verify(args.run,args.repeat)
    except Exception as e:result=dict(ok=False,error=str(e))
    payload=json.dumps(result,ensure_ascii=False,indent=2)
    print(payload)
    if args.out:
        dest=args.out.resolve()
        need(not dest.is_relative_to(KIT),'do not write into the kit')
        dest.parent.mkdir(exist_ok=True,parents=True)
        with dest.open('x',encoding='utf-8') as f:f.write(payload+'\n')
    return 0 if result['ok'] else 1
if __name__=='__main__':
    sys.exit(main())
