"""Seal prior predictors without opening the target windows. Paths relative to fixed/Training."""
import argparse, csv, json, hashlib
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from statistics import mean, median
from collections import defaultdict

A='step4/results/'; M='step4/revision_2/results/'; C='step5/'; P='step5/revision/'; Q='step6/exp_2/'
def paths():
    p=argparse.ArgumentParser()
    p.add_argument('--base',type=Path,required=True,help='fixed/Training')
    p.add_argument('--out',type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument('--observe',action='store_true')
    a=p.parse_args()
    assert __debug__, 'Run without -O'
    return a.base,a.out,a.observe

def rows(p,**filters):
    with p.open(encoding='utf-8-sig',newline='') as f:
        for t in csv.DictReader(f):
            if all(t[k]==v for k,v in filters.items()):
                yield t

def keyed(it,*keys):
    out={}
    for row in it:
        key=tuple(row[k] for k in keys)
        if len(key)==1: key=key[0]
        assert key not in out, key
        out[key]=row
    return out

def by(it,*keys):
    out=defaultdict(list)
    for r in it:
        k=tuple(r[m] for m in keys)
        out[k[0] if len(k)==1 else k].append(r)
    return out

def save(dst,it):
    it=list(it)
    assert it, dst
    dst.parent.mkdir(exist_ok=True,parents=True)
    with dst.open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(it[0]),lineterminator='\n')
        w.writeheader();w.writerows(it)

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def near(x,y):
    assert abs(float(x)-float(y))<=1e-7,(x,y)

def ids(s):
    return sorted(s.split('|')) if s else []

def lock(B,D):
    jobs=keyed(rows(B/(A+'jobs.csv'),source='S01'),'run_id')
    j3=keyed(rows(B/'step3/revision/results/jobs.csv',source='S01'),'run_id')
    cj=keyed(rows(B/(C+'results/jobs.csv')),'run_id')
    platform=keyed(rows(B/(P+'audit/platform/folds.csv'),scheme='prior'),'target_id')
    clock=keyed(rows(B/(P+'audit/platform/clock.csv')),'run_id')
    corp=keyed(rows(B/(C+'registry/history.csv')),'run_id')
    csel=keyed(rows(B/(P+'results/selection.csv'),scheme='prior'),'run_id','policy')
    creg=by(rows(B/(C+'registry/folds.csv'),scheme='prior'),'params_id')
    lora={i for i,j in jobs.items() if j['task']=='LoRA'}
    lsel=keyed((r for r in rows(B/(A+'predictions.csv'),protocol='prior',tier='B1')
                if r['target_key'] in lora and r['requested_method'] in ['F','H','S']),'target_key','requested_method')
    handles={r['donors_key'] for r in lsel.values() if r['eligible']=='1'}
    ldon=by((r for r in rows(B/(A+'donors.csv')) if r['prediction_id'] in handles and r['eligible']=='1'),'prediction_id')
    lfit=keyed(rows(B/(A+'fit/historical_prior.csv')),'run_id')
    ssel=keyed(rows(B/(M+'selection.csv'),protocol='prior'),'run_id')
    shist=by(rows(B/(M+'m/history.csv')),'split_id')
    sev=by(rows(B/(M+'m/events.csv'),protocol='prior'),'run_id','method')
    spro=keyed(rows(B/(M+'m/profiles.csv')),'representative')
    stpl=by(rows(B/(M+'m/templates.csv')),'representative')
    assert len(jobs)==46 and jobs.keys()==cj.keys()==clock.keys()==platform.keys()
    folds=[]; events=[]; pool=[]
    for i,j in sorted(jobs.items()):
        b=j['task']; m=int(j['nodes']); cutoff=j['start_local']; group=j['group_id']
        config=f'{b}-{m:02d}'; c=cj[i]; cl=clock[i]; pf=platform[i]
        assert c['business']==b and c['planned_config']==config and c['group_id']==group
        assert c['platform']=='Kestrel_EPYC9554x2_H100x4' and c['cpu_scope']=='RAPL_top0+2_proxy'
        assert m==int(c['hosts']) and int(c['planned_gpu_per_host'])==4 and j['gpu']=='H100'
        assert j3[i]['model']==j['model']==c['model'] and j3[i]['start']==cutoff==c['origin'] and j3[i]['end']==j['end_local']
        assert int(c['active_gpu_total'])==int(j['active_cards'])==4*m and not j['readable_at'] and not cl['readable_at']
        prior=sorted(k for k,u in jobs.items() if datetime.fromisoformat(u['end_local'])<datetime.fromisoformat(cutoff) and u['group_id']!=group)
        assert prior==ids(pf['new_history'])==ids(pf['old_history']) and pf['match']==cl['match']=='1'
        assert set(ids(cl['strict_history']))<=set(prior)
        cpu=[k for k in prior if jobs[k]['task']==b]
        gpu=[k for k in cpu if int(jobs[k]['nodes'])==m]
        assert all(jobs[k]['model']==j['model'] for k in cpu)
        for k in cpu:
            pool.append(dict(target=i,cutoff=cutoff,configuration=config,target_group=group,donor=k,
                             donor_group=jobs[k]['group_id'],ended_at=jobs[k]['end_local'],donor_nodes=jobs[k]['nodes'],
                             model=j['model'],platform=c['platform'],GPU_same_scale=int(k in gpu),CPU_business=1,
                             conservative_clock=int(k in ids(cl['strict_history'])),readable_at='unknown'))
        def add(part,method,actual,donors,pieces,*,rep='',ties='',fallback='',pid='',wk='',dk='',phase='',reason='',params=''):
            folds.append(dict(run_id=i,configuration=config,part=part,method=method,actual=actual,
                direct=int(bool(pieces)),cutoff=cutoff,donors='|'.join(donors),donor_count=len(donors),
                representative=rep,tied_reps=ties,archived_fallback=fallback,prior_id=pid,windows_key=wk,donors_key=dk,
                phase_basis=phase,reason=reason,params_id=params,recorded_prior=len(prior),
                conservative_prior=len(ids(cl['strict_history'])),readable_prior=cl['strictly_before_and_disjoint_and_readable'],
                group_id=group,model=j['model'],platform=c['platform'],nodes=m))
            t=0
            for a,z,w,f in pieces:
                assert float(a)==float(t)<float(z) and 0<float(w)<10000
                events.append(dict(run_id=i,configuration=config,part=part,method=method,start_s=a,end_s=z,
                    W_per_node=w,fallback=int(f),representative=rep,prior_id=pid))
                t=z
        for policy in (['C1','C3B300'] if i in lora else ['C1']):
            r=csel[i,policy]; key=r['params_id']
            assert r['business']==b and int(r['nodes'])==m and r['fold']=='prior-'+i
            if r['branch']!='direct':
                assert not cpu
                add('Cp',policy,r['executed_method'],[],[],fallback=r['branch'],pid=r['fold'],reason=r['fallback_reason'],params=key)
                continue
            assert r['native']=='1' and r['executed_method']==policy and int(r['jobs'])==len(cpu)==int(r['same_business_n'])
            expected={'full_W':'run_W'} if policy=='C1' else {'start300_W':'head_W','body300_W':'run_W'}
            assert set(expected)=={t['parameter'] for t in creg[key]}
            for t in creg[key]:
                attr=t['parameter']
                assert ids(t['used'])==cpu and t['platform']==c['platform'] and t['cpu_scope']==c['cpu_scope']
                assert t['unit']=='W/node' and t['business']==b and t['fold']==r['fold']
                near(mean(float(corp[k][attr]) for k in cpu),t['value']);near(t['value'],r[expected[attr]])
            start=r['boundary_s'] or '0'
            pieces=[] if policy=='C1' else [(0,start,r['head_W'],0)]
            if policy!='C1': assert float(start)==300
            add('Cp',policy,r['executed_method'],cpu,pieces+[(start,r['end_s'],r['run_W'],0)],pid=r['fold'],params=key,phase='record_zero_proxy')
        if i in lora:
            assert ids(lfit[i]['donors'])==gpu and lfit[i]['history_cutoff']==cutoff
            for method in ['F','H','S']:
                r=lsel[i,method];wk=r['windows_key'];dk=r['donors_key'];pieces=[]
                assert (r['eligible']=='1')==bool(gpu) and int(r['history_count'])==len(gpu)
                if gpu:
                    assert r['actual_branch']==method+'_mean'
                    assert sorted(t['run_id'] for t in ldon[dk])==gpu
                    for t in ldon[dk]:
                        assert t['target_key']==i and t['source']=='S01' and t['ended_at']==jobs[t['run_id']]['end_local']
                        near(t['weight'],1/len(gpu))
                    def avg(k): return mean(float(j3[d][k]) for d in gpu)
                    level=4*avg('per_card_full_W' if method=='F' else 'per_card_headless_W')
                    near(level,r['level_W']);start=0
                    if method=='S':
                        start=r['startup_s'];near(start,avg('head_valley_s'))
                        near(r['initial_W'],level-3600*avg('head_deficit_Wh4')/float(start))
                        pieces.append((0,start,r['initial_W'],0))
                    pieces.append((start,r['plan_s'],r['level_W'],0))
                add('G',method,r['actual_branch'],gpu,pieces,pid=r['prediction_id'],dk=dk,wk=wk,reason=r['abstain_reason'],
                    fallback=r['fallback_reason'],phase=r['phase_basis'])
        else:
            r=ssel[i];rep=r['corrected_rep'];hh=shist[r['split_id']]
            assert b=='SD' and ids(r['donor_ids'])==gpu and int(r['n_candidates'])==len(gpu)
            assert r['cutoff']==cutoff and sorted(t['donor'] for t in hh)==gpu
            if gpu:
                vals={t['donor']:Decimal(t['level_W4']) for t in hh}
                for t in hh:
                    k=t['donor']
                    assert Decimal(j3[k]['per_card_full_W'])*4==vals[k] and int(t['cards'])==m*4
                    assert t['ended_at']==jobs[k]['end_local'] and t['cutoff']==cutoff
                mid=median(vals.values()); dist={k:abs(v-mid) for k,v in vals.items()}
                tied=sorted(k for k,v in dist.items() if v==min(dist.values()))
                assert mid==Decimal(r['median_W4']) and rep==tied[0] and ids(r['tied_ids'])==tied
                pro=spro[rep];tpl=sorted(stpl[rep],key=lambda t:float(t['start_s']))
                assert float(pro['complete_s'])==len(tpl)*300
                near(4*float(j3[rep]['per_card_headless_W']),pro['fallback_W4'])
                near(mean(float(t['level_W4']) for t in tpl[1:]),pro['plateau_W4'])
            for variant in ['constant','matched','blocks']:
                method='F' if variant=='constant' else variant
                segs=sorted(sev[i,variant],key=lambda t:float(t['start_s']))
                pieces=[(t['start_s'],t['end_s'],t['power_W4'],int(t['fallback'])) for t in segs]
                assert bool(pieces)==bool(gpu) and all(t['representative']==rep for t in segs)
                if gpu and method=='F':
                    assert len(pieces)==1 and not pieces[0][3]
                    near(pieces[0][2],mean(vals.values()))
                elif gpu:
                    assert float(pieces[-1][0])==float(pro['complete_s']) and pieces[-1][3]==1 and not any(t[3] for t in pieces[:-1])
                    near(pieces[-1][2],pro['fallback_W4'])
                    if method=='matched':
                        assert len(pieces)==3 and float(pieces[1][0])==300
                        near(pieces[0][2],tpl[0]['level_W4']);near(pieces[1][2],pro['plateau_W4'])
                    else:
                        assert len(pieces)==len(tpl)+1
                        for (a,z,w,f),t in zip(pieces,tpl):
                            assert float(a)==float(t['start_s']) and float(z)==float(t['end_s'])
                            near(w,t['level_W4'])
                add('G',method,variant if gpu else 'abstain',gpu,pieces,rep=rep,ties=r['tied_ids'],pid=r['split_id'],
                    phase='record_zero_proxy',reason='' if gpu else r['branch'])
    root=D/'audit'
    for name,data in [('hist_folds',folds),('hist_events',events),('hist_pool',pool)]:
        save(root/(name+'.csv'),data)
    seal={name:digest(root/name) for name in ['hist_folds.csv','hist_events.csv','hist_pool.csv']}
    (root/'hist_lock.json').write_bytes((json.dumps(seal,indent=2)+'\n').encode())
    print(len(folds),'requests',len(events),'prior event segments',seal)

if __name__=='__main__': lock(*paths()[:2])
