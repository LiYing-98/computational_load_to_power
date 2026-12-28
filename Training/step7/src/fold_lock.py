"""Rebuild both histories from the recorded end/start relation before score input is opened."""
from study import *
import datetime as dt
from statistics import median
f,o=args()
job={r['run_id']:r for r in rows(f/'step4/results/jobs.csv') if r['source']=='S01'}
gpu={v['run_id']:v for v in rows(f/'step3/revision/results/jobs.csv') if v['source']=='S01'}
cpu={r['run_id']:r for r in rows(f/'step5/registry/history.csv')}
prev={r['run_id']:r for r in rows(f/'step3/revision/results/scale/profile.csv') if r['split']=='prior'}
cref={i['fold'].removeprefix('prior-'):i['used'] for i in rows(f/'step5/registry/folds.csv')if i['scheme']=='prior' and i['model']=='C1'}
chosen={i['run_id']:i['corrected_rep'] for i in rows(f/'step4/revision_2/results/selection.csv') if i['protocol']=='prior'}
assert job.keys()==cpu.keys()==gpu.keys()==prev.keys()
def mean(records,k):return sum(D(x[k])for x in records)/len(records)
plans=[]
for key,t in sorted(job.items()):
    c=sorted(k for k,x in job.items() if x['group_id']!=t['group_id'] and x['task']==t['task']
             and x['gpu']==t['gpu'] and dt.datetime.fromisoformat(x['end_local'])<dt.datetime.fromisoformat(t['start_local']))
    g=[k for k in c if job[k]['active_cards']==t['active_cards']]
    assert sorted(filter(None,cref.get(key,'').split('|')))==c and sorted(filter(None,prev[key]['donor_ids'].split('|')))==g
    cp=[cpu[x]for x in c];gp=[gpu[x]for x in g]
    r=dict(run_id=key,business=t['task'],nodes=int(t['nodes']),cutoff=t['start_local'],gpu_donors='|'.join(g),cpu_donors='|'.join(c),
           F_W4='',H_W4='',d_s='',deficit_Wh4='',initial_W4='',representative='',C1='',head='',body='',
           known_at='prior_by_record_end_only',historical_readable_at=t['readable_at'])
    if c:
        r.update(C1=mean(cp,'full_W'),head=mean(cp,'start300_W'),body=mean(cp,'body300_W'))
    if g:
        r.update(F_W4=4*mean(gp,'per_card_full_W'))
        if t['task']=='LoRA':
            d=mean(gp,'head_valley_s');e=mean(gp,'head_deficit_Wh4');h=4*mean(gp,'per_card_headless_W')
            r.update(H_W4=h,d_s=d,deficit_Wh4=e,initial_W4=h-3600*e/d)
        else:
            level={k:4*D(gpu[k]['per_card_full_W'])for k in g}
            mid=median(level.values())
            winner=min(g,key=lambda k:(abs(level[k]-mid),k))
            assert chosen[key]==winner,(key,winner,chosen[key]);r['representative']=winner
    plans.append(r)
path=o/'audit/independent_folds.csv';save(path,plans)
files=[path]+[f/'step4/revision_2/results/m'/name for name in ('templates.csv','profiles.csv')]
dump(o/'audit/independent_lock.json',{k.name:sha(k) for k in files})
print('LOCK',len(plans),sum(bool(p['C1']) for p in plans),sum(bool(p['F_W4']) for p in plans),sha(path))
