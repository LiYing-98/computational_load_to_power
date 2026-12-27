"""Independent numerical audit: source group times, per-host cumulative channels, support, locks, errors and decisions.
This standalone file intentionally imports none of src. The second path uses a separate time-grid sweep.
"""
import os,csv,math,statistics,json,gzip,hashlib,itertools
from datetime import datetime
from pathlib import Path
from collections import defaultdict,Counter
import numpy as np
S=Path(__file__).resolve().parents[1];O=Path(os.environ.get('STEP5_OUT',S)).resolve()
assert __debug__ and (S==O or (S/'.runtime').resolve() in O.parents)
T=S.parent;N=T/'step2/nlr';CACHE=T/'step1/.runtime/nlr'
def rows(f):
    with (O/f).open(encoding='utf-8-sig',newline='') as fp:yield from csv.DictReader(fp)
def write(f,L):
    out=O/f;out.parent.mkdir(exist_ok=True,parents=True)
    with out.open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,list(dict.fromkeys(k for r in L for k in r)),lineterminator='\n');w.writeheader();w.writerows(L)
def index(A,*keys):
    d={}
    for row in A:
        k=row[keys[0]] if len(keys)==1 else tuple(row[u] for u in keys)
        assert k not in d,k
        d[k]=row
    return d
def group(A):
    out=defaultdict(list)
    for z in A:out[z['run_id']].append(z)
    return out
def mean(x):return statistics.mean(list(x))
def wmean(x,t):return sum(a*b for a,b in zip(x,t,strict=True))/sum(t)
def us(s):return int(round(float(s)*1_000_000))
def by(r):return r['run_id']
def check(k,id,x,y,eps=1e-5):
    a=float(x);b=float(y)
    delta=abs(a-b)
    if not math.isfinite(delta) or delta>eps:raise AssertionError((k,id,x,y,delta,eps))
    k=(k,eps);CT[k]+=1
    if k not in MAX or MAX[k][0]<delta:MAX[k]=delta,id,x,y
def equal(k,id,x,y):
    if x!=y:raise AssertionError((k,id,x,y))
    CT[k,0]+=1
    if (k,0) not in MAX:MAX[k,0]=(0,id,str(x)[:54],str(y)[:54])
CT=Counter();MAX={}
def main():
    J=index((z for z in rows(N/'jobs.csv') if z['window_kind']=='full' and z['eligible']=='True'),'run_id')
    node=group(z for z in rows(N/'nodes.csv') if z['position']=='full')
    codes={k:{r['host_id'] for r in a} for k,a in node.items()}
    M=group(z for z in rows(N/'mask.csv') if z['valid']=='True')
    T4=index((r for r in rows(T/'step4/results/jobs.csv') if r['source']=='S01'),'run_id')
    B=group(z for z in rows(N/'bins.csv') if z['representation']=='whole' and z['rule_id']=='observed' and float(z['origin_s'])==0)
    X=index(rows(N/'audit.csv'),'run_id');meta=index(rows(N/'metadata.csv'),'slurmid')
    assert J.keys()==B.keys()==M.keys()==node.keys()==X.keys()==T4.keys()
    expected={};H={};traces={};counts=Counter();represent=[];selected=defaultdict(list);choices=[];pairs=[];controls=[]
    channels=group(rows(N/'channels.csv'));ix=index(rows(CACHE/'index.csv'),'cache_id')
    raw_hw=index(rows('results/meter/host_windows.csv'),'run_id','host_id','scale_s','start_s')
    shapes=index(rows('results/shape/job.csv'),'run_id');groups=index(rows('results/jobs.csv'),'run_id')
    for j,u in J.items():
        n=int(u['n']);counts[u['task']]+=1;counts['hosts']+=len(node[j]);counts['metadata']+=int(j[1:] in meta)
        assert len(node[j])==len(codes[j])==n
        equal('元数据左接',j,groups[j]['metadata']=='matched',j[1:] in meta)
        valid=float(u['valid_s']);W=float(u['proxy_W'])
        check('全程逐机等权',j,mean(float(z['proxy_W']) for z in node[j]),W)
        check('全程逐机电量',j,sum(float(z['proxy_kWh']) for z in node[j]),n*valid*W/3600000,1e-9)
        check('有效秒含尾段',j,valid,sum(float(r['seconds']) for r in M[j]),1e-6)
        ma=sorted([z for z in B[j] if z['scale_s']=='60'],key=lambda z:float(z['bin_start_s']))
        qa=sorted([z for z in B[j] if z['scale_s']=='900'],key=lambda z:float(z['bin_start_s']))
        def eligible(r):
            keep=(r['is_tail']=='False' and float(r['valid_s'])>=.95*int(r['scale_s']))
            assert (r['kept']=='True' and r['is_tail']=='False')==keep
            return keep
        def tup(z):return (float(z['bin_start_s']),float(z['bin_end_s']),float(z['valid_s']),float(z['CPU_proxy_W']),float(z['actual_W']))
        m=list(map(tup,ma));q=list(map(tup,filter(eligible,qa)));good=list(map(tup,filter(eligible,ma)))
        counts['min']+=len(good);counts['q']+=len(q)
        assert len(m)==len({r[0] for r in m}) and [a[0] for a in m]==[60*i for i in range(len(m))]
        def combine(V):
            return (V[0][0],V[-1][1],sum(z[2] for z in V),*(wmean([z[k] for z in V],[z[2] for z in V]) for k in (3,4)))
        def avg_cpu(V):return combine(V)[3]
        check('全程分钟复原',j,avg_cpu(m),W);check('分钟有效秒',j,sum(x[2] for x in m),valid,1e-6)
        check('整组分钟电量',j,sum(x[2]*x[3]*n/3600000 for x in m),groups[j]['group_kWh'],1e-9)
        for z in q:
            V=[v for v in m if z[0]<=v[0]<z[1]]
            assert len(V)==15
            check('分钟与刻钟有效秒',j,sum(w[2] for w in V),z[2],1e-6)
            check('分钟与刻钟功率',j,avg_cpu(V),z[3])
            check('同区间刻钟电量',j,avg_cpu(V)*sum(w[2] for w in V)*n/3600000,z[3]*z[2]*n/3600000,1e-9)
        hours=[combine([v for v in q if s<=v[0]<s+3600]) for s in range(0,int(float(u['span_s'])),3600) if sum(s<=v[0]<s+3600 for v in q)==4]
        counts['hour']+=len(hours)
        h={'full_W':W}
        for k in [60,300,900]:
            h[f'start{k}_W']=avg_cpu([z for z in m if z[0]<k]);h[f'body{k}_W']=avg_cpu([z for z in m if z[0]>=k])
        H[j]=h
        validparts=[(us(z['start_s']),us(z['end_s'])) for z in M[j]]
        def pre(t):return sum(max(min(us(t),v)-l,0) for l,v in validparts)/1e6
        D={k:pre(k) for k in [60,270,300,330,900]}
        traces[j]=dict(minute=good,q15=q,hour=hours,first=q[:1],later=q[1:],full=m,D=D)
        for z in ma+qa:
            l=float(z['bin_start_s']);v=float(z['bin_end_s'])
            check('独立掩码裁剪',j,pre(v)-pre(l),z['valid_s'],1.e-6)
        # Direct time sweep on raw integer energy increments, per host. Each valid cell ends at a CPU, second, or gap boundary.
        ref=max(int(ix[r['channel_id']]['t0_us']) for r in channels[j])
        final=us(u['span_s']);cuts=np.array(validparts,np.int64).flatten()
        grid=np.unique(np.r_[np.arange(0,final,1000000,dtype='int64'),cuts,final])
        secs=None;averages=[];host_true={}
        for r in [v for v in channels[j] if v['channel']=='rapl']:
            with np.load(CACHE/(r['channel_id']+'.npz'),allow_pickle=False) as a:
                t=a['t']-ref;v=a['v'][:,[0,2]].astype(np.int64)
            points=np.unique(np.r_[t[(t>0)&(t<final)],grid])
            mid2=points[1:]+points[:-1]
            keep=(np.searchsorted(cuts*2,mid2)%2)==1
            length=np.diff(points)[keep];mid2=mid2[keep]
            i=np.searchsorted(t*2,mid2)-1
            diff=np.diff(v,axis=0);dt=np.diff(t);assert (diff[i]>=0).all() and dt[i].max()<=3*np.median(dt)
            e=length/dt[i]*diff[i].sum(axis=1)/1e6
            tag=r['node_id']
            p=e.sum()/valid;averages.append(p)
            check('源流逐机代理',j+tag,p,next(z['proxy_W'] for z in node[j] if z['host_id']==tag))
            ep=np.bincount(mid2//2000000,weights=e,minlength=math.ceil(final/1e6))
            d=np.bincount(mid2//2000000,weights=length,minlength=len(ep))/1e6
            if secs is None:secs=d;E=ep.copy()
            else:E+=ep;assert np.allclose(d,secs,atol=1.e-7,rtol=0)
            host_true[tag]=[p]
            for k,src in [(60,m),(900,list(map(tup,qa)))]:
                for l,b,duration,power,_ in src:
                    qv=ep[int(l):math.ceil(b)].sum()/duration
                    check('源流逐机分钟和刻钟',j+tag+str(l),qv,raw_hw[j,tag,str(k),str(l)]['cpu_W'])
                    if k==900 and b-l==900:host_true[tag].append(qv)
        traces[j]['host']=host_true
        check('逐机同掩码双重汇总',j,mean(averages),W)
        full_secs=np.arange(len(secs))+1<=final/1e6
        yy=np.divide(E,secs*n,out=np.full_like(E,-1.),where=(secs>=.95)&full_secs)
        selected['max_1s'].append((max(yy),j,float(np.argmax(yy))))
        if len(q)>=2:selected['stable_q'].append((wmean([abs(z[3]-W) for z in q],[z[2] for z in q]),j,0))
        trial=[]
        for p in range(8,len(good)-2):
            l=good[p-3:p];v=good[p:p+3]
            if all(x[3]<y[3] for x in l for y in v) or all(x[3]>y[3] for x in l for y in v):trial.append((abs(avg_cpu(v)-avg_cpu(l)),j,good[p][0]))
        if trial:selected['largest_step3'].append(sorted(trial,key=lambda u:(-u[0],u[2]))[0])
        for a,b in zip(q,q[1:]):
            diff=(b[3]-a[3])*(b[4]-a[4])
            if diff<0 and a[1]==b[0]:selected['opposite'].append((-diff,j,a[0]))
        miss=(h['body300_W']-h['start300_W'])*D[300]/q[0][2]
        selected['omit_head'].append((abs(miss),j,0))
        check('首窗分段损失',j,miss,shapes[j]['first_omission_vs_segmented_W'])
        check('删启动全程电量',j,n*D[300]*(h['body300_W']-h['start300_W'])/3600000,shapes[j]['full_omission_group_kWh'],1e-9)
        represent.append(dict(run_id=j,hosts=n,task=u['task'],full_W=W,recalc_W=mean(averages),valid_s=valid,min_count=len(good),q_count=len(q),hour_count=len(hours),
                            start300_W=h['start300_W'],body300_W=h['body300_W'],first_W=q[0][3],omission_shift_W=miss,peak_s=np.argmax(yy),peak_second_W=max(yy)))
    counts['unique']=len(set.union(*codes.values()))
    for k,v in dict(LoRA=21,SD=25,hosts=299,metadata=41,min=5324,q=334,hour=62,unique=62).items():equal('来源分母 '+k,'all',counts[k],v)
    write('audit/independent/physical.csv',represent)
    for s in rows('results/shape/selection.csv'):
        k=s['test'];Z=selected[k];sign=1 if k=='stable_q' else -1
        delta,j,t=sorted(Z,key=lambda z:(sign*z[0],z[1],z[2]))[0]
        equal('独立筛选样本 '+k,j,(j,len(Z)),(s['run_id'],int(s['denominator'])))
        check('独立筛选时点 '+k,j,t,s['at_s'],1e-6)
        check('独立筛选指标 '+k,j,delta,s['observed'])
    left=traces['N10742993']['q15'][1];right=traces['N10742994']['q15'][1]
    for col,f in [(3,'cpu_W'),(4,'gpu4_W')]:
        Z={by(z):float(z[f]) for z in rows('results/windows.csv') if z['scale_s']=='900' and float(z['start_s'])==900}
        check('第二刻钟差 '+f,'N10742994-N10742993',right[col]-left[col],Z['N10742994']-Z['N10742993'])
    for l,r in itertools.combinations(sorted(J),2):
        if any(J[l][i]!=J[r][i] for i in ('task','n')):continue
        for a,b in zip(traces[l]['q15'],traces[r]['q15']):
            assert a[0]==b[0]
            if abs(a[4]-b[4])<=50:pairs.append((abs(a[3]-b[3]),l,r,a[0],a[4]-b[4]))
    print('independent physical',counts,'opposite screen',len(pairs),max(pairs),flush=True)
    for a in rows('results/factors/comparisons.csv'):
        if a['kind']!='business':continue
        n=int(a['comparison'].split('_')[-1]);A,B=([z['full_W'] for j,z in H.items() if int(J[j]['n'])==n and J[j]['task']==k] for k in ('LoRA','SD'))
        check('同档业务均值差',n,mean(A)-mean(B),a['mean_diff_W'])
        check('同档业务中位差',n,statistics.median(A)-statistics.median(B),a['median_level_diff_W'])
        equal('同档反例',n,sum(x<y for x in A for y in B),int(a['negative']))
    compare(J,node,codes,T4,H,traces)
if __name__=='__main__' and '--meter' in __import__('sys').argv:
    def compare(*data):print('physical checks',sum(CT.values()))
    main()
    raise SystemExit()

def compare(J,node,codes,T4,H,traces):
    names=['leave','prior','disjoint','prior_disjoint','size','prior_size','readable','platform']
    # Rebuild eligibility without relying on the original selector, then reconcile all 46x46 cells.
    folds=index(rows('audit/folds.csv'),'scheme','run_id')
    intent=index(rows('audit/splits.csv'),'scheme','target_run','history_run')
    selection={};reference={};results={};L=[];R=[];trials=[]
    for scheme in names:
        for j,t in T4.items():
            start=datetime.fromisoformat(t['start_local']);donors=[]
            for k,h in T4.items():
                allow=t['group_id']!=h['group_id']
                if scheme.startswith('prior') or scheme=='readable':
                    allow=allow and datetime.fromisoformat(h['end_local'])<start
                if scheme.endswith('disjoint'):allow=allow and bool(codes[k] and codes[j]) and codes[k].isdisjoint(codes[j])
                if scheme.endswith('size'):allow=allow and int(h['nodes'])!=int(t['nodes'])
                if scheme=='readable':allow=allow and bool(h['readable_at']) and datetime.fromisoformat(h['readable_at'])<=start
                if scheme=='platform':allow=False # complete platform held back, one eligible platform
                if allow:donors.append(k)
                equal('历史逐对准入',scheme+j+k,int(allow),int(intent[scheme,j,k]['allowed']))
            s=folds[scheme,j]
            equal('全折名单',scheme+j,sorted(donors),sorted(filter(None,s['history'].split('|'))))
            check('重合率',scheme+j,len(codes[j]&set().union(*(codes[h] for h in donors)))/len(codes[j]),s['shared_fraction'],1.e-10)
            selection[scheme,j]=sorted(donors)
    equal('完整资格账','all',len(intent),len(names)*len(J)**2)
    for src in ['registry/folds.csv','registry/candidates.csv']:
        for z in rows(src):
            scheme=z['scheme'];m=z['model'];n=z['nodes']
            A=sorted(J) if scheme=='all' else selection[scheme,z['fold'].split('-')[1]]
            ids=[h for h in A if (z['business']=='pooled' or J[h]['task']==z['business']) and (not n or n==J[h]['n'])]
            equal('逐参支持 '+src,z['params_id'],ids,z['used'].split('|'))
            equal('逐参作业及主机数',z['params_id'],(len(ids),len(set.union(*(codes[h] for h in ids)))),(int(z['jobs']),int(z['hosts'])))
            check('从互斥分钟复算参数 '+src,z['params_id'],mean(H[i][z['parameter']] for i in ids),z['value'])
            if scheme=='all' and m in ('C0','C1','C2N','C3B300','C3P300'):reference[z['params_id'],z['parameter']]=float(z['value'])
    lock=index(rows('results/locked.csv'),'scheme','run_id','method')
    jobs=index(rows('results/job_scores.csv'),'scheme','run_id','method','period')
    support=index(rows('results/support.csv'),'scheme','run_id','method')
    modelset={x[2] for x in lock};assert len(modelset)==13
    assert len(lock)==len(folds)*len(modelset) and len(jobs)==len(lock)*6
    for key,z in lock.items():
        scheme,j,method=key;id=scheme+'/'+j+'/'+method;S=selection[scheme,j]
        assert j not in S
        A=[k for k in S if J[k]['task']==J[j]['task']]
        CN=[k for k in A if J[k]['n']==J[j]['n']]
        orig=method.split('_')[0]
        want=orig;U=S
        if want.startswith('C3B') or want in ['C1','C2N']:
            if not A:want='C0'
            elif want=='C2N' and CN:U=CN
            else:
                U=A
                if want=='C2N':want='C1'
        if not S:want='unknown'
        branch='unknown' if not U else 'direct' if orig==want else 'fallback'
        equal('实际执行分支',id,(want,branch,len(U)),(z['executed_method'],z['branch'],int(z['jobs'])))
        cutoff=0;start=post=None
        if U:
            if want.startswith('C3'):
                start=mean(H[k]['start'+want[3:]+'_W'] for k in U)
                post=mean(H[k]['body'+want[3:]+'_W'] for k in U)
                cutoff=int(want[3:])+(30 if method.endswith('_p30') else -30 if method.endswith('_m30') else 0)
                check('按折复算启动',id,start,z['head_W'])
            else:post=mean(H[k]['full_W'] for k in U)
            check('按折复算主体',id,post,z['run_W'])
            equal('锁定边界',id,cutoff,int(z['boundary_s'] or 0))
        else:equal('无历史不补',id,z['run_W']+z['head_W']+z['params_id'],'')
        n=int(J[j]['n']);v=float(J[j]['valid_s']);span=float(J[j]['span_s'])
        check('未知节点时',id,n*(span-(v if U else 0))/3600,support[key]['unknown_node_h'],1.e-9)
        def forecast(c,s):
            if not U:return None
            if not cutoff:return post
            # cumulative valid seconds at the beginning c, not elapsed clock time
            first=min(s,max(traces[j]['D'][cutoff]-c,0))
            return (first*start+(s-first)*post)/s
        def records(seq):
            cum=0;out=[]
            for l,b,s,y,g in seq:
                pred=forecast(cum,s)
                out.append((s,pred,pred-y if U else None,y,g))
                cum+=s
            return out
        m=records(traces[j]['full']);q=records(traces[j]['q15'])
        assert traces[j]['minute']==traces[j]['full'][:-1]
        if traces[j]['hour']:assert traces[j]['hour'][0][0]==0
        by_period={'minute':m[:-1],'full':m,'q15':q,'first':q[:1],'later':q[1:],'hour':records(traces[j]['hour'])}
        expected={};results[key]=expected
        for period,arr in by_period.items():
            a=jobs[(*key,period)]
            valid=sum(t[0] for t in arr)
            check('逐期有效秒',id,valid,a['valid_s'],1.e-6)
            equal('逐期支持',id,(len(arr),int(bool(U and arr)),int(bool(arr and branch=='direct'))),
                  tuple(int(a[k]) for k in ('windows','scored','native_scored')))
            if not U or not arr:
                equal('无支持不报误差',id,a['MAE_W']+a['group_net_kWh'],'')
                continue
            net=sum(t[0]*t[2] for t in arr);absolute=sum(t[0]*abs(t[2]) for t in arr)
            mae=(abs(net) if period=='full' else absolute)/valid
            v0=net/valid
            d=dict(MAE_W=mae,bias_W=v0,group_net_kWh=net*n/3600000,group_abs_kWh=absolute*n/3600000,
                   group_bias_kW=n*v0/1000,group_MAE_kW=n*mae/1000,node_net_kWh=net/3600000,node_abs_kWh=absolute/3600000)
            if period=='full':
                mu=sum(t[0]*t[3] for t in arr)/valid
                d.update(MAPE_pct=100*mae/mu,known_terms_effect_pct=100*mae/(mu+sum(t[0]*t[4] for t in arr)/valid))
            else:d.update(MAPE_pct=sum(t[0]*abs(t[2])*100/t[3] for t in arr)/valid,known_terms_effect_pct=sum(t[0]*abs(t[2])*100/(t[3]+t[4]) for t in arr)/valid)
            if period in ('q15','full'):
                ev=[(valid,forecast(0,valid))] if period=='full' else [(v[0],v[1]) for v in q]
                eh=[[p-y[0 if period=='full' else i+1] for y in traces[j]['host'].values()] for i,(_,p) in enumerate(ev)]
                phys=sum(x[0]*sum(abs(k) for k in v) for v,x in zip(eh,ev))
                sync=sum(x[0]*abs(sum(v)) for v,x in zip(eh,ev))
                d.update(host_MAE_W=phys/n/valid,host_sum_abs_kWh=phys/3600000,synchronous_abs_group_kWh=sync/3600000)
                if phys>0:check('逐机同窗抵消比例',id,1-sync/phys,a['host_cancel_fraction'],1.e-6)
            for k,vv in d.items():check('重算 '+period+' '+k,id,vv,a[k],1e-9 if 'kWh' in k else 1e-5)
            expected[period]=dict(**d,direct=branch=='direct',valid_s=valid)
        if scheme=='prior' and j=='N10742981' and method in ['C0','C1']:
            for i in U:L.append(dict(run_id=j,model=method,donor=i,business=J[i]['task'],node_W=H[i]['full_W'],valid_s=J[i]['valid_s'],weight=1/len(U)))
            for i,(v,p,e,y,g) in enumerate(q):R.append(dict(run_id=j,model=method,n_train=len(U),total_train_W=sum(H[x]['full_W'] for x in U),
                predicted_W=p,quarter=i,start_s=900*i,measured_W=y,error_W=e,valid_s=v,abs_Ws=v*abs(e),MAE_W=expected['q15']['MAE_W']))
        if U:
            trials.append(dict(scheme=scheme,run_id=j,method=method,branch=branch,donors=len(U),q_W=expected['q15']['MAE_W'],
                bias_W=expected['q15']['bias_W'],first_W=expected['first']['MAE_W'],abs_group_kWh=expected['q15']['group_abs_kWh'],net_kWh=expected['full']['group_net_kWh']))
    write('audit/independent/example_histories.csv',L);write('audit/independent/example_steps.csv',R)
    write('audit/independent/recomputed.csv',trials)
    print('recomputed locks',len(lock),'scores',len(jobs),'checks',sum(CT.values()),flush=True)
    summaries(names,J,results,lock,modelset)
    detail(lock,traces)
    report()

def summaries(names,J,R,lock,methods):
    conclusions=[];macro=[];trial=[]
    def choose(sc,m,per,native):
        return {j:R[sc,j,m][per] for j in J if per in R[sc,j,m] and (not native or R[sc,j,m][per]['direct'])}
    for row in rows('results/coverage.csv'):
        sc=row['scheme'];p=row['period'];m=row['method']
        a=choose(sc,m,p,True);b=choose(sc,m,p,False)
        equal('覆盖率计数',sc+p+m,(len(a),len(b),len(b)-len(a)),tuple(int(row[k]) for k in ['native','service','fallback']))
        check('覆盖有效秒',sc+p+m,sum(v['valid_s'] for v in b.values()),row['scored_valid_s'],1.e-6)
    for row in rows('results/scores.csv'):
        sc=row['scheme'];p=row['period'];m=row['method'];cmp=row['comparison'];view=row['support_set']
        b=choose(sc,m,p,view=='native');key=sc+p+view+cmp+m
        if view=='fallback_only':b={j:d for j,d in b.items() if not d['direct']}
        if cmp!='single':
            other=next(v for v in cmp.split('-vs-') if v!=m)
            y=choose(sc,other,p,view=='native')
            b={j:x for j,x in b.items() if j in y}
        equal('共同支持与服务作业数',key,len(b),int(row['paired_jobs']))
        if not b:
            assert row['MAE_W']=='';continue
        for k in ('MAE_W','bias_W','MAPE_pct','group_bias_kW','known_terms_effect_pct','group_net_kWh','group_abs_kWh'):
            v=[x[k] for x in b.values()]
            check('跨作业 '+k,key,sum(v) if 'kWh' in k else mean(v),row[k],1e-9 if 'kWh' in k else 1.e-5)
        if p=='q15' and cmp=='single' and view!='fallback_only':
            macro.append(dict(scheme=sc,method=m,view=view,observations=len(b),MAE_W=mean(x['MAE_W'] for x in b.values()),bias_W=mean(x['bias_W'] for x in b.values())))
    for row in rows('results/gains.csv'):
        sc=row['scheme'];p=row['period'];v=row['support_set'];m,n=row['comparison'].split('-vs-');key=sc+p+v+m+n
        if row['axis'] not in ('business','joint','all','cards'):continue
        a=choose(sc,m,p,v=='native');b=choose(sc,n,p,v=='native')
        def keep(j):
            r=J[j];biz=r['task'];g=str(int(r['n'])*4)
            return row['axis']=='all' or row['level']==dict(business=biz,joint=biz+'-'+g,cards=g)[row['axis']]
        ids=[j for j in sorted(J) if j in a and j in b and keep(j)]
        equal('配对计数',key,len(ids),int(row['paired_jobs']))
        if not ids:continue
        D={j:a[j]['MAE_W']-b[j]['MAE_W'] for j in ids}
        better=sum(x>1.e-6 for x in D.values());worse=sum(x< -1.e-6 for x in D.values())
        result=better,len(ids)-better-worse,worse
        equal('胜平负',key,result,tuple(int(row[k]) for k in ('wins','ties','losses')))
        check('配对改善',key,mean(D.values()),row['gain_W'])
        check('最有利差',key,max(D.values()),row['best_gain_W'])
        check('最不利差',key,min(D.values()),row['worst_gain_W'])
        assert abs(D[row['best_job']]-max(D.values()))<=1.e-5 and abs(D[row['worst_job']]-min(D.values()))<=1.e-5
        if p=='q15' and v=='native' and row['axis'] in ('business','all'):
            trial.append(dict(scheme=sc,comparison=row['comparison'],group=row['level'],common=len(ids),gain_W=mean(D.values()),better=better,worse=worse,
                          minimum_W=min(D.values()),maximum_W=max(D.values())))
    for cmp in ['C0-vs-C1','C1-vs-C2N','C1-vs-C3B300','C0-vs-C3P300']:
        for biz in ('all','LoRA','SD'):
            vals={r['scheme']:r for r in trial if r['comparison']==cmp and r['group']==biz}
            if not vals:continue
            z=vals['prior'];d=vals['prior_disjoint']
            signs=[r['gain_W'] for k,r in vals.items() if k in names[:4]]
            verdict='consistent_improvement' if min(signs)>0 and z['better']>z['worse'] and d['better']>d['worse'] else (
                'no_consistent_improvement' if min(signs)<=0 else 'split_across_jobs')
            conclusions.append(dict(comparison=cmp,group=biz,prior_gain_W=z['gain_W'],prior_n=z['common'],disjoint_prior_gain_W=d['gain_W'],
                disjoint_prior_n=d['common'],min_gain_W=min(signs),max_gain_W=max(signs),diagnostic=verdict,role='diagnostic, availability and support reviewed separately'))
    write('audit/independent/verdicts.csv',conclusions);write('audit/independent/paired.csv',trial);write('audit/independent/macro.csv',macro)
def detail(locks,traces):
    count=Counter()
    def verify(r):
        j=by(r);key=(r['scheme'],j,r['method']);z=locks[key];s=int(r['scale_s'])
        idx=int(float(r['start_s'])//s)
        seq=traces[j][{60:'full',900:'q15',3600:'hour'}[s]]
        l,b,d,y,g=seq[idx]
        assert (l,b)==(float(r['start_s']),float(r['end_s']))
        check('逐窗积分有效秒',key,d,r['valid_s'],1.e-6)
        check('逐窗观测',key,y,r['observed_W'])
        check('逐窗相同 GPU 支持',key,g,r['gpu4_W'])
        count[key,s]+=1
        if z['run_W']=='':
            assert not (r['predicted_W'] or r['error_W'] or r['group_net_kWh']);return
        h=int(z['boundary_s'] or 0)
        if h<=l:t=0
        elif h>=b:t=d
        else:t=traces[j]['D'][h]-sum(u[2] for u in seq[:idx])
        pred=(float(z['head_W'] or 0)*t+float(z['run_W'])*(d-t))/d
        check('逐窗锁定预测',key,pred,r['predicted_W'])
        check('逐窗偏差',key,pred-y,r['error_W'])
        check('逐窗组电量',key,(pred-y)*d*int(r['node_count'])/3600000,r['group_net_kWh'],1e-9)
    for r in rows('results/predictions.csv'):verify(r)
    with gzip.open(O/'results/predictions_min.csv.gz','rt',encoding='utf-8-sig',newline='') as fp:
        for r in csv.DictReader(fp):verify(r)
    for k,z in locks.items():
        for scale,period in [(60,'full'),(900,'q15'),(3600,'hour')]:
            equal('分折逐窗齐备',k,count[k,scale],len(traces[z['run_id']][period]))
    print('joined rows',sum(count.values()),flush=True)
def report():
    L=[]
    for (name,eps),(delta,case,a,b) in MAX.items():
        L.append(dict(test=name,comparisons=CT[name,eps],max_abs_diff=delta,worst_case=case,from_source=a,primary=b,tolerance=eps,
           basis='same identifier/count' if eps==0 else ('kWh or fraction: propagation of source rounding' if eps<=1.e-9 else
           'us precision or fraction' if eps==1.e-6 else 'W or percentage point absolute, published precision'),status='PASS'))
    write('audit/independent/checks.csv',L)
    print('independent tests',len(L),'scalar & set comparisons',sum(CT.values()))
if __name__=='__main__':main()
