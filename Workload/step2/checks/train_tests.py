"""Small independent cases, requiring no historical data or output files."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import json
import tempfile

from engine.training import schedule, snapshot, fifo_example, generate


def _job(label,hour,cards,duration,order=0):
    return dict(job_id=label,submit=hour*3600,gpu_num=cards,runtime_s=duration,source_nodes=1,
                source_gpus_per_node=cards,draw_no=order)


def _must_fail(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError('invalid training input accepted')


def run():
    result={}
    ex=fifo_example()
    assert [ex[k]['start'] for k in 'ABC']==[0,7200,7200]
    assert [ex[k]['end'] for k in 'ABC']==[7200,10800,9000]
    assert [ex[k]['wait_s'] for k in 'ABC']==[0,6600,6000]
    assert ex['D']['status']=='rejected' and not ex['D']['hosts']
    before=sum(min(ex[k]['runtime_s'],max(0,3600-ex[k]['start']))*ex[k]['needed_hosts'] for k in 'ABC')
    all_s=sum(ex[k]['runtime_s']*ex[k]['needed_hosts'] for k in 'ABC')
    assert (before,all_s-before)==(10800,19800)
    result.update(fifo_node_s=all_s,before_midnight_node_s=before,after_midnight_node_s=all_s-before,
                  B_start_s=ex['B']['start'],C_start_s=ex['C']['start'],rejected=ex['D']['job_id'])
    hosts=['T01','T02','T03','T04']
    jobs=[_job('A',21,17,5*3600+1),_job('B',22,9,19*3600),
          _job('C',23,1,24*3600),_job('D',25,5,600),_job('E',46,24,10*3600),
          _job('F',47,9,1),_job('G',48,1,15),_job('H',70,8,5*3600)]
    continuous=schedule(jobs,hosts,8)
    assert continuous[0]['unused_gpus']==7 and continuous[0]['hosts']==hosts[:3]
    state='empty'
    daily=[]
    seen=set()
    for day in range(3):
        t=86400*day
        day_jobs=[j for j in jobs if t<=j['submit']<t+86400]
        segment=schedule(day_jobs,hosts,8,t,state)
        for j in segment:
            if j['job_id'] not in seen and j['start']<t+86400:
                daily.append(j)
                seen.add(j['job_id'])
        state=json.loads(json.dumps(snapshot(segment,t+86400)))
        expected=snapshot(continuous,t+86400)
        for key in ['running','queued']:
            assert state[key]==expected[key],(day,key)
        if day<2:
            assert state['running'] and state['queued']
    fields=['job_id','submit','start','end','runtime_s','wait_s','hosts','gpu_num']
    assert [[j[k] for k in fields] for j in continuous]==[[j[k] for k in fields] for j in daily]
    result['continuous_days']=3
    result['cross_day_jobs_checked']=len(daily)
    # A finishing at the exact boundary releases before a queued job, then a new simultaneous arrival.
    x=schedule([_job('a',0,32,3600),_job('b',0,32,1,1),_job('d',1,1,1,3),_job('c',1,1,1,2)],hosts,8)
    state=snapshot(x,3600)
    assert not state['running'] and state['queued'][0]['job_id']=='b'
    assert x[1]['start']==3600 and x[2]['job_id']=='c' and x[2]['start']==3601 and x[2]['hosts']==hosts[:1]
    assert x[3]['hosts']==hosts[1:2]
    dup=snapshot(continuous,86400)
    dup['running'][0]['hosts'][1]=dup['running'][0]['hosts'][0]
    _must_fail(lambda:schedule([],hosts,8,86400,dup))
    _must_fail(lambda:schedule([],hosts,8,0,{'running':[], 'queued':[_job('bad',1,1,5)]}))
    result['state_conflicts_rejected']=True
    # Deterministic tiny source exercises zero, tie, rejections and a partial final host.
    zone=timezone(timedelta(hours=8))
    origin=datetime(2025,1,1,tzinfo=zone)
    cfg=dict(training=dict(scheduler='strict_fifo',whole_host_exclusive=True,gpu_count_policy='preserve_total_cards',
            period_keys=[5],offsets_in_target_year_lengths=[0],training_seed=32,month_factors=[1]*12,
            target_mode='submitted_node_hours',target_node_hours=0,initial_state_at_first_period='empty'))
    base=Path(__file__).resolve().parents[1]/'scratch/train'
    base.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as temp:
        p=Path(temp)
        src=p/'sample.csv'
        src.write_text('library_index,job_id,state,node_num,gpu_num,submit_time,duration\n'
                       '0,1,CANCELLED,3,9,2025-01-01 00:00:00+08:00,3600\n',encoding='utf-8')
        def trial(name,pool=hosts):
            return generate(cfg,src,p/name,pool,8,origin,72)
        c=cfg['training']
        result['zero_target_retained']=trial('zero',[])[2]['retained']
        assert result['zero_target_retained']==0
        c['target_node_hours']=1
        assert trial('tie')[2]['retained']==0
        _must_fail(lambda:trial('empty',[]))
        c['target_node_hours']=Decimal('2')
        c['month_factors']=[0]*12
        _must_fail(lambda:trial('zero_probability'))
        c['month_factors']=[1]*12
        rejected=trial('too_large',hosts[:1])[2]
        assert rejected['rejected_node_s']==7200 and rejected['rejected_gpu_s']==32400
        assert rejected['accepted_jobs']==0 and rejected['wait_mean_s'] is None
        a=trial('first')
        b=trial('repeat')
        assert a==b and a[2]['unused_gpu_s']==7*3600
        assert a[0][0]['hosts']==hosts[:2] and a[0][0]['state']=='CANCELLED'
        c['training_seed']+=1
        d=trial('new_seed')
        assert a[0][0]['submit']!=d[0][0]['submit'] and d[0][0]['library_index']==0
        c['target_node_hours']=0
        c['initial_state_at_first_period']=snapshot(continuous,86400)
        opening=trial('initial')
        assert opening[2]['opening_queue_jobs']==2 and opening[2]['opening_running_jobs']==1
        assert opening[2]['start_left_gpu_s']==opening[2]['executed_gpu_s']+opening[2]['end_left_gpu_s']
        result.update(same_seed_repeat=True,changed_seed_trace=True,empty_pool_positive_rejected=True,
                      zero_weights_positive_rejected=True,tie_shorter=True,opening_queue=2,unused_gpu_s=7*3600)
    return result

