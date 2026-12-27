"""Additional requests and input transformations. No model outputs or fixture answers."""
from copy import deepcopy
from datetime import datetime, timedelta
from common import PLATFORM
from contracts import request, running

T0 = datetime(2026, 1, 1, 23, 55)
CARDS = [0, 1, 2, 3]

def time(s):
    return (T0 + timedelta(seconds=s)).isoformat()

def make(label, hosts, rows, model='auto'):
    return request(label, 900, hosts, rows, a=T0, platform=PLATFORM, model=model)

def permutations(q):
    for mask in range(1, 8):
        variant = deepcopy(q)
        p = variant['plan']
        if mask & 1:
            p['servers'].reverse()
        if mask & 2:
            p['periods'].reverse()
        if mask & 4:
            for row in p['periods']:
                if 'cards' in row:
                    row['cards'].reverse()
        yield ('servers' if mask & 1 else '') + ('_periods' if mask & 2 else '') + ('_cards' if mask & 4 else ''), variant

def dynamic():
    names = [f'N{i:02d}' for i in range(1, 18)]
    def row(host, task, **fields):
        return running(host, task, cards=CARDS, business='SD', **fields)
    periods = [row(h,'A') for h in names[:-1]]
    for task, start in [('B',0), ('A',300), ('C',600)]:
        periods.append(row(names[-1], task, start=time(start), end=time(start+300)))
    plan = make('dynamic', names, periods)
    yield plan
    for start in (0,300,600):
        # Clip actual schedule to the identical left-closed atomic boundaries.
        p = deepcopy(plan['plan'])
        p.update(start=time(start), end=time(start+300), plan_id='slice_'+str(start))
        p['periods'] = [dict(row,start=p['start'],end=p['end']) for row in p['periods']
                        if row.get('start',time(0)) <= p['start'] < row.get('end',time(900))]
        yield {'plan':p}

def extra():
    def sd(h='A', task='J', **opts):
        return running(h,task,business='SD',cards=CARDS,**opts)
    def pool(count, **opts):
        return dict(id='P',pool_size=count,independent=True,**opts)
    yield make('pool17_declared', [pool(17)], [sd('P',job_nodes=17)])
    yield make('pool17_lie', [pool(17)], [sd('P',job_nodes=16)])
    yield make('pool17_independent', [pool(17)], [sd('P')])
    yield make('pool1000_one_job', [pool(1000)], [sd('P',job_nodes=1000)])
    yield make('pool_plus_node', [pool(16),'A'], [sd('P',job_nodes=16),sd(job_nodes=16)])
    yield make('two_pools', [pool(16),dict(id='Q',pool_size=1,independent=True)],
               [sd('P',job_nodes=17),sd('Q',job_nodes=17)])
    yield make('c2_lower_bound', ['A','B','C','D'], [sd(h) for h in 'ABCD'], 'C2N')
    yield make('lower_lora', ['A'], [running('A','J',business='LoRA',cards=CARDS)])
    yield make('explicit_too_small', ['A','B'], [sd(h,job_nodes=1,offload='x') for h in 'AB'])
    yield make('unknown_domain_conflict', [dict(id=h,domain='unknown') for h in 'AB'],
               [sd(h,job_nodes=1) for h in 'AB'])
    outside = make('unknown_platform_conflict', ['A'], [sd(offload='None'),sd(offload=None)])
    outside['plan']['platform'] = 'foreign'
    yield outside
    yield make('null_omitted', ['A'], [sd(),sd(offload=None,loader_workers=None,business_known=True,
                                              start=time(0),end=time(900),active_cards=4)])
    yield make('business_omitted',['A'],[running('A','J'),running('A','J',business=None,business_known=False)])
    yield make('four_cards',['A'],[sd(),running('A','J',business='SD',active_cards=4)])
    yield make('duplicated_unknown',['A'],[sd(offload='None'),sd(offload='None')])
    yield make('duplicated_partial',['A'],[running('A','J',cards=[0,1]),running('A','J',cards=[1,0])])
    yield make('task_conflict_hosts',['A','B'],[sd(offload='None'),sd('B',offload=None)])
    yield make('task_conflict_slices',['A'],[sd(start=time(0),end=time(300),loader_workers=2),
                                            sd(start=time(300),end=time(900),loader_workers=3)])
    yield make('task_conflict_job_nodes',['A'],[sd(job_nodes=2),sd(job_nodes=4)])
    yield make('task_conflict_business',['A'],[sd(),running('A','J',business='LoRA',cards=CARDS)])
    yield make('task_conflict_cards',['A'],[sd(),running('A','J',business='SD',cards=[0])])
    yield make('bool_card',['A'],[sd(),dict(sd(),cards=[False,1,2,3])])
    yield make('bool_running',['A'],[sd(active_cards=True)])
    yield make('bool_size',['A'],[sd(job_nodes=True),sd(job_nodes=1)])
    yield make('bool_worker',['A'],[sd(loader_workers=True),sd(loader_workers=1)])
    yield make('numeric_known',['A'],[sd(business_known=1),sd(business_known=True)])
    yield make('bool_offload',['A'],[sd(offload=False)])
    yield make('numeric_pool',['A',dict(id='P',pool_size=4,independent=1)],[sd()])
    yield make('null_size',['A'],[sd(job_nodes=None)])
    yield make('null_anchor',['A'],[sd(start_at=None)])
    yield make('multiple_errors',['A'],[sd(loader_workers=True),sd(job_nodes=False)])
    yield make('c3p_no_anchor',['A'],[sd()],'C3P300')
    yield make('c3b_no_business',['A'],[running('A','J',cards=CARDS,start_at=time(0))],'C3B300')
    yield make('auto_with_anchor',['A'],[sd(start_at=time(0))])
    yield make('mixed_distinct_tasks',['A'],[running('A','J',cards=[0,1]),running('A','K',cards=[2,3])])
    for method in ('auto','C0','C1','C2N','C3P300','C3B300'):
        names = ['H'+str(i) for i in range(17)]
        yield make('above_16_'+method,names,[sd(h,start_at=time(0)) for h in names],method)
    for method in ('C3B60','C3B900','C3P60','C3P900'):
        yield make('disabled_'+method,['A'],[sd(start_at=time(0))],method)

def model_cases(library):
    """Exercise every supported registry combination, independently of the values."""
    for model,biz,nodes in sorted(library):
        if model not in ('C0','C1','C2N','C3P300','C3B300'):
            continue
        fields = dict(cards=CARDS,job_nodes=int(nodes or 4),start_at=time(0))
        if biz!='pooled':
            fields.update(business=biz)
        yield make('param_'+model+'_'+biz+'_'+(nodes or 'all'), ['A'], [running('A','job',**fields)], model)
