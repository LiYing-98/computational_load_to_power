"""After locking independent details, compare methods, resolve each published key, then inspect prior review."""
from rvlib import *
a=paths();res=a.out/'results';audit=a.out/'audit'
def cell(r):return tuple(r[k]for k in ('run_id','method','age_s','start_us'))
ref={cell(x):x for x in rows(audit/'cross_cells.csv')}
main=rows(res/'hist_windows.csv');delta=[]
assert len(set(map(cell,main)))==len(main)==460
for x in main:
    y=ref.pop(cell(x));assert y['valid_us']==x['valid_us']
    diffs={k:abs(D(x[k])-D(y[k]))for k in ('observed_K_W','predicted_K_W','error_group_kWh')}
    assert max(diffs.values())<D('1e-7')
    delta.append(dict(run_id=x['run_id'],start_us=x['start_us'],method=x['method'],age_s=x['age_s'],kind=x['kind'],**diffs))
assert all(x['terminal']=='CANCELLED' and x['age_s']!='0'for x in ref.values())
save(audit/'paired_cross.csv',delta)
ind={i['id']:D(i['value'])for i in rows(audit/'cross_values.csv')}
marks=rows(audit/'hist_landmarks.csv')+rows(audit/'shift_landmarks.csv')
assert [(i['id'],i['unit'])for i in marks]==[(i['id'],i['unit'])for i in rows(a.kit/'cases/landmarks.csv')]
def valid(v,f):
    if '!='in f:
        k,z=f.split('!=');return v[k]!=z
    k,z=f.split('=');return v[k]==z
keyed=[]
for x in marks:
    c=x['id'];fields=rows(a.out/x['evidence']);value=D(x['value'])
    if c.startswith('shift'):
        rp=c.split('_')[1];rule=c.split('_')[2]
        sub=[r for r in fields if r['Rp_W']==rp and (rule=='event'or r['scale']==rule)]
        number=sum(D(t['over_s'])for t in sub) if rule=='event' else max(D(t['avg_W'])for t in sub)
        check=next(z for z in rows(res/'shift_peaks.csv')if z['Rp_W']==rp and z['scale']==rule)
        if rule=='event':
            seq=rows(res/'shift_events.csv')
            alt=sum(int(z['end_s'])-int(z['start_s'])for z in seq if z['Rp_W']==rp and D(z['A_W'])+D(z['B_W'])>11500)
        else:alt=D(check['independent_W'])
        assert x['n_jobs']=='2'
    else:
        where,fun=x['key'].split(', ');sub=[v for v in fields if all(valid(v,t)for t in where.split(','))]
        fn,col=fun[:-1].split('(');values=[D(v[col])for v in sub]
        number={'min':min(values),'mean':sum(values)/len(values),'sum':sum(values)}[fn];alt=ind[c]
        assert len(sub)==int(x['n_jobs'])==len(set(r['run_id']for r in sub))
    diff=abs(value-alt)
    assert abs(value-number)<D('1e-30') and (diff==0 if x['unit']=='jobs' else diff<D('1e-7')),(c,value,number,alt)
    keyed.append(dict(id=c,unit=x['unit'],matched_rows=len(sub),n_jobs=x['n_jobs'],published=value,via_filter=number,alternative=alt,absolute_difference=diff))
save(audit/'key_check.csv',keyed)
save(audit/'landmarks.csv',marks)
dump(audit/'before_inspection.json',{p.name:sha(p)for p in [audit/'landmarks.csv',audit/'key_check.csv',audit/'cross_cells.csv',res/'hist_windows.csv',res/'hist_jobs.csv',res/'shift_events.csv',res/'shift_windows.csv']})
print('cross rows',len(delta),'max',max(x['predicted_K_W']for x in delta),'keys',len(keyed),'max score diff',max(x['absolute_difference']for x in keyed))
# Read outside assessment only after the local evidence files have been written and sealed.
review=a.work/'inspection';reviewed=[]
def check(table,key,metric,ours,theirs):
    diff=abs(D(ours)-D(theirs))
    reviewed.append(dict(source=table,key=key,field=metric,this_study=ours,prior_inspection=theirs,abs_delta=diff,within_1e_7=diff<=D('1e-7')))
old={(x['job'],x['branch'],x['advance_s']):x for x in rows(review/'diagnostic/job_tail.csv')}
for x in rows(res/'hist_jobs.csv'):
    if x['terminal']!='COMPLETED' or x['range']!='tail':continue
    match=x['run_id'],x['method']+'+C1',x['age_s']
    t=old[match]
    for m,k in [('observed_kWh','all_obs_kWh'),('signed_kWh','all_err_kWh'),('tail_signed_kWh','tail_err_kWh')]:
        check('diagnostic/job_tail.csv','/'.join(match),k,x[m],t[k])
old={(x['excluded'],x['span']):x for x in rows(review/'diagnostic/SD_leave_one_out_kWh.csv')}
for x in rows(res/'hist_delete.csv'):
    k=x['excluded'],'q' if x['range']=='quarters' else 'all'
    for m in ('F','matched','blocks'):check('diagnostic/SD_leave_one_out_kWh.csv','/'.join(k),m,x[m],old[k][m+'+C1'])
old={(x['configuration'],x['branch'],x['subset']):x for x in rows(review/'history/same_support.csv')}
for x in rows(res/'hist_metrics.csv'):
    if x['scope']not in ('SD','LoRA')or x['terminal']!='COMPLETED'or x['age_s']!='0'or x['range']not in ('quarters','same_q','same_h'):continue
    k=x['scope'],x['method']+'+C1',dict(quarters='all_quarters',same_q='quarters_in_full_hours',same_h='full_hours')[x['range']]
    check('history/same_support.csv','/'.join(k),'mae_node_W',x['mae_W'],old[k]['mae_node_W'])
for z in rows(review/'calendar/shift_recheck.csv'):
    if z['case']!='shift_1800':continue
    for x in rows(res/'shift_peaks.csv'):
        if z['scale'].split('_')[0]!=x['scale']:continue
        for k,field in [('start_s','peak_start_s'),('end_s','peak_end_s'),('max_W','peak_W_Rp'+x['Rp_W'])]:
            check('calendar/shift_recheck.csv',x['scale']+'/'+x['Rp_W'],field,x[k],z[field])
save(audit/'inspection_comparison.csv',reviewed)
print('prior inspection',len(reviewed),'exceptions',sum(not z['within_1e_7']for z in reviewed))
