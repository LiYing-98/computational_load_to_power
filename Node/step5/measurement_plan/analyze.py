"""Offline importer for the joint field protocol. No device I/O. No automatic approval."""
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import argparse
import csv
import json
import sys

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/'src'))
import interval5 as I
import ledger5 as L

DOMAINS={'N':'AC_input','G':'board','C':'package'}
CONTRASTS={'load':('S0','S1'),'request':('S1','S2'),'total':('S0','S2'),
           'shift':('S2','S2'),'stop':('S2','S1'),'unload':('S2','S0'),'close':('S1','S0')}


def utc(x):
    dt=datetime.fromisoformat(x)
    if dt.tzinfo is None:
        raise ValueError('时间必须带时区')
    return dt.timestamp()


def number(x):
    n=float(x)
    if not L.number(n):
        raise ValueError('非有限值')
    return n


def truth(x):
    if str(x).lower() not in ('true','false','1','0'):
        raise ValueError('布尔量缺失或拼写错误')
    return str(x).lower() in ('true','1')


def ids(row):
    return (row['host_id'],row['session_id'])


def rows(path):
    with path.open(encoding='utf-8-sig',newline='') as fp:
        return list(csv.DictReader(fp))


def index(items,key):
    result={}
    for r in items:
        k=key(r)
        if k in result or not all(L.known(x) for x in (k if type(k)==tuple else [k])):
            raise ValueError('重复或无效主键 '+str(k))
        result[k]=r
    return result


def inventory(host,k):
    field={'N':'active_feeds','G':'physical_gpu_ids','C':'physical_socket_ids'}[k]
    devices=json.loads(host[field])
    if not isinstance(devices,list):
        raise ValueError(field+' 需提供已核实的物理 ID 列表')
    n=len(devices) if k=='N' else int(host['installed_gpus' if k=='G' else 'installed_sockets'])
    if not L.complete_ids(devices,devices,n):
        raise ValueError('物理清单重复或数量不符')
    return devices


def channels_for(host, definitions, readings):
    if (host['count_unit']!='node' or not truth(host['independent_N']) or
        not all(L.known(host[k]) for k in ('host_proof','topology_id','topology_source','sync_proof','policy','clock_log','background_list'))):
        raise ValueError('缺独立单机、同步、拓扑、策略或后台依据')
    lines=defaultdict(list)
    for spec in definitions:
        if ids(spec)==ids(host):
            lines[spec['quantity']].append(spec)
    meters={}
    issues={}
    for k,port in DOMAINS.items():
        try:
            physical=inventory(host,k)
            if not L.complete_ids([z['physical_device_id'] for z in lines[k]],physical,len(physical)):
                raise ValueError('物理测点重复或缺失')
            if k=='C' and not truth(host['independent_domains']):
                raise ValueError('CPU 与其他扣减域重叠')
            resolved=[]
            for channel in lines[k]:
                mode=channel['meter_kind']
                if (not truth(channel['verified']) or channel['meter_boundary']!=port
                    or channel['native_unit']!=('J' if mode=='counter_J' else 'W')
                    or channel['derived_from'].strip() or channel['parent_domain'].strip()
                    or not all(L.known(channel[f]) for f in ('mapping_proof','clock_source','source_id'))):
                    raise ValueError('通道来源、层级、单位或计量域未核实')
                key=(*ids(channel),channel['channel_id'])
                step=number(channel['refresh_ms'])/1000
                if step<=0 or number(channel['sample_ms'])<=0:
                    raise ValueError('缺实际刷新信息')
                data=readings.get(key,[])
                if not data or not all(L.known(r['raw_locator']) for r in data):
                    raise ValueError('缺原始测点或索引')
                native=[(utc(r['utc_time']),number(r['native_value']) if r['native_value'] else None,r['quality_flag']) for r in data]
                runs=I.segments(native,mode,number(channel['max_gap_s']),number(channel['offset_ms'])/1000,
                                number(channel['modulus_J']) if channel['modulus_J'] else None,
                                number(channel['max_W']) if channel['max_W'] else None)
                resolved.append((key[-1],step,runs))
            meters[k]=resolved
        except (KeyError,ValueError,TypeError) as exc:
            issues[k]=str(exc)
            meters[k]=[]
    return meters,issues


def classify(w,logs):
    if w['kind']=='transition':
        if not L.known(w['phase']):
            raise ValueError('过渡窗需注明具体动作')
        return 'transition'
    if w['kind']!='stable':
        raise ValueError('未知时间窗类型')
    lines=sorted(logs,key=lambda r:utc(r['utc_time']))
    if not lines:
        raise ValueError('无连续服务事件')
    previous=w['start_s']
    quantities=['request_count','completion_count','new_accepts','rejection_count','failed','in_flight','decoding','queued']
    flags=['engine_loaded','resident','warm','ready','overlaps_call','stable','background_clean']
    for log in lines:
        if (utc(log['utc_time'])!=previous or utc(log['end_utc'])<=previous
            or any(log[k]!=w[k] for k in ('host_id','session_id','block_id','run_id','deployment_id'))
            or not L.known(log['event_source']) or log['quality_flag']!='ok'):
            raise ValueError('服务时段不连续或主机、部署、证据冲突')
        previous=utc(log['end_utc'])
        if any(int(log[k])<0 for k in quantities):
            raise ValueError('负计数')
    if previous!=w['end_s']:
        raise ValueError('服务日志未覆盖全窗')
    # Every span reports extrema for queue and in-flight, totals for sent/completed.
    env={}
    for k in flags:
        values={truth(r[k]) for r in lines}
        if k=='overlaps_call':
            env[k]=any(values)
        elif len(values)==1:
            env[k]=values.pop()
        else:
            raise ValueError('服务状态在窗内改变')
    counts={k:sum(int(r[k]) for r in lines) for k in quantities}
    if not counts['request_count'] and any(counts[k] for k in ('completion_count','new_accepts','rejection_count','failed')):
        raise ValueError('无发送窗出现请求事件')
    state=L.state(dict(env,events_complete=True,arrivals=counts['request_count'],completed=counts['completion_count'],
                       waiting=counts['queued'],inflight=counts['in_flight'],decoding=counts['decoding'],
                       deployment_id=w['deployment_id'],service_mode=w['service_mode']))
    if not state or state!=w['expected_state']:
        raise ValueError('事件不满足声明状态')
    if w.get('state') and w['state']!=state:
        raise ValueError('登记状态与事件判定冲突')
    if state in ('S1','S2') and not L.known(w['deployment_id']):
        raise ValueError('缺部署')
    if state=='S2':
        field='batch' if w['service_mode']=='offline_batch' else 'plan_req_s'
        if not L.known(w['service_mode']) or number(w[field])<=0 or not counts['new_accepts']:
            raise ValueError('运行方式、计划负荷或接纳不足')
    return state


def analyze_window(w,host,channels,issues,logs):
    start,end=utc(w['start_utc']),utc(w['end_utc'])
    row=dict(w,start_s=start,end_s=end,duration_s=end-start,boundary='AC_input')
    if w['policy']!=host['policy'] or w['topology_id']!=host['topology_id']:
        raise ValueError('策略或物理清单不一致')
    if not all(L.known(w[f]) for f in ('run_id','block_id')):
        raise ValueError('缺少真实运行或实验块')
    reasons=[k+' '+msg for k,msg in issues.items()]
    try:
        row['state']=classify(row,logs)
    except (KeyError,ValueError) as exc:
        row['state']='unconfirmed'
        reasons.append(str(exc))
    row['channel_ids']=' '.join(k for group in channels.values() for k,_,_ in group)
    tests=[]
    for trial,group,sign,trim in [('primary','',0,0),('trim','',0,.1),('G_minus','G',-1,0),('G_plus','G',1,0),
                                  ('C_minus','C',-1,0),('C_plus','C',1,0)]:
        if group and not channels[group]:
            continue
        values={}
        for k,device_list in channels.items():
            values[k]=[]
            for _,step,segs in device_list:
                offset=sign*step if k==group else 0
                values[k].append([(a+offset,b+offset,p,q) for a,b,p,q in segs] if offset else segs)
        lo,hi=start+trim*(end-start),end-trim*(end-start)
        stats,masks,parts=I.align(values,lo,hi)
        for threshold in ((.90,.95,.99) if trial=='primary' else (.95,)):
            tests.append(dict(window_id=w['window_id'],trial=trial,coverage_min=threshold,
                              B_NG_W=stats['B_NG_W'],B_NGC_W=stats['B_NGC_W'],R_NGC_W=stats['R_NGC_W'],
                              pass_NG=I.fraction(stats['valid_NG_s'],hi-lo,threshold),
                              pass_NGC=I.fraction(stats['valid_NGC_s'],hi-lo,threshold),
                              valid_NG_s=stats['valid_NG_s'],valid_NGC_s=stats['valid_NGC_s']))
        if trial=='primary':
            row.update(stats)
            intervals=[dict(window_id=w['window_id'],start_s=a,end_s=b,N_W=n,G_W=g,C_W=c,
                            NG=(n is not None and g is not None),NGC=all(x is not None for x in (n,g,c)))
                       for a,b,n,g,c in parts]
            row.update(mask_NG=w['window_id']+' / intervals.NG',mask_NGC=w['window_id']+' / intervals.NGC')
    for name in ('NG','NGC'):
        if not row['pass_'+name] or row['negative_'+name] or row['negative_s_'+name]:
            reasons.append(name+' 有效覆盖不足或负差待核')
            row['pass_'+name]=False
    row.update(eligible_B=False,eligible_R=False,DRAM_W='',closure_W='',evidence_grade='待审核',
               exclusion=' | '.join(reasons),candidate_B=row['state'] in ('S0','S1','S2') and row['pass_NG'],
               candidate_R=row['state'] in ('S0','S1','S2') and row['pass_NGC'])
    return row,tests,intervals


def action_times(pair,a,b,windows,events):
    """Elapsed & Wh for a completely logged stop, unload or shutdown. No deadline claims."""
    if pair['contrast'] not in ('stop','unload','close'):
        return {}
    chain={'stop':['stop_send','last_completion','empty_ready'],
           'unload':['stop_send','last_completion','empty_ready','begin_unload','engine_unloaded','background_restored'],
           'close':['begin_unload','engine_unloaded','background_restored']}[pair['contrast']]
    timeline=[event for event in events if event['event_block']==pair['event_block'] and ids(event)==ids(a)
              and event['block_id']==a['block_id'] and L.known(event['event_source'])]
    marker=index(timeline,lambda x:x['milestone'])
    times=[utc(marker[m]['utc_time']) for m in chain]
    if not L.known(pair.get('event_block')) or a['block_id']!=b['block_id'] or times!=sorted(times) or times[0]<a['end_s'] or times[-1]>b['start_s'] or times[-1]<=times[0]:
        raise ValueError('停发、排空、卸载或恢复时序冲突')
    segs=[windows[k] for k in pair['transition_ids'].split()]
    t=times[0]
    for s in segs:
        if (s['start_s']!=t or ids(s)!=ids(a) or s['block_id']!=a['block_id']
            or s['state'] not in ('transition','S1') or s['policy']!=a['policy'] or s['topology_id']!=a['topology_id']
            or (s['state']=='S1' and s['deployment_id']!=a['deployment_id'])
            or not s['pass_NG'] or s['valid_NG_s']<s['duration_s']-1e-6):
            raise ValueError('过渡时段与主机、动作或有效覆盖不匹配')
        t=s['end_s']
    if t!=times[-1]:
        raise ValueError('过渡日志不完整')
    return dict(delay_s=t-times[0],last_completion_s=times[1]-times[0] if 'last_completion' in chain else '',
                transition_Wh=sum(s['N_NG_Wh'] for s in segs),B_transition_Wh=sum(s['B_NG_Wh'] for s in segs),
                R_transition_Wh=sum(s['R_NGC_Wh'] for s in segs) if all(s['pass_NGC'] and s['valid_NGC_s']>=s['duration_s']-1e-6 for s in segs) else None,
                observed_event=True)


def analyze_pair(p,windows,events):
    a,b=windows[p['from_window']],windows[p['to_window']]
    base=dict(pair_id=p['pair_id'],contrast=p['contrast'],host_id=a['host_id'],from_window=a['window_id'],to_window=b['window_id'],
              from_state=a['state'],to_state=b['state'],shared_baseline_id=p['shared_baseline_id'],observed_event=False,
              guaranteed_cut_W=None,approved=False)
    if (p.get('host_id') and p['host_id']!=a['host_id']) or any(
            p.get(k) and p[k]!=v for k,v in [('from_state',a['state']),('to_state',b['state'])]):
        return [dict(base,reason='配对登记与实际窗口不符')]
    if CONTRASTS.get(p['contrast'])!=(a['state'],b['state']):
        return [dict(base,reason='无效的状态转换')]
    if p['contrast']!='shift' and a['block_id']!=b['block_id']:
        return [dict(base,reason='跨实验块')]
    if p['contrast']=='shift':
        if a['service_mode']!=b['service_mode']:
            return [dict(base,reason='服务模式不一致')]
        level='batch' if a['service_mode']=='offline_batch' else 'plan_req_s'
        if number(a[level])==number(b[level]):
            return [dict(base,reason='同档重复，单列波动')]
        base.update(from_level=a[level],to_level=b[level],reload=a['block_id']!=b['block_id'])
    why=[]
    try:
        base.update(action_times(p,a,b,windows,events))
    except (KeyError,ValueError) as exc:
        why.append('端点对照，无完整响应日志 '+str(exc))
    output=[]
    for k in 'BR':
        try:
            out=I.paired(a,b,k)
            output.append(dict(base,**out,component=k,reason=' | '.join(why)))
        except ValueError as exc:
            output.append(dict(base,component=k,reason=' | '.join([*why,str(exc)])))
    return output


def evaluate(tables):
    hosts=index(tables['hosts'],ids)
    channels=index(tables['channels'],lambda z:(*ids(z),z['channel_id']))
    raw=defaultdict(list)
    for row in tables['readings']:
        channel=(*ids(row),row['channel_id'])
        if channel not in channels:
            raise ValueError('未声明测点')
        raw[channel].append(row)
    declared=index(tables['windows'],lambda r:r['window_id'])
    if not declared:
        raise ValueError('空模板不含观测')
    previous={}
    for w in sorted(declared.values(),key=lambda q:utc(q['start_utc'])):
        if previous.get(ids(w),-float('inf'))>utc(w['start_utc']):
            raise ValueError('同一会话声明的窗口重叠')
        previous[ids(w)]=utc(w['end_utc'])
    logs=defaultdict(list)
    for r in tables['measurement_log']:
        if r['window_id'] not in declared:
            raise ValueError('未知服务窗口')
        logs[r['window_id']].append(r)
    windows={}
    sensitivity=[]
    masks=[]
    mounted={h:channels_for(x,channels.values(),raw) for h,x in hosts.items()}
    for k,w in declared.items():
        if ids(w) not in mounted:
            raise ValueError('缺匹配的主机及会话')
        out,tests,intervals=analyze_window(w,hosts[ids(w)],*mounted[ids(w)],logs[k])
        windows[k]=out
        sensitivity.extend(tests)
        masks.extend(intervals)
    pairs=[]
    seen=set()
    for p in index(tables['pairs'],lambda r:r['pair_id']).values():
        keys=p['from_window'],p['to_window']
        if keys in seen:
            raise ValueError('重复对照端点')
        seen.add(keys)
        pairs.extend(analyze_pair(p,windows,tables['milestones']))
    drift=[]
    grouped=defaultdict(list)
    for w in windows.values():
        grouped[(*ids(w),w['block_id'])].append(w)
    for group in grouped.values():
        for x in group:
            if x['state']!='S2':
                continue
            for state in ('S0','S1'):
                peers=[w for w in group if w['state']==state]
                before=max((w for w in peers if w['end_s']<=x['start_s']),default=None,key=lambda q:q['end_s'])
                after=min((w for w in peers if w['start_s']>=x['end_s']),default=None,key=lambda q:q['start_s'])
                if not before or not after:
                    continue
                for key in ('B_NG_W','B_NGC_W','R_NGC_W'):
                    entry=dict(pre=before['window_id'],run=x['window_id'],post=after['window_id'],key=key)
                    try:
                        entry.update(I.drift(before,x,after,key))
                    except ValueError as exc:
                        entry.update(reason=str(exc))
                    drift.append(entry)
    return dict(windows=list(windows.values()),intervals=masks,sensitivity=sensitivity,pairs=pairs,drift=drift)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    folder=args.out.resolve()
    if not folder.is_relative_to((BASE/'measurement_plan').resolve()):
        raise ValueError('输出仅限本阶段 measurement_plan 内的新目录')
    contents=evaluate({name:rows(args.input/(name+'.csv')) for name in
                       ('hosts','channels','windows','readings','measurement_log','pairs','milestones')})
    folder.mkdir(exist_ok=False,parents=True)
    for k,data in contents.items():
        keys=list(dict.fromkeys(s for d in data for s in d)) or ['reason']
        with (folder/(k+'.csv')).open('x',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=keys,lineterminator='\n')
            w.writeheader()
            w.writerows(data)
    print({k:len(data) for k,data in contents.items()})


if __name__=='__main__':
    main()
