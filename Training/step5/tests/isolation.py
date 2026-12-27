"""Counterfactual metamorphic tests. Redo model fitting, do not map row IDs to predictions."""
from pathlib import Path
import sys,random
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from common import *
from groups import select,from_row,SCHEMES
from estimate import forecast,subset,ALLOW
def main():
    rng=random.Random(51226)
    Q=keyed(O/'audit/requests.csv');H=keyed(O/'registry/history.csv')
    folds=read(O/'audit/folds.csv')
    lock=bins(read(O/'results/locked.csv'),'fold')
    groups=[from_row(a) for a in read(O/'audit/groups.csv')]
    targets={v['id']:v for v in groups}
    # Inputs are contaminated before preprocessing and history selection; split origin and group stay fixed.
    jobs=keyed(O/'results/jobs.csv');masks=bins(read(O/'results/meter/masks.csv'))
    after=keyed(O/'results/shape/job.csv');stages=bins(read(O/'results/meter/stages.csv'))
    stats=[]
    def build(testjob,support,feature,phases,group):
        # A one-row substitution for the complete post-event feature store.
        j=testjob['run_id']
        target_row=dict(H[j],full_W=testjob['cpu_proxy_mean_W'],phases=feature,mask=support,end=group['ends'].isoformat(),gpu_W=testjob['gpu4_W'])
        for a in phases:target_row[a['position']+str(a['split_s'])+'_W']=a['cpu_W']
        return {**H,j:target_row}
    for f in folds:
        j=f['run_id'];q=Q[j];sch=f['scheme'];t=targets[j]
        baseline=build(jobs[j],masks[j],after[j],stages[j],t)
        A,B=forecast(q,f,subset(baseline,f))
        assert len(lock[f['fold']])==len(A)
        for r,s in zip(A,lock[f['fold']]):
            assert {k:str(v) if v is not None else '' for k,v in r.items()}==s
        a=stamp(A);p=stamp(B)
        # Alter the actual outcome and end in the source metadata. For the given target, donors are also reselected.
        alt=dict(t,ends=t['starts'],latest=t['starts'])
        altered=build(dict(jobs[j],cpu_proxy_mean_W=-1.e8,gpu4_W=9.1e8,valid_s=7,span_s=11),[],{'counterfeit':'all start'},
            [dict(z,cpu_W=999999) for z in stages[j]],alt)
        assert stamp(altered[j])!=stamp(baseline[j])
        scene=[alt if g['id']==j else g for g in groups];rng.shuffle(scene)
        ids=select(alt,scene,sch)
        assert ids==list(filter(None,f['history'].split('|'))) and j not in ids
        altered_req=dict(q,**{k:v for k,v in altered[j].items() if k not in ALLOW})
        rng.shuffle(ids)
        a1,b1=forecast(altered_req,f,{i:altered[i] for i in ids})
        removed={i:x for i,x in H.items() if i!=j}
        a2,b2=forecast(q,f,subset(removed,f))
        assert a==stamp(a1)==stamp(a2) and p==stamp(b1)==stamp(b2)
        # A changed scoring target must not look like a no-op to the diagnostic.
        change=max([abs(float(z['run_W'])-float(jobs[j]['cpu_proxy_mean_W'])-(z['run_W']+1e8)) for z in A if z['service']],default=None)
        if ids:assert change>1e7
        stats.append(dict(scheme=sch,fold=f['fold'],run_id=j,changed='CPU|GPU|mask|valid|end|stage|order',n_methods=len(A),history=len(ids),
          selection_identical=True,prediction=a,after_replacement=stamp(a1),after_deletion=stamp(a2),params=p,changed_params=stamp(b1),
          score_change_control_W=change,status='PASS'))
    put('audit/isolation.csv',stats)
    # boundary, order and unknown identities for real groups as targets
    aux=[]
    for t in groups:
        j=t['id']
        future=[g for g in groups if g['ends']>t['starts'] and g['group']!=t['group']]
        same=dict(t,id='clone_same',hosts=['X'],n=1,ends=t['starts'])
        edge=dict(same,id='equal',group='else')
        hidden=dict(edge,id='unknown',hosts=[None]);shared=dict(edge,id='shared',hosts=[t['hosts'][0]])
        assert not select(t,[same],'leave') and not select(t,[edge]+future,'prior')
        assert not select(t,[hidden,shared],'disjoint') and not select(dict(t,hosts=[]),[edge],'disjoint')
        assert select(t,[edge],'disjoint')==['equal']
        try:select(t,[same,same],'leave')
        except ValueError:pass
        else:raise AssertionError('duplicate accepted')
        f=dict(run_id=j,history='',scheme='leave',fold='empty')
        out,_=forecast(Q[j],f,{})
        assert all(z['branch']=='unknown' and z['run_W'] is None for z in out)
        f=next(x for x in folds if x['scheme']=='leave' and x['run_id']==j)
        try:forecast(Q[j],f,H)
        except ValueError:pass
        else:raise AssertionError('contamination accepted')
        r,_=forecast(dict(Q[j],start_anchor='not_known'),f,subset(H,f))
        assert all(not x['boundary_s'] for x in r)
        # positive control: changes to a permitted historical response propagate to C0
        h=subset(H,f);k=next(iter(h))
        h[k]=dict(h[k],full_W=float(h[k]['full_W'])+len(h))
        y=forecast(Q[j],f,h)[0][0]['run_W']-r[0]['run_W']
        close(y,1,1e-9)
        aux.append(dict(run_id=j,future_or_overlap=len(future),clone='excluded',end_equal='excluded',shared='excluded',unknown_donor='excluded',
            unknown_target='excluded',disjoint_new='allowed',duplicate='rejected',no_history='unknown',target_as_donor='rejected',no_anchor='constant',
            donor_control_delta_W=y,status='PASS'))
    put('audit/boundaries.csv',aux)
    print('Isolation',len(stats),'folds',sum(x['n_methods'] for x in stats),'predictions, boundaries',len(aux))
if __name__=='__main__':main()
