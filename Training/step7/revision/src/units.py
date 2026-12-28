"""Card telemetry is a screen of channel statistics, never a limiter for the archive."""
from rvlib import *
a=paths();base=a.work/'base';params=base/'parameters';out=a.out/'results';audit=a.out/'audit'
src=rows(a.kit/'inputs/card_check.csv')
material='kit card index'
if a.repo:
    p=a.repo/'Training/step1/nlr/windows.csv'
    if p.is_file():
        assert sha(p)=='b64abc7e917dd732292b641f9bc7ddb0c1cf31ecbbf71815679f352b1793151f'
        orig=[dict(line=str(i),**{k:r[k]for k in src[0]if k!='line'})for i,r in enumerate(rows(p),2)if r['channel_id']in {'GPU0','GPU1','GPU2','GPU3'}]
        assert orig==src
        hw,=[r for r in rows(a.repo/'Training/step1/data/hardware.csv')if r['hardware_id']=='Kestrel' and r['source_id']=='S01']
        assert hw['form_factor']=='SXM'and hw['spec_power_W']=='700' and not hw['configured_cap_W'] and not hw['observed_cap_W']
        material='Step1 nlr/windows.csv and hardware.csv verified against index'
cards={(r['run_id'],r['host_id'],r['channel_id'])for r in src}
assert len(src)==len(cards)==1196 and len({i for i,h,c in cards})==46
assert len({(j,h)for j,h,c in cards})*4==len(cards)
byjob={r['case_id']:r for r in rows(base/'results/workload.csv')}
assert all(sum(i==j for i,h,c in cards)==4*int(d['nodes'])for j,d in byjob.items())
for r in src:
    r.update(configuration=byjob[r['run_id']]['configuration'],terminal=byjob[r['run_id']]['status'])
    for k in ['mean_W','p95_W','max_W']:r[k+'_above700']=D(r[k])>700
save(out/'card_screen.csv',src)
stats=[]
def statistic(name,tab,column,key,unit):
    values=[D(r[column])for r in tab];assert all(x.is_finite()and x>=0 for x in values)
    jobs={r[key] for r in tab}if key else set()
    high={r[key] for r in tab if D(r[column])>700}if key else set()
    winner=tab[values.index(max(values))]
    stats.append(dict(scope=name,field=column,denominator=unit,n=len(tab),runs=len(jobs)if jobs else None,
       low_W=min(values),high_W=max(values),n_above700=sum(i>700 for i in values),runs_above700=len(high) if jobs else None,
       max_record=' / '.join(str(winner[k]) for k in ('run_id','host_id','channel_id','configuration','branch','representative','start_s')if winner.get(k))))
for k in ('mean_W','p95_W','max_W'):statistic('Step1',src,k,'run_id','run_host_channel')
statistic('max_condition', [r for r in src if r['max_W_above700']],'mean_W','run_id','channels_with_max_above700')
save(out/'card_by_run.csv',[dict(run_id=j,configuration=d['configuration'],channels=sum(i==j for i,h,c in cards),**{k+'_n700':sum(x[k+'_above700']for x in src if x['run_id']==j)for k in ('mean_W','p95_W','max_W')}) for j,d in sorted(byjob.items())])
q=rows(a.work/'fixed/Training/step6/exp_2/audit/quarter.csv')
pred=rows(base/'results/windows.csv')
fr={r['configuration']:r for r in rows(params/'frozen.csv')}
detail=[];types=collections.defaultdict(list)
def add(kind,config,g,basis,rep='',lo='',hi='',r='',branch='',c=None,wire=None):
    f=fr[config];m=int(f['job_nodes']);pp=g/4;cp=D(f['Cp_W'])if c is None else c
    assert pp>=0 and g==4*pp and m==int(config.split('-')[1])
    row=dict(scope=kind,configuration=config,run_id=r,representative=rep,branch=branch,start_s=lo,end_s=hi,
       nodes=m,cards=4*m,avg_card_W=pp,G_W=g,job_G_W=m*g,Cp_W=cp,K_W=g+cp,job_K_W=m*(g+cp),N_W=None,
       over_reference=pp>700,basis=basis,static_minus_series_W=wire)
    detail.append(row);types[kind].append(row)
for cfg,r in fr.items():
    g=D(r['card_W'])*4;diff=D(r['G_W'])-g
    assert diff==D(r['wire_delta_W'])and D(r['G_W'])+D(r['Cp_W'])==D(r['K_W'])
    add('F',cfg,g,'frozen.card_W x4 + planning C1',wire=diff)
for r in rows(params/'lora.csv'):
    h,d,e=map(D,(r['H_W_card'],r['d_s'],r['e_Wh_card']))
    assert d>0
    add('LoRA_head',r['configuration'],4*(h-3600*e/d),'H-3600e/d then x4 + C1',lo=0,hi=d)
    add('LoRA_body',r['configuration'],4*h,'H x4 + C1',lo=d)
profiles={r['representative']:r for r in rows(params/'profiles.csv')}
for j,r in profiles.items():
    for col in ('plateau','fallback'):
        add(col,r['configuration'],D(r[col+'_W4']),'W4 + C1',j,300 if col=='plateau' else r['complete_s'],r['complete_s'] if col=='plateau' else '')
for r in rows(params/'templates.csv'):
    j=r['representative'];add('SD_300',profiles[j]['configuration'],D(r['level_W4']),'300 s W4 + C1',j,r['start_s'],r['end_s'])
for r in rows(base/'audit/hist_events.csv'):
    if r['part']=='G':
        add('prior_G',r['configuration'],D(r['W_per_node']),'prior GPU W4 with corresponding prior C1',r['representative'],r['start_s'],r['end_s'],r['run_id'],r['method'],
           D(next(d['C1']for d in rows(base/'audit/independent_folds.csv') if d['run_id']==r['run_id'])))
for r in q:
    if r['status']!='candidate':continue
    j=r['run_id'];t=D(r['start_us'])/10**6
    add('observed',byjob[j]['configuration'],D(r['G_W_per_node']),'joint observation',lo=t,hi=t+900,r=j,c=D(r['C_proxy_W_per_node']))
for r in pred:
    add('predicted',r['configuration'],D(r['predicted_G_W']),'prior branch',r['representative'],D(r['start_us'])/10**6,D(r['end_us'])/10**6,r['run_id'],r['branch'],D(r['predicted_Cp_W']))
    assert abs(detail[-1]['K_W']-D(r['predicted_K_W']))<D('1e-7')
for k,v in types.items():statistic(k,v,'avg_card_W','run_id'if v[0]['run_id']else None,'rows_with_branch_repetition'if k=='predicted'else 'segments_or_profiles')
assert [len(types[k])for k in ['F','LoRA_head','LoRA_body','SD_300','observed','predicted']]==[9,4,4,372,334,390]
save(out/'power_units.csv',detail);save(out/'card_summary.csv',stats)
reg=[]
for row in types['F']:
    cfg=row['configuration'];p=[z for z in pred if z['configuration']==cfg and z['branch']=='F+C1']
    reg.append(dict(**row,prior_jobs=len({z['run_id']for z in p}),prior_q=len(p),
       completed_jobs=len({z['run_id']for z in p if z['terminal']=='COMPLETED'}),completed_q=sum(z['terminal']=='COMPLETED'for z in p),
       terminal_scope=fr[cfg]['restriction']))
assert sum(i['completed_q']>0 for i in reg)==5 and sum(i['completed_jobs']for i in reg)==19
save(out/'configuration.csv',reg)
dump(audit/'card_source.json',dict(basis=material,ref_W_per_card=700,measured_enforced=None,raw_data_clipped=False,
     sample_interval_s_range=[min(D(x['sample_interval_s'])for x in src),max(D(x['sample_interval_s'])for x in src)],
     alias_and_slot_count=len({(h,c)for j,h,c in cards}),max_record=max(src,key=lambda x:D(x['max_W']))))
print(material)
for x in stats:print(x['scope'],x['n'],round(x['high_W'],6),x['n_above700'],x['runs_above700'])
