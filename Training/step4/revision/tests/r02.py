"""R02 independent arithmetic. Historical observed, support, P tiers and template endpoints only."""
from pathlib import Path
from math import fsum
from statistics import fmean,median
import csv,math,hashlib,json,argparse,sys
import pandas as pd
import numpy as np
from collections import defaultdict,Counter

def rows(f):
    with f.open(encoding='utf-8-sig',newline='') as fp:
        return list(csv.DictReader(fp))
def byid(records):
    v=defaultdict(list)
    for z in records:v[z['run_id']].append(z)
    return v
checks=[]
def check(scope,pr,keys,baseline,revised,independent,unit,tol,explanation,ev='results/r02_jobs.csv'):
    d=abs(float(revised)-float(independent));good=d<=tol
    if baseline!='':good=good and abs(float(revised)-float(baseline))<=tol
    r=dict(check_id='R02-%04d'%(1+len(checks)),task='R02',scope=scope,protocol=pr,keys=keys,
        baseline_value=baseline,revised_value=revised,independent_value=independent,units=unit,tolerance=tol,
        difference=d,result='PASS' if good else 'FAIL',explanation=explanation,evidence=ev)
    if not good:print(r)
    checks.append(r)
def toy(A):
    t={r['case']:r for r in rows(A/'r02_synthetic.csv')}
    spec={'D01':{'bias_W4':-3400/106,'mae_A_W4':17600/106,'mse_A_W4sq':3860000/106,
            'mae_B_W4':(71*(100+3400/106)+35*(300-3400/106))/106,
            'mae_C_W4':3400/106,'mae_D_W4':0,'shape_mse_W4sq':3860000/106-(3400/106)**2,
            'sum_abs_kWh':440000*4/3600000,'net_abs_kWh':85000*4/3600000},
          'D02_level':{'mae_B_W4':0,'mae_C_W4':80,'level_share_pct':100},
          'D02_shape':{'mae_A_W4':800/3,'mae_B_W4':800/3,'mae_C_W4':0,'mae_Dp_W4':140/3,'shape_share_pct':100},
          'D02_single':{'shape_identifiable':0,'bias_W4':-120},'D02_exact':{'mae_A_W4':0,'mae_Dp_W4':20}}
    for case,m in spec.items():
        for k,y in m.items():
            unit='kWh' if 'kWh' in k else ('%' if 'pct' in k else ('W²' if 'sq' in k else ('W' if 'W4' in k else 'bool')))
            check('诊断手算','synthetic',case+'/'+k,'',float(t[case][k]),y,unit,1e-9,'题设直接代数代入','audit/r02_synthetic.csv')
    for k in ['D02_single','D02_exact']:
        check('退化','synthetic',k,'',int(t[k]['level_share_pct']==t[k]['shape_share_pct']==''),1,'bool',0,'单窗或零误差占比不解释','audit/r02_synthetic.csv')
def compute(R,O):
    V=O/'results';A=O/'audit';S=R/'Training/step4';T=R/'Training/step3'
    toy(A)
    lock=rows(V/'r02/locked.csv')
    iso=rows(A/'r02_isolation.csv')
    check('隔离','same+prior','delete+replace',100,len(iso),sum(x['original_digest']==x['masked_digest'] for x in iso),'requests',0,'比对两组重跑输出','audit/r02_isolation.csv')
    jobs=[r for r in rows(V/'r02_jobs.csv') if r['cohort']!='same11']
    W=defaultdict(list)
    for r in rows(V/'r02_windows.csv'):
        if r['eligible']=='1' and r['cohort']!='same11':W[r['run_id'],r['protocol'],r['method']].append(r)
    raw={r['run_id']:r for r in rows(T/'revision/results/jobs.csv') if r['task']=='SD'}
    observed=byid(r for r in rows(T/'results/observed.csv') if r['run_id'] in raw and r['protocol']=='A' and r['scale_s']=='900' and r['origin_s']=='0')
    valid=byid(r for r in rows(T/'results/support.csv') if r['run_id'] in raw)
    seg=byid(r for r in rows(S/'results/shape/intervals.csv') if r['run_id'] in raw and r['method']=='P')
    old={};curves=defaultdict(list)
    for pr in ['same','prior']:
        path=S/'results'/('transfer' if pr=='same' else 'prior_transfer')
        for r in rows(path/'scores.csv'):
            if r['business']=='SD' and r['scale_s']=='900':old[pr,r['run_id'],r['method']]=r
        for r in rows(path/'templates.csv'):
            if r['representative'] in raw and r['method'] in ('blocks','matched'):
                curves[pr,r['representative'],r['method']].append((float(r['start_s']),float(r['end_s']),float(r['power_W'])))
    def overlap(a,b,x,y):return max(0.,min(b,y)-max(a,x))
    def calc(k,f):
        # Restrict each interval before forming the power integral. No minute aggregation.
        spans=[(float(q['start_s']),float(q['end_s'])) for q in valid[k]]
        y=[];p=[];z=[];w=[];t=[];values=[]
        pseg=[(float(r['start_s']),float(r['end_s']),float(r['level_W'])) for r in seg[k]]
        for r in observed[k]:
            a,b=float(r['start_s']),float(r['end_s'])
            slices=[(max(l,a),min(h,b)) for l,h in spans if h>a and l<b]
            v=fsum(h-l for l,h in slices)
            def watt(g):
                return fsum(power*overlap(l,h,x,u) for x,u,power in g if u>a and x<b for l,h in slices)
            assert abs(v-float(r['valid_s']))<1e-5
            if v==0:continue
            mj=float(r['actual_W']);tj=watt(f)
            values.append(tj-v*mj)
            if 'common' not in r['used'].split('|'):continue
            t.append(a);w.append(v);y.append(mj);p.append(tj/v);z.append(watt(pseg)/v)
        def mu(x):return fsum(v*q for v,q in zip(w,x))/fsum(w)
        m=mu(p);u=mu(y);pz=mu(z);delta=[q-o for q,o in zip(p,y)]
        dev=mu(delta);n=int(raw[k]['active_cards'])
        a=mu(list(map(abs,delta)))
        out=dict(n_windows=len(w),valid_s=fsum(w),mae_A_W4=a,bias_W4=dev,mae_B_W4=mu([abs(d-dev) for d in delta]),
            mae_C_W4=abs(dev),mae_D_W4=0.,mae_Cp_W4=mu([abs(h-o+(m-pz)) for o,h in zip(y,z)]),
            mae_Dp_W4=mu([abs(h-o+(u-pz)) for o,h in zip(y,z)]),group_mae_kW=a*n/4000,
            sum_abs_kWh=fsum(abs(d*v) for d,v in zip(delta,w))*n/14400000,net_abs_kWh=abs(dev)*fsum(w)*n/14400000,
            visible_abs_kWh=abs(fsum(values))*n/14400000,mse_A_W4sq=mu([d*d for d in delta]),
            shape_mse_W4sq=mu([d*d for d in delta])-dev*dev,level_mse_W4sq=dev*dev)
        return out,t,p,z
    calc_rows=[];key_commit={}
    for info in jobs:
        key=info['run_id'];pr=info['protocol'];m=info['method'];c=info['representative']
        dates={i:r for i,r in raw.items() if i!=key and r['active_cards']==raw[key]['active_cards'] and (pr=='same' or r['end']<raw[key]['start'])}
        levels={i:4*float(r['per_card_full_W']) for i,r in dates.items()};mid=median(levels.values())
        rep=min(levels,key=lambda i:(abs(levels[i]-mid),i))
        assert rep==c and len(levels)==int(info['n_candidates'])
        f=curves[pr,c,m] if m!='constant' else [(0.,86400.,fmean(levels.values()))]
        answer,starts,p,z=calc(key,f)
        expected=W[key,pr,m];assert [float(q['start_s']) for q in expected]==starts
        left=pr+'/'+key+'/'+m
        for item,ref in [('predicted_W4',p),('post_P_W4',z)]:
            diff=max(abs(float(r[item])-v) for r,v in zip(expected,ref))
            check('逐窗',pr,left+'/'+item,'',diff,0,'W',1e-5,'Step3 有效块与模板或实际 P 平台逐段求交','results/r02_windows.csv')
        oldname={'n_windows':'n','valid_s':'valid_s','mae_A_W4':'offset0_mae_W','net_abs_kWh':'abs_group_kWh','visible_abs_kWh':'all_abs_group_kWh'}
        for col,val in answer.items():
            orig=old[pr,key,m][oldname[col]] if col in oldname else ''
            unit,tol=('W',1e-5)
            if 'kWh' in col:unit,tol='kWh',1e-9
            if col=='valid_s':unit,tol='s',1e-6
            if col=='n_windows':unit,tol='window',0
            if col.endswith('_kW'):unit,tol='kW',1e-7
            if 'W4sq' in col:unit,tol='W²',1e-4
            check('独立复算',pr,left+'/'+col,orig,float(info[col]),val,unit,tol,'原刻钟及有效块，无分钟还原或调用修订程序')
        calc_rows.append(dict(run_id=key,protocol=pr,method=m,**answer))
    df=pd.DataFrame(calc_rows);summary=pd.read_csv(V/'r02/summary.csv')
    common=set(df[df.protocol=='prior'].run_id)
    for cohort in ['prior11','same25','same11']:
        for m in ('constant','matched','blocks'):
            d=df[(df.method==m)&(df.protocol==('prior' if cohort=='prior11' else 'same'))]
            if cohort=='same11':d=d[d.run_id.isin(common)]
            row=summary[(summary.cohort==cohort)&(summary.group=='all')&(summary.method==m)&(summary.weighting=='job')].iloc[0]
            for met in ('mae_A_W4','mae_B_W4','mae_C_W4','mae_D_W4','mae_Cp_W4','mae_Dp_W4','group_mae_kW','sum_abs_kWh','net_abs_kWh','visible_abs_kWh'):
                value=d[met].sum() if met.endswith('kWh') else d[met].mean()
                unit='kWh' if met.endswith('kWh') else 'kW' if met.endswith('kW') else 'W'
                check('总体',cohort,m+'/'+met,'',row[met],value,unit,1e-9 if unit=='kWh' else 1e-5,'按作业独立汇总','results/r02/summary.csv')
    out=pd.DataFrame(checks)
    out.to_csv(A/'r02_rechecks.csv',index=False,encoding='utf-8-sig',lineterminator='\n',float_format='%.17g')
    print('R02 independent',len(out),out.result.value_counts().to_dict())
    assert (out.result=='PASS').all()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,default=Path('../../..'));p.add_argument('--out',type=Path,default=Path('.'))
    args=p.parse_args();root=Path(__file__).resolve().parents[1];assert args.out.resolve()==root or root in args.out.resolve().parents
    compute(args.repo.resolve(),args.out.resolve())

