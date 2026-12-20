"""ORFEO retrospective drift checks. Only observed 2026-03-02 UTC windows from orfeo5.
Never predicts from contemporaneous utilization. All-zero indicators define diagnostic strata.
"""
import datetime as dt
from collections import defaultdict
import sys,statistics as st,json,math
import numpy as np
from common5 import read, out, save, sha, R, groups

PREFIX='orfeo/drift_'
W='orfeo/windows.csv'
GATE=.95
DAY='2026-03-02'
START=dt.datetime.fromisoformat(DAY+'T00:00:00+00:00')
KEYS=('mean_B','median_B','mean_CR','median_CR','mean_C','median_C','mean_R','median_R')
TARGET=dict(zip(KEYS,('B','B','B','B','C','C','R','R')))
cuts=(5,10,20,50)

def emit(tag,rows):out(PREFIX+tag+'.csv',rows)
def clock(iso):return (dt.datetime.fromisoformat(iso)-START).total_seconds()
def power(r,mask,component):return r[component+'_'+mask+'_W']
def valid(r,mask):return r['valid_'+mask+'_s']
def passes(r,mask):return r['coverage_'+mask]+1e-12>=GATE
def fmt(x):return format(x,'.9f').rstrip('0').rstrip('.')

def table():
    rows=read(W)
    hw={h['host_id']:(h['gpu_sku'],int(h['installed_gpus']))for h in read('orfeo/hosts.csv')}
    data=[]
    for row in rows:
        if row['session_id']!='UTC0302':
            assert row['source_id']=='O5P'
            continue
        assert row['source_id']=='O5N' and row['state']=='unknown'
        k=row['window_id']
        h=row['host_id']
        t=clock(row['start_utc']);u=clock(row['end_utc']);width=int(row['duration_s'])
        assert t%width==0 and u-t==width and 0<=t<u<=86400
        assert int(row['installed_gpus'])==hw[h][1] and int(row['gpu_frames'])>0
        x=dict(id=k,host=h,start=t,end=u,width=width,block=row['block_id'],sku=hw[h][0],
           zero=float(row['max_util_pct'])==0,frames=int(row['gpu_frames']),planned_cpu=t%10800<900)
        for m in ('NG','NGC'):
            assert bool(row['mask_'+m])==(m=='NG'or x['planned_cpu'])
            for f in ['coverage_'+m,'valid_'+m+'_s']:x[f]=float(row[f])
            assert math.isclose(x['coverage_'+m]*width,valid(x,m),abs_tol=1e-7)
            if not passes(x,m):continue
            for v in ('NGCBR'if m=='NGC'else 'NGB'):
                key=v+'_'+m+'_W'
                x[key]=float(row[key]);assert math.isfinite(x[key])
            assert abs(power(x,m,'N')-power(x,m,'G')-power(x,m,'B'))<1e-7
            if m=='NGC':
                assert passes(x,'NG') and abs(power(x,m,'B')-power(x,m,'C')-power(x,m,'R'))<1e-7
        assert valid(x,'NGC')<=valid(x,'NG')+1e-7
        data.append(x)
    assert len(data)==len({x['id']for x in data})==10752 and len(rows)-len(data)==8
    for (h,w),z in groups(data,'host','width').items():
        assert sorted(x['start']for x in z)==list(range(0,86400,w))
    return data,hw

def describe(data):
    result=[]
    for (width,h),raw in groups(data,'width','host').items():
        for mask in ('NG','NGC'):
            plan=[x for x in raw if mask=='NG'or x['planned_cpu']]
            accepted=[x for x in plan if passes(x,mask)]
            for zero in (False,True):
                z=[x for x in accepted if not zero or x['zero']]
                for component in ('BCR'if mask=='NGC'else 'B'):
                    a=[power(x,mask,component)for x in z]
                    am=[power(x,mask,component)for x in z if x['start']<43200]
                    pm=[power(x,mask,component)for x in z if x['start']>=43200]
                    sec=[valid(x,mask)for x in z]
                    summary=dict(host_id=h,width_s=width,mask=mask,stratum='zero'if zero else'all',
                           component=component,planned_before_stratum=len(plan),gate_before_stratum=len(accepted),
                           n=len(a),first_half_n=len(am),second_half_n=len(pm),valid_s=sum(sec))
                    if a:
                        summary.update(min_W=min(a),max_W=max(a),span_W=max(a)-min(a),mean_W=st.mean(a),
                            time_mean_W=float(np.average(a,weights=sec)),median_W=st.median(a),
                            sd_W=st.stdev(a)if len(a)>1 else'',p90_W=float(np.quantile(a,.9)),
                            min_gpu_frames=min(r['frames']for r in z),max_gpu_frames=max(r['frames']for r in z),
                            morning_median_W=st.median(am)if am else'',afternoon_median_W=st.median(pm)if pm else'',
                            median_shift_W=st.median(pm)-st.median(am)if pm and am else'')
                    result.append(summary)
    emit('levels',result)

def fit(train,mask):
    """Fit constant estimators using accepted earlier windows only.
    When borrowing, aggregate donor constants equally by host, not by logged seconds.
    """
    values={}
    donors=groups(train,'host')
    for name,fn in [('mean',st.mean),('median',st.median)]:
        for c in ('BCR'if mask=='NGC'else 'B'):
            values[name+'_'+c]=fn([fn([power(x,mask,c)for x in rs])for rs in donors.values()])
        if mask=='NGC':
            values[name+'_CR']=values[name+'_C']+values[name+'_R']
    if mask=='NGC':assert abs(values['mean_B']-values['mean_CR'])<1e-7
    return values

class Plans:
    """A normalized set dictionary prevents long lists replicated per prediction."""
    def __init__(self):
        self.ids={};self.members=[];self.pred=[];self.refusals=[]
        self.outputs=[];self.byfold=defaultdict(list)
        self.pairs=[];self.reference={}
    def select(self,xs,mask):
        key=(mask,tuple(r['id']for r in xs))
        if key not in self.ids:
            sid='U%04d'%len(self.ids);self.ids[key]=sid
            self.members.extend(dict(set_id=sid,order=i+1,window_id=r['id'],mask=mask)for i,r in enumerate(xs))
        return self.ids[key]
    def evaluate(self,mode,mask,width,h,dev,test,budgets,sku,source_mask=None):
        src=source_mask or mask
        base=dict(regime=mode,mask=mask,training_mask=src,width_s=width,host_id=h,gpu_sku=sku)
        assert all(r['host']==h and r['width']==width and passes(r,mask)for r in test)
        assert all(r['width']==width and passes(r,src)for r in dev)
        if mode=='held_host':
            assert all(r['host']!=h and r['sku']==sku for r in dev)
        else:
            assert all(r['host']==h for r in dev)
        assert not ({r['id']for r in dev}&{r['id']for r in test})
        if dev and test:assert max(r['end']for r in dev)<=min(r['start']for r in test)
        for budget in budgets:
            n=len(dev)if budget=='all'else int(budget)
            if not test or not dev or n>len(dev):
                reason='no later accepted window'if not test else'insufficient early accepted windows'
                self.refusals.append(dict(base,budget=budget,dev_n=len(dev),test_n=len(test),reason=reason))
                continue
            train=dev[:n]
            values=fit(train,src)
            fid='F%04d'%len(self.pred)
            fams=len(set(r['host']for r in train))
            shared={r['block']for r in train}&{r['block']for r in test}
            if shared:assert width==60 and mode=='post5'
            p=dict(base,budget=budget,fit_id=fid,use_mode='X',train_set=self.select(train,src),
                test_set=self.select(test,mask),dev_available=len(dev),train_n=n,unused_dev_n=len(dev)-n,
                test_n=len(test),calibration_valid_s=sum(valid(r,src)for r in train),
                test_valid_s=sum(valid(r,mask)for r in test),
                calendar_span_s=max(r['end']for r in train)-min(r['start']for r in train),
                first_train_start_s=min(r['start']for r in train),last_train_end_s=max(r['end']for r in train),
                first_test_start_s=min(r['start']for r in test),donor_hosts=fams,shared_15min_blocks=len(shared),
                uncertainty='unknown task/state; one day; overlapping parent day',**values)
            self.pred.append(p)
            for r in test:
                record=dict(fit_id=fid,window_id=r['id'])
                errors={}
                for method,y in values.items():
                    e=y-power(r,mask,TARGET[method]);errors[method]=e
                    record[method]=fmt(e)
                    if TARGET[method]=='B':
                        conditional_N=y+power(r,mask,'G')
                        assert abs(conditional_N-power(r,mask,'N')-e)<1e-7
                if src=='NGC':
                    for k in ('mean','median'):
                        assert abs(errors[k+'_CR']-errors[k+'_C']-errors[k+'_R'])<1e-7
                        a,b=errors[k+'_B'],errors[k+'_CR']
                        self.pairs.append(dict(fit_id=fid,window_id=r['id'],method=k,
                             direct_minus_split_AE_W=fmt(abs(a)-abs(b)),
                             abs_cancellation_W=fmt(abs(errors[k+'_C'])+abs(errors[k+'_R'])-abs(b)),
                             direct_error_Wh=fmt(a*valid(r,mask)/3600),
                             split_error_Wh=fmt(b*valid(r,mask)/3600)))
                        if mode=='half'and budget=='all':
                            self.reference[r['id'],k]=(fid,a,b)
                if mode=='own_NG':
                    for k in ('mean','median'):
                        matched,ad,asplit=self.reference[r['id'],k]
                        a=errors[k+'_B']
                        self.pairs.append(dict(fit_id=fid,window_id=r['id'],method=k,
                             matched_ref=matched,matched_direct_minus_own_AE_W=fmt(abs(ad)-abs(a)),
                             direct_minus_split_AE_W=fmt(abs(a)-abs(asplit)),
                             direct_error_Wh=fmt(a*valid(r,mask)/3600),split_error_Wh=fmt(asplit*valid(r,mask)/3600)))
                self.outputs.append(record)
                self.byfold[mode,mask,src,width,budget].append((r,errors,fid))
    def dump(self):
        emit('sets',self.members)
        emit('predictions',self.pred)
        emit('refusals',self.refusals)
        emit('errors',self.outputs)
        emit('paired',self.pairs)
        return self.byfold

def plan(data,hw):
    p=Plans()
    for width in (60,900):
        keep=[x for x in data if x['width']==width]
        for mask in ('NG','NGC'):
            eligible=sorted((x for x in keep if passes(x,mask)),key=lambda x:(x['start'],x['host']))
            for h,(sku,cardcount)in hw.items():
                same=[x for x in eligible if x['host']==h]
                train=[x for x in same if x['end']<=43200];test=[x for x in same if x['start']>=43200]
                p.evaluate('half',mask,width,h,train,test,[1,3,5,'all'],sku)
                p.evaluate('zero_half',mask,width,h,[x for x in train if x['zero']],
                    [x for x in test if x['zero']],[1,3,5,'all'],sku)
                others=[x for x in eligible if x['end']<=43200 and x['host']!=h and hw[x['host']]==hw[h]]
                p.evaluate('held_host',mask,width,h,others,test,['all'],sku)
                if mask=='NG':
                    p.evaluate('post5',mask,width,h,same[:5],same[5:],[1,3,5],sku)
                    if width==60:
                        block_end=900*(1+int(same[4]['start']//900))
                        p.evaluate('post5_blocks',mask,width,h,same[:5],
                            [x for x in same[5:]if x['start']>=block_end],[1,3,5],sku)
                else:
                    # Full N∩G development pool, tested against the three-channel target only.
                    early=sorted((x for x in keep if x['host']==h and x['end']<=43200 and passes(x,'NG')),key=lambda x:x['start'])
                    p.evaluate('own_NG',mask,width,h,early,test,['all'],sku,'NG')
    return p.dump()

def by_host_sku(rows):
    byname=defaultdict(list);bysku=defaultdict(list)
    for t in rows:
        r=t[0]
        byname[r['host']].append(t);bysku[r['sku']].append(t)
    for name,z in byname.items():yield 'host',name,z
    for name,z in bysku.items():yield 'gpu',name,z
    yield 'all','all',rows

def stats(items):
    a=[];decomp=[];effects=[]
    for (mode,mask,src,width,budget),rows in items.items():
        for zero in ([True]if mode=='zero_half'else[False,True]):
            z=[r for r in rows if not zero or r[0]['zero']]
            if not z:continue
            for level,label,sub in by_host_sku(z):
                hosts=sorted(set(x['host']for x,_,_ in sub))
                ih=[np.asarray([i for i,(x,_,_)in enumerate(sub)if x['host']==h])for h in hosts]
                seconds=np.asarray([valid(x,mask)for x,_,_ in sub])
                n=len(sub)
                def host_mean(vec):return float(np.mean([np.mean(vec[j])for j in ih]))
                def timed(vec):return float(np.average(vec,weights=seconds))
                base=dict(regime=mode,mask=mask,training_mask=src,width_s=width,budget=budget,
                        test_group='zero'if zero else'all',aggregation=level,scope=label,
                        n=n,host_count=len(hosts),valid_s=float(sum(seconds)),family_n=1)
                methods=KEYS if src=='NGC'else KEYS[:2]
                vec={key:np.asarray([e[key]for x,e,f in sub])for key in methods}
                for key,e in vec.items():
                    ae=np.abs(e);index=int(np.argmax(ae));r,_,fid=sub[index]
                    p=dict(base,model_id=key,target=TARGET[key],route='split'if key.endswith('CR')else
                          'direct'if key.endswith('B')else'component',individual_meter_cost='N G C'if src=='NGC'and not key.endswith('_B') else'N G',
                          MAE_W=float(np.mean(ae)),host_equal_MAE_W=host_mean(ae),valid_time_MAE_W=timed(ae),
                          bias_W=float(np.mean(e)),host_equal_bias_W=host_mean(e),valid_time_bias_W=timed(e),
                          median_AE_W=float(np.median(ae)),P90_W=float(np.quantile(ae,.9)),max_W=float(ae[index]),
                          error_Wh=float(np.dot(e,seconds)/3600),sum_abs_error_Wh=float(np.dot(ae,seconds)/3600),
                          worst_id=r['id'],worst_fit_id=fid,worst_signed_W=float(e[index]),MSE_W2=float(np.mean(e**2)))
                    for cut in cuts:
                        count=int(np.sum(ae>cut+1e-10))
                        p[f'over_{cut}W']=count
                        p[f'rate_over_{cut}W']=count/n
                    a.append(p)
                if src=='NGC':
                    for fn in ('mean','median'):
                        eb,es,ec,er=[vec[fn+'_'+s]for s in ('B','CR','C','R')]
                        residual=es-ec-er
                        assert np.max(np.abs(residual))<1e-7
                        cross=2*ec*er
                        sum_errors=np.abs(ec)+np.abs(er)-np.abs(es)
                        gain=np.abs(eb)-np.abs(es)
                        crossgap=np.mean(es**2)-np.mean(ec**2)-np.mean(er**2)-np.mean(cross)
                        assert abs(crossgap)<1e-6
                        decomp.append(dict(base,method=fn,MSE_B_split_W2=float(np.mean(es**2)),
                            MSE_C_W2=float(np.mean(ec**2)),MSE_R_W2=float(np.mean(er**2)),
                            cross_W2=float(np.mean(cross)),MSE_identity_gap_W2=float(crossgap),
                            n_opposite_sign=int(np.sum(ec*er< -1e-10)),abs_cancellation_mean_W=float(np.mean(sum_errors)),
                            max_component_identity_gap_W=float(np.max(np.abs(residual))),
                            gain_direct_minus_split_W=float(np.mean(gain)),host_equal_gain_W=host_mean(gain),
                            valid_time_gain_W=timed(gain),split_wins=int(np.sum(gain>1e-8)),
                            split_losses=int(np.sum(gain< -1e-8)),ties=int(np.sum(abs(gain)<=1e-8))))
                if mode=='own_NG':
                    compare=items['half','NGC','NGC',width,'all']
                    lookup={r['id']:e for r,e,_ in compare}
                    for fn in ('mean','median'):
                        for key in ('B','CR'):
                            method=fn+'_'+key
                            paired=np.array([abs(lookup[r['id']][method])for r,_,_ in sub])
                            own=np.abs(vec[fn+'_B'])
                            gain=paired-own
                            effects.append(dict(base,matched_method=method,own_method=fn+'_B',
                                own_MAE_W=float(np.mean(own)),matched_MAE_W=float(np.mean(paired)),
                                paired_minus_own_gain_W=float(np.mean(gain)),host_equal_gain_W=host_mean(gain),valid_time_gain_W=timed(gain),
                                n_own_better=int(np.sum(gain>1e-8)),n_matched_better=int(np.sum(gain< -1e-8))))
    emit('metrics',a);emit('cancellation',decomp);emit('support_effect',effects)
    return len(a),len(decomp),max(abs(d['MSE_identity_gap_W2'])for d in decomp)

def availability(data):
    """Coverage conditional on this day only. Denominator includes unsampled CPU slots."""
    rows=[]
    for (h,w),part in groups(data,'host','width').items():
        for stage in ('dev','test','day'):
            subset=[r for r in part if stage=='day'or (r['start']<43200)==(stage=='dev')]
            n=len(subset)
            for mask in ('NG','NGC'):
                scheduled=sum(mask=='NG'or r['planned_cpu']for r in subset)
                supported=sum(passes(r,mask)for r in subset)
                assert supported<=scheduled<=n
                rows.append(dict(host_id=h,width_s=w,phase=stage,mask=mask,day_grid_slots=n,
                   scheduled=scheduled,not_scheduled=n-scheduled,below_gate=scheduled-supported,
                   supported=supported,support_fraction=supported/n,withheld_fraction=(n-supported)/n,
                   accepted_given_scheduled=supported/scheduled,formal_eligible=0))
    emit('availability',rows)

def main():
    if not __debug__:raise RuntimeError('请勿禁用断言')
    lock=json.loads((R/'scope/extension_lock.json').read_bytes())
    assert sha('scope/extension.md')==lock['sha256']
    data,hw=table()
    describe(data)
    availability(data)
    items=plan(data,hw)
    n,comb,gap=stats(items)
    digest=dict(status='PASS',estimand='X, retrospective drift; no service labels',
       date=DAY,trace_windows=len(data),paper_windows_excluded=8,host_n=len(hw),source_families=1,
       input_hashes={f:sha(f)for f in [W,'orfeo/hosts.csv','scope/extension.md','scope/cpu_extension.md']},
       unique_group_count=len(items),fold_window_predictions=sum(len(x)for x in items.values()),
       metrics=n,paired_cancellation=comb,max_mse_identity_gap_W2=gap,
       columns=['regime','mask','training_mask','width_s','budget','test_group','aggregation','scope','model_id'])
    save(PREFIX+'check.json',digest)
    print(digest)
if __name__=='__main__':main()
