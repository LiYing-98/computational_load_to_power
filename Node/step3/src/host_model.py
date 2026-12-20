"""Cross-platform H comparison (SERT only). No information from the held-out power labels."""
from host_data import *
import os
for env in ('MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','BLIS_NUM_THREADS'):os.environ[env]='1'
import numpy as np
from functools import lru_cache
CPU=['n_cpu','cpu_series','cores']
DIM=CPU+['n_dimm'];MEM=DIM+['memory_used_GB'];DISK=MEM+['n_ssd','n_hdd']
BRAND=DISK+['vendor'];PSU=BRAND+['n_psu','psu_used_W','psu_redundant'];ALL=PSU+['liquid_delivery']
CAT={'cpu_series','vendor','liquid_delivery','psu_redundant'}
SETS={
'L1_none':[],
'L2_cpu_count':['n_cpu'],'L2_cpu':CPU,'L2_dimm':DIM,'L2_mem':MEM,'L2_disks':DISK,
'L3_vendor':BRAND,'L3_psu':PSU,'L3_full':ALL,
'L2_only_DIMM':['n_dimm'],'L2_only_GB':['memory_used_GB'],'L2_only_cores':['cores'],'L2_only_gen':['cpu_series'],
'L2_cpu_GB':CPU+['memory_used_GB'],'L3_only_PSU':['n_psu'],'L3_only_PSU_W':['psu_used_W'],
'L3_only_cooling':['liquid_delivery'],'L3_without_n_cpu':[k for k in ALL if k!='n_cpu'],
'L3_without_n_dimm':[k for k in ALL if k!='n_dimm'],'L3_without_vendor':[k for k in ALL if k!='vendor'],
'L3_without_psu':[k for k in ALL if k not in ('n_psu','psu_used_W','psu_redundant')],
'L3_without_gen':[k for k in ALL if k!='cpu_series'],'L3_without_memory':[k for k in ALL if k!='memory_used_GB'],
'L3_without_disk':[k for k in ALL if k not in ('n_ssd','n_hdd')]}
def observed(r,k):
    return r[k] not in ('',None,'UNK')
def available(x,F):
    return all(observed(x,k)for k in F)
def weights(rows):
    # Equal platform mass. Within each platform give equal mass to a hardware vector
    # and divide that among filings with that same vector and component IDs.
    multiplicity=Counter(x['same_hardware']for x in rows)
    vec={k:len(by(v,'same_hardware'))for k,v in by(rows,'platform').items()}
    return np.array([1/len(vec)/vec[r['platform']]/multiplicity[r['same_hardware']] for r in rows])
def qtile(x,w,q):
    o=np.argsort(x,kind='stable');a=np.asarray(x)[o];weights=np.asarray(w)[o]
    i=np.searchsorted(np.cumsum(weights),q*weights.sum()-1e-12)
    return float(a[min(len(a)-1,i)])
def num(v,k):
    return math.log2(1+float(v)) if k=='memory_used_GB' else float(v)
def matrix(train,test,fields,w):
    # All centering, vocabulary and imputation fitted inside the current train sample.
    tr=[np.ones(len(train))];te=[np.ones(len(test))]
    reasons=[set()for r in test]
    for k in fields:
        if k in CAT:
            values=sorted(set(r[k] or 'UNK' for r in train))
            for v in values:
                a=np.array([(x[k] or 'UNK')==v for x in train],float)
                mu=a@w
                tr.append(a-mu)
                te.append(np.array([(x[k] or 'UNK')==v for x in test],float)-mu)
            for j,t in enumerate(test):
                if (t[k] or 'UNK') not in values:reasons[j].add(k)
        else:
            vals=[(num(x[k],k),v)for x,v in zip(train,w)if observed(x,k)]
            if not vals:continue
            m=qtile(*zip(*vals),.5)
            a=np.array([num(x[k],k) if observed(x,k)else m for x in train])
            b=np.array([num(x[k],k) if observed(x,k)else m for x in test])
            for j,v in enumerate(b):
                if v<a.min() or v>a.max():reasons[j].add(k)
            mean=a@w;sd=math.sqrt(((a-mean)**2)@w)
            if sd>1e-8:
                tr.append((a-mean)/sd);te.append((b-mean)/sd)
            miss=np.array([not observed(x,k)for x in train],float)
            if 0<miss.sum()<len(train):
                tr.append(miss-miss@w);te.append(np.array([not observed(x,k)for x in test],float)-miss@w)
    return np.stack(tr,axis=1),np.stack(te,axis=1),[';'.join(sorted(a)) for a in reasons]
def regress(train,test,fields,methods):
    w=weights(train); X,V,flags=matrix(train,test,fields,w);y=np.array([r['point_W']for r in train])
    reg=np.eye(X.shape[1]);reg[0,0]=0
    def fit(weight,penalty):
        # intercept is unpenalized. Robust starts from Ridge to reduce instability.
        a=X.T*weight
        return np.linalg.solve(a@X+penalty*reg,a@y)
    preds={}
    if 'Ridge'in methods:
        preds['Ridge']=V@fit(w,.04)
    if 'OLS'in methods:preds['OLS']=V@np.linalg.lstsq(X*np.sqrt(w)[:,None],y*np.sqrt(w),rcond=1e-8)[0]
    if 'Huber'in methods:
        beta=fit(w,.04)
        for i in range(24):
            err=np.abs(y-X@beta); delta=max(2,1.345*1.4826*qtile(err,w,.5))
            wt=w*np.minimum(1,delta/np.maximum(err,1e-10))
            nxt=fit(wt,.005)
            if np.max(np.abs(nxt-beta))<1e-6:
                beta=nxt;break
            beta=nxt
        preds['Huber']=V@beta
    return preds,flags
def blocks(rows,count):
    groups=by(rows,'platform')
    mass=[0]*count;assignment={}
    for name,items in sorted(groups.items(),key=lambda z:(-len(z[1]),z[0])):
        i=mass.index(min(mass));assignment[name]=i;mass[i]+=len(items)
    return assignment
def pools(allrows):
    M=[r for r in allrows if r['eligible']]
    alt=lambda r:dict(r,psu_used_W=r['psu_rating_W'],memory_used_GB=r['memory_GB'])
    return dict(main=M,
        rule=[r for r in M if r['H_by_rule']],
        exclude_flags=[r for r in M if not(r['psu_bad']or r['ram_bad'])],
        with_raw_errors=[alt(r)for r in M],
        with_disputed_chassis=[r for r in allrows if r['eligible']or (r['positive']and r['topology_conflict'])],
        no_IBM=[r for r in M if r['cpu_maker']!='IBM'],
        incl_tower=[r for r in allrows if r['eligible']or (r['positive'] and r['form']=='Tower/Pedestal')],
        incl_tower_raw=[alt(r)for r in allrows if r['eligible']or (r['positive'] and r['form']=='Tower/Pedestal')])
def freeze(allrows):
    groups=pools(allrows);master=groups['with_disputed_chassis']+[r for r in allrows if r['form']=='Tower/Pedestal'and r['positive']]
    assign=blocks(master,5);records=[]; training=[]; inner=[]
    folds=[]
    for name,rows in groups.items():
        for split in (('platform','manufacturer')if name in ('main','rule')else ('platform',)):
            for f,test in sorted(by(rows,lambda x:'P'+str(assign[x['platform']]) if split=='platform'else x['vendor']).items()):
                banned=set(t['platform'] for t in test)
                train=[x for x in rows if x['platform']not in banned]
                assert len(set(t['platform']for t in train))>=15
                assert not set(t['pd_id'] for t in train)&set(t['pd_id']for t in test)
                assert not set(t['fingerprint'] for t in train)&set(t['fingerprint']for t in test)
                if split=='manufacturer':assert not set(t['vendor']for t in train)&set(t['vendor']for t in test)
                ix=name+'__'+split+'__'+f.replace(' ','_')
                folds.append((name,split,f,ix,train,test))
                for r in test:
                    records.append(dict(pool=name,split=split,fold=f,train_id=ix,reference_id=r['reference_id'],pd_id=r['pd_id'],platform=r['platform'],vendor=r['vendor'],fingerprint=r['fingerprint'],same_hardware=r['same_hardware']))
                training.append(dict(train_id=ix,pool=name,split=split,fold=f,train_groups=' '.join(sorted(set(r['platform']for r in train))),train_ids=' '.join(x['reference_id']for x in train),removed_related_other_vendor=len(rows)-len(train)-len(test),train_n=len(train),test_n=len(test),test_groups=' '.join(sorted(banned))))
                if name=='main':
                    innerblock=blocks(train,4)
                    for j in range(4):
                        inner.append(dict(train_id=ix,inner=j,calibration_groups=' '.join(sorted(k for k,x in innerblock.items() if x==j)),fit_groups=' '.join(sorted(k for k,x in innerblock.items() if x!=j))))
    write('validation/host_folds.csv',records);write('validation/host_train.csv',training);write('validation/host_inner.csv',inner)
    manifest=[]
    for n in ('folds','train','inner'):
        path='validation/host_'+n+'.csv';manifest.append(dict(path=path,sha256=sha((ROOT/path).read_bytes()),protocol='before fit; fixed penalties; no hyperparameter selection; deterministic'))
    write('validation/host_freeze.csv',manifest)
    return folds
def calibration(train,level):
    folds=blocks(train,4);w=weights(train); errors={m:np.zeros(len(train))for m in ['Ridge','Huber']}
    for j in range(4):
        tr=[x for x in train if folds[x['platform']]!=j]
        mask=[i for i,x in enumerate(train) if folds[x['platform']]==j];va=[train[i]for i in mask]
        vals,_=regress(tr,va,SETS[level],list(errors))
        for m in vals:errors[m][mask]=[x['point_W']for x in va]-vals[m]
    return {m:(qtile(v,w,.05),qtile(v,w,.95))for m,v in errors.items()}
def donors(train,test,mode):
    # Per-cluster median of distinct hardware-cell medians, then median across clusters.
    cache={};out=[]
    for t in test:
        key=(t['n_cpu']if mode!='global'else'',t['cpu_series'] if mode=='family'else'')
        if key not in cache:
            select=mode
            while True:
                rows=[x for x in train if select=='global' or (x['n_cpu']==key[0] and (select=='socket' or x['cpu_series']==key[1]))]
                parts=by(rows,'platform')
                if len(parts)>=3 or select=='global':break
                select='socket' if select=='family'else 'global'
            vals=[st.median(st.median(x['point_W']for x in h) for h in by(g,'same_hardware').values()) for g in parts.values()]
            cache[key]=(st.median(vals),min(vals)if len(vals)>1 else '',max(vals)if len(vals)>1 else '',select,rows)
        out.append(cache[key])
    return out
def fit_all(folds):
    preds=[];donorsets={}; calibration_rows=[]
    for pool,split,f,ix,train,test in folds:
        rich=pool in ('main','rule')
        def submit(t,level,m,p,extra='',donor='',fallback='',low='',high='',kind=''):
            err=p-t['point_W']
            preds.append(dict(pool=pool,split=split,fold=f,train_id=ix,platform=t['platform'],vendor=t['vendor'],reference_id=t['reference_id'],same_hardware=t['same_hardware'],fingerprint=t['fingerprint'],L=level[:2],features=level,method=m,donor_id=donor or ix,fallback=fallback,missing_features=' '.join(k for k in SETS[level]if not observed(t,k)),complete_current=available(t,SETS[level]),complete_L3=available(t,ALL),out_of_range=extra,
                actual_W=t['point_W'],pred_W=round(p,8),bias_W=round(err,8),abs_error_W=round(abs(err),8),APE_pct=round(100*abs(err)/t['point_W'],8),low_W=low,high_W=high,range_kind=kind,nonpositive_prediction=p<=0,abstain_reason=''))
        if rich:
            for mode,level in [('global','L1_none'),('socket','L2_cpu_count'),('family','L2_cpu')]:
                for t,(m,lo,hi,sel,rows) in zip(test,donors(train,test,mode)):
                    key=ix+'_'+sel+('_'+code([t['n_cpu'],t['cpu_series'] if sel=='family'else'']) if sel!='global'else'')
                    if key not in donorsets:
                        donorsets[key]=dict(donor_id=key,train_id=ix,rule=sel,platform_n=len(by(rows,'platform')),platforms=' '.join(sorted(by(rows,'platform'))),references=' '.join(r['reference_id']for r in rows))
                    submit(t,level,'M1_'+mode,m,donor=key,fallback=sel,low=lo,high=hi,kind='donor platform medians')
        levels=list(SETS)[1:]if pool=='main'else list(SETS)[1:9]if rich else ['L2_disks','L3_full']
        for level in levels:
            methods=['Ridge','OLS','Huber'] if rich and level in ('L2_cpu','L2_disks','L3_full')else ['Ridge']
            out,flags=regress(train,test,SETS[level],methods)
            calibrated=pool=='main' and level in ('L2_disks','L3_full')
            if calibrated:
                limits=calibration(train,level)
                for m,(low,high) in limits.items():
                    calibration_rows.append(dict(train_id=ix,level=level,method=m,lower_adjustment_W=low,upper_adjustment_W=high,coverage_target=.90,calibration='training groups only; 4-fold OOF, actual minus prediction, weighted empirical Q05 Q95'))
            for m,ps in out.items():
                for t,pr,ex in zip(test,ps,flags):
                    if calibrated and m in limits:
                        low,high=limits[m]
                        submit(t,level,m,float(pr),ex,low=round(pr+low,8),high=round(pr+high,8),kind='training_OOF_residual_Q05_Q95')
                    else:submit(t,level,m,float(pr),ex)
    write('validation/host_predictions.csv',preds)
    write('validation/host_donors.csv',donorsets.values())
    write('validation/host_intervals.csv',calibration_rows)
    return preds


def stats(rows,mass):
    v=np.array([r['bias_W']for r in rows]);a=np.abs(v);q=np.array([r['APE_pct']for r in rows])
    w=weights(rows)if mass=='platform'else np.ones(len(rows))/len(rows)
    assert abs(w.sum()-1)<1e-7
    cover=width=''
    if rows[0]['range_kind']:
        cover=round(100*(np.array([r['low_W']<=r['actual_W']<=r['high_W'] for r in rows])@w),5)
        width=round(np.array([r['high_W']-r['low_W']for r in rows])@w,5)
    return dict(weighting=mass,n=len(rows),platforms=len(by(rows,'platform')),mean_actual_W=round(np.array([r['actual_W']for r in rows])@w,5),MAE_W=round(a@w,5),MedAE_W=round(qtile(a,w,.50),5),P90_W=round(qtile(a,w,.90),5),bias_W=round(v@w,5),MAPE_pct=round(q@w,5),max_abs_W=round(max(a),5),out_of_range_n=sum(bool(r['out_of_range'])for r in rows),nonpositive_n=sum(r['nonpositive_prediction']for r in rows),interval_kind=rows[0]['range_kind'],hit_pct=cover,width_W=width)
def evaluate(pred,allrows):
    out=[];vendor=[];byseries=[]; info=[];sensitivity=[];pools0=pools(allrows)
    good={r['reference_id'] for r in pools0['exclude_flags']}
    for (pool,split,level,m),items in by(pred,lambda x:(x['pool'],x['split'],x['features'],x['method'])).items():
        denom=len(pools0[pool]);assert len(items)==len(by(items,'reference_id'))==denom
        valid=sum(r['pred_W']>0 for r in items)
        safe=sum(r['pred_W']>0 and r['complete_current'] and not r['out_of_range'] for r in items)
        base=dict(pool=pool,split=split,L=level[:2],features=level,method=m,all_targets=denom,raw_prediction_pct=100.,positive_predictions=valid,positive_pct=round(100*valid/denom,4),complete_supported_positive=safe,complete_supported_pct=round(100*safe/denom,4),fields=' '.join(SETS[level]))
        for subset,rows in [('all',items),('complete_current',[r for r in items if r['complete_current']]),('same_L3',[r for r in items if r['complete_L3']])]:
            if not rows:continue
            for mass in ('platform','configuration'):
                rec=dict(base,subset=subset,subset_pct=round(len(rows)/denom*100,4),**stats(rows,mass))
                out.append(rec)
                if pool=='main' and mass=='platform'and m in ('M1_global','M1_socket','M1_family','Ridge'):info.append(rec)
        if pool=='main' and m in ('Ridge','Huber','M1_global') and level in ('L1_none','L2_disks','L3_full'):
            for name,ss in by(items,'vendor').items():
                vendor.append(dict(base,vendor=name,**stats(ss,'platform')))
        if m=='Ridge' and level in ('L2_disks','L3_full')and split=='platform':
            for variant,v in [('all',items),('common_good',[x for x in items if x['reference_id'] in good]),('no_extrapolation',[x for x in items if not x['out_of_range']])]:
                if v:sensitivity.append(dict(base,support=variant,**stats(v,'platform')))
    write('validation/host_metrics.csv',out);write('validation/host_information.csv',info)
    write('validation/host_vendor.csv',vendor);write('validation/host_sensitivity.csv',sensitivity)
    # Equally weighted platform differences, for the selected comparison paths.
    pairs=[('L1_none','L2_cpu_count'),('L2_cpu_count','L2_cpu'),('L2_cpu','L2_dimm'),('L2_dimm','L2_mem'),('L2_mem','L2_disks'),('L2_disks','L3_vendor'),('L3_vendor','L3_psu'),('L3_psu','L3_full'),('L2_disks','L3_full'),('L1_none','L3_full')]
    t=by([r for r in pred if r['pool']=='main'and r['method'] in ('Ridge','M1_global')],lambda r:(r['split'],r['features']))
    for split in ('platform','manufacturer'):
        for a,b in pairs:
            aa=by(t[split,a],'platform');bb=by(t[split,b],'platform')
            for g,x in aa.items():
                y=bb[g]; assert {r['reference_id'] for r in x}=={r['reference_id'] for r in y}
                lx=sum(w*r['abs_error_W']for w,r in zip(weights(x),x))
                ly=sum(w*r['abs_error_W']for w,r in zip(weights(y),y))
                byseries.append(dict(split=split,before=a,after=b,platform=g,n=len(x),MAE_before=round(lx,6),MAE_after=round(ly,6),improvement_W=round(lx-ly,6)))
    write('validation/host_paired.csv',byseries)
    changes=[]
    for (split,a,b),items in by(byseries,lambda x:(x['split'],x['before'],x['after'])).items():
        v=[x['improvement_W']for x in items];changes.append(dict(split=split,before=a,after=b,n=len(v),improved=sum(x>0 for x in v),worsened=sum(x<0 for x in v),mean_delta_W=round(st.mean(v),5),median_delta_W=round(st.median(v),5),positive_means='adding fields reduced absolute error'))
    write('validation/host_increment.csv',changes)
    z=pools0['main'];corr=[]
    for k,l in itertools.combinations([k for k in ALL if k not in CAT],2):
        group=[x for x in z if observed(x,k) and observed(x,l)]
        col=lambda key:np.array([float(r[key])for r in group])
        corr.append(dict(first=k,second=l,valid=len(group),pearson=round(float(np.corrcoef(col(k),col(l))[0,1]),6),unit='untransformed fields; configuration level; descriptive'))
    write('validation/host_correlations.csv',corr)
    return out
def run(allrows):
    folds=freeze(allrows)
    print('Host splits exported before fitting',len(folds),flush=True)
    preds=fit_all(folds)
    return evaluate(preds,allrows)

