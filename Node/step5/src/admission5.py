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
        for k in context.intersection(item):
            if endpoint and k in DEP+LOAD and item.get('state')=='S0':continue
            if item[k]!=r.get(k) or type(item[k])!=type(r.get(k)) and not (number(item[k]) and number(r.get(k))):raise ValueError('冗余证据字段冲突 '+k)
        if item.get('scope',scope)!=scope:raise ValueError('审查范围冲突')
    crosscheck(obs);crosscheck(proof)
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
        b=w['N_W']-w['G_W']
        if b<0:raise ValueError('负差')
        if need_c:
            if w['mask_C']!=w['mask_N'] or w['packages']!=q['sockets'] or not nonneg(w.get('C_W')) or w['C_W']>b:raise ValueError('C 覆盖不足')
            residual=b-w['C_W']
            if q['component']=='R':b=residual
            else:
                if not nonneg(w.get('R_W')) or abs(w['R_W']-residual)>1e-6:raise ValueError('C+R 闭合失败')
                b=w['C_W']+w['R_W']
        vals.append(b)
    value=vals[-1] if len(vals)==1 else vals[-1]-vals[0]
    if not number(r.get('value_W')) or abs(r['value_W']-value)>1e-6:raise ValueError('值与有效端点不符')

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

def coverage(target_ids,records,events,requests,scope='planning',registry=None):
    targets=set(target_ids)
    covered={q['target_id'] for q in requests if q['target_id'] in targets and len(grants(records,events,q,scope,registry))==1}
    return dict(denominator=len(targets),covered=len(covered),rejected=len(targets-covered))
