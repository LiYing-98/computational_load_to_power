"""Independent admission of a synchronized N minus G and its optional GPU model connection.

The input contract uses counts of distinct verified physical domains. No S0
flag or evidence grade can stand in for the matching N/G measurement.
"""
from decimal import Decimal,InvalidOperation

TOL=Decimal('0.000001')
# G_cards counts distinct physical devices. A module may expose more logical devices.
B_FIELDS=('G_port','G_b_source','G_cards','G_state','window','complete_feeds','direct_measured')
PROOF={'T1':('aligned_intervals',{'aligned_mean','time_weighted_mean'}),
       'T2':('mean_same_weights',{'mean','energy_over_duration','time_weighted_mean'})}

def yes(x):
    return x is True or str(x).strip().casefold() in ('true','yes')

def val(x):
    try:
        v=Decimal(str(x))
        return v if v.is_finite() else None
    except (InvalidOperation,ValueError):
        return None

def admission(a,b=None):
    """Return only a permitted, closed difference. Missing and invalid values stay blank."""
    z=a if b is None else b
    def reject(why):
        return dict(B_b_W='',can_derive_B=False,can_connect_gpu=False,B_gap=why)
    method=z.get('B_method')
    if method not in PROOF:
        return reject(z.get('B_gap') or a.get('B_gap') or '未取得 T1/T2 同步证据')
    if b is not None:
        for f in ('reference_id','seed_id','physical_config','state','N_port','scope','unit','statistic',
                  'B_method','source_id','family','model','cards'):
            if a.get(f)!=b.get(f):
                return reject('关联记录冲突 '+f)
        if b.get('power_unit')!='W' or val(a.get('N_b_W'))!=val(b.get('N_b_W')):
            return reject('整机数值或功率单位不一致')
        for f in ('G_b_W','B_b_W'):
            if a.get(f) not in (None,'') and val(a[f])!=val(b.get(f)):
                return reject('关联分项数值不一致 '+f)
        for f in B_FIELDS:
            if f in a and f in b and str(a[f])!=str(b[f]):
                return reject('测量证据冲突 '+f)
    if not a.get('reference_id') or not a.get('source_id') or not a.get('physical_config'):
        return reject('缺设备、来源或观察键')
    if a.get('unit')!='node' or a.get('scope')!='one_server' or a.get('value_kind')!='point':
        return reject('非单机参考点')
    if a.get('power_unit','W')!='W':
        return reject('原记录功率单位非 W 或未确认')
    if 'can_use_Nb' in a and not yes(a['can_use_Nb']):
        return reject('整机点未获准作参考')
    if any(yes(x.get('estimate')) or not yes(x.get('can_derive_B')) for x in (a,z)):
        return reject(z.get('B_gap') or a.get('B_gap') or '测量未获准作差或含估算')
    if a.get('reference_type') in ('估算','厂商工具','缺口') or a.get('N_port') not in ('AC_input','AC_input_all_feeds','PSU_input','PDU_DCIM','DC_input','Cray_PM'):
        return reject('整机传感器位置或实测身份未确认')
    if not yes(z.get('complete_feeds')) or not yes(z.get('direct_measured')):
        return reject('缺实测整机或全通道证据')
    if z.get('G_b_source')!='same_equipment' or z.get('G_port') not in ('board','module'):
        return reject('同机全卡功率域不匹配')
    if a.get('state') not in ('reported_idle','S0','S1','resident_unknown') or z.get('G_state')!=a['state']:
        return reject('参考状态不同或未核实')
    n=val(a.get('cards'))
    if n is None or n<=0 or n!=n.to_integral_value() or n!=val(z.get('G_cards')):
        return reject('全卡覆盖不完整或未核实')
    window,stats=PROOF[method]
    if z.get('window')!=window or a.get('statistic') not in stats:
        return reject('缺同窗同权证明或统计定义不符')
    total,gpu,diff=map(val,(a.get('N_b_W'),z.get('G_b_W'),z.get('B_b_W')))
    if None in (total,gpu,diff) or min(total,gpu,diff)<=0 or abs(total-gpu-diff)>TOL:
        return reject('功率缺失、非正或 N−G 与所报 B 不闭合')
    return dict(B_b_W=str(z['B_b_W']),can_derive_B=True,
                can_connect_gpu=all(yes(x.get('can_connect_gpu')) for x in (a,z)),B_gap='')

def joined(a,b):
    """Recheck both sides of a unique pair. Never join an orphan by seed or model."""
    if not b:
        return dict(a,B_b_W='',B_summary_W='',can_derive_B=False,can_connect_gpu=False,B_gap='缺 reference_id 对应分项')
    result=dict(a)
    for f in (*B_FIELDS,'G_b_W','B_summary_W'):
        if f in b:result[f]=b[f]
    result.update(admission(a,b))
    return result

def by_reference(whole,parts):
    index={}
    for b in parts:
        k=b['reference_id']
        if k in index and index[k]!=b:
            raise ValueError('conflicting non-GPU reference '+k)
        index[k]=b
    return [joined(r,index.get(r['reference_id']))for r in whole]
