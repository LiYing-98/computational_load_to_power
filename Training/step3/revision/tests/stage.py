"""R04/R05 audit. No importing the detection, grouping, or plotting programs."""
import argparse,os,csv,math
from itertools import groupby
from pathlib import Path
from statistics import median
from collections import defaultdict
import numpy as np
import pandas as pd
def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def group(seq,*names):
    d=defaultdict(list)
    for v in seq:d[tuple(v[f] for f in names)].append(v)
    return d
def collect(raw,kind,missing,end):
    groups=[]
    eligible=0
    previous=None
    for ix,r in enumerate(raw):
        a,b=map(float,(r['start_s'],r['end_s']))
        if kind.startswith('short') and b-a>=5:continue
        if 'clean' in kind and r['truncated']=='True':continue
        if 'body' in kind and (a<300 or b>end-60):continue
        eligible+=1
        limit=120 if '120' in kind else 60
        cut=previous is None or a-previous>limit
        if not cut and 'block' in kind:
            cut=np.searchsorted(missing,previous)!=np.searchsorted(missing,a)
        if cut:groups.append([])
        groups[-1].append((a,b,ix,r['truncated']=='True'))
        previous=a
    return eligible,[g for g in groups if len(g)>=10]

def split_state(P,e,ok):
    mid=(e[:-1]+e[1:])/2
    out=np.zeros(P.shape,dtype=np.int8)
    for i in range(math.ceil(e[-1]/120)):
        # inverse weighted empirical CDF in each time block
        sl=slice(*np.searchsorted(mid,[120*i,120*i+120]))
        p=P[sl];indices=p.argsort(kind='stable')
        w=np.diff(e[sl.start:sl.stop+1])*ok[sl]
        cum=w[indices].cumsum()
        if cum[-1]==0:continue
        q=p[indices[np.argmax(cum>=.90*cum[-1])]]
        out[sl]=(p>=.9*q).astype(int)-(p<.7*q).astype(int)
    out[~ok]=0
    return out
def check(repo,out):
    H=repo/'Training/step3/results';P=out/'results';S=P/'stage'
    checks=[]
    def record(k,desc,basis,value,ref,unit,tol,file,task='R04'):
        miss=float(value)-float(ref)
        checks.append(dict(test_id='STG%04d'%(len(checks)+1),task=task,object_key=k,check=desc,basis=basis,
                     recomputed=float(value),expected=float(ref),units=unit,tolerance=tol,delta=miss,
                     status='PASS' if abs(miss)<=tol else 'FAIL',evidence='results/'+file+'.csv'))
    runs={r['run_id']:r for r in read(H/'runs.csv') if r['task']=='SD'}
    local=group(read(H/'local_dips.csv'),'run_id')
    full=group(read(H/'dips.csv'),'run_id')
    params={(a['run_id'],a['method']):a for a in read(H/'parameters.csv') if a['protocol']=='A'}
    observed=group([v for v in read(H/'observed.csv') if v['protocol']=='A' and v['origin_s']=='0' and v['run_id'] in runs],'run_id','scale_s')
    edges={r['run_id']:r for r in read(H/'edges.csv') if r['scope']=='all' and r['omit']=='both'}
    jobs=read(S/'jobs.csv')
    sel=group(read(S/'selection.csv'),'run_id')
    ep=group(read(P/'episodes.csv'),'run_id','rule')
    bins=group(read(S/'bins.csv'),'run_id','rule','scale_s')
    allsel=[]
    for job in jobs:
        k=job['run_id']
        with np.load(out/'.runtime/mesh'/(k+'.npz')) as z:
            e,p,o=z['e'],z['p'],z['ok'];dt=float(z['dt'])
        w=np.diff(e)*o
        missing=e[:-1][~o]
        n=int(job['cards'])//4
        newJ=np.dot(w,p)
        newS=w.sum()
        record(k,'全程原网格积分','共同时段线性中点×秒',newJ/newS/4,float(job['mean_card_W']),'W/卡',1e-6,'stage/jobs')
        record(k,'去首尾长谷','上游两端替代功率',float(edges[k]['replacement_W'])/4,float(job['body_card_W']),'W/卡',1e-6,'stage/jobs')
        record(k,'整组能量还原','上游原起点分钟含尾箱',sum(float(v['valid_s'])*float(v['actual_W']) for v in observed[k,'60'])*n/3600000,newJ*n/3600000,'kWh',1e-7,'stage/regions')
        for scale in ['60','900']:
            prev=observed[k,scale]
            bs=bins[k,'short60',scale]
            record(k,'完整共同'+scale+'秒箱','上游共同比较掩码',sum('common' in r['used'] for r in prev),sum(r['primary']=='True' for r in bs),'箱',0,'stage/bins')
            record(k,'全窗'+scale+'秒箱积分','原始网格与含尾箱分箱求和',sum(float(r['actual_group_kWh']) for r in bs),newJ*n/3600000,'kWh',1e-7,'stage/bins')
        state=split_state(p,e,o)
        mainstate=(p>=2240).astype(int)-(p<1400).astype(int)
        mainstate[~o]=0
        for row in sel[k,]:
            rule=row['rule']
            src=local[k,] if rule.startswith('short') else full[k,]
            accepted,g=collect(src,rule,missing,e[-1])
            a=ep[k,rule]
            record(k+'|'+rule,'谷数','历史谷表逐行筛选',accepted,int(row['n_events']),'谷',0,'stage/selection')
            record(k+'|'+rule,'段数','起点间隔法重分组',len(g),len(a),'段',0,'episodes')
            allsel.append((k,n*4,rule,len(g)))
            if not g:continue
            maxerr=defaultdict(float)
            def err(col,val):
                maxerr[col]=max(maxerr[col],abs(val))
            cmp=state if rule.startswith('short') else mainstate
            for gg,item in zip(g,a):
                l=gg[0][0];h=gg[-1][1]
                err('endpoint',abs(l-float(item['start_s'])))
                err('endpoint',abs(h-float(item['end_s'])))
                err('count',len(gg)-int(item['n_valleys']))
                err('cut',sum(t[-1] for t in gg)-int(item['censored']))
                L,R=np.searchsorted(e,[l-2e-7,h-2e-7])
                ww=w[L:R];pp=p[L:R];ss=cmp[L:R]
                v=ww.sum();j=(pp*ww).sum()
                err('gap',max(0,h-l-v)-float(item['gap_s']))
                err('power',j/v-float(item['stage_W']))
                err('kWh',j*n/3600000-float(item['energy_group_kWh']))
                for label,flag in [('H',1),('L',-1),('X',0)]:
                    filt=ss==flag
                    s=ww[filt].sum()
                    err('duration',s-float(item[label+'_s']))
                    if s>1e-8:err('power',np.average(pp[filt],weights=ww[filt])-float(item['P'+label+'_W']))
                complete=[];chain=best=0
                for (a1,b1,idx1,cut1),(a2,b2,idx2,cut2) in zip(gg,gg[1:]):
                    i,j=np.searchsorted(e,[a1-2e-7,a2-2e-7])
                    ok=not cut1 and not cut2 and idx1+1==idx2 and a2-a1>=4*dt-1.e-9 and np.all(o[i:j]) and (cmp[i:j]==1).any()
                    if ok:complete.append(a2-a1);chain+=1
                    else:chain=0
                    best=max(best,chain)
                err('count',best-int(item['strict_chain_n']))
                err('count',len(complete)-int(item['n_cycles']))
                if complete:err('T',median(complete)-float(item['T_s']))
            for key,unit,tol in [('endpoint','s',1e-6),('gap','s',1e-6),('power','W/四卡',1e-5),('duration','s',1e-6),('kWh','kWh',1e-7),('count','个',0),('cut','个',0),('T','s',1e-6)]:
                if key in maxerr:record(k+'|'+rule,key+'逐段最大差','历史谷表重组及原网格直接切片',maxerr[key],0,unit,tol,'episodes')
        for name,meth in [('local70','M2L'),('main','M2')]:
            r=params[k,meth]
            record(k+'|'+name,'周期存在','历史参数表',bool(r['T_s']),bool(job[name+'_T_s']),'布尔',0,'stage/jobs')
            if r['T_s']:
                record(k+'|'+name,'最长链周期','历史参数表',float(r['T_s']),float(job[name+'_T_s']),'s',1e-6,'stage/jobs')
                record(k+'|'+name,'链长','历史参数表',int(r['n_cycles']),int(job[name+'_n']),'个',0,'stage/jobs')

    rec=read(S/'scale.csv')
    for r in rec:
        key=r['cards']+'|'+r['rule']
        nn=[n for _,c,s,n in allsel if int(r['cards'])==c and s==r['rule']]
        record(key,'含零均值','逐作业重算',sum(nn)/len(nn),float(r['mean_incl_zero']),'段/作业',1e-8,'stage/scale','R05')
        if any(nn):
            record(key,'有段作业均值','逐作业重算',sum(nn)/sum(v>0 for v in nn),float(r['mean_positive']),'段/作业',1e-8,'stage/scale','R05')
        record(key,'参考批数','末批补齐计数',len(range(0,30000,8*int(r['cards']))),int(r['reference_batches']),'批',0,'stage/scale','R05')
    bykey={(a['run_id'],a['scheme']):a for a in read(S/'regions.csv')}
    emax=0.
    for row in read(S/'contrasts.csv'):
        a=bykey[row['first'],row['scheme']];b=bykey[row['second'],row['scheme']]
        for key in ['front','rear','dense','outside']:
            def term(c):
                return (float(c[key+'_W'] or 0)*float(c[key+'_s']))/float(c['valid_s'])
            x=term(b)-term(a)
            y=sum(float(row[key+'_'+k+'_W'] or 0) for k in ['level','dwell','unpaired'])
            emax=max(emax,abs(x-y))
    record('同卡全部对照','逐分区复原最大绝对差','各自有效秒和均功率直接作差',emax,0,'W/卡',1e-6,'stage/contrasts')
    data=read(S/'x04.csv')
    record('X04','保存时标可用点','原导出清单',sum(int(a['stage_points']) for a in read(H/'export_check.csv')),sum(int(a['stage_points']) for a in data),'点',0,'stage/x04','R05')
    cases=read(P/'mechanisms.csv')
    for typ in ['S01','X04']:
        q=[r for r in cases if r['source']==typ]
        record(typ,'缺件不升级','无同钟事件命题须保留阻塞',sum(r['status']!='BLOCKED' or not r['missing'] for r in q),0,'条',0,'mechanisms','R05')
    fake=[dict(start_s=i*3,end_s=i*3+1,truncated='False') for i in range(11)]
    record('合成缺口','密集谷在第六谷后有断点','两个块均不足十谷',len(collect(fake,'short_block',np.array([17.]),50)[1]),0,'段',0,'stage/selection')
    record('合成缺口','同样本允许跨缺口分组','仅用于分段，不授予连续周期',len(collect(fake,'short60',np.array([17.]),50)[1]),1,'段',0,'stage/selection')
    q=pd.DataFrame(checks)
    (out/'audit').mkdir(parents=True,exist_ok=True)
    q.to_csv(out/'audit/check_stage.csv',index=False,encoding='utf-8-sig',lineterminator='\n',float_format='%.12g')
    print(q.groupby(['task','status']).size())
    if q.status.ne('PASS').any():
        print(q.loc[q.status!='PASS'].head().to_string(index=False))
        raise RuntimeError('stage checks failed')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--repo',type=Path,default=Path('../../..'))
    p.add_argument('--out',type=Path,default=Path('.'))
    args=p.parse_args()
    check(args.repo.resolve(),args.out.resolve())
