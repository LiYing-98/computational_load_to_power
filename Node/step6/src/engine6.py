"""Unit-safe node arithmetic with no write access to any upstream registry.

solve() is the common in-memory, CLI and batch entry. Inputs do not confer rights.
Exact decimal arithmetic is kept until serialization, including epoch seconds.
"""
import csv
from decimal import Decimal
from fractions import Fraction as F
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
WINDOWS = 'Node/step5/evidence/bw_windows.csv'
WINDOWS_SHA = 'c219726ca62091510ba89cfc758ffc2ebcbfc85aa750efb5cf2d71c7c3bc0c48'
IDENTITY = ('host_id','deployment_id','state','version','source_id','family_id','window_id',
            'model_id','gpu_model','engine_version','policy','TP','instances','precision',
            'boundary','start_s','end_s','duration_s','session_id','service_mode',
            'time_scale_s','reference_window_id','target_window_id','prediction_key','contract',
            'level','model','strategy','mask_id','policy_id','source_version','engine','precision_id')
EPS = F(1, 10**6)
MISSING = ('','?','unknown','n/a','na','none','null','-','未知','不明','待核')
PERCENT95 = F(95, 100)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def known(x):
    return isinstance(x,str) and x.strip().casefold() not in MISSING and x==x.strip()


def number(x, key, *, signed=False, positive=False):
    require(type(x) in (int,float,F,Decimal), f'{key} 需要数值，不能用布尔值或字符串')
    if isinstance(x, Decimal):
        require(x.is_finite() and abs(x.adjusted()) <= 325, f'{key} 数值超界')
    require(math.isfinite(x), f'{key} 不是有限数')
    value = F(str(x)) if type(x) is float else F(x)
    if positive:
        require(value > 0, f'{key} 必须为正')
    elif not signed:
        require(value >= 0, f'{key} 不能为负')
    return value


def get(d, key, **kw):
    return number(d[key], key, **kw) if d.get(key) is not None else None


def count(d,k):
    n=d.get(k)
    require(type(n) is int and n>=0, f'{k} 必须为非负整数')
    return n


def cards(v,k):
    require(type(v) is list and len(v)>0 and all(known(a) for a in v), f'{k} 缺少物理卡号')
    require(len(v)==len(set(v)),f'{k} 重复计卡')
    return set(v)


def active_only_model(*parts):
    restricted=False
    for part in parts:
        require(part.get('model_scope','all') in ('active','all')
                and type(part.get('active_only',False)) is bool,'模型作用域声明无效')
        restricted |= part.get('model_scope')=='active' or part.get('active_only') is True
    return restricted


def equal(d,key,value):
    if d.get(key) is not None:
        require(value is not None and abs(get(d,key,signed=True)-value)<=EPS, f'{key} 与同口径重算值不符')


def dto(v):
    if isinstance(v, (F,Decimal)):
        v=float(v)
    if type(v) is float:
        require(math.isfinite(v), '结果非有限数')
    if isinstance(v,dict):
        return {k:dto(t) for k,t in v.items()}
    if isinstance(v,list):
        return [dto(t) for t in v]
    return v


def watts(d):
    """Named fields only; a card ID ending in _kW is still a card ID."""
    require(isinstance(d,dict) and all(isinstance(k,str) for k in d), '应为字段对象')
    q=dict(d)
    for k,v in d.items():
        if k.endswith('_kW') or k=='kW':
            dest=k[:-2]+'W'
            if v is None:
                del q[k]
                q.setdefault(dest,None)
                continue
            require(dest not in d, '不得为同一字段重复声明功率单位 '+k)
            if k in ('idle_kW','idle_ref_kW'):
                require(isinstance(v,dict),k+' 须逐卡')
                q[dest]={i:1000*number(z,k) for i,z in v.items()}
            else:
                q[dest]=1000*number(v,k,signed=True)
            del q[k]
    return q


def same_scope(*parts):
    for k in IDENTITY:
        values=[d[k] for d in parts if k in d]
        for v in values:
            if k in ('start_s','end_s','duration_s','time_scale_s','TP','instances'):
                number(v,k,signed=k in ('start_s','end_s'),positive=k not in ('start_s','end_s'))
            else:
                require(known(v), f'{k} 身份或范围未知')
            require(v==values[0],f'{k} 声明跨主机、部署、窗口或来源')
    installed=None
    for k in ('installed_ids','active_gpu_ids','gpu_ids'):
        values=[cards(d[k],k) for d in parts if k in d]
        require(all(v==values[0] for v in values),f'{k} 与其他声明冲突')
        if values and k=='installed_ids':
            installed=values[0]
        elif installed is not None and values:
            require(values[0]<=installed,k+' 不在已声明的实装集合内')


SELF_GRANTS=('request_formal','formal','approved','can_plan','can_use_calibration',
             'can_validate_node','observed_event','independently_validated','can_compute_B',
             'can_compute_R','can_delta_B','can_delta_R','can_connect_gpu','authorized')


def permissions(d):
    for k in SELF_GRANTS:
        if k in d:
            require(d[k] is False,k+' 不能由调用者授予，当前无正式整机登记或动作')
    for k in ('approval','authorization'):
        if k in d:
            require(d[k] in ('none','scenario'), '审批不可由请求声明，撤销或异机记录无效')
    if 'real_approvals' in d:
        require(count(d,'real_approvals')==0,'真实审批登记不接受外部写入')
    if 'evidence' in d:
        ev=d['evidence']
        require(type(ev) is list and all(isinstance(v,dict) and known(v.get('evidence_id')) for v in ev),
                '证据键缺失')
        require(len({v['evidence_id'] for v in ev})==len(ev),'重复证据键')
        for v in ev:
            require(v.get('status')=='scenario' and v.get('revoked',False) is False,
                    '撤销、未核验或自报审批的证据不可用')
            require(set(v)<=set(IDENTITY)|{'evidence_id','status','revoked'},'证据只允许身份和情景声明')
            same_scope(v,d)
    if 'revoked' in d:
        require(d['revoked'] is False,'拒绝已撤销证据')


COUNTS=('opening','requests','accepted','rejected','failed','completed','closing')
ALIASES={'request_count':'requests','new_accepts':'accepted','completion_count':'completed',
         'rejection_count':'rejected','in_flight_start':'opening','in_flight_end':'closing',
         'peak_in_flight':'peak','in_flight_peak':'peak','peak_queue':'queued_peak'}
SERVICE_KEYS=set(COUNTS)|set(ALIASES)|{'peak','queued_peak','decoding_peak','in_flight','queued'}
NODE_BOUNDARIES=('AC_input','DC_input','BMC_IPMI','IPMI','wall_AC','assumed_input')


def evidence(*parts,shared=True):
    """Cross-object duplicate and identity checks after local permissions()."""
    records=[v for p in parts for v in p.get('evidence',[])]
    require(len({v['evidence_id'] for v in records})==len(records),'跨对象重复证据键')
    if shared:
        same_scope(*parts,*records)
    return records


def counters(*parts,required=False):
    combined={}
    for part in parts:
        for k in SERVICE_KEYS.intersection(part):
            value=count(part,k)
            canonical=ALIASES.get(k,k)
            require(combined.setdefault(canonical,value)==value,k+' 同窗计数或别名冲突')
    if required or set(combined)-{'queued','in_flight'}:
        service(combined)
    if any(p.get('state')=='S1' for p in parts):
        require(not any(combined.values()) and all(p.get('queue_empty',True) is True for p in parts),
                '驻留待机不可有业务或在途')


def service(d):
    x={k:count(d,k) for k in COUNTS}
    require(x['accepted']+x['rejected']==x['requests'],'requests 与 accepted+rejected 不闭合')
    stock=x['opening']+x['accepted']
    require(stock-x['completed']-x['failed']==x['closing'],'closing 与期初、接纳、完成、失败不闭合')
    lo=max(x['opening'],x['closing'],int(x['accepted']>0))
    peak=count(d,'peak') if 'peak' in d else stock
    require(lo<=peak<=stock,'peak 不容纳起末库存或超过累计可用请求')
    for k in ('queued_peak','decoding_peak','in_flight','queued'):
        if k in d:
            require(count(d,k)<=peak,f'{k} 超过总在途峰值或累计可用请求')
    if 'queued' in d and 'queued_peak' in d:
        require(d['queued']<=d['queued_peak'],'排队量超过峰值')
    return x


MEASURE_KEYS={'ready','stable','resident','warm','engine_loaded','events_complete',
              'background_clean','eligible','eligible_B','eligible_R','overload','all_feeds',
              'verified_NG','verified_C','queued','queue_empty','passed95'}


def measurement_claims(*parts):
    merged={}
    for item in parts:
        for k,v in item.items():
            if k in ('start_s','end_s','duration_s'):
                v=number(v,k,signed=k!='duration_s',positive=k=='duration_s')
            elif k in MEASURE_KEYS or k.startswith(('mask_','valid_','coverage_','negative_','pass_','pass95_')):
                if k.startswith(('valid_','coverage_','negative_s_')) and v is not None:
                    v=number(v,k)
            else:
                continue
            require(k not in merged or (merged[k]==v and type(v) is type(merged[k])),k+' 冗余声明冲突')
            merged[k]=v
    return merged


def support(d, require_c=True):
    """Check claims about one aggregate. No inference of a missing timestamp."""
    duration=get(d,'duration_s',positive=True)
    if 'start_s' in d or 'end_s' in d:
        width=number(d.get('end_s'),'end_s',signed=True)-number(d.get('start_s'),'start_s',signed=True)
        require(width>0 and duration in (None,width),'窗口时刻或时长冲突')
        duration=width
    for key in ('eligible','eligible_B','eligible_R','passed95','all_feeds','verified_NG','verified_C',
                'ready','stable','resident','warm','engine_loaded','events_complete','background_clean'):
        if key in d:
            if not require_c and key in ('eligible_R','verified_C') and d[key] is False:
                continue
            require(d[key] is True,'无效资格或状态 '+key)
    if 'overload' in d:
        require(d['overload'] is False,'非稳定负荷')
    if 'queue_empty' in d:
        require(type(d['queue_empty']) is bool and ('queued' not in d or d['queue_empty']==(count(d,'queued')==0)),
                'queue_empty 与队列矛盾')
    masks=['NG']
    if require_c or d.get('eligible_R') is True:
        masks.append('NGC')
        require(d.get('verified_C',True) is True,'C 未通过核验，不能声明分项合格')
    else:
        # Direct B does not need CPU coverage. A reported optional statistic
        # must still respect the physical range, including zero for absent C.
        valid=get(d,'valid_NGC_s')
        rate=get(d,'coverage_NGC')
        require(valid is None or duration is None or valid<=duration,'NGC 有效秒超过窗口')
        require(rate is None or rate<=1,'NGC 覆盖率越界')
        if None not in (valid,rate,duration):
            require(abs(rate-valid/duration)<=F(1,10**9),'NGC 覆盖率和有效秒不符')
    for mask in masks:
        for k in ('pass_'+mask,'pass95_'+mask):
            if k in d:
                require(d[k] is True, k+' 不通过')
        if 'negative_'+mask in d:
            require(d['negative_'+mask] is False,'出现负差 '+mask)
        if 'negative_s_'+mask in d:
            require(get(d,'negative_s_'+mask)==0,'存在负差时长 '+mask)
        valid=get(d,'valid_'+mask+'_s')
        rate=get(d,'coverage_'+mask)
        if valid is not None:
            require(duration is not None and PERCENT95*duration<=valid<=duration,mask+' 有效秒不达95%或缺时长')
            if rate is not None:
                require(abs(rate-valid/duration)<=F(1,10**9),mask+' 覆盖率和有效秒不符')
        if rate is not None:
            require(PERCENT95<=rate<=1,mask+' 覆盖率不达95%或越界')
    fields=['mask_id','mask_N','mask_G','mask_NG']+(['mask_C','mask_NGC'] if 'NGC' in masks else [])
    keys=[d[k]for k in fields if k in d]
    require(all(known(k) and k==keys[0] for k in keys),'同一算式混用不同计量交集')
    # Optional NGC statistics are not a CPU qualification requirement, but
    # they still describe a subset of NG. mask_id alone does not bind both.
    same=('NGC' in masks or
          ('mask_NG' in d and 'mask_NGC' in d and d['mask_NG']==d['mask_NGC']))
    ng,ngc=get(d,'valid_NG_s'),get(d,'valid_NGC_s')
    rate_ng,rate_ngc=get(d,'coverage_NG'),get(d,'coverage_NGC')
    for parent,child,label in ((ng,ngc,'有效秒'),(rate_ng,rate_ngc,'覆盖率')):
        if parent is not None and child is not None:
            require(child<=parent,'NGC '+label+'不能超过同窗 NG')
            require(not same or parent==child,'同一计量交集的 NG、NGC '+label+'必须相等')
    if duration is not None:
        # Only comparisons involving conversion to a fraction of the window
        # use a tolerance. Do not round or infer missing duration or seconds.
        tol=F(1,10**9)
        for parent,child in ((None if ng is None else ng/duration,rate_ngc),
                             (rate_ng,None if ngc is None else ngc/duration)):
            if parent is not None and child is not None:
                require(child-parent<=tol,'同窗 NGC 有效范围超过 NG（有效秒与覆盖率）')
                require(not same or abs(child-parent)<=tol,
                        '同一计量交集的 NG、NGC 有效秒与覆盖率不符')


def non_gpu(q):
    requested=q.get('route')
    require(requested in (None,'direct','split'),'仅接受 direct 或 split 单一路线')
    b,c,r=[get(q,k+'_W') for k in 'BCR']
    if c is not None and r is not None:
        equal(q,'B_W',c+r)
        if requested=='split' or (requested is None and b is None):
            return c+r, c, r, 'split'
    if requested=='split':
        require(c is not None and r is not None,'指定分项需同时提供 C 和 R')
    if requested=='direct':
        require(b is not None,'指定直接路线需提供 B')
    if b is not None:
        for v in [c,r]:
            require(v is None or v<=b+EPS,'分项超过 B')
        return b,c,r,'direct'
    return None,c,r,'incomplete'


def check_powers(d,n,g,b,c,r):
    vals={'N':n,'G':g,'B':b,'C':c,'R':r}
    for k,v in vals.items():
        if d.get(k+'_W') is not None:
            u=get(d,k+'_W')
            if v is not None:
                equal(d,k+'_W',v)
            else:
                vals[k]=u
    if vals['C'] is not None and vals['R'] is not None:
        total=vals['C']+vals['R']
        require(vals['B'] is None or abs(vals['B']-total)<=EPS, 'B 与 C+R 不闭合')
        vals['B']=total if vals['B'] is None else vals['B']
    if vals['N'] is not None and vals['G'] is not None:
        rem=vals['N']-vals['G']
        require(rem>=-EPS and (vals['B'] is None or abs(vals['B']-rem)<=EPS),'N 与 G+B 不闭合')
        if vals['B'] is None:
            vals['B']=rem
    for k in 'CR':
        require(vals['B'] is None or vals[k] is None or vals[k]<=vals['B']+EPS,k+' 不得超过 B')
    if vals['N'] is not None:
        lower_b=max(vals[k] or 0 for k in 'BCR')
        require((vals['G'] or 0)+lower_b<=vals['N']+EPS,'已知分项超过整机功率')
    for mask in ('NG','NGC'):
        for k,v in vals.items():
            if mask=='NG' and k in 'CR':
                continue
            equal(d,k+'_'+mask+'_W',v)
    equal(d,'closure_W',0)
    return vals


def joint_powers(parts,n,g,b,c=None,r=None):
    # Auxiliary declarations constrain a common accounting identity. Never use
    # them as a substitute for an unprovided prediction or primary input.
    merged={}
    for item in parts:
        for k in 'NGBCR':
            for mask in ('','_NG','_NGC'):
                key=k+mask+'_W'
                if item.get(key) is not None:
                    v=get(item,key)
                    require(abs(merged.setdefault(k+'_W',v)-v)<=EPS,key+' 同口径声明冲突')
        equal(item,'closure_W',0)
    checked=check_powers(merged,n,g,b,c,r)
    for item in parts:
        check_powers(item,**{k.lower():v for k,v in checked.items()})
    return checked


def rates(parts,rho):
    """Planning rate is never inferred from observed arrivals or completions."""
    values={}
    for item in parts:
        for key in ('plan_req_s','capacity_req_s','accepted_req_s','completed_req_s','completed_tok_s'):
            v=get(item,key,positive=key=='capacity_req_s')
            if v is not None:
                require(values.setdefault(key,v)==v,key+' 跨记录冲突')
        if 'capacity_source' in item:
            src=item['capacity_source']
            require(known(src) and values.setdefault('capacity_source',src)==src,'容量来源缺失或冲突')
    if 'plan_req_s' in values and rho is not None:
        require((values['plan_req_s']==0)==(rho==0),'计划率与相对需求零值矛盾')
        if 'capacity_req_s' in values:
            require('capacity_source' in values,'计划率换算缺少容量来源')
            require(abs(values['plan_req_s']/values['capacity_req_s']-rho)<=F(1,10**10),
                    '计划率与容量不能还原相对需求')


def direction(lo,hi):
    return 'increase' if lo>0 else 'decrease' if hi<0 else 'uncertain'


def answer(status,source,formula,reason='',info_mode='P',**values):
    return dict(status=status,kind=status,info_mode=info_mode,source=source,formula=formula,
                reason=reason,**values)


def supplement(q,gpu):
    """Either predict from an artifact/frozen key, or use a declared group."""
    if 'anchor' not in q:
        return gpu
    require('gpu' not in q,'只能指定一个 GPU 来源')
    from anchor6 import predict
    anchor=q['anchor']
    require(isinstance(anchor,dict),'anchor 应为对象')
    p=predict(dto(anchor))
    require(isinstance(p,dict),'工件返回格式错误')
    group=q.get('scope','all')
    ids=q.get('installed_ids') if group=='all' else q.get('active_gpu_ids')
    if group=='all' and ids is not None and q.get('active_gpu_ids') is not None:
        require(cards(ids,'实装卡')==cards(q['active_gpu_ids'],'参与卡'),
                '冻结工件只预测参与组，存在闲卡时须用 active 并逐卡申报')
    same_scope(q,p)
    if p.get('gpu_count') is not None and ids is not None:
        require(count(p,'gpu_count')==len(cards(ids,'物理卡')),'部署冻结卡数与声明组不符')
    p=dict(p,scope=group,**{k:q[k] for k in ('host_id','deployment_id') if k in q})
    if ids is not None:
        p['gpu_ids']=ids
    return p

def node_bounds(parts,checked,g_floor=0):
    """Intersect same-window accounting constraints without promoting a summary.

    Test existence separately from the requested sensitivity ranges. A known G
    in its declared range fixes G for this check, not for the rectangular sweep.
    """
    q=parts[0]
    bounds={}
    for name in ('B','G'):
        keys=(name+'_lo_W',name+'_hi_W')
        primary=[get(q,k) for k in keys]
        require((primary[0] is None)==(primary[1] is None),name+' 区间缺端点或反序')
        intervals={}
        for part in parts:
            for k in keys:
                val=get(part,k)
                if val is not None:
                    require(intervals.setdefault(k,val)==val,k+' 同窗声明冲突')
        lo,hi=[intervals.get(k) for k in keys]
        if intervals:
            require(lo is not None and hi is not None and lo<=hi,name+' 区间缺端点或反序')
        bounds[name]=lo,hi
    (blo,bhi),(glo,ghi)=bounds['B'],bounds['G']
    minimum=max(checked['C'] or 0,checked['R'] or 0,blo or 0)
    require(bhi is None or minimum<=bhi,'同窗分项超过 B 区间上界')
    b,g,n=checked['B'],checked['G'],checked['N']
    # Missing idle cards cannot reduce a mapped group's already known draw.
    require((g is None or g+EPS>=g_floor) and (ghi is None or ghi+EPS>=g_floor),
            '整机 G 不能低于已知卡组功率合计')
    for name,v in (('B',b),('G',g)):
        lo,hi=bounds[name]
        require(v is None or lo is None or lo<=v<=hi,name+' 声明值超出区间')
    if n is not None:
        low_b=b if b is not None else minimum
        low_g=g if g is not None else max(glo or 0,g_floor)
        high_b=b if b is not None else bhi
        high_g=g if g is not None else ghi
        require(low_b+low_g<=n+EPS and
                (high_b is None or high_g is None or n<=high_b+high_g+EPS),
                '声明 N 与同窗 G、B 和非负分项无可行交集')
    return tuple(get(q,k) for k in ('B_lo_W','B_hi_W','G_lo_W','G_hi_W'))


def node(q):
    # Only declarations on the primary object can supply the requested route.
    # Preserve their explicit aliases for the subsequent cross-object check.
    for name in 'NGBCR':
        for mask in ('NG','NGC'):
            alias=name+'_'+mask+'_W'
            if q.get(name+'_W') is None and q.get(alias) is not None:
                q[name+'_W']=get(q,alias)
    require(q.get('state') in ('S0','S1','S2',None),'状态未知')
    require(q.get('info_mode')!='K','K 只保留同机标定区间对照')
    standby=q.get('state') in ('S0','S1')
    if standby:
        require(not ('anchor' in q or 'gpu' in q),'S0/S1 不得使用运行态负荷模型')
    if 'gpu' in q:
        require(isinstance(q['gpu'],dict),'gpu 需要对象')
        require(not {'summary','service','groups','gpu','anchor','calibration'}.intersection(q['gpu']),
                'gpu 不支持嵌套预测、标定、汇总或业务对象，请在主对象声明')
    direct=not ('gpu' in q or 'anchor' in q)
    gpu=supplement(q,watts(q.get('gpu',{})))
    summary=watts(q.get('summary',{}))
    svc=watts(q.get('service',{}))
    inputs=[q,gpu,summary,svc]
    if 'anchor' in q:
        require(q.get('scope','all') in ('active','all'),'工件卡组作用域错误')
        for tag in ('method','pair_id','ref_id'):
            if tag in q:
                require(q[tag]==q['anchor'].get(tag),'外层与工件键冲突 '+tag)
    for tag in ('B_source','C_source','R_source'):
        if tag in q:
            require(known(q[tag]),tag+' 不是有效来源')
    for tag in ('count','hours'):
        if tag in q:
            count(q,tag) if tag=='count' else number(q[tag],tag)
    if 'n_on' in q or 'n_all' in q:
        raise ValueError('异构运行状态请使用 scale')
    if 'synthetic' in q:
        require(type(q['synthetic']) is bool,'synthetic 只能用布尔值')
    for tag in ('C_W','R_W','B_W','G_W','N_W','scope','prediction_key','level','support_status'):
        supplied=[d[tag] for d in inputs if d.get(tag) is not None]
        if tag.endswith('_W'):
            require(all(abs(number(v,tag)-number(supplied[0],tag))<=EPS for v in supplied),tag+' 跨声明数值矛盾')
        else:
            require(all(v==supplied[0] for v in supplied),tag+' 跨声明矛盾')
    for item in inputs:
        permissions(item)
        for k in item:
            if k.endswith(('_W','_Wh','_MWh')) and k not in {
                'reference_W','G_group_W','G_active_W','G_idle_W','idle_W','B_W','C_W','R_W',
                'N_W','G_W','N_NG_W','G_NG_W','B_NG_W','N_NGC_W','G_NGC_W','B_NGC_W','C_NGC_W',
                'R_NGC_W','B_lo_W','B_hi_W','G_lo_W','G_hi_W','closure_W',
                'measured_reference_power_W','P_ref_total_W','P_point_total_W','measured_target_power_W'
            }:
                raise ValueError('不支持的同窗功率字段 '+k)
        if item is not q and 'idle_W' in item:
            require('idle_W' in q and q['idle_W']==item['idle_W'],'idle_W 应在外层明确且与内层一致')
        if item is summary or item is svc:
            require(not any(isinstance(v,dict) and k!='idle_W' for k,v in item.items()),
                    '不支持在单窗汇总或业务记录内继续嵌套声明')
        for k in ('measured_reference_power_W','P_ref_total_W','P_point_total_W','k_power','measured_target_power_W'):
            require(k not in item,'禁止额外实测标签 '+k)
        for k in ('reference_W','G_group_W','G_active_W','G_idle_W'):
            if item.get(k) is not None:
                get(item,k,positive=k=='reference_W')
    if 'service' in q:
        require(all(k in svc for k in COUNTS),'service 缺少同窗主计数')
    counters(*inputs)
    records=evidence(*inputs)
    identity={k:v for item in inputs+records for k,v in item.items() if k in IDENTITY}
    merged=measurement_claims(*inputs,*records)
    support(merged,any(v is not None and (k in ('C_W','R_W') or k.endswith('_NGC_W'))
                       for item in inputs for k,v in item.items()))
    if 'boundary' in identity:
        require(identity['boundary'] in NODE_BOUNDARIES,
                '整机边界不明或非单台输入')
    if standby:
        node_bounds(inputs,joint_powers(inputs,None,None,None))
        return answer('partial','standby','N=G_idle+B_idle','待机需另有同状态整机或全卡依据，不能填零',G_W=None)
    installed=cards(q.get('installed_ids'),'installed_ids') if q.get('installed_ids') is not None else set()
    active=cards(q.get('active_gpu_ids'),'active_gpu_ids') if q.get('active_gpu_ids') is not None else set()
    require(not installed or active<=installed,'参与卡不在实装集合')
    scope='all' if direct else gpu.get('scope')
    require(scope in ('active','all',None),'scope 必须为 active 或 all')
    if active_only_model(*inputs) and scope=='all':
        covered=next((set(t['installed_ids']) for t in inputs if 'installed_ids' in t),None)
        actors=next((set(t['active_gpu_ids']) for t in inputs if 'active_gpu_ids' in t),None)
        require(actors is None or covered is None or actors==covered,'仅参与卡模型不能覆盖其余闲卡')
    if 'scope' in q:
        require(q['scope']==scope,'内外层作用域冲突')
    ids=cards(gpu['gpu_ids'],'gpu_ids') if gpu.get('gpu_ids') is not None else set()
    group=installed if scope=='all' else active
    if ids and group:
        require(ids==group,'GPU 组与外层卡号不符')
    for item in inputs:
        for k,num in [('installed_gpus',len(installed)),('active_gpus',len(active)),('gpu_count',len(ids or group))]:
            if item.get(k) is not None and num:
                require(count(item,k)==num,k+' 与物理卡组矛盾')
        if 'scope' in item:
            require(item['scope']==scope,'作用域声明冲突')
        if 'TP' in item and active:
            require(1<=count(item,'TP')<=len(active),'TP 与参与卡数不符')
    idle=q.get('idle_W',{})
    require(type(idle) is dict and all(known(k)for k in idle),'idle_W 必须按物理卡号给出')
    require(scope!='all' or not idle,'全卡已含闲卡，不允许重复')
    require(not (set(idle)&active) and (not installed or set(idle)<=installed),'闲卡混入参与卡或未实装卡')
    require(q.get('idle_state','S2_inactive') in ('S2_inactive','S2'),'闲卡状态不可与裸空闲或驻留混用')
    idle_values={i:number(v,'idle_W') for i,v in idle.items() if v is not None}
    idle_missing=sorted(installed-active-set(idle_values)) if scope=='active' else []
    inactive=sum(idle_values.values(),F(0))
    missing=[]
    if not installed or not active or not scope or (not direct and not ids):
        missing.append('实装、参与和模型卡组映射不完整')
    if not all(known(t.get(k)) for t in ([q] if direct else [q,gpu]) for k in ('host_id','deployment_id')):
        missing.append('主机或部署键缺失')
    if q.get('state')!='S2':
        missing.append('缺运行态 S2')
    aligned=not missing
    if idle_missing:
        missing.append('缺闲卡 '+','.join(idle_missing))
    # B and its components come from the request, never from the predicted GPU value.
    b,c,r,route=non_gpu(q)
    src={k:q.get(k+'_source','user_assumption') for k in 'BCR' if q.get(k+'_W') is not None}
    require(all(known(t) for t in src.values()),'分项来源不能空')
    source=gpu.get('source')
    mode='P'
    rho=k=ref=group_w=None
    extra={}
    if direct:
        require('k' not in q and 'reference_W' not in q,'比值需指定 GPU 作用域')
        group_w=get(q,'G_W')
        for item in inputs:
            require(all(item.get(tag) is None for tag in ('reference_W','k','rho','regime','reference_source')),
                    '直接全卡 G 与参考工况混用')
            require(item.get('source','assumption') in ('assumption','predicted'),
                    '直接 G 只接受事前假设或预测，实测参考需独立路径')
            if 'gpu_ids' in item:
                require(cards(item['gpu_ids'],'gpu_ids')==installed,'直接 G 必须覆盖全实装卡')
        label='declared_all_gpu'
        formula='G=G_all'
        if group_w is None:
            missing.append('缺模型或全卡 G')
    else:
        require(source in ('predicted','measured'),'reference_W 来源须为 predicted 或 measured')
        if source=='measured':
            require(q.get('info_mode')!='P','P 不可使用实测锚点')
        mode='X' if source=='measured' or gpu.get('info_mode')=='X' else 'P'
        label=('model:'+str(q['anchor'].get('method','artifact')) if 'anchor' in q
               else ('declared_prediction' if source=='predicted' else 'measured_reference'))
        require(not (mode=='X' and q.get('info_mode')=='P'),'历史输入不可标为 P')
        ref=get(gpu,'reference_W',positive=True)
        rho=get(gpu,'rho')
        rates(inputs+[q.get('anchor',{})],rho)
        k=get(gpu,'k',positive=True)
        regime=gpu.get('regime')
        status=gpu.get('support_status')
        if rho is None:
            missing.append('缺 ρ 或可信 Q_ref，仅能提供相对需求网格')
            extra['rho_grid']=[.1,.25,.5,.75,.9,1.]
        elif regime=='backlogged_reference':
            require(status in (None,'defined_reference_anchor','observed_neighbourhood'),
                    '充分供应点与支持状态矛盾')
            require(rho==1 and k in (None,1),'充分供应参考要求 ρ=k=1')
            k=F(1)
        elif regime=='variable_load':
            if rho==0:
                require(k is None,'ρ=0 应改用待机或空闲状态，禁止把 G 设零')
                missing.append('零需求须有独立待机或空闲功率依据')
            require(rho!=1,'ρ=1 应指定 backlogged_reference')
            if rho>1:
                missing.append('超出负荷域，容量缺口另列')
                extra['overload_ratio']=rho-1
            if 'reference_window_id' in identity:
                require(identity['reference_window_id']!=identity.get('target_window_id',identity.get('window_id')),
                        '同一窗不能声明两个负荷')
            if status!='observed_neighbourhood':
                missing.append('相对模型不支持该请求 '+str(status))
        else:
            require('anchor' in q and k is None,'未知需求模式')
            missing.append('工件未返回可用工况')
        if k is None:
            missing.append(gpu.get('reason') or '未取得功率比 k')
        if ref is None:
            missing.append('缺参考组绝对 W')
        for item in inputs:
            for k_mode in ('info_mode','usage_mode','use_mode'):
                if k_mode in item:
                    require(item[k_mode]==mode,'实际输入与信息模式冲突 '+k_mode)
            if item.get('reference_source') is not None:
                require(item['reference_source']==source,'reference_source 冲突')
            if 'source' in item and item is not gpu:
                require(item['source']==source,'GPU 参考来源冲突，分项来源请用 B_source 等字段')
            for name,v in [('k',k),('k_hat',k),('predicted_power_ratio',k),('rho',rho),('rho_request',rho),('relative_request_load',rho),('reference_W',ref)]:
                equal(item,name,v)
            for name,v in [('regime',regime),('support_status',status)]:
                if name in item:
                    require(item[name]==v,'重复声明冲突 '+name)
        supported=(rho is not None and 0<rho<=1 and
                   (regime=='backlogged_reference' or status=='observed_neighbourhood'))
        if not supported:
            k=None
        if supported and ref is not None and k is not None:
            group_w=ref*k
        formula='G=k×Gref'+(' + sum(G_idle)' if scope=='active' else '')
        extra.update({a:gpu.get(a)for a in ('prediction_key','support_status','warnings','model_id','gpu_model',
                                             'regime','level','gpu_count','transfer_status','pair_id','ref_id')})
        if 'anchor' in q:
            for key in ('ref_id','pair_id'):
                if key in q['anchor']:
                    extra[key]=q['anchor'][key]
        extra.update(method=gpu.get('method','declared'),reference_source=source,reference_W=ref,rho=rho,k=k,
                     transfer_status='not_yet_validated',uses_measured_reference=source=='measured')
    g=group_w+inactive if aligned and group_w is not None and not idle_missing else None
    n=g+b if g is not None and b is not None else None
    checked=joint_powers(inputs,n,g,b,c,r)
    known_group=(group_w or 0)+inactive if aligned and scope=='active' and idle_missing else 0
    blo,bhi,glo,ghi=node_bounds(inputs,checked,known_group)
    for item in inputs:
        equal(item,'G_group_W',group_w)
        if 'G_active_W' in item:
            require(scope=='active' or active==installed,'全组不能识别参与子组')
            equal(item,'G_active_W',group_w)
        if item.get('G_idle_W') is not None:
            require(scope=='active' and not idle_missing,'闲卡明细缺失或重复声明')
            equal(item,'G_idle_W',inactive)
    # Only the primary request supplies a new prediction or sensitivity sweep.
    if blo is not None:
        if c is not None and r is not None:
            require(blo<=c+r<=bhi,'固定 C+R 与给定 B 区间无交集')
            blo=bhi=c+r
        else:
            blo=max(blo,c or 0,r or 0)
            require(blo<=bhi,'非负分解与给定 B 区间无交集')
        if g is not None:
            extra.update(N_lo_W=g+blo,N_hi_W=g+bhi,range_basis='fixed_G')
        extra.update(B_lo_W=blo,B_hi_W=bhi)
    if glo is not None:
        extra.update(G_lo_W=glo,G_hi_W=ghi)
        if q.get('rectangular') is True and blo is not None and g is not None:
            extra.update(joint_lo_W=glo+blo,joint_hi_W=ghi+bhi)
    if b is None and blo is None:
        missing.append('缺 B 或同窗 C 与 R')
    formula+='; N=G+'+{'direct':'B','split':'(C+R)','incomplete':'B (parameter)'}[route]
    if n is not None and ('count' in q or 'hours' in q):
        m=count(q,'count') if 'count' in q else 1
        h=get(q,'hours')
        extra.update(count=m,power_kW=m*n/1000,energy_MWh=None if h is None else n*m*h/1000000)
    status='partial' if missing else ('conditional' if source=='measured' else 'scenario')
    if not aligned and group_w is not None:
        extra['unmapped_group_W']=group_w
    return answer(status,label,formula,'；'.join(dict.fromkeys(missing)),mode,N_W=n,G_W=g,B_W=b,C_W=c,R_W=r,
                  G_group_W=group_w if aligned else None,
                  G_idle_known_W=inactive if idle_values else None,
                  idle_missing=idle_missing,missing=missing,scope=scope,route=route,
                  boundary=identity.get('boundary','unspecified_scenario'),component_sources=src,
                  installed_ids=sorted(installed),active_gpu_ids=sorted(active),
                  host_id=q.get('host_id'),deployment_id=q.get('deployment_id'),**extra)

def decompose(q):
    n0,g0,b0,c0,r0=[get(q,k+'0_W') for k in 'NGBCR']
    dc,dr=[number(q.get(k),k,signed=True) for k in ('dC_W','dR_W')]
    g=get(q,'G_W')
    if n0 is not None and g0 is not None:
        calc=n0-g0
        require(calc>=0 and b0 in (None,calc),'基准 N0−G0 与 B0 矛盾')
        b0=calc
    if c0 is not None and r0 is not None:
        require(b0 in (None,c0+r0),'基准分项不闭合')
        b0=c0+r0
    formula='B=B0+ΔC+ΔR; N=G+B'
    # Even without G0, N0 caps any feasible B0. Check partial declarations
    # before returning, but never treat a lower bound as an observed split.
    lower=max(0,-dc)+max(0,-dr)
    if b0 is None:
        # Endpoint declarations constrain feasibility even if the initial total
        # cannot be supplied. Do not promote them to a new baseline or forecast.
        c=None if c0 is None else c0+dc
        r=None if r0 is None else r0+dr
        declared=joint_powers([q],None,g,None,c,r)
        required=F(0)
        for end,delta in ((declared['C'],dc),(declared['R'],dr)):
            if end is None:
                required+=max(0,-delta)
            else:
                require(end>=0 and end>=delta,'实际分解产生负初值或负终值')
                required+=end-delta
        if declared['B'] is not None:
            implied=declared['B']-dc-dr
            require(implied>=required,'声明的终点 B 无法容纳初值与分项变化')
            required=implied
        if declared['N'] is not None:
            require(required+dc+dr+(declared['G'] or 0)<=declared['N']+EPS,
                    '终点整机功率不足以容纳分项')
        require(n0 is None or required<=n0,'基准 N0 无法容纳分项非负初值与下降量')
        return answer('partial','assumption',formula,'缺 B0 或可还原的基准分项',G_W=g)
    require(n0 is None or b0<=n0,'基准 B0 超过 N0，隐含 G0 为负')
    require(lower<=b0,'基准不能容纳两分项各自下降量')
    c=r=None
    if c0 is not None or r0 is not None:
        if c0 is None:
            c0=b0-r0
        if r0 is None:
            r0=b0-c0
        c,r=c0+dc,r0+dr
        require(min(c0,r0,c,r)>=0,'实际分解产生负初值或负终值')
    b=b0+dc+dr
    n=None if g is None else g+b
    check_powers(q,n,g,b,c,r)
    require(c is not None or (q.get('C_W') is None and q.get('R_W') is None),
            '缺基准分配不可指定唯一终点分项')
    return answer('scenario' if n is not None else 'partial','assumption',formula,'' if n is not None else '缺全卡 G',
                  N_W=n,G_W=g,B_W=b,C_W=c,R_W=r,min_B0_W=lower,known_split=c is not None)


# Calibration metadata is a closed interface. Only evidence has a record
# schema below summary/service. Do not silently flatten a third window.
WINDOW_KEYS=(set(IDENTITY)|set(SELF_GRANTS)|SERVICE_KEYS|MEASURE_KEYS|
             {'approval','authorization','real_approvals','evidence','revoked','installed_ids',
              'active_gpu_ids','gpu_ids','mask_N','mask_G','mask_C','mask_NG','mask_NGC'}|
             {p.format(m) for m in ('NG','NGC') for p in
              ('valid_{}_s','coverage_{}','negative_{}','negative_s_{}','pass_{}','pass95_{}')})
CAL_KEYS=(WINDOW_KEYS|{'parent_ids','reading_ids','closure_W'}|
          {k+tail+'_W' for k in 'NGBCR' for tail in ('','_ref','_NGC')}|
          {k+'_NG_W' for k in 'NGB'})
TARGET_KEYS=(WINDOW_KEYS|{'target_start_s','target_end_s'}|
             {'target_'+k+tail for k in ('parent','reading') for tail in ('','_ids')})


def window_fields(part,allowed,label):
    permissions(part)
    for key in part:
        require(key in allowed,label+' 不支持字段或嵌套声明 '+key)


def calibration(q):
    c=watts(q['calibration'])
    svc=watts(c.get('service',{}))
    summary=watts(c.get('summary',{}))
    target_svc=watts(q.get('service',{}))
    window=(c,svc,summary)
    goal=(q,target_svc)
    window_fields(c,CAL_KEYS|{'service','summary'},'calibration')
    window_fields(svc,CAL_KEYS,'calibration.service')
    window_fields(summary,CAL_KEYS,'calibration.summary')
    window_fields(target_svc,TARGET_KEYS,'service')
    records=evidence(*window)
    target_records=evidence(*goal)
    evidence(*goal,*window,shared=False)
    counters(*window,required='service' in c)
    require(c.get('boundary') in NODE_BOUNDARIES,'标定需已知单机输入边界')
    for k in ('host_id','deployment_id','policy','boundary','version','time_scale_s'):
        require(k in q and k in c,'标定缺 '+k)
    deployment=('host_id','deployment_id','policy','boundary','version','time_scale_s','model_id',
                'gpu_model','precision','TP','instances','engine_version','installed_ids','active_gpu_ids')
    deployment+=('model','engine','precision_id','policy_id','strategy','gpu_ids','source_version')
    # Compare deployment fields across windows, never masks, rates or clocks.
    same_scope(*[{k:p[k] for k in deployment if k in p}
                 for p in (*window,*goal,*records,*target_records)])
    t0=number(c.get('start_s'),'calibration.start_s',signed=True)
    t1=number(c.get('end_s'),'calibration.end_s',signed=True)
    ts=number(q.get('target_start_s'),'target_start_s',signed=True)
    require(t0<t1<=ts,'标定须严格在目标前完成')
    for p in (*goal,*target_records):
        for key in ('target_start_s','start_s'):
            if key in p:
                require(get(p,key,signed=True)==ts,'目标开始时刻冲突')
    ends=[get(p,key,signed=True) for p in (*goal,*target_records)
          for key in ('target_end_s','end_s') if key in p]
    goal_claims=measurement_claims(*goal,*target_records)
    if ends:
        require(all(e is not None and e==ends[0] and e>ts for e in ends),'目标结束时刻冲突')
        goal_claims.update(start_s=ts,end_s=ends[0])
    support(goal_claims,require_c=False)
    cal_ids={p[k] for p in (*window,*records) for k in ('window_id','reference_window_id') if k in p}
    goal_ids={p[k] for p in (*goal,*target_records) for k in ('window_id','target_window_id') if k in p}
    cal_ids.update(p['reference_window_id'] for p in (*goal,*target_records) if 'reference_window_id' in p)
    goal_ids.update(p['target_window_id'] for p in (*window,*records) if 'target_window_id' in p)
    require(len(cal_ids)<=1 and len(goal_ids)<=1 and cal_ids.isdisjoint(goal_ids),
            '标定与目标同窗或窗口编号矛盾')
    for k in ('parent','reading'):
        target=q.get('target_'+k)
        targets=cards(q.get('target_'+k+'_ids',[target]),'target_'+k+'_ids')
        ref_ids=cards(c.get(k+'_ids'),k+'_ids')
        require(known(target) and target in targets and targets.isdisjoint(ref_ids),
                '标定共享 '+k+' 或身份不全')
        for part in (svc,summary):
            if k+'_ids' in part:
                require(cards(part[k+'_ids'],k+'_ids')==ref_ids,'标定窗 '+k+' 来源声明冲突')
        if 'target_'+k+'_ids' in target_svc:
            require(cards(target_svc['target_'+k+'_ids'],k)==targets,'目标窗 '+k+' 来源声明冲突')
        require(target_svc.get('target_'+k,target)==target,'目标窗 '+k+' 来源冲突')
    for k in ('N_ref_W','G_ref_W'):
        require(k in c and q.get(k) is not None,'标定缺少可追溯实测 '+k)
        equal(c,k,get(q,k))
        require(c[k] is not None,'标定缺值 '+k)
    bounds=[{k+'_W':item[k+'_ref_W'] for k in 'NGBCR' if k+'_ref_W' in item} for item in (q,*window)]
    checked=joint_powers([*window,*bounds],get(q,'N_ref_W'),get(q,'G_ref_W'),None)
    uses_C=(checked['C'] is not None or checked['R'] is not None or
            any(k.endswith('_NGC_W') and v is not None for p in window for k,v in p.items()))
    claims=measurement_claims(*window,*records)
    support(claims,uses_C)
    if any(k.startswith('mask_') for k in claims):
        require('mask_NG' in claims or 'mask_NGC' in claims or {'mask_N','mask_G'}<=set(claims),
                '标定计量交集缺少 N 或 G')
        if uses_C:
            require('mask_NGC' in claims or 'mask_C' in claims,'标定分项交集缺少 C')
    return 'K'


def interval(q):
    mode=calibration(q) if 'calibration' in q else 'X'
    require(q.get('info_mode',mode)==mode,'无独立标定不得声明 K，实测参考不得声明 P')
    ref=get(q,'N_ref_W')
    k=get(q,'k_all',positive=True)
    g=get(q,'G_ref_W',positive=k is not None)
    dg=get(q,'dG_W',signed=True)
    lo=number(q.get('dB_lo_W'),'dB_lo_W',signed=True)
    hi=number(q.get('dB_hi_W'),'dB_hi_W',signed=True)
    require(lo<=hi,'ΔB 区间反序')
    if ref is not None and g is not None:
        require(ref>=g and ref-g+lo>=0,'参考或目标 B 为负')
    # One reference split must support both endpoints. An auxiliary B_ref
    # constrains that split but cannot supply a missing G_ref for a ratio.
    refs={key+'_W':q.get(key+'_ref_W') for key in 'NGBCR'}
    values=check_powers(refs,ref,g,None,None,None)
    bmin=max(0,-lo,values['C'] or 0,values['R'] or 0)
    if values['B'] is not None:
        require(values['B']>=bmin,'参考或目标 B 为负或与分项不符')
        bmin=values['B']
    if k is not None:
        require(dg is None,'不可重复指定 k_all 与 ΔG')
        if g is not None:
            dg=g*(k-1)
    else:
        require(dg is None or known(q.get('dG_source')),'ΔG 缺来源')
    rule='ΔN=ΔG+[ΔB_lo,ΔB_hi]; cut=-ΔN; N=Nref+ΔN'
    if ref is not None and g is None:
        require(max(0,-dg if dg is not None else 0)<=ref-bmin,
                'ΔG 与完整 ΔB 区间缺少共同的非负参考分配')
        require(k is None or ref>bmin,'给定功率比要求参考 G 可以严格为正')
    if dg is None:
        return answer('partial','conditional_range',rule,'缺 G_ref 与 k_all 组合或可追溯 ΔG',mode,
                      N_lo_W=None,N_hi_W=None,cut_lo_W=None,cut_hi_W=None,direction=None)
    require(g is None or g+dg>=0,'终点 G 为负')
    a,b=lo+dg,hi+dg
    require(ref is None or ref+a>=0,'终点 N 为负')
    return answer('scenario' if ref is not None else 'partial','conditional_range',rule,
                  '' if ref is not None else '无 N_ref，仅计算变化范围',mode,
                  delta_lo_W=a,delta_hi_W=b,cut_lo_W=-b,cut_hi_W=-a,direction=direction(a,b),dG_W=dg,
                  N_lo_W=None if ref is None else ref+a,N_hi_W=None if ref is None else ref+b)


@lru_cache(maxsize=1)
def bw_windows():
    source=HERE.parents[1]/WINDOWS
    raw=source.read_bytes()
    require(hashlib.sha256(raw).hexdigest()==WINDOWS_SHA,'S02 版本摘要变化，需复核')
    rows=list(csv.DictReader(raw.decode('utf-8-sig').splitlines()))
    d={z['window_id']:z for z in rows}
    require(len(d)==len(rows),'重复 S02 键')
    return d


def endpoint(q):
    table=bw_windows()
    a,b=[q.get(key+'_window') for key in ('from','to')]
    require(known(a) and known(b) and a!=b and a in table and b in table,'端点需为两条不同的 S02 v2 原报键')
    x,y=table[a],table[b]
    for k in ('source_id','host_id','deployment_id','model','boundary','state','unit','G_scope','C_scope'):
        require(known(x[k]) and x[k]==y[k]==q.get(k,x[k]),k+' 与同机同部署对照冲突')
    require(x['source_id']=='S02' and x['state']=='S2' and q.get('version','v2')=='v2','S02 端点版本或状态不符')
    require(q.get('info_mode','X')=='X','历史端点只允许 X')
    points=[]
    for name,row in [('from',x),('to',y)]:
        n,g,bb,c,r=[F(row[k+'_W']) for k in 'NGBCR']
        require(n==g+bb and bb==c+r,'原报不闭合')
        equal(q,name+'_rate',F(row['plan_req_s']))
        for k,v in zip('NGBCR',(n,g,bb,c,r)):
            equal(q,name+'_'+k+'_W',v)
        points.append([n,g,bb,c,r])
    cuts=[u-v for u,v in zip(*points)]
    return answer('diagnostic',WINDOWS,'ΔN=N(to)-N(from); cut=N(from)-N(to)',info_mode='X',
                  from_window=a,to_window=b,version='v2',boundary=x['boundary'],deployment_id=x['deployment_id'],
                  host_id=x['host_id'],delta_W=-cuts[0],cut_W=cuts[0],cutG_W=cuts[1],cutB_W=cuts[2],
                  cutC_W=cuts[3],cutR_W=cuts[4],from_N_W=points[0][0],to_N_W=points[1][0])


def scale(q):
    # The physical groups already cover all installed cards, including idle
    # cards in any all-card group. No second per-card input is meaningful.
    idle=q.get('idle_W',{})
    require(isinstance(idle,dict) and not idle,'scale 已覆盖全部实装卡，idle_W 只能省略或为空映射')
    ids=cards(q.get('installed_ids'),'installed_ids')
    used=set()
    g=F(0)
    groups=q.get('groups')
    require(isinstance(groups,list) and len(groups)>0,'缺少物理卡组')
    common=('host_id','window_id','boundary','start_s','end_s','version','duration_s','state','mask_id','time_scale_s')
    require(all(isinstance(x,dict) for x in groups),'groups 须为对象数组')
    for item in groups:
        permissions(item)
    records=evidence(q,q.get('service',{}),*groups,shared=False)
    if any('host_id' in x for x in groups):
        require('host_id' in q or all('host_id' in x for x in groups),'物理组主机映射不全')
    context=[q,q.get('service',{})]+groups+records
    same_scope(*[{k:v for k,v in x.items() if k in common} for x in context])
    require(all(x['boundary'] in NODE_BOUNDARIES for x in context if 'boundary' in x),'规模试算边界非单机')
    uses_c=any(v is not None and (k in ('C_W','R_W') or k.endswith('_NGC_W')) for k,v in q.items())
    support(measurement_claims(*context),uses_c)
    if 'gpu_ids' in q:
        require(cards(q['gpu_ids'],'gpu_ids')==ids,'合计卡组不是实装集合')
    outer_active=None
    for part in (q,q.get('service',{})):
        if 'active_gpu_ids' in part:
            outer_active=cards(part['active_gpu_ids'],'active_gpu_ids')
            require(outer_active<=ids,'参与卡越界')
    active_union=set()
    active_known=True
    restrict_all=active_only_model(q,q.get('service',{}))
    for tag in ('gpu_count','installed_gpus'):
        if tag in q:
            require(count(q,tag)==len(ids),tag+' 与实装不符')
    for item in groups:
        part=watts(item)
        counters(part)
        require(not any(k.endswith('_W') and k not in ('G_W','G_group_W') for k in part),
                '卡组不得分摊或重复加入其他功率')
        require(not {'anchor','gpu','groups','summary','service'}.intersection(part),
                '卡组仅支持已明确范围的组功率，不支持嵌套预测或汇总')
        subset=cards(part.get('ids'),'groups.ids')
        require(part.get('scope','active') in ('active','all'),'分组作用域未知')
        restrict_group=active_only_model(part)
        if 'installed_ids' in part:
            require(cards(part['installed_ids'],'installed_ids')==ids,'卡组实装集合与整机不符')
        if 'installed_gpus' in part:
            require(count(part,'installed_gpus')==len(ids),'分组实装卡数与整机不符')
        declared=cards(part['active_gpu_ids'],'active_gpu_ids') if 'active_gpu_ids' in part else None
        if part.get('scope')=='all':
            require(subset==ids,'全卡声明没有覆盖整机实装集合')
            require(declared is None or outer_active is None or declared==outer_active,
                    '全组参与卡与外层不符')
            active=declared if declared is not None else outer_active
            require(active is None or active<=ids,'参与卡与分组不符')
            if restrict_group or restrict_all:
                require(active==ids,'仅参与卡模型不能覆盖其余闲卡')
        else:
            # ids themselves are a claim of participation for an active group.
            active=subset
            require(declared is None or declared==active,'参与卡与分组不符')
            require(outer_active is None or active<=outer_active,'分组使用了外层未参与的卡')
        if active is None:
            active_known=False
        else:
            active_union.update(active)
        if 'active_gpus' in part:
            nactive=count(part,'active_gpus')
            require(nactive<=len(subset) and (active is None or nactive==len(active)),
                    '分组参与卡数与物理集合不符')
        if 'gpu_ids' in part:
            require(cards(part['gpu_ids'],'gpu_ids')==subset,'groups.ids 与 gpu_ids 不符')
        if 'gpu_count' in part:
            require(count(part,'gpu_count')==len(subset),'分组卡数与物理集合不符')
        require(not used.intersection(subset) and subset<=ids,'卡组重复或跨机')
        used.update(subset)
        w=number(part.get('W'),'groups.W')
        for k in ('G_W','G_group_W'):
            equal(part,k,w)
        g+=w
    require(used==ids,'实装卡组并集不完整')
    require(outer_active is None or active_union==outer_active,'分组参与卡并集与外层不符')
    if 'active_gpus' in q:
        nactive=count(q,'active_gpus')
        require(nactive<=len(ids) and (not active_known or nactive==len(active_union))
                and all(p.get('active_gpus',nactive)==nactive for p in groups if p.get('scope')=='all'),
                '参与卡数与分组不符')
    b,c,r,route=non_gpu(q)
    on,total=count(q,'n_on'),count(q,'n_all')
    require(on<=total,'n_on 大于 n_all')
    other=get(q,'other_W')
    hours=get(q,'hours')
    formula='N=sum(G_groups)+B; kW=(N×n_on+other×(n_all−n_on))/1000'
    # Bounds and redundant readings constrain the point, never supply it.
    if 'B_lo_W' in q or 'B_hi_W' in q:
        require(q.get('B_lo_W') is not None and q.get('B_hi_W') is not None,
                'scale 的 B_lo_W 和 B_hi_W 必须成对给出有效端点')
    n=None if b is None else g+b
    checked=joint_powers([q],n,g,b,c,r)
    node_bounds([q],checked)
    if b is None:
        return answer('partial','assumption',formula,'缺机级 B 或 C+R',G_W=g)
    running=n*on/1000
    fleet=None if other is None and total!=on else running+(other or 0)*(total-on)/1000
    return answer('scenario','assumption',formula,'其余节点功率未知，仅报开机部分' if fleet is None else '',
                  N_W=n,G_W=g,B_W=b,route=route,on_kW=running,fleet_kW=fleet,
                  on_MWh=None if hours is None else running*hours/1000,
                  energy_MWh=None if fleet is None or hours is None else fleet*hours/1000)


def bias(q):
    m=count(q,'count')
    h=number(q.get('hours'),'hours')
    e,a,b=[number(q.get(k),k,signed=True) for k in ('persistent_error_W','from_error_W','to_error_W')]
    return answer('scenario','assumption','Eerr=e×count×h/10⁶; cut_err=(e_a−e_b)×count/1000',
                  energy_error_MWh=e*m*h/1000000,cut_error_kW=(a-b)*m/1000)

FUNCTIONS={'node':node,'interval':interval,'decompose':decompose,'endpoint':endpoint,'scale':scale,'bias':bias}


def envelope(case=None):
    return dict(case_id=case,formal=False,observed_event=False,guaranteed_cut_W=None,delay_s=None,
                recovery_s=None,transition_Wh=None,independently_validated=False,N_W=None,
                unit='W per node / kW fleet / MWh',G_W=None)


def rejected(reason,case=None):
    return {**envelope(case),**answer('rejected','not_used','',reason or '输入无效',None)}


def validate_finite(x):
    if type(x) in (float,Decimal):
        number(x,'数值',signed=True)
    elif isinstance(x,list):
        for a in x:
            validate_finite(a)
    elif isinstance(x,dict):
        for a in x.values():
            validate_finite(a)


def solve(request):
    case=None
    try:
        require(type(request) is dict,'请求必须为对象')
        case=request.get('case_id')
        if case is not None and type(case) not in (str,int):
            case=None
            raise ValueError('case_id 应为字符串或整数')
        validate_finite(request)
        q=watts(request)
        permissions(q)
        if 'calibration' in q:
            require(q.get('op')=='interval','标定仅在带隔离证据的 interval 中接入')
        op=q.get('op')
        require(op in FUNCTIONS,'未知 op')
        if op!='node':
            svc=watts(q.get('service',{}))
            permissions(svc)
            evidence(q,svc)
            counters(q,svc,required='service' in q)
            require(not any(k.endswith(('_W','_Wh','_MWh')) for k in svc),
                    '非 node 操作的 service 仅接受业务记录，功率须在主对象声明')
            # scale merges group and evidence timing before its support check.
            if 'calibration' not in q and op!='scale':
                support(measurement_claims(q,svc))
            if 'summary' in q:
                raise ValueError('summary 只用于 node 单窗核对')
        z=FUNCTIONS[op](q)
        for tag in ('info_mode','usage_mode','use_mode'):
            if tag in q:
                require(q[tag]==z['info_mode'],'信息模式与实际来源不一致')
        result=envelope(case)
        result.update(z)
        result.update(op=op,synthetic=q.get('synthetic',False))
        return dto(result)
    except (FileNotFoundError,ImportError) as e:
        detail=type(e).__name__
        if isinstance(e,FileNotFoundError):
            if e.filename and Path(e.filename).resolve().is_relative_to(HERE.parents[1]):
                detail+=' '+Path(e.filename).resolve().relative_to(HERE.parents[1]).as_posix()
            elif str(e).startswith('缺冻结文件 '):
                detail+=' '+str(e)
        elif e.name:
            detail+=' '+e.name
        return {**envelope(case),**answer('partial','unavailable','',f'缺少工件、历史来源或依赖 {detail}',None)}
    except (ValueError,TypeError,KeyError,ArithmeticError,AttributeError,RecursionError) as e:
        return rejected(str(e),case)


def unique_fields(items):
    out=dict(items)
    require(len(out)==len(items),'JSON 存在重复字段或卡号')
    return out


def parse_and_solve(line):
    try:
        return solve(json.loads(line,object_pairs_hook=unique_fields,parse_float=Decimal))
    except (ValueError,RecursionError) as exc:
        return rejected(str(exc))
