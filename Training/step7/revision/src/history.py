"""R04/R05: recompute from locked components, joint support and observed quarters only."""
import argparse,csv,hashlib,json,struct
from pathlib import Path
from datetime import datetime
from collections import defaultdict
from decimal import Decimal as D, getcontext
getcontext().prec=50
U=10**6
WUS=3600000000000
QUARTER=900*U
HOUR=4*QUARTER
AGES=(0,60,120,300)
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def rows(f):
    with f.open(encoding='utf-8-sig',newline='') as h:return list(csv.DictReader(h))
def save(f,data):
    f.parent.mkdir(parents=True,exist_ok=True)
    with f.open('x',encoding='utf-8-sig',newline='') as h:
        w=csv.DictWriter(h,list(data[0]),lineterminator='\n')
        w.writeheader();w.writerows(data)
def emit(f,z):
    with f.open('x',encoding='utf-8',newline='\n')as h:json.dump(z,h,indent=2,ensure_ascii=False,default=str);h.write('\n')
def group(data,*keys):
    g=defaultdict(list)
    for v in data:g[tuple(v[k] for k in keys)].append(v)
    return g
def one(data,key):
    seq=list(data);out={v[key]:v for v in seq};assert len(seq)==len(out);return out
def avg(vals):
    v=list(vals);return sum(v)/D(len(v))
def branch(task):return ['F','matched','blocks'] if task=='SD' else ['F','S']
def intervals(t):
    m=defaultdict(list)
    for i in rows(t/'step5/results/meter/masks.csv'):
        if i['mask']=='joint':m[i['run_id']].append((int(i['start_us']),int(i['end_us'])))
    for pp in m.values():
        pp.sort()
        assert all(b>a>=0 for a,b in pp) and all(z<=x for (_,z),(x,_) in zip(pp,pp[1:]))
    return m
def supports(p,a,b):
    return [(max(x,a),min(z,b))for x,z in p if z>a and x<b]
def frames(w,o):
    base=w/'base';t=w/'fixed/Training';e=t/'step6/exp_2'
    for fname,h in json.loads((base/'audit/hist_lock.json').read_bytes()).items():assert sha(base/'audit'/fname)==h
    names=['base/audit/hist_lock.json','base/audit/hist_folds.csv','base/audit/hist_pool.csv','base/audit/hist_events.csv',
           'fixed/Training/step4/results/jobs.csv','fixed/Training/step5/results/meter/masks.csv',
           'fixed/Training/step6/exp_2/audit/quarter.csv','fixed/Training/step6/exp_2/results/runs.csv']
    save(o/'audit/hist_inputs.csv',[dict(source=n,sha256=sha(w/n),bytes=(w/n).stat().st_size)for n in names])
    folds={(x['run_id'],x['method']):x for x in rows(base/'audit/hist_folds.csv')if x['direct']=='1'}
    seg=group(rows(base/'audit/hist_events.csv'),'run_id','method')
    for k,v in seg.items():
        v.sort(key=lambda a:D(a['start_s']))
        assert k in folds and D(v[0]['start_s'])==0
        assert all(D(a['end_s'])>D(a['start_s']) and D(a['W_per_node'])>=0 for a in v)
        assert all(D(a['end_s'])==D(b['start_s']) for a,b in zip(v,v[1:]))
    jobs=one(rows(e/'results/runs.csv'),'run_id')
    obs=group(rows(e/'audit/quarter.csv'),'run_id')
    joint=intervals(t);panels=[];sheets=[];gates=[];lines=[]
    for j,r in sorted(jobs.items()):
        cfg=r['configuration'];task=cfg.split('-')[0];n=int(r['m'])
        studied=all((j,k) in folds for k in ['C1',*branch(task)])
        v=sorted(obs[j,],key=lambda x:int(x['start_us']))
        assert int(v[0]['start_us'])==0 and int(v[-1]['nominal_us'])<QUARTER
        endpoint=0;valid=0;total=0
        for i,x in enumerate(v):
            a=int(x['start_us']);b=a+int(x['nominal_us'])
            assert a==endpoint==QUARTER*i and b>a
            endpoint=b
            short=x['status']=='short_tail'
            assert short==(i==len(v)-1) and b-a<=QUARTER
            assert (int(x['nodes']),x['state'])==(n,r['terminal'])
            chunks=supports(joint[j],a,b);m=sum(z-y for y,z in chunks);valid+=m
            digest=hashlib.sha256(b''.join(struct.pack('<qq',q,z)for q,z in chunks)).hexdigest()
            assert m==int(x['GC_proxy_us'])>0 and digest==x['mask_sha256']
            if not short:
                assert b-a==QUARTER and x['status']=='candidate' and m>=855*U
                assert all(sum(z-y for y,z in supports(chunks,u,u+60*U))>=57*U for u in range(a,b,60*U))
            g,c=D(x['G_W_per_node']),D(x['C_proxy_W_per_node']);obsE=(g+c)*n*m/WUS;total+=obsE
            if not studied:continue
            tags=dict(run_id=j,configuration=cfg,task=task,terminal=r['terminal'],nodes=n)
            frame=dict(kind='tail' if short else 'quarter',start_us=a,end_us=b,valid_us=m,mask_sha256=digest,
                       observed_G_W=g,observed_Cp_W=c,observed_K_W=g+c,observed_group_kWh=obsE)
            for y,z in chunks:panels.append(dict(**tags,kind=frame['kind'],start_us=a,valid_start_us=y,valid_end_us=z,K_W=g+c))
            c1=seg[j,'C1']
            assert len(c1)==1 and D(c1[0]['end_s'])*U>=b
            cp=D(c1[0]['W_per_node'])
            for method in branch(task):
                specs=seg[j,method]
                assert all(z['configuration']==cfg and z['part']=='G'for z in specs)
                for age in (AGES if method=='S' and r['terminal']=='COMPLETED' else (0,)):
                    covered=accum=fallback=D(0)
                    for step in specs:
                        left=max(D(a),(D(step['start_s'])-age)*U)
                        right=min(D(b),(D(step['end_s'])-age)*U)
                        if right<=left:continue
                        width=sum((z-y for y,z in supports(chunks,left,right)),D(0))
                        watts=D(step['W_per_node'])
                        covered+=width;accum+=watts*width
                        if step['fallback']=='1':fallback+=width
                        lines.append(dict(run_id=j,configuration=cfg,method=method,age_s=age,q_left_us=a,
                           start_us=left,end_us=right,valid_us=width,G_W=watts,Cp_W=cp,K_W=watts+cp,
                           fallback=step['fallback'],prior_id=step['prior_id'],representative=step['representative']))
                    assert covered==m
                    pred=accum/m
                    err=pred+cp-g-c
                    sheets.append(dict(**tags,method=method,age_s=age,**frame,
                         predicted_G_W=pred,predicted_Cp_W=cp,predicted_K_W=pred+cp,error_K_W=err,
                         error_group_kWh=err*m*n/WUS,predicted_group_kWh=(pred+cp)*m*n/WUS,
                         fallback_us=fallback,representative=folds[j,method]['representative']))
        assert valid==sum(z-y for y,z in joint[j]) and valid==D(r['valid_s'])*U
        delta=total-D(r['group_known_kWh']);assert abs(delta)<D('1e-7')
        gates.append(dict(run_id=j,configuration=cfg,terminal=r['terminal'],direct=studied,
                         quarters=len(v)-1,total_valid_us=valid,tail_nominal_us=int(v[-1]['nominal_us']),
                         tail_valid_us=int(v[-1]['GC_proxy_us']),observed_group_kWh=total,archive_group_kWh=r['group_known_kWh'],delta_kWh=delta))
    save(o/'audit/hist_support.csv',gates)
    save(o/'results/hist_observed.csv',panels)
    save(o/'results/hist_curves.csv',lines)
    save(o/'results/hist_windows.csv',sheets)
    from hist_charts import draw
    draw(o,panels,lines,sheets)
    print('Hash-checked support, plotted observations and locked predictions',flush=True)
    return sheets

def jobScores(sheets,o):
    jobs=[];peaks=[];hourly=[]
    for (j,method,age),v in group(sheets,'run_id','method','age_s').items():
        x=v[0]
        keys={k:x[k]for k in ['run_id','configuration','task','terminal','nodes','method','age_s','representative']}
        q=[r for r in v if r['kind']=='quarter']
        tail,=[r for r in v if r['kind']=='tail']
        assert len(v)==len(q)+1 and len(q)>0
        def score(key,seq):
            t=sum(r['valid_us']for r in seq)
            def weighted(f):return sum(f(r)*r['valid_us']for r in seq)/t
            energy=sum(r['error_group_kWh'] for r in seq)
            abswin=sum(abs(r['error_group_kWh'])for r in seq)
            first=seq[0]['error_group_kWh'];later=energy-first
            jobs.append(dict(**keys,range=key,windows=len(seq),valid_us=t,
                bias_W=weighted(lambda x:x['error_K_W']),mae_W=weighted(lambda x:abs(x['error_K_W'])),
                signed_kWh=energy,abs_job_kWh=abs(energy),sum_abs_win_kWh=abswin,
                observed_kWh=sum(r['observed_group_kWh']for r in seq),predicted_kWh=sum(r['predicted_group_kWh']for r in seq),
                first_kWh=first,rest_kWh=later,cancel_first_rest_kWh=abs(first)+abs(later)-abs(energy),
                cancel_all_windows_kWh=abswin-abs(energy),
                tail_valid_us=tail['valid_us'] if key=='tail' else None,
                tail_valid_pct=D(100)*tail['valid_us']/t if key=='tail'else None,
                tail_signed_kWh=tail['error_group_kWh'] if key=='tail' else None,
                tail_obs_kWh=tail['observed_group_kWh'] if key=='tail' else None,
                tail_pred_kWh=tail['predicted_group_kWh'] if key=='tail' else None))
        score('quarters',q);score('first',q[:1]);score('tail',v)
        if len(q)>1:score('later',q[1:])
        if age:continue
        obs=max(r['observed_K_W']for r in q);pred=max(r['predicted_K_W']for r in q)
        obs_peaks=[r for r in q if obs-r['observed_K_W']<D('1e-7')]
        pred_peaks=[r for r in q if pred-r['predicted_K_W']<D('1e-7')]
        peak=obs_peaks[0];scale=D(x['nodes'])/1000
        e=peak['error_K_W']*scale
        peaks.append(dict(**keys,n_q=len(q),obs_peak_start_us=peak['start_us'],obs_peak_ties=len(obs_peaks),
                obs_peak_starts_us='|'.join(str(r['start_us'])for r in obs_peaks),
                obs_peak_G_W=peak['observed_G_W'],obs_peak_Cp_W=peak['observed_Cp_W'],obs_peak_K_W=peak['observed_K_W'],
                predicted_at_obs_G_W=peak['predicted_G_W'],predicted_at_obs_Cp_W=peak['predicted_Cp_W'],
                predicted_at_obs_K_W=peak['predicted_K_W'],error_G_W=peak['predicted_G_W']-peak['observed_G_W'],
                error_Cp_W=peak['predicted_Cp_W']-peak['observed_Cp_W'],same_time_kW=e,under=int(e<D('-1e-9')),
                predicted_peak_starts_us='|'.join(str(r['start_us'])for r in pred_peaks),predicted_peak_K_W=pred,
                own_peak_diff_kW=scale*(pred-obs),own_under=int(scale*(pred-obs)<D('-1e-9')),
                shift_s=(pred_peaks[0]['start_us']-peak['start_us'])//U if len(pred_peaks)==len(obs_peaks)==1 and len(q)>1 else None))
        assert len(obs_peaks)==1
        hours=[];selected=[]
        for start in range(0,len(q)*QUARTER,HOUR):
            sq=[r for r in q if start<=r['start_us']<start+HOUR]
            if len(sq)!=4:continue
            assert [r['start_us'] for r in sq]==[start+b*QUARTER for b in range(4)]
            t=sum(r['valid_us']for r in sq)
            means={n:sum(r[n]*r['valid_us']for r in sq)/t for n in ['observed_K_W','predicted_K_W']}
            error=means['predicted_K_W']-means['observed_K_W']
            z=dict(**keys,**means,start_us=start,end_us=start+HOUR,valid_us=t,
                   error_K_W=error,selected_starts_us='|'.join(str(r['start_us'])for r in sq))
            for n in ['error_group_kWh','observed_group_kWh','predicted_group_kWh']:
                z[n]=sum(r[n] for r in sq)
            assert abs(error*t*x['nodes']/WUS-z['error_group_kWh'])<D('1e-40')
            selected+=sq;hours.append(z);hourly.append(z)
        if hours:
            score('same_q',selected);score('same_h',hours)
    for name,ls in [('jobs',jobs),('hours',hourly),('peaks',peaks)]:
        save(o/('results/hist_'+name+'.csv'),ls)
    return jobs,peaks
def lock(o):
    files=[p for k in ['figures','results','audit'] for p in sorted((o/k).glob('hist*'))if p.is_file()]
    emit(o/'audit/hist_detail_sha256.json',{f.relative_to(o).as_posix():sha(f) for f in files})
def compare(w,o,sheets):
    for f,s in json.loads((o/'audit/hist_detail_sha256.json').read_bytes()).items():assert sha(o/f)==s
    prior=w/'base/results/windows.csv'
    def label(x):return x['run_id'],x['configuration'],int(x['start_us']),int(x['end_us'])
    old=[r for r in rows(prior)if r['branch'] in {'F+C1','S+C1','matched+C1','blocks+C1'}]
    gate={(*label(r),r['branch'].split('+')[0]):r for r in old}
    assert len(gate)==len(old)
    details=[]
    for x in sheets:
        if x['kind']!='quarter'or x['age_s']:continue
        y=gate.pop((*label(x),x['method']))
        assert int(y['nodes'])==x['nodes'] and y['terminal']==x['terminal'] and y['mask_sha256']==x['mask_sha256']
        assert int(y['valid_us'])==x['valid_us'] and abs(D(y['fallback_s'])*U-x['fallback_us'])<D('0.5')
        delta={n:x[n]-D(y[n])for n in ('observed_G_W','predicted_G_W','observed_Cp_W','predicted_Cp_W','observed_K_W','predicted_K_W','error_K_W','error_group_kWh')}
        assert max(map(abs,delta.values()))<=D('1e-7')
        details.append(dict(run_id=x['run_id'],configuration=x['configuration'],start_us=x['start_us'],end_us=x['end_us'],branch=y['branch'],mask_time_match=True,**delta))
    assert not gate
    save(o/'audit/hist_delta.csv',details)
    emit(o/'audit/hist_compare.json',dict(mode='revision minus original, matched zero-age complete quarters only',reference_sha256=sha(prior),
        pairs=len(details),max_abs_difference={k:max(abs(r[k])for r in details)for k in delta}))
def delay(w,o):
    base=w/'base';step4=w/'fixed/Training/step4'
    rec=one((r for r in rows(step4/'results/jobs.csv')if r['source']=='S01'),'run_id')
    runs=one(rows(w/'fixed/Training/step6/exp_2/results/runs.csv'),'run_id')
    assert rec.keys()==runs.keys()
    archived=rows(base/'audit/hist_pool.csv')
    expected={(r['target'],r['donor']):r for r in archived}
    assert len(expected)==len(archived)
    pairs=[];targets=[]
    for j,t in sorted(rec.items()):
        cutoff=datetime.fromisoformat(t['start_local']);task=t['task'];r=runs[j]
        tags=dict(run_id=j,configuration=r['configuration'],terminal=r['terminal'],task=task)
        c0=set();c60=set();g0=set();g60=set()
        for k,d in sorted(rec.items()):
            delta=cutoff-datetime.fromisoformat(d['end_local'])
            gap=(delta.days*86400+delta.seconds)*U+delta.microseconds
            same=d['group_id']==t['group_id']
            comp=(d['task'],d['model'],d['gpu'],d['domain'])==(t['task'],t['model'],t['gpu'],t['domain'])
            cfg=d['nodes']==t['nodes'] and d['active_cards']==t['active_cards']
            why='group' if same else 'domain' if not comp else 'time' if gap<=0 else 'late' if gap<=60*U else 'prior'
            if not same and comp and gap>0:
                orig=expected.pop((j,k))
                assert orig['cutoff']==t['start_local'] and orig['ended_at']==d['end_local']
                assert bool(int(orig['GPU_same_scale']))==cfg and orig['CPU_business']=='1'
                c0.add(k)
                if cfg:g0.add(k)
                if gap>60*U:
                    c60.add(k)
                    if cfg:g60.add(k)
            pairs.append(dict(**tags,start_local=t['start_local'],donor=k,donor_configuration=runs[k]['configuration'],donor_end_local=d['end_local'],
                gap_us=gap,reason=why,same_scale=cfg,CPU0=k in c0,CPU60=k in c60,GPU0=k in g0,GPU60=k in g60))
        ids=lambda x:'|'.join(sorted(x))
        targets.append(dict(**tags,direct=int(bool(c0 and g0)),both60=int(bool(c60 and g60)),cpu_unchanged=int(c0==c60),gpu_unchanged=int(g0==g60),
            n_cpu0=len(c0),n_cpu60=len(c60),n_gpu0=len(g0),n_gpu60=len(g60),cpu_removed=ids(c0-c60),gpu_removed=ids(g0-g60),
            cpu0=ids(c0),gpu0=ids(g0),cpu60=ids(c60),gpu60=ids(g60)))
    assert not expected
    save(o/'results/hist_availability.csv',targets);save(o/'results/hist_candidates.csv',pairs)
    return targets
def aggregate(jobs,peaks,targets,o):
    def sub(seq,**labels):return [i for i in seq if all(i[k]==v for k,v in labels.items())]
    sums=[];highs=[];delays=[];loo=[]
    for a in ['SD','LoRA']:
        for cfg in [a,*sorted({v['configuration'] for v in targets if v['task']==a})]:
            for state in ('COMPLETED','CANCELLED'):
                filt=dict(task=a,terminal=state)
                if cfg!=a:filt['configuration']=cfg
                items=sub(jobs,**filt)
                def total(v,k):return sum(r[k]for r in v)
                for (m,b,s),v in group(items,'method','age_s','range').items():
                    assert len(set(r['run_id']for r in v))==len(v)
                    row=dict(scope=cfg,terminal=state,method=m,age_s=b,range=s,n_jobs=len(v),windows=total(v,'windows'),valid_us=total(v,'valid_us'),
                        mae_W=avg(r['mae_W']for r in v),bias_W=avg(r['bias_W']for r in v))
                    for q in ('signed_kWh','abs_job_kWh','sum_abs_win_kWh','observed_kWh','predicted_kWh','first_kWh','rest_kWh',
                              'cancel_first_rest_kWh','cancel_all_windows_kWh'):
                        row[q]=total(v,q)
                    row.update(sum_abs_first_kWh=sum(abs(r['first_kWh'])for r in v),sum_abs_rest_kWh=sum(abs(r['rest_kWh'])for r in v))
                    sums.append(row)
                for (m,),v in group(sub(peaks,**filt),'method').items():
                    worst=min(v,key=lambda r:r['same_time_kW'])
                    highs.append(dict(scope=cfg,terminal=state,method=m,n_jobs=len(v),under=total(v,'under'),worst_run=worst['run_id'],
                        min_kW=worst['same_time_kW'],bias_kW=avg(r['same_time_kW']for r in v),mae_kW=avg(abs(r['same_time_kW'])for r in v),
                        own_peak_diff_kW=avg(r['own_peak_diff_kW']for r in v),own_under=total(v,'own_under')))
                matched=sub(targets,direct=1,**filt)
                if matched:
                    delays.append(dict(scope=cfg,terminal=state,n_jobs=len(matched),both60=total(matched,'both60'),
                        cpu_unchanged=total(matched,'cpu_unchanged'),gpu_unchanged=total(matched,'gpu_unchanged')))
    for s in ['quarters','tail']:
        data=sub(jobs,task='SD',terminal='COMPLETED',age_s=0,range=s)
        keys=sorted({x['run_id']for x in data})
        for omit in ['none']+keys:
            v=[r for r in data if r['run_id']!=omit]
            scores={m:sum(x['abs_job_kWh']for x in v if x['method']==m)for m in branch('SD')}
            loo.append(dict(range=s,excluded=omit,jobs=len(v)//3,**scores,ascending='<'.join(sorted(scores,key=scores.get))))
    for name,z in [('metrics',sums),('peak_groups',highs),('delay_groups',delays),('delete',loo)]:save(o/('results/hist_'+name+'.csv'),z)
    lm=[]
    def mark(key,unit,src,data,labels,column,fn,oper,omit=None):
        take=sub(data,**labels)
        if omit:take=[x for x in take if x['run_id']!=omit]
        selector=','.join(k+'='+str(v)for k,v in labels.items())+(',run_id!='+omit if omit else '')
        assert len(take)>0 and len(take)==len(set(x['run_id']for x in take))
        lm.append(dict(id=key,unit=unit,n_jobs=len(take),value=fn(x[column]for x in take),
                       evidence='results/hist_'+src+'.csv',key=selector+', '+oper+'('+column+')'))
    for task in ['SD','LoRA']:
        for zone in (['quarters','tail','tail_omit005']if task=='SD'else ['tail']):
            for m in branch(task):
                mark(task.lower()+'_'+zone+'_'+m,'kWh','jobs',jobs,
                     dict(task=task,terminal='COMPLETED',age_s=0,range=zone.split('_')[0],method=m),
                     'abs_job_kWh',sum,'sum','N10743005'if 'omit' in zone else None)
    for zone in ['same_q','same_h']:
        for m in ['matched','blocks']:
            mark('sd_'+zone+'_'+m,'W/node','jobs',jobs,dict(task='SD',terminal='COMPLETED',method=m,age_s=0,range=zone),'mae_W',avg,'mean')
    for task,m in [('SD','blocks'),('LoRA','S')]:
        labels=dict(task=task,terminal='COMPLETED',method=m)
        mark(task.lower()+'_peak_under_'+m,'jobs','peaks',peaks,labels,'under',sum,'sum')
        f,op=(min,'min')if task=='SD'else(avg,'mean')
        mark(task.lower()+'_peak_'+op+'_'+m,'kW/group','peaks',peaks,labels,'same_time_kW',f,op)
    for sec in AGES:
        mark('lora_age_'+str(sec)+'_S','W/node','jobs',jobs,dict(task='LoRA',terminal='COMPLETED',age_s=sec,range='quarters',method='S'),'mae_W',avg,'mean')
    for label,col in [('cpu_unchanged','cpu_unchanged'),('both_supported','both60')]:
        mark('sd_delay_60_'+label,'jobs','availability',targets,dict(task='SD',terminal='COMPLETED',direct=1),col,sum,'sum')
    save(o/'audit/hist_landmarks.csv',lm)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--work',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    w=args.work.resolve();o=args.out.resolve()
    if not __debug__ or o.is_relative_to(w):raise ValueError('Run with assertions, write outside baseline')
    data=frames(w,o)
    jobs,peaks=jobScores(data,o)
    lock(o)
    compare(w,o,data)
    targets=delay(w,o)
    assert {r['run_id']for r in targets if r['direct']}=={r['run_id']for r in jobs}
    aggregate(jobs,peaks,targets,o)
    print(len(data),'observed matches including tails, branches and time shifts;',len(jobs),'job metrics;',len(peaks),'peak pairs')
if __name__=='__main__':main()
