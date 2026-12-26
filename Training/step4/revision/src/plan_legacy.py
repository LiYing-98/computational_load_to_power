"""Retain the fixed Step4 toy and schedule adapters only. Imports revised generator."""
from __future__ import annotations
from pathlib import Path
import argparse, hashlib, math, shutil
from collections import defaultdict
import numpy as np
from plan_generate import (J,read,write,dump,load,require,registry,generate,aggregate,curve,rows_of_curve,span,digest)

HERE=Path(__file__).resolve().parents[1]
ORIGIN='2027-01-01T00:00:00+08:00'
DEFAULT_SEED=2412
def group(key,first,n,reg,tier,business,start=0,end=None,mode='ongoing',**kw):
    return dict(id=key,cards=list(range(first,first+n)),start_s=start,registry_id=reg,
                tier=tier,business=business,mode=mode,**({'end_s':end} if end is not None else {}),**kw)

def base(plan_id,case,n,seconds,groups,note,**kw):
    return dict(id=plan_id,scenario=case,gpu='H100',origin=ORIGIN,duration_s=seconds,installed=n,
                assumption=note,groups=groups,**kw)

def toy(data,c):
    """Translate only planning fields of the supplied problem, no expected result access."""
    models={}
    groups=[]
    for i,g in enumerate(c['groups']):
        mode=g['mode']
        if mode=='ongoing':
            q=data['pulse']
            mean=(q['high_W_card']*q['high_s']+q['low_W_card']*q['low_s'])/(q['high_s']+q['low_s'])
            p=dict(base_W=mean,high_W=q['high_W_card'],low_W=q['low_W_card'],
                   stage_W=mean,high_s=q['high_s'],low_s=q['low_s'])
            require(g['start_s']==0,'ongoing_at_origin')
        else:
            q=data['startup']
            d=q[mode+'_s']
            p=dict(base_W=q['body_W_card'],start_s=d,loss_Wh=(q['body_W_card']-q['start_W_card'])*d/3600)
        models[mode]=dict(gpu=data['hardware'],cards=len(g['cards']),tier='toy',business='',domain='card_share',p=p)
        groups.append(dict(**g,id=f'g{i+1}',registry_id=mode,tier='toy'))
    plan=base('toy',c['id'],c['installed'],c['duration_s'],groups,'独立算术样例，合成数值',other_W_card=data['idle_W_card'])
    plan.update(gpu=data['hardware'],origin=data['origin'])
    return plan,models

def validate_resource(spec):
    now=0
    for r in spec['periods']:
        require(all(type(x) is int and x>=0 for x in r.values()),'nonnegative_integer')
        require(now==r['from_s']<r['to_s']<=86400,'coverage')
        require(r['idle']+r['running']==spec['installed'],'balance')
        require((r['full_groups'],r['extra_group_cards'])==divmod(r['running'],spec['group_size']),'groups')
        now=r['to_s']
    require(now==86400,'coverage')

def resource(spec,days,tier,case,size=16,skip4=False,measure='full'):
    """The named resource fixture is periodic. Coalesce persistent groups across all dates."""
    validate_resource(spec)
    require(24*days>0 and 896%size==0,'size')
    if tier=='B1':
        business='LoRA'
        def key(n):
            return f'S01_LoRA_{n}_{measure}'
        note='16 卡 LoRA，4 卡无同业务参数。' if not skip4 else '16 卡 LoRA，只允整组。'
    elif tier=='B0':
        business=''
        def key(n):
            return f'S01_B0_{n}_{measure}'
        note=f'仅硬件与编组，{size} 卡主体组。4 卡历史单一业务。'
    else:
        business=''
        def key(n):
            return ''
        note='原题仅核对资源，未给功率参数。'
    periods=spec['periods']
    running=[r['running'] if not skip4 else (r['running']//16)*16 for r in periods]
    keep=min(running)
    require(keep%size==0,'persistent_groups')
    groups=[group(f'base{i:03}',i*size,size,key(size),tier,business) for i in range(keep//size)]
    for day in range(days):
        for j,(r,total) in enumerate(zip(periods,running)):
            if total>keep:
                count=total-keep
                groups.append(group(f'add{day:03}_{j}',keep,count,key(count),tier,business,
                                    day*86400+r['from_s'],day*86400+r['to_s'],'proxy'))
    p=base('capacity',case,spec['installed'],days*86400,groups,note+'全时接续，年龄未知，新增组按给定水平接入，空闲待补。',scales_s=[900,3600])
    if tier=='none':
        p['gpu']='unspecified'
    return p

