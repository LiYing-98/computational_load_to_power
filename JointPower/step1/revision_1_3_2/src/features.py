"""JointPower Step1 v1.3.2. Resolve one deployment from pre-execution facts.

The numbers in the directed acyclic graph are positions in the signed L4
contract, not historical row numbers. No outcome or sampling data are read.
"""
import math
from copy import deepcopy
from fractions import Fraction
from collections import defaultdict
from datetime import datetime
from graphlib import TopologicalSorter

import numpy as np
import pandas as pd

from step8.revision import validation as prior
from step8.revision_2 import predict as ref
from step8.revision_2.validation import endpoint_quantiles, validate as validate_ref
from step8.scripts.features import derive_static, compact_physics, PHYSICS_COLUMNS
from step8_exp_1_2.revision_2.standard import validate as validate_ratio
from .catalog import (ROOT, S8, BROOT, LS, BS, COLS, L_SPEC, B_SPEC, DICT, LOCK, F, I,
                      AUX_KEYS, HW, STRUCT, BENCHMARK, EXPERT_BASIS, binding, hardware,
                      resolve_profile, resolve_dtype, check_experts, PEAK_KEYS)

RULE_VERSION = 'JP1.3.2/static.3'
NAMES = dict(enumerate((
    'GPU型号 架构大类 权重精度 注意力类型 MLP结构 单实例GPU数 总参数量 每参数位数 总权重字节 '
    '单卡参考额定功率 实例参考额定功率 单卡显存容量 显存带宽 同精度稠密计算峰值 双向互连带宽 '
    '激活参数量 激活参数比例 激活权重字节 最大并发序列数 张量并行度 数据并行度 专家并行度 '
    '每副本模型并行卡数 每卡并发 每卡总权重字节 每卡激活权重字节 总权重显存占比 激活权重显存占比 '
    '层数 隐层宽度 中间层宽度 单头维度 设计上下文长度 Q头数 KV头数 稠密层数 MoE层数 '
    '前馈扩展比 GQA分组比 GQA适用标志 纯Transformer层构成适用标志 MoE层占比 稠密层占比 每层总参数 每层激活参数 '
    '规划输出上限 输入均值 输入中位数 输入P90 输入P95 输入最小值 输入最大值 输入总体标准差 输入二阶矩 输入均方根 输入变异系数 '
    '投影预填充 注意力预填充 MLP预填充 均长KV字节 P95长度KV字节 最大长度KV字节 单步解码'
).split(),1))
# Interpret only unambiguous whole names. Never replace the raw F3 value
# in the professional projection or infer a weight format from KV or bits.
BITS = {'bfloat16':16,'fp8':8,'mxfp4':4,'fp32':32,'fp16':16,'fp64':64,
        'fp4':4,'fp8_e4m3':8,'fp8_e5m2':8,'int4':4,'int8':8}
JOINT_FORMULA = {
    8:'明确权重格式映射见 precision132.md。无匹配则使用有依据的外部 F8',
    14:'按型号与型谱、F3 及已核对的 F8 查询同精度稠密单卡峰值，未覆盖不补值'
}
ALIASES = {'bf16':'bfloat16','float32':'fp32','float16':'fp16','half':'fp16',
           'float64':'fp64','float8':'fp8'}

def precision_name(value):
    if not isinstance(value,str):
        return None
    label=value.strip().casefold()
    label=ALIASES.get(label,label)
    return label if label in BITS else None


BASE = (1,2,3,6,7,16,19,20,21,22,*STRUCT,*range(46,54))
# Absolute units, maxima and statistical semantics come from the signed professional contracts.
ARITH = {
    8:((3,),lambda p:BITS.get(precision_name(p))), 9:((7,8),lambda t,b:t*1e9*b/8),
    11:((6,10),lambda n,p:n*p), 17:((16,7),lambda a,t:a/t),
    18:((16,8),lambda a,b:a*1e9*b/8), 23:((6,21),lambda n,d:n/d),
    24:((19,6),lambda c,n:c/n), 25:((9,23),lambda w,m:w/m),26:((18,23),lambda w,m:w/m),
    27:((25,12),lambda w,h:w/(h*1e9)),28:((26,12),lambda w,h:w/(h*1e9)),
    54:((47,53),lambda m,s:m*m+s*s),55:((54,),math.sqrt),56:((53,47),lambda s,m:s/m)
}
ARCH = {38:(31,30),39:(4,34,35),40:(4,),41:(29,36,37),42:(29,36,37),
        43:(29,36,37),44:(7,29),45:(16,29)}
PHYS = (4,5,29,30,31,32,34,35,36,37,47,50,52,54)
DEPS = {**{i:args for i,(args,_) in ARITH.items()},**ARCH,**{i:PHYS for i in range(57,64)}}
DAG = {**DEPS,**{i:((1,3,8) if i==14 else (1,)) for i in HW}}
ORDER = tuple(TopologicalSorter(DAG).static_order())  # raises CycleError on inconsistent rules
if (sorted((*BASE,*HW,*DEPS))!=list(range(1,64)) or len(NAMES)!=63 or
        tuple(F[i] for i in range(57,64))!=PHYSICS_COLUMNS):
    raise RuntimeError('joint feature classes or L4 order differ from contract')
CONTEXT = set(AUX_KEYS)|{'model_profile','deployment_dtype','static_deployment','planned_lengths',
                         'repeat_count','length_unit','length_summary_basis','std_ddof','units','as_of','prediction_time','scope'}
INTS = {I[k] for k in prior.COUNTS}|{23}
FLAGS = {40,41}


def _same(i,a,b):
    if i==3 and precision_name(a) is not None:
        return precision_name(a)==precision_name(b)
    if (a is None or b is None or isinstance(a,str) or isinstance(b,str) or
        i in INTS|FLAGS or i in (8,46)):
        return a==b
    return abs(a-b)<=max(1e-12,1e-10*max(abs(a),abs(b)))


def _scalar(i,v):
    k=F[i]
    if v is None:
        return
    if DICT[k]['kind']=='categorical':
        if not isinstance(v,str) or not v.strip():
            raise ValueError('invalid category '+k)
        return
    if type(v) not in (int,float) or not math.isfinite(v):
        raise ValueError('invalid number '+k)
    prior.number(v,k)
    if i in INTS and int(v)!=v:
        raise ValueError('integer required '+k)
    if (47<=i<=52 or i in (54,55) or 57<=i<=63) and v<=0:
        raise ValueError('positive planned length or proxy required '+k)
    if i in (17,42,43) and v>1:
        raise ValueError('invalid fraction '+k)


def _context(ctx):
    if not isinstance(ctx,dict) or not set(ctx)<=CONTEXT:
        raise ValueError('invalid context or extra fields '+str(sorted(set(ctx)-CONTEXT) if isinstance(ctx,dict) else ''))
    if ctx.get('length_unit','token')!='token':
        raise ValueError('length_unit must be token')
    if type(ctx.get('std_ddof',0))!=int or ctx.get('std_ddof',0)!=0:
        raise ValueError('require population std_ddof=0')
    if ctx.get('length_summary_basis','exact') not in ('exact','approximate','different_population'):
        raise ValueError('length_summary_basis requires exact, approximate or different_population')
    if ctx.get('scope','instance')!='instance':
        raise ValueError('per-instance pre-execution data only')
    if set(ctx)&{'as_of','prediction_time'}:
        try:
            a,b=[datetime.fromisoformat(ctx[k]) for k in ('as_of','prediction_time')]
        except (TypeError,KeyError,ValueError) as e:
            raise ValueError('require ISO as_of and prediction_time') from e
        if a.utcoffset() is None or b.utcoffset() is None or a>b:
            raise ValueError('as_of must precede prediction_time with timezone')
    units=ctx.get('units',{})
    if not isinstance(units,dict):
        raise ValueError('require canonical units map')
    for key,value in units.items():
        if key not in I or value!=DICT[key]['canonical_unit']:
            raise ValueError('invalid unit for '+key)


def aggregate_lengths(lengths,repeat):
    """Equivalent pure calculation to step3/scripts/reconstruct_planned_workload.py:54-71.

    Avoid importing dataset/tokenizer loaders. Only the seven base statistics
    use floating arithmetic. Totals keep exact integers even for many repetitions.
    """
    if (not isinstance(lengths,list) or not lengths or type(repeat)!=int or repeat<1 or
        any(type(x)!=int or not 1<=x<=2**53-1 for x in lengths)):
        raise ValueError('positive integer planned_lengths and repeat_count required')
    v=np.asarray(lengths,dtype=np.float64)
    qs=np.quantile(v,[.50,.90,.95],method='linear')
    return dict(planned_base_request_count=len(lengths),planned_request_count=len(lengths)*repeat,
                planned_unique_prompt_count=len(set(lengths)),planned_total_input_tokens=sum(lengths)*repeat,
                planned_input_tokens_mean=float(v.mean()),planned_input_tokens_p50=float(qs[0]),
                planned_input_tokens_p90=float(qs[1]),planned_input_tokens_p95=float(qs[2]),
                planned_input_tokens_min=min(lengths),planned_input_tokens_max=max(lengths),
                planned_input_tokens_std=float(v.std(ddof=0)),
                planned_sum_input_tokens_squared=sum(i*i for i in lengths)*repeat)


def _validate_stats(x):
    """Necessary conditions only. Interpolated quantiles are not CDF thresholds."""
    get=lambda i:x.get(F[i])
    lo,hi,mean,std,med=map(get,(51,52,47,53,48))
    known=[get(i) for i in (51,48,49,50,52) if get(i) is not None]
    if sorted(known)!=known or mean is not None and (
        lo is not None and lo>mean or hi is not None and hi<mean):
        raise ValueError('input-token bounds/quantile order '+repr((known,mean)))
    if mean is not None and med is not None and std is not None:
        # For the population at least half lies on the side of the median
        # opposite the mean. Cantelli's bound gives |mean - median| <= sigma.
        gap=abs(mean-med)
        tolerance=max(1e-12,1e-10*max(gap,std))
        if gap-std>tolerance:
            raise ValueError('abs(mean-p50) <= std violated '+repr(dict(
                mean=mean,p50=med,std=std,gap=gap,excess=gap-std,tolerance=tolerance,
                unit='token',method='linear',ddof=0)))
    if std is not None and std==0 and len(set(known+([mean] if mean is not None else [])))>1:
        raise ValueError('constant input variance conflicts with lengths '+repr((known,mean)))
    if None not in (lo,hi,mean,std):
        if not ((lo==hi and std==0) or (lo<mean<hi and std>0)):
            raise ValueError('input range/variance '+repr((lo,hi,mean,std)))
        upper=(hi-mean)*(mean-lo)
        if std**2>upper and not _same(53,std**2,upper):
            raise ValueError('std^2 <= (max-mean)(mean-min) violated '+repr(dict(
                minimum=lo,maximum=hi,mean=mean,std=std,upper=upper,excess=std**2-upper)))
        if all(get(i) is not None for i in (48,49,50)):
            endpoint_quantiles(x)


def _check_physical(x):
    get=lambda i:x.get(F[i])
    n,d,tp,ep,h,w=map(get,(6,21,20,22,12,9))
    if get(16) and get(7) and get(16)>get(7):
        raise ValueError('activated params exceed total')
    if n:
        if d and n%d:
            raise ValueError('DP must divide GPU count')
        if tp and tp>n/(d or 1) or ep and ep>n:
            raise ValueError('TP or EP exceeds deployment')
        if h and w and w>h*1e9*n/(d or 1):
            raise ValueError('weight bytes exceed available HBM')
    if get(4)=='gqa' and get(34) and get(35) and get(34)%get(35):
        raise ValueError('GQA groups require divisible head counts')
    layers,dense,moe=map(get,(29,36,37))
    if layers and (dense or 0)+(moe or 0)>layers:
        raise ValueError('layer count exceeds depth')
    if get(2)=='Dense Transformer' and (get(41)==0 or moe):
        raise ValueError('dense contradicts MoE or hybrid')
    if get(2)=='Mamba-Transformer Hybrid' and (get(41)==1 or get(4)=='gqa'):
        raise ValueError('inconsistent hybrid architecture')
    if get(2)=='MoE' and get(41)==1 and moe==0:
        raise ValueError('MoE stack without MoE layers')


def _static(x,aux,put):
    """Evaluate Step8 before hybrid encoding. A pre-encoded vector stays external."""
    g=lambda i:x.get(F[i])
    work={**x,'x_model_model_type':aux.get('model_type')}
    hybrid=g(4)=='hybrid' and aux.get('model_type')=='nemotron_h'
    encoded=(g(4)=='hybrid' and g(36)==g(37)==g(41)==g(42)==g(43)==0)
    if encoded or hybrid:
        work.pop(F[36],None)
        work.pop(F[37],None)
    try:
        raw=derive_static(work)
    except ValueError as e:
        raise ValueError(str(e)+' '+repr({F[i]:g(i) for i in (29,36,37)})) from e
    for i,parents in ARCH.items():
        src='Step8.derive_static'
        if i in (41,42,43):
            if hybrid:
                parents=(4,'context.model_type')
                src='Step8.structural_na'
            elif encoded:
                continue
        if i in (39,40) and g(4)!='gqa':
            parents=(4,)
            if g(4) in ('mla','hybrid'):
                src='Step8.structural_na'
        if any(type(j)==int and F[j] not in x for j in parents):
            continue
        v=raw[F[i]]
        put(i,v if math.isfinite(v) else None,src,parents)
    if hybrid:
        for i in (36,37):
            put(i,0.,'Step8.structural_na',(4,'context.model_type'))
    aux['composition_encoding']=('nemotron_h_structural_na' if hybrid else 'external_structural_na'
                                 if encoded else 'pure_transformer' if g(41)==1 else 'unknown')


def _cross_check_external(x,aux,proof):
    """When the all-or-nothing generator is unavailable, check only stated facts.

    Step8 compact_physics, KV and MLP factors. This function never supplies
    missing features and never guesses an expert count or a KV dtype.
    """
    g=lambda i:x.get(F[i])
    checked={}
    def verify(i,value,parents):
        if F[i] not in x:
            return
        if not _same(i,g(i),value):
            raise ValueError('external conflict '+F[i]+' '+repr(dict(
                supplied=g(i),independent=value,dependencies=parents)))
        checked[F[i]]=dict(supplied=g(i),independent=value,dependencies=parents)
    b=aux.get('kv_bytes')
    if b and all(g(i) is not None for i in (29,35,32)):
        for i,j in ((60,47),(61,50),(62,52)):
            if g(j) is not None:
                verify(i,2*g(29)*g(35)*g(32)*b*g(j),
                       [F[29],F[35],F[32],'auxiliary.kv_bytes',F[j]])
    # Caller has checked GQA and the transformer layer identity. Apply the
    # routed-expert test only to the verified, no-shared-expert implementation.
    if (proof and g(37) and g(5) in ('gated','non_gated')
            and all(g(i) is not None for i in (30,36,31,47,59))):
        gate=3 if g(5)=='gated' else 2
        width,active=aux.get('moe_intermediate_size'),aux.get('active_expert_count')
        scale=2*gate*int(g(30))
        dense=int(g(36))*int(g(31))
        routed=int(g(37))
        deps=[F[i] for i in (5,30,36,31,37,47)]+['context.'+k for k in AUX_KEYS if aux.get(k)]
        if width and active:
            verify(59,scale*(dense+routed*int(width)*int(active))*g(47),deps)
        elif width or active:
            # F59 is affine in the missing positive integer. Minimise the
            # residual in FLOP/request. Do not expose or adopt the trial factor.
            factor=int(width or active)
            quotient=(Fraction(g(59))/Fraction(g(47))/scale-dense)/(routed*factor)
            trial=max(1,round(quotient))
            projected=scale*(dense+routed*factor*trial)*g(47)
            residual=abs(g(59)-projected)
            tolerance=max(1e-12,1e-10*max(g(59),projected))
            name='moe_intermediate_size' if width else 'active_expert_count'
            diagnostic=dict(supplied=g(59),unit='FLOP/request',known='context.'+name,
                            known_value=factor,residual=residual,tolerance=tolerance,
                            dependencies=deps,proof=aux['expert_proof']['id'])
            if residual>tolerance:
                raise ValueError('external conflict '+F[59]+' no compatible positive integer '+repr(diagnostic))
            aux['expert_feasibility']=dict(diagnostic,compatible=True,derived=False)
    if checked:
        aux['external_checks']=checked


def _expert_missing(aux,key):
    if key=='shared_absence_basis':
        return aux.get('expert_basis_status') not in ('pending_model_type','verified')
    return not aux.get(key)


def _physics(x,aux,put):
    get=lambda i:x.get(F[i])
    moe=get(37)
    proof=check_experts(aux)
    reasons=[]
    if get(4)!='gqa':
        reasons.append('requires_gqa')
    if get(5) not in ('gated','non_gated'):
        reasons.append('requires_supported_mlp')
    if get(41)!=1:
        reasons.append('requires_pure_transformer')
    structure_ok=not reasons
    unsupported_experts=bool(moe and aux.get('model_type') not in (None,'qwen3_moe'))
    if structure_ok and unsupported_experts:
        reasons.append('unsupported_expert_implementation')
    eligible=structure_ok and not unsupported_experts
    if eligible and not aux.get('kv_bytes'):
        reasons.append('requires_deployment_dtype')
    needs=[F[i] for i in PHYS if get(i) is None]
    if needs:
        reasons.append('incomplete_physics_inputs')
    extra=['context.deployment_dtype']
    if eligible and moe:
        for k in AUX_KEYS:
            if _expert_missing(aux,k):
                reasons.append('requires_'+k)
            extra.append('context.'+k)
    work={**x,**{'x_model_'+k:aux.get(k) for k in AUX_KEYS[:3]}}
    values=compact_physics(work,aux.get('kv_bytes'),proof)
    valid=not reasons and all(math.isfinite(v) for v in values.values())
    external=all(get(i) is not None for i in range(57,64))
    if valid:
        for k,v in values.items():
            put(I[k],v,'Step8.compact_physics',(*PHYS,*extra))
    elif structure_ok and any(F[i] in x for i in range(57,64)):
        _cross_check_external(x,aux,proof)
    aux.update(physics_evidence_applicable=eligible,physics_derived=valid,physics_provided=external,physics_blockers=reasons,
               physics_missing=needs,physics_compatible=valid or external)



def condition(i):
    if i==8:
        return '每参数位数，由明确的 F3 语义确定，未知格式需同口径资料'
    if i==14:
        return 'F3 格式与 F8 一致且有同格式稠密峰值。仅有位数不匹配型谱'
    if i in (1,2,3,4,5):
        return '非空类别，具体值由同一部署资料确认'
    if i in FLAGS:
        return '适用性指示量，0 或 1'
    if i in (36,37):
        return '非负整数，纯 Transformer 两类合计等于层数，已知混合块另按结构编码'
    if i in INTS:
        return '正整数，以实际部署或模型设计为准'
    if i in (53,56):
        return '非负，事前基础请求总体，ddof=0'
    if i in (17,42,43):
        return '比例在 0 至 1 之间'
    if i in (15,39):
        return '非负，结构零须有明确依据'
    if i in (47,48,49,50,54,55):
        return '正值，基础请求长度，分位数采用线性插值'
    return '有限正值，须与同一部署资料一致'


def alternative(i):
    if i==14:
        return '未覆盖的格式按同口径直接给值。确认未知且模型允许时可显式给 null'
    if i in STRUCT:
        return '手填缺失的规范结构项，或一次选择可用的 context.model_profile（模型及精确修订）'
    if i in HW:
        return '按同口径实填硬件，或一次指定匹配型号的 gpu_profile_id'
    if i in BENCHMARK:
        return '提供实际基准，或明确采用同版本档案基准并给出 basis'
    if i in (1,6):
        return '物理登记与单实例部署复用，或按相同口径直接提供'
    if i in range(47,54):
        return '提供所缺的事前总体摘要，或一次提供 context.planned_lengths 和统一重复次数'
    if i in range(57,64):
        return '补充适用证据后调用 compact_physics，或提供经专业校验的完整外部七列'
    if i in DEPS:
        return '优先从原始资料推导，外部值须通过冗余校验'
    return '按已核实的实际部署或规划明示填写'


def _requirements(x,aux,levels):
    """Trace missing and unusable static inputs to facts, sharing roots between L and B."""
    out={}
    profile=aux['model_profile']['status']
    def require(key,name,unit,rule,option,reason,level):
        row=out.setdefault(key,dict(key=key,name_zh=name,unit=unit,condition=rule,
                                     alternative=option,reason=reason,levels=[]))
        if level not in row['levels']:
            row['levels'].append(level)
    def trace(i,level,force=False):
        if F[i] in x and not force:
            return
        if i in HW:
            if aux.get('profile_pending_model'):
                trace(1,level,True)
            unsupported=F[3] in x and precision_name(x[F[3]]) not in PEAK_KEYS
            if i==14:
                trace(3,level)
                trace(8,level)
                if unsupported:
                    require(F[14],NAMES[14],DICT[F[14]]['canonical_unit'],
                            condition(14),alternative(14),
                            '型谱未覆盖权重格式 '+repr(x[F[3]])+'，不得仅按位数借用其他精度',level)
                    return
            if not aux.get('hardware') and not aux.get('profile_pending_model'):
                omitted=[F[j] for j in HW if F[j] not in x and not (j==14 and unsupported)]
                require('gpu_profile_id','参考型谱标识','identifier','与单实例 GPU 型号精确匹配',
                        '或直接补充硬件字段 '+', '.join(omitted),'未选型谱且硬件资料不全',level)
                out['gpu_profile_id']['direct_fields']=omitted
            return
        if 47<=i<=56 and aux.get('length_summary') and not aux.get('length_stats'):
            require('context.planned_lengths','事前基础请求长度','token',
                    '同一基础请求总体的正整数列表，保持原有重复',
                    '或以同总体精确摘要替换不适用资料，设置 length_summary_basis=exact',
                    aux['length_summary']['reason'],level)
            return
        if i>=57:
            if force:
                aux.setdefault('explicit_unknown_proxies',[]).append(F[i])
            if not aux['physics_evidence_applicable']:
                return  # Missing or unsupported architecture, defer conditional inputs.
            if not aux.get('kv_bytes'):
                require('context.deployment_dtype','部署 KV 精度依据','dtype','指定缓存精度或提供明确默认语义',
                        '或选定与模型、GPU 匹配的 context.static_deployment，已有合格七列可直接提供',
                        ('请先撤回显式未知，或核实外部值。' if force else '')+
                        aux['kv_source']+' / '+aux.get('kv_status','no_evidence'),level)
            if x.get(F[37]):
                for k,label,unit in zip(AUX_KEYS,('模型类型','专家中间层宽度','每 token 激活专家数','无共享专家依据'),
                                        ('category','count','count','identifier')):
                    if _expert_missing(aux,k):
                        if k=='model_type':
                            require('context.'+k,label,unit,'填写真实部署的具体模型类型，不能由证明名称反推',
                                    '或指定 context.model_profile 的精确模型版本，已有合格七列可直接提供',
                                    '含 MoE 层，无共享专家证明须按实际模型类型核验',level)
                        else:
                            require('context.'+k,label,unit,'当前依据要求 qwen3_moe 及其冻结实现，宽度与数量为正整数',
                                    '或选择具备对应证据的精确版本模型档案，已有合格七列可直接提供','含 MoE 层',level)
            return
        if i in DEPS and not (i==8 and F[3] in x and precision_name(x[F[3]]) is None):
            for j in DEPS[i]:
                trace(j,level)
            return
        why='已给未知，该层要求有效值' if force else '未提供原始资料'
        if i in STRUCT:
            why+='，结构档案状态 '+profile
        if i==8:
            why='权重格式无明确映射，不推测位数'
        require(F[i],NAMES[i],DICT[F[i]]['canonical_unit'],condition(i),alternative(i),why,level)
    mandatory={'L0':(6,), 'L0A':(6,16), 'L1':(6,16,21),'L2':(6,16,21,29),
               'L3':(6,16,21,29,*range(46,54)), 'L4':(6,16,21,29,*range(46,54)),
               'B2':(19,), 'B3':(6,19), 'B4':(6,19), 'B5':(6,19)}
    for level,data in levels.items():
        for k in data['missing']:
            trace(I[k],level)
        for i in mandatory.get(level,()):
            if F[i] in x and x[F[i]] is None:
                trace(i,level,True)
        if level=='L4' and not data['available']:
            for i in (*PHYS,*range(57,64)):
                if F[i] in x and x[F[i]] is None:
                    trace(i,level,True)
    for level,data in levels.items():
        data['missing_inputs']=[k for k in sorted(out) if level in out[k]['levels']]
    return {k:out[k] for k in sorted(out)}


def _options(source,x,aux):
    l,b=source.get('L'),source.get('B')
    if l is not None and l not in LS or b is not None and b not in BS:
        raise ValueError('unknown L or B')
    levels={}
    for level,cols in COLS.items():
        missing=[k for k in cols if k not in x]
        issue=None
        if not missing:
            row={k:x[k] for k in cols}
            try:
                if level in LS:
                    validate_ref(pd.DataFrame([row],columns=cols),L_SPEC[level])
                else:
                    validate_ratio(row,B_SPEC[level])
            except (TypeError,ValueError,ArithmeticError) as exc:
                issue=str(exc)
        available=not missing and issue is None
        levels[level]=dict(available=available,static_ready=available,missing=missing,issue=issue,
                           blockers=aux['physics_blockers'] if level=='L4' and not available else [],
                           identity=deepcopy(ref.PINS[level]) if level in LS else binding(level))
    roots=_requirements(x,aux,levels)
    combos=[]
    for i in LS:
        for j in BS:
            u,v=levels[i],levels[j]
            ok=u['available'] and v['available']
            combos.append(dict(L=i,B=j,available=ok,static_ready=ok,
                missing=sorted(set(u['missing']+v['missing'])),issues=[z['issue'] for z in (u,v) if z['issue']],
                missing_inputs=sorted(set(u['missing_inputs']+v['missing_inputs'])),blockers=u['blockers']))
    pair=next((r for r in combos if (r['L'],r['B'])==(l,b)),None)
    required=sorted(set(COLS.get(l,[])+COLS.get(b,[])))
    requested=[k for k in roots if (not l and not b) or set(roots[k]['levels']).intersection((l,b))]
    return dict(available=bool(pair and pair['available']),L=l,B=b,
                missing=(pair['missing']+pair['issues'] if pair else [k for k in ('L','B') if not source.get(k)]),
                levels=levels,combinations=combos,required=required,
                available_pairs=[r['L']+'+'+r['B'] for r in combos if r['available']],
                missing_inputs=[deepcopy(roots[k]) for k in requested],all_missing_inputs=list(roots.values()),
                eligibility_scope='static_only',rule_version=RULE_VERSION)


def resolve_source(source):
    try:
        return _resolve_source(source)
    except OverflowError as exc:
        raise ValueError('feature outside finite numeric domain: '+str(exc)) from exc

def _resolve_source(source):
    """Single static resolver. No selection is required to query all twelve levels."""
    if not isinstance(source,dict):
        raise ValueError('expected deployment object')
    ctx=source.get('context',{})
    _context(ctx)
    x,ledger={},{}
    aux=dict(rule_version=RULE_VERSION,scope='instance',source_context=deepcopy(ctx))
    basis=ctx.get('length_summary_basis','exact')
    if basis!='exact':
        # Do not compare or project an approximate / different-population
        # summary, or external columns calculated from it. Keep its provenance.
        aux['length_summary']=dict(basis=basis,withheld={},reason=(
            '摘要为近似值' if basis=='approximate' else '摘要来自不同请求总体')+
            '，请补同总体、同单位的未舍入资料或基础长度列表')
    def put(i,v,origin,parents=(),record_key=None):
        _scalar(i,v)
        k=F[i]
        parents=[F[j] if type(j)==int else j for j in parents]
        candidate=dict(value=v,source=origin,dependencies=parents,record_key=record_key or k)
        if k in ledger and not _same(i,v,x[k]):
            raise ValueError('conflict '+k+' '+repr({'original':ledger[k]['candidates'],'candidate':candidate}))
        if k not in ledger:
            x[k]=v
            ledger[k]=dict(**candidate,unit=DICT[k]['canonical_unit'],name_zh=NAMES[i],candidates=[],
                           formula=DICT[k]['formula'],warning='reference proxy only' if i in HW else None)
            if i in JOINT_FORMULA:
                ledger[k].update(professional_formula=DICT[k]['formula'],formula=JOINT_FORMULA[i])
        ledger[k]['candidates'].append(candidate)
        if parents:
            ledger[k]['dependencies']=parents
    for name in ('features','reuse'):
        facts=source.get(name,{})
        if not isinstance(facts,dict):
            raise ValueError('expected mapping '+name)
        for k in sorted(facts):
            if k not in I:
                raise ValueError('not a standard predictor: '+k)
            if name=='reuse' and I[k] not in (1,6):
                raise ValueError('physical reuse limited to model and instance count')
            v=facts[k]
            if basis!='exact' and I[k]>=47:
                _scalar(I[k],v)
                aux['length_summary']['withheld'][k]=v
                continue
            put(I[k],v,'configuration_reuse' if name=='reuse' else 'supplied' if v is not None else 'explicit_unknown')
    if 'cards' in source:
        if type(source['cards'])!=int or source['cards']<=0:
            raise ValueError('cards must be positive instance integer')
        put(6,source['cards'],'deployment.cards',record_key='cards')
    values,config=resolve_profile(ctx,put,aux)
    for k in AUX_KEYS:
        if k in ctx:
            v=ctx[k]
            if v is not None:
                if k in ('moe_intermediate_size','active_expert_count'):
                    if type(v) not in (int,float) or not math.isfinite(v) or int(v)!=v or v<1:
                        raise ValueError('expected positive integer '+k)
                elif not isinstance(v,str) or not v.strip():
                    raise ValueError('invalid auxiliary field '+k)
            if k in values and v!=values[k]:
                raise ValueError('profile conflict '+k+' '+repr({'context.'+k:v,
                    'context.model_profile':values[k],'config':aux['model_profile'].get('config')}))
            values[k]=v
    aux.update(values)
    if aux.get('model_type')=='qwen3_moe' and (x.get(F[2])=='Dense Transformer' or x.get(F[37])==0):
        raise ValueError('qwen3_moe contradicts dense architecture or zero MoE layers')
    if 'planned_lengths' in ctx:
        stats=aggregate_lengths(ctx['planned_lengths'],ctx.get('repeat_count',1))
        aux['length_stats']=stats
        for i in range(47,54):
            key='planned_'+F[i].removeprefix('x_workload_benchmark_')
            put(i,stats[key],'Step3.planned_lengths',['context.planned_lengths'],key)
        put(54,stats['planned_sum_input_tokens_squared']/stats['planned_request_count'],
            'Step3.planned_lengths',['context.planned_lengths','context.repeat_count'],'sum_squared/count')
    elif 'repeat_count' in ctx:
        raise ValueError('repeat_count requires planned_lengths')
    # F8 is the first dependency gate. Check both provenance records before
    # producing F9, matching a hardware profile or deriving active-weight bytes.
    fmt=precision_name(x.get(F[3]))
    if fmt is not None:
        bits=ARITH[8][1](x[F[3]])
        if F[8] in x and not _same(8,x[F[8]],bits):
            raise ValueError('precision conflict F3 '+F[3]+' vs F8 '+F[8]+' '+repr(dict(
                precision=ledger[F[3]]['candidates'],bits=ledger[F[8]]['candidates'],
                expected_bits=bits,format=fmt,rule=RULE_VERSION)))
        put(8,bits,'derived',ARITH[8][0])
    _validate_stats(x)
    resolve_dtype(ctx,config,x,aux)
    p=None
    if source.get('gpu_profile_id') is not None:
        if x.get(F[1]) is None:
            # The choice of SKU must be intentional. Its name alone is not a deployment fact.
            from .catalog import snapshot,SOURCES
            import json
            valid={v['gpu_profile_id'] for v in json.loads(snapshot(SOURCES['gpu_specs']))['profiles'].values()}
            if not isinstance(source['gpu_profile_id'],str) or source['gpu_profile_id'] not in valid:
                raise ValueError('unknown gpu_profile_id')
            aux['profile_pending_model']=source['gpu_profile_id']
        else:
            p,aux['hardware']=hardware(x.get(F[1]),source['gpu_profile_id'])
    for i in ORDER:
        if i in HW and p:
            key=F[i].removeprefix('x_hardware_')
            if i==14:
                key=PEAK_KEYS.get(fmt)
                if key is None or key not in p:
                    continue
            put(i,p[key],'Step8.reference_profile',(*DAG[i],'gpu_profile_id'),key)
        if i in ARITH and i!=8:
            args,op=ARITH[i]
            if not all(F[j] in x for j in args):
                continue
            vals=[x[F[j]] for j in args]
            put(i,op(*vals) if None not in vals else None,'derived',args)
    aux['weight_precision']=dict(
        raw=x.get(F[3]),format=fmt,declared=F[3] in x,expected_bits=BITS.get(fmt),
        profile_key=PEAK_KEYS.get(fmt) if p else None,matched=bool(p and PEAK_KEYS.get(fmt) in p),
        sources={F[i]:[v['source'] for v in ledger[F[i]]['candidates']]
                 for i in (1,3,7,8,9,14) if F[i] in ledger},
        rule=RULE_VERSION)
    _check_physical(x)
    _static(x,aux,put)
    _check_physical(x)
    _physics(x,aux,put)
    groups=defaultdict(list)
    for k in F.values():
        if k not in ledger:
            continue
        entry=ledger[k]
        methods=[r['source'] for r in entry['candidates']]
        state=('structural_na' if 'Step8.structural_na' in methods else
               'unknown' if x[k] is None else 'known')
        entry.update(state=state,verified_by=methods[1:])
        groups[state].append(k)
    # Validate raw counts before float64 conversion. Retain their original JSON
    # types in candidates and give every route the identical professional dtype.
    ordered={}
    for k in F.values():
        if k not in x: continue
        v=x[k]
        if v is not None and DICT[k]['dtype']=='float64':
            if type(v) is int and int(float(v))!=v:
                raise ValueError('integer loses precision in float64 '+k)
            v=float(v)
        ordered[k]=v
        ledger[k]['value']=v
        ledger[k]['dtype']=DICT[k]['dtype']
    return dict(_options(source,ordered,aux),values=ordered,features=ordered,
                ledger={k:ledger[k] for k in ordered},provenance=dict(groups),auxiliary=aux)

