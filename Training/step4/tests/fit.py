"""Independent checks using Step3 original aggregates, historical support and explicit overlaps."""
from pathlib import Path
import argparse,csv,math,statistics as st,sys,numpy as np,collections,hashlib,json
def stream(path):
    with open(path,encoding='utf-8-sig',newline='') as f:yield from csv.DictReader(f)
def ix(p,k='run_id'):return {z[k]:z for z in stream(p)}
def write(p,rows):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,rows[0].keys(),lineterminator='\n')
        w.writeheader();w.writerows(rows)
p=argparse.ArgumentParser()
p.add_argument('--repo',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
a=p.parse_args();o=a.out.resolve();t=a.repo.resolve()/'Training'
b=t/'step3/results';u=t/'step3/revision/results/scale';fit=o/'results/fit'
checks=[]
def check(task,case,metric,unit,expected,actual,tol,method,path,note=''):
    diff=abs(actual-expected)
    checks.append(dict(check_id='FIT%03d'%(len(checks)+1),task=task,case_id=case,scope='internal',metric=metric,unit=unit,
                   expected=expected,actual=actual,abs_diff=diff,tolerance=tol,method=method,evidence=path,status='PASS' if diff<=tol else 'FAIL',note=note))

def verify():
    jobs=ix(o/'results/jobs.csv')
    old=ix(b/'runs.csv'); n=ix(t/'step1/nlr/runs.csv');x=ix(t/'step2/survey/x04_runs.csv')
    main={k:r for k,r in old.items() if r['quality']!='PASS_LIMITED'}
    check('T01','identity','symmetric_diff','runs',0,len(set(old)^set(jobs)),0,'Step3 runs vs reconstructed manifest','results/jobs.csv')
    check('T01','X04','unique_runs','runs',251,min(len({r[f] for r in x.values()}) for f in ('source_run_sha256','trace_sha256','watts_sha256')),0,
        'count each original hash family independently','results/jobs.csv')
    check('T01','X04','known_precision','runs',sum(x[k]['precision']!='Not reported' for k in main if k in x),
          sum(bool(jobs[k]['precision']) for k in main if k in x),0,'original X04 metadata','results/fields.csv')
    check('T01','strict','eligible','runs',0,len({r['run_id'] for r in stream(u/'strict.csv') if r['eligible']!='0'}),0,'all original strict routes','results/fields.csv','原严格同配，当前为宽松条件')
    fold=collections.defaultdict(dict);keymap={}
    for r in stream(o/'audit/splits.csv'):
        f=r['split_id'];k=r['run_id']
        assert k not in fold[f];fold[f][k]=r['role']
        if r['role']=='test':keymap[(r['protocol'],k)]=f
    failures=0
    for (protocol,k),fid in keymap.items():
        z=main[k]
        expected={j for j,h in main.items() if h['domain']==z['domain'] and h['hardware']==z['hardware'] and j!=k and
                  (protocol=='pool' or (h['cards']==z['cards'])==(protocol!='block')) and
                  (protocol!='prior' or n[j]['local_end']<n[k]['local_start'])}
        failures+=int(expected!={j for j,role in fold[fid].items() if role=='train'})
    check('T04','group','candidate_set_mismatches','fold_targets',0,failures,0,'rebuild training sets without splits or target measurements','audit/splits.csv')
    ids=ix(o/'results/predictions.csv','prediction_id')
    isolation=ix(o/'audit/isolation.csv','registry_id')
    count=sum(int(r['n_predictions']) for r in isolation.values() if r['original']==r['deleted']==r['replaced'] and (not r['future'] or r['future']==r['original']))
    check('T04','isolation','identical_digest','predictions',len(ids),count,0,'deleted vs replaced vs prior future injection','audit/isolation.csv','所有层次与分项，覆盖弃算')
    check('T04','B0','business_swap','predictions',sum(r['tier']=='B0' for r in ids.values()),
        sum(int(r['n_predictions']) for r in isolation.values() if r['B0_swapped']=='1'),0,'identity and task removed from B0 model inputs','audit/isolation.csv')
    seen=collections.defaultdict(set)
    for r in stream(o/'results/donors.csv'):
        if r['eligible']=='1':seen[r['prediction_id']].add(r['run_id'])
    wrong=0;bad=0;errs=[]
    for r in stream(fit/'registry.csv'):
        k=r['target_key'];z=jobs[k]
        donors=seen[r['donors_key']]
        wrong+=int(donors!=set(filter(None,r['donor_ids'].split('|'))) or k in donors or any(fold[r['split_id']][j]!='train' for j in donors))
        if not donors:continue
        if r['tier'] in ('B0','B1'):
            before={j for j,role in fold[r['split_id']].items() if role=='train'}
            same={j for j in before if jobs[j]['business']==z['business']}
            bad+=int(donors!=(same if r['tier']=='B1' and same else before))
        if r['tier'].startswith('B'):
            j=sorted(donors);ws=np.array([float(old[q]['mean_W']) for q in j]);want=ws.mean()
            if r['curve'].startswith('log2_ols'):
                xs=np.log2([int(old[q]['cards']) for q in j])
                intercept,slope=np.linalg.lstsq(np.c_[np.ones(len(xs)),xs],ws,rcond=None)[0]
                want=np.clip(intercept+slope*math.log2(int(old[k]['cards'])),ws.min(),ws.max())
            errs.append(abs(want-float(r['full_W'])))
    check('T04','fit','outside_training_or_link_mismatch','registries',0,wrong,0,'resolve donors including aliases','results/donors.csv')
    check('T04','B0_B1','unexpected_donor_rule','registries',0,bad,0,'rebuild baseline and business filter','results/fit/registry.csv')
    check('T04','F_R','max_abs_difference','W4',0,max(errs),1e-6,'original aggregate and matrix least squares on every primary registry','results/fit/registry.csv','允许公开表小数舍入')
    # Explicit overlap with original Step3 support, no call to the research mesh or fit code.
    edges={r['run_id']:r for r in stream(b/'edges.csv') if r['scope']=='all' and r['omit']=='head'}
    support=collections.defaultdict(list)
    for r in stream(b/'support.csv'):
        support[r['run_id']].append((float(r['start_s']),float(r['end_s'])))
    actual=collections.defaultdict(list)
    for r in stream(b/'observed.csv'):
        if r['protocol']=='A' and r['origin_s']=='0' and r['scale_s']=='900' and 'common' in r['used'].split('|'):
            actual[r['run_id']].append((float(r['start_s']),float(r['end_s']),float(r['valid_s']),float(r['actual_W'])))
    historical={(r['run_id'],r['method']):r for r in stream(u/'scores.csv') if r['split']=='prior' and r['scale_s']=='900' and r['scope']=='common'}
    new={r['prediction_id']:r for r in stream(o/'results/scores.csv') if r['slice']=='primary' and r['scale_s']=='900'}
    wtable={(r['prediction_id'],int(float(r['start_s']))):r for r in stream(o/'results/windows.csv') if 'primary' in r['slice']}
    out=[];check_rows=[];de=[];dw=[];dt=[];dc=[];old_err=[];new_err=[]
    for k,r in n.items():
        js=[j for j,h in n.items() if h['local_end']<r['local_start'] and h['training_method']==r['training_method']
            and h['gpus_active']==r['gpus_active'] and h['gpu_sku']==r['gpu_sku']]
        z=dict(run_id=k,task=old[k]['task'],cards=old[k]['cards'],donors='|'.join(js),count=len(js),bins=len(actual[k]),status='prior_supported' if js else 'no_business_prior',
               C0_W='',C1_W='',C2_W='',gain_W='',first_C1_W='',first_C2_W='',history_cutoff=r['local_start'])
        out.append(z)
        if not js:continue
        c0=st.mean(float(old[j]['mean_W']) for j in js)
        c1=st.mean(float(edges[j]['replacement_W']) for j in js)
        deficit=st.mean(float(edges[j]['error_kWh'])*1000 for j in js)
        duration=st.mean(float(edges[j]['overlap_s']) for j in js)
        y=[[],[],[]]
        for l,h,v,mu in actual[k]:
            ov=sum(max(0,min(h,duration,end)-max(l,start)) for start,end in support[k])
            secs=sum(max(0,min(h,end)-max(l,start)) for start,end in support[k])
            dt.append(abs(v-secs));dc.append(abs((v-secs)*int(r['gpus_active'])/3600))
            for i,val in enumerate([c0,c1,c1-deficit*3600/duration*ov/v]):
                eq=f'prior-{k}-B1-'+'FHS'[i]
                row=wtable[ids[eq]['windows_key'],int(l)]
                y[i].append((abs(val-mu),v))
                if l==0 and i:z[f'first_C{i}_W']=abs(val-mu)
                pred=float(row['predicted_W']);predE=float(row['predicted_kWh'])
                expectedE=val*secs*int(r['num_nodes'])/3.6e6
                de.append(abs(predE-expectedE));dw.append(abs(pred-val))
                check_rows.append(dict(run_id=k,method='C'+str(i),start_s=l,end_s=h,n_nodes=r['num_nodes'],valid_s=secs,card_h=secs*int(r['gpus_active'])/3600,
                       expected_W=val,observed_W=mu,generated_W=pred,expected_group_kWh=expectedE,generated_group_kWh=predE,window_id=row['window_id']))
        for i,a in enumerate(y):
            expected=math.fsum(err*sec for err,sec in a)/math.fsum(sec for err,sec in a)
            z[f'C{i}_W']=expected
            old_err.append(abs(expected-float(historical[k,'C'+str(i)]['mae_W'])))
            new_err.append(abs(expected-float(new[f'prior-{k}-B1-'+'FHS'[i]]['value'])))
        z['gain_W']=z['C1_W']-z['C2_W']
    write(fit/'historical_prior.csv',out);write(fit/'prior_windows.csv',check_rows)
    for task,known in [('LoRA',(11,36,11)),('SD',(11,82,3))]:
        good=[r for r in out if r['task']==task and r['count']]
        for name,target,v in zip(['supported','windows','improved'],known,[len(good),sum(r['bins'] for r in good),sum(r['gain_W']>1e-5 for r in good)]):
            check('T08',task,name,'count',target,v,0,'original prior by independent clocks and support','results/fit/historical_prior.csv')
        print(task,*[round(st.mean(r[f'C{i}_W'] for r in good),4) for i in range(3)])
    for name,unit,vals,tol in [('seconds','s',dt,1e-6),('card_hours','GPU_h',dc,1e-8),('prediction','W4',dw,1e-6),('energy','kWh_group',de,1e-8),
                ('vs_old','W4',old_err,1e-6),('vs_new','W4',new_err,1e-6)]:
        check('T08','prior',name,unit,0,max(vals),tol,'reintegrate from independent Step3 windows and disjoint support','results/fit/prior_windows.csv',
              '公开表舍入与浮点累积的绝对容差；原前推有同业务历史的22次')
    # Independent aligned full-run test including ineligible minutes and a short tail.
    one='N10742995';label='prior-'+one+'-B1-S'
    bins=[r for r in stream(b/'observed.csv') if r['run_id']==one and r['protocol']=='A' and r['origin_s']=='0' and r['scale_s']=='60']
    assert len(bins)==50 and bins[-1]['tail']=='True'
    assert all(float(x['end_s'])==float(y['start_s']) for x,y in zip(bins,bins[1:]))
    score=next(z for z in stream(o/'results/scores.csv') if z['prediction_id']==label and z['slice']=='full')
    sec=math.fsum(float(r['valid_s']) for r in bins)
    integral=math.fsum(float(r['valid_s'])*float(r['actual_W']) for r in bins)
    d=edges['N10742992'];dur=float(d['overlap_s']);head=math.fsum(max(0,min(end,dur)-start) for start,end in support[one])
    predicted=float(d['replacement_W'])*sec-head*float(d['error_kWh'])*3.6e6/dur
    actual_E=float(score['actual_kWh']);predicted_E=actual_E+float(score['signed_kWh'])
    for metric,unit,expected,actual,tol in [
            ('record_span','s',float(bins[-1]['end_s']),float(jobs[one]['span_s']),1e-7),
            ('valid','s',sec,float(score['valid_s']),1e-7),('time','GPU_h',sec*32/3600,float(score['card_h']),1e-8),
            ('observed_mean','W4',integral/sec,actual_E*3.6e6/8/float(score['valid_s']),1e-6),
            ('observed_energy','kWh_group',integral*8/3.6e6,actual_E,1e-8),
            ('predicted_mean','W4',predicted/sec,predicted_E*3.6e6/8/float(score['valid_s']),1e-6),
            ('predicted_energy','kWh_group',predicted*8/3.6e6,predicted_E,1e-8)]:
        check('T08',one,metric,unit,expected,actual,tol,'Step3 original 50 bins + support vs direct Step4 integration','results/scores.csv',
              'prior-N10742995-B1-S/full，含尾段，32卡8节点，四卡均值及整组电量')
    write(o/'audit/check_fit.csv',checks)
    print(len(checks),'checks');print([z for z in checks if z['status']!='PASS'])
    assert all(z['status']=='PASS' for z in checks)
if __name__=='__main__':verify()
