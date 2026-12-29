"""Read finished files and original evidence in a separate process.
This validator imports no business-generation, resource or plotting functions.
"""
from datetime import datetime,timedelta
from decimal import Decimal as D, getcontext
import csv
from pathlib import Path
import collections
import json
import hashlib
import sys
import numpy as np
getcontext().prec=48

def read(p):
    return p.read_text(encoding="utf-8-sig")

def doc(p):
    return json.loads(read(p),parse_float=D)

def records(p):
    with p.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def put(p,rows):
    with p.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

class Check:
    def __init__(self):
        self.log=[]

    def value(self,name,expected,actual,unit='',tol=0,at='',source='',first=None):
        tol=D(str(tol))
        error=abs(D(str(expected))-D(str(actual)))
        ok=error<=tol
        self.log.append(dict(item=name,expected=expected,actual=actual,unit=unit,absolute_error=error,limit=tol,
            status='通过' if ok else '失败',comparison_at=at,first_difference=first if first is not None else ('' if ok else at or name),
            basis=source))

    def absent(self,name,what):
        self.log.append(dict(item=name,expected='',actual='',unit='',absolute_error='',limit='',status='证据不足',
                             comparison_at='',first_difference='',basis=what))

    def sequence(self,name,pairs,unit,tol=0,source=''):
        worst=D(-1)
        first=''
        for i,a,b in pairs:
            diff=abs(D(a)-D(b))
            if diff>worst:
                worst=diff
                at,base,value=i,a,b
            if diff>D(str(tol)) and first=='':
                first=str(i)
        if worst<0:
            return self.value(name,1,0,'非空序列')
        self.value(name,base,value,unit,tol,at,source,first)

def history(b,o,x,ck):
    src=records(b/'inputs/seren_jobs.csv')
    freq=collections.Counter()
    all_s=0
    truth={}
    for r in src:
        t,l,u=(datetime.fromisoformat(r[k]) for k in ['submit_time','start_time','end_time'])
        seconds=int((u-l).total_seconds())
        cards=int(r['gpu_num'])
        freq[t.weekday(),t.hour]+=1
        all_s+=cards*seconds
        truth[r['library_index']]=(cards,seconds,int((l-t).total_seconds()),cards*seconds)
    h=o/'results/training/history'
    check=x['hist_seren']
    ck.value('Seren 唯一作业编号',check['count'],len({r['job_id'] for r in src}),'项')
    ck.value('Seren 全样本卡秒',check['total_gpu_s'],all_s,'卡秒')
    ck.value('Seren 零频时段',check['zero_slots'],168-len(freq),'格')
    ck.value('Seren 零等待',check['queue_eq_0s'],sum(v[2]==0 for v in truth.values()),'项')
    ck.value('Seren 短于1小时',check['duration_lt_3600s'],sum(v[1]<3600 for v in truth.values()),'项')
    for st,n in check['original_states'].items():
        ck.value('Seren '+st,n,sum(r['state']==st for r in src),'项')
    jobs=records(h/'jobs.csv')
    ck.value('逐行保留',len(src),len(jobs),'项')
    ck.value('派生时长、等待和卡秒',0,sum(
        truth[r['library_index']]!=tuple(int(r[k]) for k in ('gpu_num','runtime_s','wait_s','gpu_s')) for r in jobs),'错误行')
    expected={r['library_index']:r for r in src}
    ck.value('源配置与终态保留',0,sum(any(expected[r['library_index']][k]!=r[k] for k in
            ('job_id','state','node_num','gpu_num','type')) for r in jobs),'错误行')
    slots=records(h/'slots.csv')
    ck.value('时段行数',168,len(slots),'格')
    ck.sequence('提交矩阵与重算频次',((j,freq[int(r['weekday']),int(r['hour'])],r['jobs']) for j,r in enumerate(slots)),'项')
    ck.sequence('频次原表与重算',((i,freq[int(r['weekday']),int(r['hour'])],r['source_job_count'])
        for i,r in enumerate(records(b/'inputs/seren_hour_counts.csv'))),'项')
    for r in records(h/'coverage.csv'):
        k=r['pool_gpus']
        n,s=check['coverage_by_pool_gpu'][k]
        ck.value(k+'卡可承载作业数',n,r['jobs'],'项')
        ck.value(k+'卡可承载卡秒',s,sum(v[3] for v in truth.values() if v[0]<=int(k)),'卡秒')
        ck.value(k+'卡覆盖比例',D(s)/all_s,r['gpu_share'],'比例','1e-12')
    ck.value('历史并行档汇总卡时',D(all_s)/3600,sum(D(r['gpu_h']) for r in records(h/'by_gpu.csv')),'卡时','1e-7')
    ref=x['replay_training_calendar']
    hours=[datetime(2025,1,1)+timedelta(hours=h) for h in range(8760)]
    wt=[freq[t.weekday(),t.hour] for t in hours]
    for field,v in [('total_weight',sum(wt)),('zero_weight_hours',wt.count(0)),('first_wednesday_00',wt[0]),('second_wednesday_00',wt[168])]:
        ck.value(field,ref[field],v,'计数')

def raw_week_check(b,o,x,ck):
    inf=o/'results/proposed'
    a=records(b/'inputs/burst_weeks.csv')
    meta=doc(b/'inputs/burst_aggregation.json')
    ck.value('源周表哈希',1,int(hashlib.sha256((b/'inputs/burst_weeks.csv').read_bytes()).hexdigest()==meta['frozen_weeks_sha256']))
    week=x['hist_burst']
    lookup={(int(r['source_week_start_day']),int(r['week_hour_index'])):int(r['conversation_arrivals']) for r in a}
    ck.value('小时索引唯一',1176,len(lookup),'小时')
    ck.value('总提交数',week['sum'],sum(lookup.values()),'次')
    ck.value('源零值小时',week['zero_hours'],list(lookup.values()).count(0),'小时')
    starts=week['start_days']
    for r in records(inf/'source_weeks.csv'):
        j=starts.index(int(r['start_day']))
        ck.value('源周合计 '+r['start_day'],meta['eligible_week_request_counts'][j],r['total'],'次')
        ck.value('源周峰值 '+r['start_day'],week['peaks'][j],r['peak'],'次')
    rng=np.random.Generator(np.random.PCG64(2025))
    weeks=[starts[i] for i in rng.integers(7,size=53)]
    draws=records(inf/'week_draws.csv')
    ck.value('整周抽取',53,len(draws),'周')
    ck.value('源周与裁剪',0,sum(int(r['start_day'])!=weeks[i] or int(r['hours'])!=([120]+[168]*51+[72])[i]
                 for i,r in enumerate(draws)),'错周')
    z=records(inf/'trace.csv')
    ck.value('年度小时记录',8760,len(z),'小时')
    oracle=[(weeks[(48+i)//168],(48+i)%168) for i in range(8760)]
    counts=[lookup[k] for k in oracle]
    ck.value('源周位置回查',0,sum((int(r['start_day']),int(r['week_hour']))!=oracle[i] or int(r['count'])!=counts[i]
                    for i,r in enumerate(z)),'错行')
    ck.value('权重和',x['replay_week_sampling']['annual_weight_sum'],sum(counts),'次')
    ck.value('首小时计数',x['replay_week_sampling']['first_value'],counts[0],'次')
    maxima={d:max(lookup[d,i] for i in range(168)) for d in starts}
    global_curve=[D('0.9')*n/max(counts) for n in counts]
    weekly=[D('0.9')*n/maxima[oracle[i][0]] for i,n in enumerate(counts)]
    for name,curve in [('rho_global',global_curve),('rho_weekly',weekly)]:
        ck.sequence('逐时源周重算 '+name,((i,curve[i],r[name]) for i,r in enumerate(z)),'比例','1e-12')
    ck.value('年均在线全局',x['replay_week_sampling']['mean_online_ratio_global'],sum(global_curve)/8760,'比例','1e-12')
    s=x['scenario_week_normalized']
    ck.value('逐周年均',s['mean_online_ratio'],sum(weekly)/8760,'比例','1e-12')
    for k,n in [('zero_hours',weekly.count(0)),('strictly_between_zero_and_point_one',sum(0<x<D('.1') for x in weekly)),
                ('hours_at_alpha',weekly.count(D('.9')))]:
        ck.value(k,s[k],n,'小时')
    return global_curve,weekly

def web(b,o,x,ck):
    r=o/'results/reference'
    raw=doc(b/'case_50mw/case_excerpt.json')
    ck.value('指定运行标识',1,int(raw['run']['id']==x['case_id'] and raw['summary']['model_version']=='E159-web-3'))
    summary=raw['summary']
    train=summary['training']
    a=summary['business']
    bench=doc(r/'capacity.json')
    for k in ('training_nodes','inference_nodes','total_nodes','su_count','unit_budget_kW','installed_budget_MW'):
        ck.value(k,summary['capacity'][k],bench[k],k.split('_')[-1])
    for k in ('selected_concurrency','capacity_requests_per_instance_h','pool_capacity_requests_h'):
        ck.value(k,a[k],bench[k],'并发' if k=='selected_concurrency' else '次/h',0 if k=='selected_concurrency' else '1e-8')
    src=records(b/'case_50mw/hourly.csv')
    sim=records(r/'hourly.csv')
    for name,rows in [('网站',src),('离线',sim)]:
        ck.value(name+'逐时行数',8760,len(rows),'小时')
        ck.value(name+'时标逐行一致',0,sum(int(v['hour_index'])!=i or datetime.fromisoformat(v['time_beijing'])!=
            datetime(2025,1,1)+timedelta(hours=i) for i,v in enumerate(rows)),'错误行')
    diffs=[dict(hour_index=i,time_beijing=v['time_beijing']) for i,v in enumerate(sim)]
    for orig,new,tol in [('online_served_requests','online_served','0.00051'),('batch_served_requests','batch_served','0.00051'),
        ('batch_queue_end_requests','queue_end','0.005'),('active_instances','active_instances',0)]:
        for row,s,t in zip(diffs,src,sim):
            row[new+'_abs_error']=abs(D(s[orig])-D(t[new]))
        ck.sequence('逐时 '+orig,((i,s[orig],t[new]) for i,(s,t) in enumerate(zip(src,sim))),
            '次' if tol else '台',tol,'离线复算积压列' if new=='queue_end' else '交互图原载')
    put(o/'audit/web_hourly_differences.csv',diffs)
    for k,f in [('online_annual_requests','online_served'),('online_unserved_requests','online_unserved'),
                ('batch_annual_arrivals','batch_arrivals'),('batch_completed_requests','batch_served'),
                ('batch_expired_requests','batch_expired')]:
        ck.value(k,a[k],sum(D(v[f]) for v in sim),'次','.01',source='summary.business')
    ck.value('年度期末',a['batch_final_queue_requests'],sim[-1]['queue_end'],'次','.005')
    ck.value('批量逐时新增',a['batch_hourly_arrivals'],sim[0]['batch_arrivals'],'次','.00051')
    s=records(r/'summary.csv')[0]
    for k,f in [('batch_mean_wait_h','mean_wait_h'),('batch_max_wait_h','max_wait_h'),('inference_actual_occupancy','active_share')]:
        ck.value(k,a[k],s[f],'小时' if f.endswith('_h') else '比例','1e-12')
    n=bench['training_nodes']
    log=[]
    for t in src:
        c=D(t['train_compute_node_h'])
        sv=D(t['train_save_node_h'])
        log.append(dict(hour=t['hour_index'],time_beijing=t['time_beijing'],compute_node_h=c,save_node_h=sv,
                       active_node_h=c+sv,idle_node_h=n-c-sv))
    put(o/'results/training/reference_hours.csv',log)
    ck.value('计算保存台时非负且不超池',0,sum(min(row[k] for k in ('compute_node_h','save_node_h','idle_node_h'))<0 for row in log),'小时')
    for name in ('compute_node_h','save_node_h','active_node_h','idle_node_h'):
        ck.value('训练小时加总 '+name,train['actual_active_node_h' if name=='active_node_h' else name],sum(row[name] for row in log),
            '台时','.0001',source='网站汇总与交互图，空闲由差额计算')
    ts=train
    ck.value('训练作业数量守恒',ts['initial_running_jobs']+ts['initial_queued_jobs']+ts['annual_submitted_jobs'],
             ts['completed_run_segments']+ts['final_running_jobs']+ts['final_queued_jobs'],'项')
    ck.value('训练剩余工作量守恒',ts['initial_remaining_node_h']+ts['annual_arriving_node_h'],
             ts['actual_active_node_h']+ts['final_remaining_node_h'],'台时','.0001')
    ck.value('训练执行构成',ts['actual_active_node_h'],ts['compute_node_h']+ts['save_node_h'],'台时','.0001')
    ck.value('训练设备总量',n*8760,ts['actual_active_node_h']+ts['idle_node_h'],'台时','.0001')
    ck.value('年度提交目标',x['replay_training_calendar']['target_submitted_node_h'],
        n*8760*doc(b/'case_50mw/config.json')['training_demand_fraction'],'台时')
    for k,v in x['case_training'].items():
        if k in ts and k!='work_balance_residual_node_h':
            ck.value('指定运行 '+k,v,ts[k],'台时' if 'node_h' in k else '项','.0001' if 'node_h' in k else 0)
    ck.absent('全年训练逐作业、等待与检查点一致性','未提供原作业表、年初队列、随机顺序及检查点事件表')
    ck.absent('从原始日志重现两份抽取结果','仅有筛选后的作业、汇总周和 LFS 指针')

def queue_checks(o,curves,x,ck):
    ref=o/'results/reference'
    prop=o/'results/proposed'
    totals=records(ref/'summary.csv')+records(prop/'summary.csv')
    single=None
    for row in totals:
        sid=row['scenario']
        site=sid=='web'
        folder=ref if site else prop/sid
        cap=D(row['pool_capacity'])
        beta=D(row['beta'])
        a=cap*beta
        rows=records(folder/'hourly.csv')
        online=curves[0 if site or sid.startswith('global') else 1]
        ck.value(sid+'时序完整',8760,len(rows),'小时')
        # Cumulative mass removed from FIFO, including expired volume. Before hour i,
        # all cohorts through i-24 must leave. No per-batch deque or tick conversion here.
        removed=D(0)
        errors=[]
        wait_total=D(0)
        hours=0
        for i,r in enumerate(rows):
            previous=i*a-removed
            expire=max(D(0),(i-23)*a-removed)
            removed+=expire
            service=min((i+1)*a-removed,cap*(1-online[i]))
            removed+=service
            end=(i+1)*a-removed
            expected=(previous,expire,service,end,cap*online[i],a)
            seen=[D(r[f]) for f in ('queue_start','batch_expired','batch_served','queue_end','online_served','batch_arrivals')]
            err=max(abs(u-v) for u,v in zip(expected,seen))
            errors.append((i,0,err))
            if not (0<=D(r['rho_exec'])<=1 and D(r['online_unserved'])==0 and
                    abs(D(r['rho_exec'])-online[i]-service/cap)<=D('1e-12') and
                    abs(D(r['rho_batch_exec'])-service/cap)<=D('1e-12') and
                    abs(D(r['rho_online_exec'])-online[i])<=D('1e-12') and
                    abs(seen[0]+seen[5]-seen[1]-seen[2]-seen[3])<=D('1e-10')):
                hours+=1
        ck.sequence(sid+'累计出队独立复算',errors,row['unit'],'1e-10',source='累计到达-累计移出，含到期下界')
        ck.value(sid+'逐时守恒及比例约束',0,hours,'不符小时')
        ledger=records(folder/'batch_ledger.csv')
        by_origin=collections.defaultdict(D)
        by_end=collections.defaultdict(D)
        wrong=0
        last=-1
        for event in ledger:
            t=int(event['event_hour'])
            j=int(event['arrival_hour'])
            kind=event['event']
            val=D(event['work'])
            by_origin[j]+=val
            by_end[t,kind]+=val
            if kind=='served':
                wait_total+=val*(t-j)
            wrong+=int(not(j>=last and (kind=='served' and j<=t<j+24 or kind=='expired' and t==j+24 or kind=='carry' and t==8760 and t-j<=24)))
            last=j
        ck.value(sid+'批次顺序与期限',0,wrong,'条')
        ck.sequence(sid+'每批到达去向',((i,a,by_origin[i]) for i in range(8760)),row['unit'],'1e-10')
        ck.sequence(sid+'分批执行及超期',((i,r['batch_'+k],by_end[i,k]) for i,r in enumerate(rows)
                      for k in ['served','expired']),row['unit'],'1e-10')
        ck.value(sid+'年末结转逐批',row['end'],by_end[8760,'carry'],row['unit'],'1e-7')
        if D(row['batch']):
            ck.value(sid+'按完成量加权等待',row['mean_wait_h'],wait_total/D(row['batch']),'h','1e-12')
        ck.value(sid+'总量守恒',D(row['batch_arrivals']),D(row['batch'])+D(row['expired'])+D(row['end']),row['unit'],'1e-7')
        if sid.startswith('weekly') and row['instances']=='1':
            check=x['scenario_week_normalized']['beta_cases'][str(float(beta))]
            for key,val in check.items():
                k={'hours_with_backlog_gt_1e_minus_9':'backlog_gt_1e_9_h'}.get(key,key)
                unit,tol=('比例','1e-12') if key=='avg_exec_ratio' else ('h',0) if 'wait' in key or 'hours' in key else ('实例小时','1e-7')
                ck.value(sid+' '+key,val,row[k] or 0,unit,tol,source='checking.scenario_week_normalized')
        if sid=='weekly_b20_n1':
            single=rows
        if sid=='weekly_b20_n8':
            ck.sequence('扩容后总执行比例',((i,u['rho_exec'],v['rho_exec']) for i,(u,v) in enumerate(zip(single,rows))),'比例','1e-12')
            ck.sequence('扩容后工作量',((f'{i}/{k}',D(u[k])*8,v[k]) for i,(u,v) in enumerate(zip(single,rows))
                        for k in ('online_served','batch_served','batch_arrivals','queue_start','queue_end','batch_expired')),'实例小时','1e-10')
        for summary in records(prop/'distributions.csv'):
            if summary['scenario']!=sid:
                continue
            key='rho_online_demand' if summary['series']=='online' else 'rho_exec'
            vs=[D(r[key]) for r in rows]
            dist={'zero_h':vs.count(0),'low_h':sum(0<v<D('.1') for v in vs),'full_h':vs.count(1),
                  'mean':sum(vs)/len(vs),'minimum':min(vs),'maximum':max(vs)}
            for k,v in dist.items():
                ck.value(sid+' '+key+' '+k,v,summary[k],'h' if k.endswith('_h') else '比例',0 if k.endswith('_h') else '1e-12')

def main(b,o):
    ck=Check()
    x=doc(b/'checking/acceptance.json')
    # Run all audit families and retain first-difference locations even after a failure.
    for label,task in [('reference',lambda:web(b,o,x,ck)),('history',lambda:history(b,o,x,ck)),
          ('inference',lambda:queue_checks(o,raw_week_check(b,o,x,ck),x,ck))]:
        try:
            task()
        except Exception as exc:
            import traceback
            traceback.print_exc()
            ck.value(label+' 验收异常',0,1,'异常',source=str(exc))
    put(o/'audit/acceptance.csv',ck.log)
    print(dict(collections.Counter(r['status'] for r in ck.log)))
    failed=[r for r in ck.log if r['status']=='失败']
    for r in failed[:10]:
        print(r)
    return bool(failed)

if __name__=='__main__':
    raise SystemExit(main(*map(Path,sys.argv[1:3])))
