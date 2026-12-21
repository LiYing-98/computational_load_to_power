"""Versioned evidence binding for B/R. Untrusted import fails closed.
A decision signs the record, which in turn binds the exact source, observations
and independent validation or past calibration. No global mutable test registry.
"""
from collections import defaultdict
from hashlib import sha256
import json,math
from account5r import valid_config,nonneg,integer,known,number

BASE='boundary count_unit unit gpu_sku installed_gpus board psu platform policy cpu_sku sockets'.split()
DEP='deployment_id model service_mode precision TP engine_version active_gpus'.split()
LINK='source_id family_id version host_id evidence_id'.split()
OPT='instances memory_GB dimm_count cooling power_limit_W power_cap_W length_policy'.split()
TIME='host_id calibration_ref time_scale_s target_start target_parent target_reading'.split()
LOAD='input_tokens_plan output_tokens_plan'.split()
META=set('case_id count hours active_nodes fleet nodes allow_scenario use_mode target gpu_or_platform route'.split())
def fingerprint(record):
    return sha256(json.dumps(record,sort_keys=True,separators=(',',':'),allow_nan=False,ensure_ascii=False).encode()).hexdigest()

def unique(rows,k,v):
    if not known(v):raise ValueError(k)
    candidates={fingerprint(x):x for x in rows if x.get(k)==v}
    if len(candidates)!=1:raise ValueError('来源、证据或验证记录缺失或冲突 '+k)
    return next(iter(candidates.values()))

def bundle(r,reg,scope):
    key='transfer_basis' if scope=='planning' else 'calibration_ref'
    src=unique(reg['sources'],'source_id',r['source_id'])
    obs=unique(reg['evidence'],'evidence_id',r['evidence_id'])
    proof=unique(reg['checks'],key,r[key])
    return src,obs,proof

def present(v):
    return known(v) or number(v)

def conditions(q):
    states=[q['from_state'],q['to_state']] if q.get('from_state') else [q['to_state']]
    fields=list(BASE)
    if any(s not in ('S0','S1','S2') for s in states):raise ValueError('状态')
    if set(states)-{'S0'}:
        fields+=DEP
        if not integer(q.get('active_gpus'),1) or not integer(q.get('TP'),1) or q['TP']>q['active_gpus']:raise ValueError('参与卡与 TP')
        if q.get('service_mode') not in ('offline_batch','online','online_timed','online_finite') or ('S1' in states and q['service_mode']=='offline_batch'):raise ValueError('服务模式')
    if states==['S0'] and any(k in q for k in DEP+LOAD):raise ValueError('裸空闲不绑定部署或负荷')
    if states[0]!='S2' and 'from_req_s' in q or len(states)==1 and 'from_req_s'in q:raise ValueError('起点不应设置负荷')
    if states[-1]!='S2' and 'to_req_s' in q:raise ValueError('终点不应设置负荷')
    if 'S2' not in states and any(k in q for k in LOAD+['batch','from_batch','to_batch']):raise ValueError('非运行态不设置负荷')
    if 'S2' in states:
        fields+=LOAD
        if not all(integer(q.get(k),1) for k in LOAD):raise ValueError('长度')
        batch=q['service_mode']=='offline_batch'
        allowed={('batch' if len(states)==1 else end+'_batch') if batch else end+'_req_s' for end in ('from','to') if q.get(end+'_state')=='S2'}
        if (set(q)&{'batch','from_batch','to_batch','from_req_s','to_req_s'})-allowed:raise ValueError('批量、到达率或端点混用')
        for end in ('from','to'):
            if q.get(end+'_state')!='S2':continue
            k=(end+'_batch' if len(states)>1 else 'batch') if batch else end+'_req_s'
            if not (integer(q.get(k),1) if batch else number(q.get(k)) and q[k]>0):raise ValueError('两端计划负荷')
            fields.append(k)
        if states==['S2','S2'] and q[fields[-1]]==q[fields[-2]]:raise ValueError('同档')
    return fields

def audit_endpoint(w,state,need_c,batch):
    """Canonical N/G[/C] are averages on ONE named support. Never mix supports."""
    def require(ok,k):
        if not ok:raise ValueError('端点状态或计量冲突 '+k)
    require(known(w.get('raw_locator')),'raw_locator')
    require(known(w.get('parent_id')),'parent_id')
    require(w.get('background_clean') is True,'background_clean')
    for k in ('engine_loaded','resident','warmed','ready'):
        require(w.get(k) is (state!='S0'),k)
    require(type(w.get('queue_empty')) is bool,'queue_empty')
    for k in ('waiting','in_flight','decoding','arrivals','completed'):
        require(integer(w.get(k)) and (state=='S2' or w[k]==0),k)
    require(w['queue_empty']==(w['waiting']==0),'queue_empty')
    for k in ('stable','events_complete'):require(w.get(k) is True,k)
    require(type(w.get('overlaps_call')) is bool and (state=='S2' or not w['overlaps_call']),'overlaps_call')
    if state=='S2':
        require(w['arrivals']>0,'arrivals')
        require(w['completed']>0,'completed')
    for k,alias in [('warm','warmed'),('queued','waiting'),('inflight','in_flight'),
                    ('request_count','arrivals'),('completion_count','completed')]:
        if k in w:require(type(w[k]) is type(w[alias]) and w[k]==w[alias],k)
    if 'plan_req_s' in w:
        require(number(w['plan_req_s']) and w['plan_req_s']==(w.get('level') if state=='S2' and not batch else 0),'plan_req_s')
    for k in ('accepted_req_s','completed_tok_s'):
        if k in w:require(nonneg(w[k]) and (w[k]>0)==(state=='S2'),k)
    for k in ('overload','background_task'):
        if k in w:require(w[k] is False,k)
    seconds=w['end']-w['start']
    require(number(w.get('duration_s')) and w['duration_s']>0 and abs(w['duration_s']-seconds)<=1e-6,'duration_s')
    for mask,component in [('NG','B')]+([('NGC','R')] if need_c else []):
        mk='mask_'+mask;vk='valid_'+mask+'_s';ck='coverage_'+mask;ek='eligible_'+component
        require(w.get(mk)==w['mask_N'],mk)
        valid=w.get(vk);coverage=w.get(ck)
        require(number(valid) and 0<valid<=seconds and valid>=.95*seconds,vk)
        require(number(coverage) and .95<=coverage<=1 and abs(coverage-valid/seconds)<=1e-6,ck)
        require(w.get(ek) is True,ek)
        for k in ('pass95_'+mask,'pass_'+mask,'candidate_'+component):
            if k in w:require(w[k] is True,k)
        k='negative_'+mask
        if k in w:require(w[k] is False,k)
        k='negative_s_'+mask
        if k in w:require(number(w[k]) and w[k]==0,k)
    if need_c:
        require(abs(w['valid_NG_s']-w['valid_NGC_s'])<=1e-6,'valid_NGC_s 同掩码')
    if 'valid_s' in w:
        require(number(w['valid_s']) and abs(w['valid_s']-w['valid_NG_s'])<=1e-6,'valid_s')
    if 'coverage' in w:
        require(number(w['coverage']) and .95<=w['coverage']<=1 and abs(w['coverage']-w['coverage_NG'])<=1e-6,'coverage')
    if 'passed95' in w:require(w['passed95'] is True,'passed95')

def agrees(item,k,value):
    if k in item and (not number(item[k]) or abs(item[k]-value)>1e-6):
        raise ValueError('功率不闭合 '+k)

def end_power(w,need_c,component):
    n=w['N_W'];g=w['G_W'];b=n-g
    if b<0:raise ValueError('负差 B_W')
    for k,v in [('B_W',b),('N_NG_W',n),('G_NG_W',g),('B_NG_W',b)]:
        agrees(w,k,v)
    # A direct B needs no C. A redundant R, however, must close on this very mask.
    if need_c or w.get('R_W') is not None or w.get('R_NGC_W') is not None:
        if w.get('mask_C')!=w['mask_N'] or w.get('mask_NGC')!=w['mask_N'] or not nonneg(w.get('C_W')) or w['C_W']>b:
            raise ValueError('C_W 或 mask_C 与差额不符')
        c=w['C_W'];residual=b-c
        for k,v in [('R_W',residual),('N_NGC_W',n),('G_NGC_W',g),('C_NGC_W',c),
                    ('B_NGC_W',b),('R_NGC_W',residual),('closure_W',0)]:
            agrees(w,k,v)
        if component=='R':return residual
        if need_c:
            if not nonneg(w.get('R_W')):raise ValueError('分项缺 R_W')
            return c+w['R_W']
    return b

def summary_checks(items,obs,ends,value,need_c):
    # Unqualified endpoint fields are only unambiguous for an absolute question.
    # Changes use from_*/to_* for endpoint evidence, value_W for the signed delta.
    summaries={}
    for end in ends:
        w=obs[end];b=w['N_W']-w['G_W']
        values=dict(N_W=w['N_W'],G_W=w['G_W'],B_W=b,N_NG_W=w['N_W'],G_NG_W=w['G_W'],B_NG_W=b)
        if need_c:
            c=w['C_W']
            values.update(C_W=c,R_W=b-c,N_NGC_W=w['N_W'],G_NGC_W=w['G_W'],B_NGC_W=b,
                          C_NGC_W=c,R_NGC_W=b-c,closure_W=0)
        status='state ready queue_empty in_flight waiting decoding arrivals completed warmed resident engine_loaded background_clean eligible_B valid_NG_s coverage_NG mask_NG duration_s raw_locator stable events_complete overlaps_call'.split()
        if need_c:status+='eligible_R valid_NGC_s coverage_NGC mask_NGC'.split()
        refs={k:w[k] for k in status}
        refs.update(host_id=w['host_id'],deployment=w.get('deployment_id'),deployment_id=w.get('deployment_id'),
                    rate=w.get('level'),coverage=w['coverage_NG'],passed95=True,queued=w['waiting'],
                    inflight=w['in_flight'],warm=w['warmed'],request_count=w['arrivals'],completion_count=w['completed'])
        summaries[end]=(values,refs)
    for item in items:
        agrees(item,'value_W',value)
        for end,(values,refs) in summaries.items():
            for prefix in ([end+'_',''] if len(ends)==1 else [end+'_']):
                for k,v in values.items():agrees(item,prefix+k,v)
                for k,v in refs.items():
                    key=prefix+k
                    if key not in item:continue
                    a=item[key]
                    if a!=v or type(a)!=type(v) and not (number(a) and number(v)):
                        raise ValueError('冗余端点证据冲突 '+key)
        if len(ends)==2:
            for k in 'NGB'+('CR' if need_c else ''):
                delta=summaries['to'][0][k+'_W']-summaries['from'][0][k+'_W']
                agrees(item,'delta'+k+'_W',delta)
                if k in 'BR':agrees(item,'cut'+k+'_W',-delta)
            for k in sorted(set(status+list(values)+['passed95']).intersection(item)):
                if any(item[k]!=v.get(k,refs.get(k)) for v,refs in summaries.values()):
                    raise ValueError('双端证据未区分起末 '+k)

def match(q,r,scope,reg):
    planning=scope=='planning'
    if not valid_config(r) or r.get('provenance')!='derived' or r.get('verified_NG') is not True:raise ValueError('非核实差额')
    for k in LINK:
        if not known(r.get(k)):raise ValueError('来源标识不完整')
    if q['count_unit']!='node' or q['unit']!='W/台' or q['boundary'] not in ('AC_input','DC_input'):raise ValueError('计数单位或计量边界')
    if any(not integer(q.get(k),1) for k in ['psu','installed_gpus','sockets']):raise ValueError('硬件计数')
    fields=conditions(q)
    if not planning:fields+=TIME
    if planning and any(k in q for k in TIME[1:]):raise ValueError('P 不借用标定')
    if not all(present(q.get(k)) for k in fields):raise ValueError('缺必要身份、时间或部署条件')
    if any(r.get(k)!=q.get(k) for k in fields) or any(q[k]!=r.get(k) for k in q if k not in META):raise ValueError('请求与签批证据冲突')
    if r.get('from_state')!=q.get('from_state') or any(r.get(k)!=q.get(k) for k in ('from_req_s','to_req_s','batch','from_batch','to_batch')):raise ValueError('缺负荷端点或范围不一致')
    if r.get('route') not in (('direct','split') if q['component']=='B' else ('residual',)):raise ValueError('路线不匹配')
    need_c=r['route']!='direct'
    if need_c and r.get('verified_C') is not True:raise ValueError('封装域未核实')
    src,obs,proof=bundle(r,reg,scope)
    # Any redundant identity carried by an observation or validation record is binding.
    context=set(BASE+DEP+LINK+OPT+TIME+LOAD+['target_id','component','route','from_state','to_state','from_req_s','to_req_s','batch','from_batch','to_batch','transfer_basis','record_id','verified_NG','verified_C','provenance'])
    def crosscheck(item,endpoint=False):
        mode='P' if planning else 'K'
        for k in ('mode','use_mode','usage_mode'):
            if k in item and item[k]!=mode:raise ValueError('信息模式冲突 '+k)
        for k in sorted(context.intersection(item)):
            if endpoint and k in DEP+LOAD and item.get('state')=='S0':continue
            if item[k]!=r.get(k) or type(item[k])!=type(r.get(k)) and not (number(item[k]) and number(r.get(k))):raise ValueError('冗余证据字段冲突 '+k)
        if item.get('scope',scope)!=scope:raise ValueError('审查范围冲突')
    for item in (r,src,obs,proof):crosscheck(item)
    if r.get('proof_hash')!=fingerprint([src,obs,proof]):raise ValueError('底表变更未复签')
    if not known(src.get('locator')) or any(src.get(k)!=r[k] for k in LINK[:3]):raise ValueError('来源或版本不匹配')
    if any(obs.get(k)!=r.get(k) for k in set(fields+LINK+OPT+['to_state','from_state'])-set(TIME[1:])):raise ValueError('证据映射不符')
    if obs.get('verified_NG') is not True or need_c and obs.get('verified_C') is not True or obs.get('provenance')!='derived':raise ValueError('底表未核实')
    if proof.get('host_id')!=r['host_id'] or proof.get('evidence_id')!=r['evidence_id'] or proof.get('target_id')!=r['target_id'] or proof.get('scope')!=scope:raise ValueError('审核范围不一致')
    if planning:
        if not known(proof.get('held_host')) or proof['held_host']==r['host_id'] or not known(proof.get('validation_key')):raise ValueError('缺独立迁移依据')
    else:
        if not known(q['host_id']) or not known(q['calibration_ref']) or not number(q['time_scale_s']) or q['time_scale_s']<=0:raise ValueError('标定主机或时间尺度不明')
        if any(proof.get(k)!=r.get(k) for k in ('policy','deployment_id','time_scale_s')):raise ValueError('非同机同部署同尺度标定')
        if not all(number(v) for v in (proof.get('start'),proof.get('end'),q['target_start'])) or not proof['start']<proof['end']<=q['target_start']:raise ValueError('标定未在目标前结束')
        for s in ('parent','reading'):
            keys=proof.get(s+'_ids')
            if not known(q['target_'+s]) or not isinstance(keys,list) or not keys or not all(map(known,keys)) or q['target_'+s] in keys:raise ValueError('标定与目标共享读数、父窗或时间未知')
    ends=['from','to'] if q.get('from_state') else ['to']
    vals=[];used=set()
    for end in ends:
        w=obs[end]; state=q[end+'_state'];crosscheck(w,True)
        if w['state']!=state or w['host_id']!=r['host_id'] or not known(w.get('reading_id')) or w['reading_id'] in used:raise ValueError('实测端点缺失或重复')
        if not all(number(w.get(k)) for k in ('start','end')) or not w['start']<w['end'] or end=='to' and len(ends)==2 and obs['from']['end']>w['start']:raise ValueError('端点时序冲突')
        if not integer(w.get('installed_measured'),1) or need_c and not integer(w.get('packages'),1):raise ValueError('非法实装数')
        if any(k in w and w[k]!=r.get(k) for k in BASE+LINK+OPT+(['policy'] if state=='S0' else DEP+LOAD)):raise ValueError('端点声明与来源冲突')
        if state=='S0' and any(w.get(k) is not None for k in DEP):raise ValueError('裸空闲端点仍绑定部署')
        if state!='S2' and w.get('level') is not None:raise ValueError('非运行端点含负荷')
        used.add(w['reading_id'])
        if not planning and (w['reading_id'] not in proof['reading_ids'] or w['parent_id'] not in proof['parent_ids'] or not proof['start']<=w['start']<w['end']<=proof['end']):raise ValueError('标定读数或时刻不一致')
        if state!='S0' and w.get('deployment_id')!=r['deployment_id']:raise ValueError('跨部署')
        if state=='S2' and (not number(w.get('level')) or w['level']!=q.get(end+'_req_s',q.get(end+'_batch',q.get('batch')))):raise ValueError('档位')
        if not known(w['mask_N']) or w['mask_G']!=w['mask_N'] or not all(nonneg(w.get(k)) for k in ['N_W','G_W']) or w['installed_measured']!=q['installed_gpus'] or w['all_feeds'] is not True:raise ValueError('NG 掩码或覆盖不足')
        audit_endpoint(w,state,need_c,r.get('service_mode')=='offline_batch')
        if need_c and w['packages']!=q['sockets']:raise ValueError('C 覆盖不足 packages')
        v=end_power(w,need_c,q['component'])
        agrees(w,'value_W',v)
        vals.append(v)
    value=vals[-1] if len(vals)==1 else vals[-1]-vals[0]
    if not number(r.get('value_W')):raise ValueError('缺少 value_W')
    summary_checks((r,obs,proof),obs,ends,value,need_c)

def grants(records,events,request,scope='planning',registry=None,reasons=None):
    """The caller must also require one match per route."""
    reg=registry or {}
    if scope not in ('local','planning') or not valid_config(request):return []
    matches=[];notes=reasons if reasons is not None else []
    ids={r.get('record_id') for r in records if isinstance(r,dict) and known(r.get('record_id')) and r.get('target_id')==request.get('target_id')}
    for i in sorted(ids):
        try:
            r=unique(records,'record_id',i)
            history=[e for e in events if e.get('scope')==scope and e.get('record_id')==i]
            if not history or not all(integer(e.get('revision'),1) for e in history):raise ValueError('未审批或修订号无效')
            rev=max(e['revision'] for e in history)
            latest={fingerprint(e):e for e in history if e['revision']==rev}
            if len(latest)!=1:raise ValueError('同版冲突')
            e=next(iter(latest.values()))
            if e.get('status')!='approved' or not known(e.get('reviewer')) or e.get('fingerprint')!=fingerprint(r):raise ValueError('未批准、已撤销或指纹失效')
            match(request,r,scope,reg)
            matches.append(r)
        except (ValueError,KeyError,TypeError,AttributeError,OverflowError) as exc:
            notes.append(str(exc))
    return matches

def route_choices(hits,notes):
    choices={}
    for route in ('direct','split','residual'):
        sub=[r for r in hits if r['route']==route]
        if len(sub)==1:choices[route]=sub[0]
        if len(sub)>1:notes.append('多个有效候选 '+route)
    return choices

def coverage(target_ids,records,events,requests,scope='planning',registry=None):
    targets=set(target_ids)
    covered=set()
    for q in requests:
        if q['target_id'] not in targets:continue
        choices=route_choices(grants(records,events,q,scope,registry),[])
        if choices and (not q.get('route') or q['route'] in choices):covered.add(q['target_id'])
    return dict(denominator=len(targets),covered=len(covered),rejected=len(targets-covered))
