"""Second path for R04/05. No import from the primary calculation or the candidate engine.
Construct GPU values from pre-locked folds and original W4 tables. Rebuild observed means from hosts.
Sweep complete masks, cutting them into phases instead of integrating hist_events.
"""
from rvlib import *
from datetime import datetime,timedelta
a=paths();b=a.work/'base';u=a.work/'fixed/Training';z=u/'step6/exp_2/audit';out=a.out/'audit'
fold={r['run_id']:r for r in rows(b/'audit/independent_folds.csv')if r['F_W4']and r['C1']}
assert len(fold)==22
pro={x['representative']:x for x in rows(u/'step4/revision_2/results/m/profiles.csv')}
block={(x['representative'],int(x['start_s'])):D(x['level_W4'])for x in rows(u/'step4/revision_2/results/m/templates.csv')}
masks=collections.defaultdict(list)
for x in rows(u/'step5/results/meter/masks.csv'):
    if x['mask']=='joint' and x['run_id']in fold:masks[x['run_id']].append((int(x['start_us']),int(x['end_us'])))
host=collections.defaultdict(list)
for x in rows(z/'host_q.csv'):
    host[x['run_id'],int(x['i'])].append(D(x['G_W'])+D(x['C_proxy_W']))
# Organize valid intervals by integer 900-s cell; do not consult the primary window table.
cells=collections.defaultdict(list)
tick=900000000
for j,v in masks.items():
    for s,t in sorted(v):
        while s<t:
            i=s//tick;l=min(t,(i+1)*tick);cells[j,i].append((s,l));s=l
times={(r['run_id'],int(r['i'])):r for r in rows(z/'quarter.csv')}
data=[];book=collections.defaultdict(dict)
for (j,i),pieces in sorted(cells.items()):
    f=fold[j];n=int(f['nodes']);cp=D(f['C1']);v=host[j,i];meta=times[j,i]
    assert len(v)==n
    measured=sum(v)/n;duration=sum(r-l for l,r in pieces)
    assert int(meta['GC_proxy_us'])==duration
    sd=f['business']=='SD'
    modes=[('F',0)]+([('matched',0),('blocks',0)]if sd else [('S',age)for age in (0,60,120,300)])
    for mode,age in modes:
        energy=0
        for s,t in pieces:
            if mode=='F':energy+=D(f['F_W4'])*(t-s)
            elif mode=='S':
                head=min(t-s,max(0,(D(f['d_s'])-age)*10**6-s))
                energy+=D(f['H_W4'])*(t-s)-D(f['deficit_Wh4'])*3600*head/D(f['d_s'])
            else:
                rep=f['representative'];p=pro[rep]
                while s<t:
                    k=(s//300000000)*300;end=min(t,(k+300)*1000000)
                    if k>=int(p['complete_s']):pw=D(p['fallback_W4'])
                    elif k and mode=='matched':pw=D(p['plateau_W4'])
                    else:pw=block[rep,k]
                    energy+=(end-s)*pw;s=end
        pred=cp+energy/duration
        d=pred-measured
        row=dict(run_id=j,method=mode,age_s=age,q0=i,start_us=tick*i,terminal=meta['state'],kind=meta['status'],valid_us=duration,
                 observed_K_W=measured,predicted_K_W=pred,error_K_W=d,error_group_kWh=d*n*duration/D('3.6e12'))
        data.append(row)
        if meta['state']=='COMPLETED':book[j,mode,age][i]=row
save(out/'cross_cells.csv',data)
seen={};hardware={x['run_id']:x for x in rows(u/'step4/results/jobs.csv') if x['source']=='S01'}
for business,modes in [('SD',['F','matched','blocks']),('LoRA',['F','S'])]:
    prefix=business.lower()
    for method in modes:
        for age in ([0,60,120,300]if method=='S'else [0]):
            jobs={i:t for (i,m,l),t in book.items() if (m,l)==(method,age) and fold[i]['business']==business}
            assert len(jobs)==(11 if prefix=='sd'else 8)
            q={j:{k:r for k,r in v.items()if r['kind']=='candidate'} for j,v in jobs.items()}
            def score(v):return sum(abs(sum(x['error_group_kWh']for x in z.values()))for z in v.values())
            def mae(v):
                return sum(sum(abs(z['error_K_W'])*z['valid_us']for z in w.values())/sum(z['valid_us']for z in w.values())for w in v.values())/len(v)
            if method=='S':seen['lora_age_'+str(age)+'_S']=mae(q)
            if age:continue
            seen[prefix+'_tail_'+method]=score(jobs)
            if prefix=='sd':
                seen['sd_quarters_'+method]=score(q)
                seen['sd_tail_omit005_'+method]=score({j:z for j,z in jobs.items()if j!='N10743005'})
                if method!='F':
                    small={};big={}
                    for j,w in q.items():
                        for k in range(0,max(w)+1,4):
                            if not all(o in w for o in range(k,k+4)):continue
                            c={o:w[o]for o in range(k,k+4)}
                            small.setdefault(j,{}).update(c)
                            d=sum(i['valid_us']for i in c.values())
                            big.setdefault(j,{})[k]=dict(valid_us=d,error_K_W=sum(i['error_K_W']*i['valid_us']for i in c.values())/d)
                    assert len(big)==6 and sum(map(len,big.values()))==16
                    seen['sd_same_q_'+method]=mae(small);seen['sd_same_h_'+method]=mae(big)
            if method in ['S','blocks']:
                errors=[max(v.values(),key=lambda a:a['observed_K_W'])['error_K_W']*int(fold[j]['nodes'])/1000 for j,v in q.items()]
                seen[prefix+'_peak_under_'+method]=sum(x<D('-1e-9')for x in errors)
                if method=='S':seen['lora_peak_mean_S']=sum(errors)/len(errors)
                else:seen['sd_peak_min_blocks']=min(errors)
unchanged=both=0
for j in {j for j,m,d in book if m=='blocks'}:
    t=datetime.fromisoformat(hardware[j]['start_local'])
    rem=lambda kind:[h for h in fold[j][kind+'_donors'].split('|')if h and datetime.fromisoformat(hardware[h]['end_local'])+timedelta(seconds=60)<t]
    unchanged+=len(rem('cpu'))==len(fold[j]['cpu_donors'].split('|'))
    both+=bool(rem('gpu')and rem('cpu'))
seen['sd_delay_60_cpu_unchanged']=unchanged;seen['sd_delay_60_both_supported']=both
assert len(seen)==25
save(out/'cross_values.csv',[dict(id=k,value=v)for k,v in sorted(seen.items())])
print('independent',len(data),'rows',len(seen),'historical indicators')
for k,v in seen.items():print(k,round(v,6))
