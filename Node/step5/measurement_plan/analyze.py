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
    if isinstance(x,bool):
        raise ValueError('布尔量不是数值')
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


FLOWS=('request_count','new_accepts','rejection_count','completion_count','failed')
PEAKS=('in_flight','decoding','queued')


def count(row,key):
    value=row.get(key)
    if type(value) is int and value>=0:
        return value
    if isinstance(value,str) and value.strip().isascii() and value.strip().isdecimal():
        return int(value)
    raise ValueError(key+' 必须是非负整数')


def service_totals(lines,prior_end=None):
    """Check flows per span. Peaks are not additive or observations of opening stock."""
    modes={'interval' if r.get('count_mode') in ('',None) else r['count_mode'] for r in lines}
    if len(modes)!=1 or not modes <= {'interval','cumulative'}:
        raise ValueError('服务计数口径未知或混用')
    cumulative='cumulative' in modes
    totals=dict.fromkeys((*FLOWS,*PEAKS),0)
    counters={}
    carry=prior_end
    for i,r in enumerate(lines):
        counts={key:count(r,key) for key in (*FLOWS,*PEAKS)}
        for key in FLOWS:
            origin=key+'_start'
            explicit=r.get(origin) not in ('',None)
            if cumulative:
                if not i and not explicit:
                    raise ValueError(key+' 累计计数缺少起值')
                start=count(r,origin) if explicit else counters[key]
                if i and start!=counters[key]:
                    raise ValueError(key+' 累计起值与上段末值冲突')
                counters[key]=counts[key]
                counts[key]-=start
                if counts[key]<0:
                    raise ValueError(key+' 累计计数回退')
            elif explicit:
                raise ValueError('区间计数口径不应混入累计起值 '+key)
            totals[key]+=counts[key]
        if counts['new_accepts']+counts['rejection_count']!=counts['request_count']:
            raise ValueError('区间接纳与拒绝之和不等于请求数')
        if r.get('in_flight_start') not in ('',None):
            opening=count(r,'in_flight_start')
            if carry is not None and opening!=carry:
                raise ValueError('期初在途与前段结转冲突')
        else:
            opening=carry if carry is not None else 0
        if not i:
            totals['in_flight_start']=opening
        carry=opening+counts['new_accepts']-counts['completion_count']-counts['failed']
        if carry<0 or (r.get('in_flight_end') not in ('',None) and count(r,'in_flight_end')!=carry):
            raise ValueError('完成、失败与接纳及在途结转不平衡')
        if max(opening,carry)>counts['in_flight']+counts['queued']:
            raise ValueError('在途结转超过执行和排队峰值之和')
        for key in PEAKS:
            totals[key]=max(totals[key],counts[key])
    totals['in_flight_end']=carry
    return totals


def classify(w,logs,prior_end=None):
    if w['kind']=='transition':
        if logs or w.get('state') not in ('',None,'transition'):
            raise ValueError('过渡段混入稳态记录或状态冲突')
        if not L.known(w['phase']) or w['expected_state']!='transition':
            raise ValueError('过渡窗需注明具体动作')
        return 'transition'
    if w['kind']!='stable':
        raise ValueError('未知时间窗类型')
    lines=sorted(logs,key=lambda r:utc(r['utc_time']))
    if not lines or not L.known(w.get('service_source')):
        raise ValueError('无连续服务事件')
    previous=w['start_s']
    flags=['engine_loaded','resident','warm','ready','overlaps_call','stable','background_clean']
    for log in lines:
        if (utc(log['utc_time'])!=previous or utc(log['end_utc'])<=previous
            or any(log[k]!=w[k] for k in ('host_id','session_id','block_id','run_id','deployment_id'))
            or log['event_source']!=w['service_source'] or log['quality_flag']!='ok'
            or log.get('state') and log['state']!=w.get('expected_state')):
            raise ValueError('服务时段不连续或主机、部署、证据冲突')
        previous=utc(log['end_utc'])
    if previous!=w['end_s']:
        raise ValueError('服务日志未覆盖全窗')
    env={}
    for k in flags:
        values={truth(r[k]) for r in lines}
        if k=='overlaps_call':
            env[k]=any(values)
        elif len(values)==1:
            env[k]=values.pop()
        else:
            raise ValueError('服务状态在窗内改变')
    counts=service_totals(lines,prior_end)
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
    if state=='S1' and w.get('plan_req_s') not in ('',None) and number(w['plan_req_s'])!=0:
        raise ValueError('就绪窗存在计划发流')
    if state=='S2':
        field='batch' if w['service_mode']=='offline_batch' else 'plan_req_s'
        if (w['service_mode'] not in (*ONLINE,'offline_batch') or number(w[field])<=0 or
            (field=='batch' and not number(w[field]).is_integer()) or not counts['new_accepts']):
            raise ValueError('运行方式、计划负荷或接纳不足')
    w.update(counts)
    return state


def analyze_window(w,host,channels,issues,logs,prior_end=None):
    start,end=utc(w['start_utc']),utc(w['end_utc'])
    row=dict(w,start_s=start,end_s=end,duration_s=end-start,boundary='AC_input')
    row.update(service_source=host.get('service_source'),action_source=host.get('action_source'))
    reasons=[k+' '+msg for k,msg in issues.items()]
    try:
        if w.get('policy')!=host.get('policy') or w.get('topology_id')!=host.get('topology_id'):
            raise ValueError('策略或物理清单不一致')
        if not all(L.known(w.get(f)) for f in ('run_id','block_id')):
            raise ValueError('缺少真实运行或实验块')
        if w.get('boundary','AC_input')!='AC_input':
            raise ValueError('整机测量边界不符')
        row['state']=classify(row,logs,prior_end)
    except (KeyError,ValueError,TypeError) as exc:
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
        # Never trust a caller-supplied derived eligibility flag, mask or coverage.
        if any(w.get(k) not in (None,'') and str(w[k])!=str(row[k]) for k in
               ('mask_'+name,'pass_'+name,'valid_'+name+'_s','coverage_'+name)):
            reasons.append(name+' 预填掩码或覆盖与积分冲突')
            row['pass_'+name]=False
        if not row['pass_'+name] or row['negative_'+name] or row['negative_s_'+name]:
            reasons.append(name+' 有效覆盖不足或负差待核')
            row['pass_'+name]=False
    row.update(eligible_B=False,eligible_R=False,DRAM_W='',closure_W='',evidence_grade='待审核',
               exclusion=' | '.join(reasons),candidate_B=row['state'] in ('S0','S1','S2') and row['pass_NG'],
               candidate_R=row['state'] in ('S0','S1','S2') and row['pass_NGC'])
    return row,tests,intervals


ONLINE=('online','online_timed','online_finite')
CHAINS={'stop':('stop_send','last_completion','empty_ready'),
        'close':('begin_unload','engine_unloaded','background_restored'),
        'shift':('change_level','level_stable')}
CHAINS['unload']=CHAINS['stop']+CHAINS['close']
LINKS=('host_id','session_id','block_id','run_id')
EMPTY_ACTION=dict(observed_event=False,delay_s=None,last_completion_s=None,recovery_s=None,
                  transition_Wh=None,B_transition_Wh=None,R_transition_Wh=None,
                  guaranteed_cut_W=None,approved=False)


def action_times(pair,a,b,windows,events,component):
    """Run only after the component-specific endpoint comparison has succeeded."""
    action=pair['contrast']
    if action not in CHAINS:
        raise ValueError('此类对照未定义实测动作')
    event_id=pair.get('event_block')
    src=a.get('action_source')
    if (not L.known(event_id) or not L.known(src) or pair.get('event_source')!=src or
            b.get('action_source')!=src or not L.known(a.get('service_source')) or
            b.get('service_source')!=a['service_source']):
        raise ValueError('动作键缺失或事件来源不一致')
    if a.get('service_mode') not in ONLINE:
        raise ValueError('在线动作不可套用到离线批量')
    if any(pair.get(k) and pair[k]!=a[k] for k in ('service_mode','policy','topology_id','boundary')):
        raise ValueError('动作声明与服务或测量条件冲突')
    if not all(L.known(pair.get(k)) and pair[k]==a[k]==b[k] for k in LINKS):
        raise ValueError('配对与运行、会话或实验块不一致')
    if pair.get('deployment_id')!=a['deployment_id']:
        raise ValueError('缺原常驻部署绑定')
    if b['state']=='S0' and b.get('action_id')!=event_id:
        raise ValueError('恢复的裸空闲未绑定本次卸载')
    for key,side in (('from_rate',a),('to_rate',b)):
        if action=='shift' or pair.get(key) not in (None,''):
            expected=number(side['plan_req_s']) if side['state']=='S2' else 0
            if number(pair[key])!=expected:
                raise ValueError('动作档位与两端实际登记不符')
    chain=CHAINS[action]
    timeline=[m for m in events if m.get('event_block')==event_id]
    marker=index(timeline,lambda x:x['milestone'])
    if set(marker)!=set(chain):
        raise ValueError('该动作里程碑缺失或混入无关标记')
    for e in timeline:
        if (any(e.get(k)!=a[k] for k in (*LINKS,'deployment_id')) or
                e.get('from_window')!=a['window_id'] or e.get('to_window')!=b['window_id'] or
                e.get('quality_flag')!='ok' or e.get('event_source')!=src):
            raise ValueError('里程碑与来源、端点或动作身份不一致')
    times={m:utc(marker[m]['utc_time']) for m in chain}
    stamps=list(times.values())
    if (stamps!=sorted(stamps) or stamps[0]!=a['end_s'] or stamps[-1]!=b['start_s'] or
            stamps[-1]<=stamps[0]):
        raise ValueError('动作时序冲突或未覆盖两端之间的完整时段')
    phases=[]
    if action in ('stop','unload'):
        phases.append(('drain','stop_send','empty_ready'))
    if action=='unload':
        phases.append(('S1','empty_ready','begin_unload'))
    if action in ('close','unload'):
        phases.extend([('unload','begin_unload','engine_unloaded'),
                       ('restore','engine_unloaded','background_restored')])
    if action=='shift':
        phases.append(('shift','change_level','level_stable'))
    required=[(k,times[lo],times[hi]) for k,lo,hi in phases if times[hi]>times[lo]]
    if any(times[j]==times[i] and k!='S1' for k,i,j in phases):
        raise ValueError('关键阶段无正时长')
    if not L.known(pair.get('transition_ids')):
        raise ValueError('过渡段索引缺失')
    segs=[windows[k] for k in pair['transition_ids'].split()]
    t=stamps[0]
    mask='NG' if component=='B' else 'NGC'
    for s in segs:
        if (s['start_s']!=t or s['end_s']<=t or
                any(s.get(k)!=a[k] for k in (*LINKS,'policy','topology_id','boundary','service_mode',
                                            'deployment_id','action_source','service_source','channel_ids')) or
                s.get('action_id')!=event_id):
            raise ValueError('过渡段不连续或与运行、部署、策略、拓扑、通道或动作不符')
        phase='S1' if s['state']=='S1' else s['phase'] if s['state']=='transition' else None
        if phase=='S1' and s['state']!='S1':
            raise ValueError('过渡段不能替代已证就绪窗口')
        if not any(phase==key and lo<=t<s['end_s']<=hi for key,lo,hi in required):
            raise ValueError('过渡阶段与动作里程碑不匹配')
        if (s['pass_'+mask] is not True or s['negative_'+mask] or s['negative_s_'+mask] or
                s['mask_'+mask]!=s['window_id']+' / intervals.'+mask or
                abs(s['valid_'+mask+'_s']-s['duration_s'])>1e-6):
            raise ValueError('过渡段 '+mask+' 掩码未全覆盖或有负差')
        t=s['end_s']
    if t!=stamps[-1]:
        raise ValueError('过渡日志不完整')
    return dict(delay_s=t-stamps[0],last_completion_s=(times['last_completion']-stamps[0]
                if 'last_completion' in times else None),recovery_s=(t-times['engine_unloaded']
                if 'engine_unloaded' in times else None),
                transition_Wh=sum(s['N_'+mask+'_Wh'] for s in segs),
                B_transition_Wh=sum(s['B_'+mask+'_Wh'] for s in segs),
                R_transition_Wh=sum(s['R_NGC_Wh'] for s in segs) if component=='R' else None,
                observed_event=True)


def analyze_pair(p,windows,events):
    a,b=windows[p['from_window']],windows[p['to_window']]
    base=dict(pair_id=p['pair_id'],contrast=p['contrast'],from_window=a['window_id'],to_window=b['window_id'],
              from_state=a['state'],to_state=b['state'],shared_baseline_id=p.get('shared_baseline_id'),
              event_block=p.get('event_block'),transition_ids=p.get('transition_ids'),event_source=p.get('event_source'),
              **{k:a.get(k) for k in (*LINKS,'deployment_id')},**EMPTY_ACTION)
    output=[]
    for k in 'BR':
        result=dict(base,component=k,endpoint_comparable=False,reason='')
        output.append(result)
        try:
            if any(p.get(field) and p[field]!=a.get(field) for field in LINKS):
                raise ValueError('配对登记与主机、会话或实验块不符')
            if any(p.get(field) and p[field]!=v for field,v in (
                    ('from_state',a['state']),('to_state',b['state']),
                    ('deployment_id',b['deployment_id'] if a['state']=='S0' else a['deployment_id']))):
                raise ValueError('配对登记与实际状态或部署不符')
            if CONTRASTS.get(p['contrast'])!=(a['state'],b['state']):
                raise ValueError('无效状态转换。'+str(a.get('exclusion',''))+' '+str(b.get('exclusion','')))
            if p['contrast']=='shift':
                level='batch' if a['service_mode']=='offline_batch' else 'plan_req_s'
                if number(a[level])==number(b[level]):
                    raise ValueError('同档重复，单列波动')
                result.update(from_level=a[level],to_level=b[level],reload=a['block_id']!=b['block_id'])
            # No event fields may be populated before validating BOTH endpoint masks.
            result.update(I.paired(a,b,k),endpoint_comparable=True)
        except (KeyError,ValueError,TypeError,ArithmeticError,OSError) as exc:
            result['reason']='端点不可比。'+str(exc)
            continue
        try:
            result.update(action_times(p,a,b,windows,events,k))
        except (KeyError,ValueError,TypeError,ArithmeticError,OSError) as exc:
            result['reason']='仅保留端点差。'+str(exc)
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
    previous={}
    for k,w in sorted(declared.items(),key=lambda item:utc(item[1]['start_utc'])):
        if ids(w) not in mounted:
            # Declared but unmatched windows are kept as explicit rejections.
            windows[k]=dict(w,state='unconfirmed',eligible_B=False,eligible_R=False,
                            candidate_B=False,candidate_R=False,pass_NG=False,pass_NGC=False,
                            start_s=utc(w['start_utc']),end_s=utc(w['end_utc']),
                            exclusion='缺匹配的主机及会话')
            continue
        # Carry only between consecutive stable windows of the same service run.
        prior=previous.get(ids(w))
        carry=None
        if (prior and prior['state'] in ('S0','S1','S2') and prior['end_s']==utc(w['start_utc'])
                and all(prior.get(f)==w.get(f) for f in ('block_id','run_id','deployment_id','service_mode'))):
            carry=prior['in_flight_end']
        out,tests,intervals=analyze_window(w,hosts[ids(w)],*mounted[ids(w)],logs[k],carry)
        previous[ids(w)]=out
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
