"""Join only after locking. Service and native eligibility remain separately observable."""
from common import *
from contextlib import contextmanager
import io,gzip,statistics
from bisect import bisect_right
from statistics import median
PERIODS=dict(q15=900,first=900,later=900,minute=60,hour=3600,full='full')
@contextmanager
def compressed(name,keys):
    with root(name).open('wb') as f,gzip.GzipFile(filename='',fileobj=f,mode='wb',compresslevel=5,mtime=0) as g,io.TextIOWrapper(g,encoding='utf-8-sig',newline='') as t:
        w=csv.DictWriter(t,keys,lineterminator='\n');w.writeheader();yield w
def arithmetic(errors,seconds,n):
    assert len(errors)>0 and len(errors)==len(seconds) and min(seconds)>0
    v=math.fsum(seconds);absE=math.fsum(abs(i)*s for i,s in zip(errors,seconds))
    net=math.fsum(i*s for i,s in zip(errors,seconds))
    return dict(MAE_W=absE/v,bias_W=net/v,group_net_kWh=n*net/KWH,group_abs_kWh=n*absE/KWH)
def macro(maes,seconds):
    return dict(macro_MAE_W=avg(maes),duration_weighted_W=weighted(maes,seconds))
def hosts(errors,s):
    ae=math.fsum(map(abs,errors));net=math.fsum(errors)
    return dict(host_MAE_W=ae/len(errors),group_error_W=net,group_net_kWh=net*s/KWH,absolute_host_sum_W=ae,
        cancel_fraction=(1-abs(net)/ae if ae>0 else None),host_max_abs_W=max(map(abs,errors)))
def duration(mask,t):
    # t in seconds. Compute exactly the measure of [0,t) on archived jointly valid intervals.
    v=round(t*1e6)
    return sum(max(0,min(v,b)-a) for a,b in mask if a<v)/1e6
def prepare(j,A,mask,hist,full):
    out=[];vfull=float(full['valid_s']);node=int(full['hosts'])
    for r in A:
        t=float(r['start_s']);u=float(r['end_s']);s=float(r['valid_s']);k=int(r['scale_s'])
        assert 0<=t<u<=86400 and s>0
        close(duration(mask,u)-duration(mask,t),s)
        if k==3600:
            assert int(r['eligible'])==1
        if k==900 and r['eligible']=='1':
            h={a['host_id']:float(a['cpu_W']) for a in hist[t]}
            assert len(h)==node and all(a['support_sha256']==r['support_sha256'] for a in hist[t])
            close(avg(h.values()),r['cpu_W'],1e-5)
        else:h=None
        seg={b:(0 if b<=t else s if b>=u else duration(mask,b)-duration(mask,t)) for b in (60,270,300,330,900)}
        out.append((k,t,u,s,float(r['cpu_W']),float(r['gpu4_W']),int(r['eligible']),int(r['is_tail']),r['support_sha256'],seg,h))
    assert len({(r[0],r[1]) for r in out})==len(out)
    close(sum(x[3] for x in out if x[0]==60),vfull)
    return out
def predict(p,a,b,weights):
    if p['run_W']=='':return None
    v=float(p['run_W'])
    if not p['boundary_s']:return v
    return v+(float(p['head_W'])-v)*weights[int(p['boundary_s'])]/(b-a)
def score_fields(X,n,period):
    # X is a list of raw predicted bins. Full period absolute energy is sum over native minute intervals including tail.
    sec=[z['valid_s'] for z in X];total=math.fsum(sec)
    err=[z['error_W'] for z in X];r=arithmetic(err,sec,n)
    observed=weighted([z['observed_W'] for z in X],sec)
    abs_group=r['group_abs_kWh'];true_kWh=observed*total/KWH
    bias=r['bias_W']
    # A full-run mean error is one signed difference. Minutely loss is retained even when mean differences cancel.
    if period=='full':r.update(MAE_W=abs(bias),max_abs_W=abs(bias))
    else:r.update(max_abs_W=max(map(abs,err)))
    r.update(group_bias_kW=bias*n/1000,group_MAE_kW=r['MAE_W']*n/1000,node_net_kWh=r['group_net_kWh']/n,
          node_abs_kWh=abs_group/n,observed_node_kWh=true_kWh,observed_group_kWh=true_kWh*n,
          observed_W=observed,predicted_W=observed+bias,rel_net_pct=100*bias/observed if observed>0 else None,
          rel_abs_energy_pct=100*abs_group/(n*true_kWh) if true_kWh>0 else None,
          subwindow_MAE_W=abs_group*KWH/(n*total),relative_scope='valid_interval_only' if observed>0 else 'denominator_zero')
    if period=='full':
        combined=observed+weighted([z['gpu4_W'] for z in X],sec)
        r.update(MAPE_pct=abs(r['rel_net_pct']) if observed>0 else None,
                 known_terms_effect_pct=100*abs(bias)/combined if combined>0 else None)
    else:
        r.update(MAPE_pct=weighted([100*abs(z['error_W'])/z['observed_W'] for z in X],sec) if min(z['observed_W'] for z in X)>0 else None,
            known_terms_effect_pct=weighted([100*abs(z['error_W'])/(z['observed_W']+z['gpu4_W']) for z in X],sec)
                   if min(z['observed_W']+z['gpu4_W'] for z in X)>0 else None)
    return r
PKEYS='scheme fold run_id method executed_method fallback_reason params_id scale_s start_s end_s host_scope node_count valid_s observed_W predicted_W error_W group_net_kWh support gpu4_W support_sha256 is_tail eligible group_bias_kW node_net_kWh abs_group_kWh head_valid_s'.split()
HKEYS='scheme fold run_id method branch executed_method period start_s valid_s host_id observed_W predicted_W error_W net_kWh'.split()
def main():
    lock=load(O/'audit/forecast_lock.json')
    for n,h in lock['sha256'].items():assert digest(O/n)==h,n
    predictions=read(O/'results/locked.csv'); assert len(predictions)==lock['requests']
    # The join starts here.
    J=keyed(O/'results/jobs.csv');F=keyed(O/'audit/folds.csv','fold');Q=bins(read(O/'results/windows.csv'))
    M=bins([a for a in read(O/'results/meter/masks.csv') if a['mask']=='joint']);S=[]
    HW=bins([r for r in read(O/'results/meter/host_windows.csv') if r['scale_s']=='900' and r['eligible']=='1'])
    HF=bins([r for r in read(O/'results/hosts.csv') if r['position']=='full'])
    pre={j:prepare(j,A,[(int(z['start_us']),int(z['end_us'])) for z in M[j]],bins(HW[j],lambda r:float(r['start_s'])),J[j]) for j,A in Q.items()}
    vals=[];bal=[];support=[];hp=[];nmin=0
    with compressed('results/predictions_min.csv.gz',PKEYS) as minute,compressed('results/host_errors.csv.gz',HKEYS) as hh:
        for p in predictions:
            j=p['run_id'];a=J[j];f=F[p['fold']];n=int(a['hosts']);span=float(a['span_s']);valid=float(a['valid_s'])
            vbase=dict(scheme=p['scheme'],fold=p['fold'],run_id=j,method=p['method'],executed_method=p['executed_method'])
            uid=dict(**vbase,branch=p['branch'])
            score_group=dict(**uid,business=a['business'],nodes=n,cards=4*n,shared_fraction=float(f['shared_fraction']),
              history_n=p['history_n'],business_history=p['same_business_n'],param_jobs=p['jobs'],native=int(p['native']),service=int(p['service']),params_id=p['params_id'],fallback_reason=p['fallback_reason'])
            def evalhosts(x,period,t,s,h,z):
                assert len(h)==n
                errors=[]
                for id,y in sorted(h.items()):
                    err=x-y;errors.append(err)
                    hh.writerow(dict(**uid,period=period,start_s=t,valid_s=s,host_id=id,observed_W=y,predicted_W=x,error_W=err,net_kWh=err*s/KWH))
                g=hosts(errors,s)
                close(g['group_error_W']/n,z,1.e-5)
                return dict(**uid,period=period,start_s=t,valid_s=s,nodes=n,**g)
            sets=collections.defaultdict(list);groups=[]
            for k,t,u,s,y,g,good,tail,code,seg,h in pre[j]:
                if k!=60 and not good:continue
                assert int(p['start_s'])<=t<u<=int(p['end_s'])
                x=predict(p,0,s,seg);err=x-y if x is not None else None
                pred=dict(**vbase,params_id=p['params_id'],fallback_reason=p['fallback_reason'],node_count=n,scale_s=k,
                   start_s=t,end_s=u,host_scope='mean_node',valid_s=s,observed_W=y,predicted_W=x,error_W=err,
                   group_net_kWh=err*n*s/KWH if x is not None else None,group_bias_kW=err*n/1000 if x is not None else None,
                   node_net_kWh=err*s/KWH if x is not None else None,abs_group_kWh=abs(err)*n*s/KWH if x is not None else None,
                   support=p['branch'],gpu4_W=g,support_sha256=code,is_tail=tail,eligible=good,
                   head_valid_s=seg[int(p['boundary_s'])] if p['boundary_s'] else None)
                if k==60:
                    minute.writerow(pred);nmin+=1
                    sets['full'].append(pred)
                    if good:sets['minute'].append(pred)
                else:
                    vals.append(pred)
                    if k==900:
                        sets['q15'].append(pred);sets['first' if t==0 else 'later'].append(pred)
                        if x is not None:groups.append(evalhosts(x,'q15',t,s,h,err))
                    else:sets['hour'].append(pred)
            periods={}
            for period,scale in PERIODS.items():
                X=sets[period];v=math.fsum(z['valid_s'] for z in X)
                avail=bool(X and int(p['service']));native=bool(X and int(p['native']))
                stats=dict(**score_group,period=period,comparison='single',support_set='request',scale_s=scale,paired_jobs=int(avail),
                    windows=len(X),valid_s=v,coverage=v/valid if valid else None,opportunity=int(bool(X)),native_scored=int(native),scored=int(avail),
                    support_key=stamp([(z['start_s'],z['support_sha256']) for z in X]),reason='no_complete_window' if not X else p['fallback_reason'])
                if avail:
                    stats.update(score_fields(X,n,period))
                    if period=='full':
                        h={w['host_id']:float(w['measured_W']) for w in HF[j]}
                        close(v,valid);close(stats['observed_W'],a['cpu_proxy_mean_W'],1e-5)
                        groups.append(evalhosts(stats['predicted_W'],'full',0,v,h,stats['bias_W']))
                        # Quartiles must close against minute-level errors on exactly their own support.
                        for b in sets['q15']:
                            i=round(b['start_s']/60);q=X[i:i+15]
                            close(sum(z['valid_s'] for z in q),b['valid_s'])
                            close(sum(z['group_net_kWh'] for z in q),b['group_net_kWh'],1e-9)
                    if period in ('q15','full'):
                        G=[z for z in groups if z['period']==period]
                        w=[z['valid_s'] for z in G];close(v,sum(w))
                        A=math.fsum(z['absolute_host_sum_W']*z['valid_s'] for z in G)
                        C=math.fsum(abs(z['group_error_W'])*z['valid_s'] for z in G)
                        stats.update(host_MAE_W=A/n/v,host_max_W=max(z['host_max_abs_W'] for z in G),host_sum_abs_kWh=A/KWH,
                            synchronous_abs_group_kWh=C/KWH,host_cancel_fraction=1-C/A if A>0 else None)
                        close(C/KWH,stats['group_abs_kWh'] if period=='q15' else abs(stats['group_net_kWh']),1e-9)
                S.append(stats);periods[period]=stats
            close(periods['full']['valid_s'],valid)
            if p['service']=='1':
                close(sum(z['group_net_kWh'] for z in sets['q15']),periods['q15']['group_net_kWh'],1e-9)
            bal.extend(groups)
            supported=bool(int(p['service']))
            support.append(dict(**score_group,span_s=span,valid_s=valid,gap_s=span-valid,known_node_h=n*valid/3600 if supported else 0,
                   unknown_parameter_node_h=0 if supported else n*valid/3600,missing_observation_node_h=n*(span-valid)/3600,
                   unknown_node_h=n*(span-(valid if supported else 0))/3600,full_windows=periods['q15']['windows'],
                   full_quarter_valid_s=periods['q15']['valid_s'],q_fraction=periods['q15']['coverage'],
                   valid_outside_full_quarters_s=valid-periods['q15']['valid_s'],q_scored_node_h=n*periods['q15']['valid_s']/3600 if supported else 0,
                   eval_only='observed spans, no 24h extrapolation'))
    put('results/predictions.csv',vals);put('results/host_balance.csv',bal);put('results/job_scores.csv',S)
    put('results/support.csv',support)
    print('pred (quarter/hour)',len(vals),'minutes',nmin,'scores',len(S),'host-groups',len(bal))
if __name__=='__main__':main()
