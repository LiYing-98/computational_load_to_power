"""Offline conditional arithmetic only. A usable result is never an approval.

See revision/tests/account/README.md for the relative-power evidence fields.
In particular, a power ratio k may exceed 1. The independent load variable rho
in the frozen variable-load GPU API is constrained to (0,1).
"""
from fractions import Fraction
from math import fsum, isclose, isfinite


def number(x):
    try:
        return type(x) in (float, int) and isfinite(x)
    except OverflowError:
        return False


def nonneg(x):
    return number(x) and x >= 0


def integer(x, minimum=0):
    return type(x) is int and number(x) and x >= minimum


def known(x):
    return isinstance(x, str) and x.strip().casefold() not in (
        '', '?', 'unknown', 'na', 'n/a', 'none', 'null', '未知', '无', '不详', '待核', '-')


def valid_config(d):
    if not isinstance(d, dict):
        return False
    if 'target' in d and not known(d['target']):
        return False
    if any(type(v) in (float,int) and not number(v) for v in d.values()):
        return False
    for k in ('count', 'nodes', 'fleet', 'active_nodes', 'racks', 'active', 'gpu_active', 'active_gpus',
              'installed', 'gpu_installed', 'installed_gpus', 'sockets', 'services_each', 'instances', 'nodes_per_rack'):
        minimum = int(k in ('installed', 'gpu_installed', 'installed_gpus', 'sockets', 'services_each', 'instances', 'nodes_per_rack'))
        if d.get(k) not in (None, '') and not integer(d[k], minimum):
            return False
    for names in (('active', 'gpu_active', 'active_gpus'), ('installed', 'gpu_installed', 'installed_gpus')):
        if len({d[k] for k in names if d.get(k) not in (None, '')}) > 1:
            return False
    installed = next((d[k] for k in ('installed', 'gpu_installed', 'installed_gpus') if d.get(k) not in (None, '')), None)
    active = next((d[k] for k in ('active', 'gpu_active', 'active_gpus') if d.get(k) not in (None, '')), None)
    if installed is not None and active is not None and active > installed:
        return False
    used = lambda k: d.get(k) not in (None, '')
    if used('nodes') and used('active_nodes'):
        return False
    rack = used('racks') or d.get('count_unit') == 'rack'
    if rack and (d.get('count_unit','rack') != 'rack' or any(used(k) for k in ('fleet','active_nodes','nodes'))):
        return False
    if used('count') and any(used(k) and d[k] != d['count'] for k in ('fleet','racks')):
        return False
    if any(used(k) and used(t) and d[k] > d[t] for k in ('active_nodes','nodes') for t in ('fleet','count')):
        return False
    return all(nonneg(d[k]) for k in ('hours', 'from_req_s', 'to_req_s') if d.get(k) not in (None, ''))


def _scale(d):
    """One physical count, including shared services. Bias is directional and may be negative."""
    out = dict(accepted=False, subtotal_kW=None, single_W=None, energy_MWh=None, reason='数量、范围或功率非法')
    if not valid_config(d) or any(d.get(k) in (None,'') for k in d if k in (
            'nodes','count','active_nodes','fleet','racks','nodes_per_rack','instances','services_each')):
        return out
    if d.get('count_unit','node') not in ('node','rack') or set(d)-{
            'nodes','count','active_nodes','fleet','racks','nodes_per_rack','count_unit',
            'power_each','shared_B_W','power_W_per_rack','bias_W','before_bias_W','after_bias_W',
            'instances','services_each','hours'}:
        return out
    if ('racks' not in d and 'nodes_per_rack' in d) or (
            'racks' in d and any(k in d for k in ('instances','services_each'))):
        return out
    rack = 'racks' in d or 'power_W_per_rack' in d
    if rack and any(k in d for k in ('active_nodes', 'nodes', 'fleet', 'power_each', 'shared_B_W')):
        return dict(out, reason='柜数与节点数量不可同时计入')
    if 'active_nodes' in d and 'nodes' in d:
        return dict(out, reason='重复开机数')
    n = d.get('racks') if rack else d.get('active_nodes', d.get('nodes'))
    if not integer(n):
        return out
    if any(k in d for k in ('bias_W', 'before_bias_W', 'after_bias_W')):
        if any(k in d for k in ('shared_B_W', 'power_each', 'power_W_per_rack')):
            return dict(out, reason='偏差与功率应分别核算')
        if 'bias_W' in d:
            if 'before_bias_W' in d or 'after_bias_W' in d or not number(d['bias_W']):
                return out
            power = d['bias_W']
        elif all(number(d.get(k)) for k in ('before_bias_W', 'after_bias_W')):
            power = d['before_bias_W'] - d['after_bias_W']
            out['cut_bias_kW'] = power*n/1000
        else:
            return out
    else:
        if sum(k in d for k in ('shared_B_W', 'power_each', 'power_W_per_rack')) > 1:
            return dict(out, reason='重复基载')
        power = d.get('power_W_per_rack') if rack else d.get('shared_B_W', d.get('power_each'))
        if power is None:
            if n:
                return dict(out, reason='缺少单机或单柜功率')
        elif not nonneg(power):
            return out
    if 'instances' in d and 'services_each' in d and d['instances'] != d['services_each']:
        return dict(out, reason='实例与服务计数冲突')
    total = 0 if n == 0 else power*n/1000
    h = d.get('hours')
    return dict(out, accepted=True, subtotal_kW=total, power_kW=total, single_W=power, reason='',
                count_unit='rack' if rack else 'node', energy_MWh=total*h/1000 if nonneg(h) else None)


def scale(d):
    try:
        z = _scale(d)
        if not any(v is not None and not number(v) for k,v in z.items()
                   if k in ('subtotal_kW','energy_MWh','single_W','cut_bias_kW')):
            return z
    except OverflowError:
        pass
    return dict(accepted=False, subtotal_kW=None, single_W=None, energy_MWh=None, reason='规模乘积越界')


def _watts(value):
    # Preserve decimal input equality at the feasibility boundary, including
    # e.g. 0.3 - 0.1 - 0.2. No epsilon is added to the available budget.
    return value if type(value) is int else Fraction(str(value))


def _reported_watts(value):
    # Preserve the public int/float representation of the original arithmetic.
    return value if type(value) is int else float(value)


def _node(d, request):
    """Select exactly one route. Gt/G_all_W denotes all installed physical cards."""
    z = dict(accepted=False, reason='缺少完整路径', Gt=None, Bt=None, Ct=None, Rt=None, Nt=None, Bb=None, Rb=None)
    if not valid_config(d) or d.get('same_boundary', True) is not True:
        return dict(z, reason='配置非法或计量范围不一致')
    _context(d, request)
    gt = _gpu(d)
    if not nonneg(gt):
        return dict(z, reason='全卡覆盖不足、重复或相对参考不明')
    z['Gt'] = gt
    if any(d.get(k) is not None and not nonneg(d[k]) for k in ('Nb', 'Gb', 'Cb', 'Bb', 'Rb', 'Bt', 'Ct', 'Rt')):
        return dict(z, reason='功率缺失或非法')
    present = lambda *keys: any(d.get(k) is not None for k in keys)
    if present('Bt', 'Ct', 'Rt'):
        if present('dB', 'dC', 'dR', 'Nb', 'Gb', 'Bb', 'Cb', 'Rb') or (present('Bt') and present('Ct', 'Rt')):
            return dict(z, reason='路径互斥，禁止重复计入')
        if present('Bt'):
            z.update(Bt=d['Bt'], path='G+B')
        elif all(nonneg(d.get(k)) for k in ('Ct', 'Rt')):
            z.update(Bt=d['Ct']+d['Rt'], Ct=d['Ct'], Rt=d['Rt'], path='G+C+R')
        else:
            return z
    else:
        if present('dB') and present('dC', 'dR'):
            return dict(z, reason='dB 与 dC+dR 必须二选一')
        if present('Nb', 'Gb') and present('Bb'):
            return dict(z, reason='整机与非卡基准重复')
        if present('Bb'):
            bb = _watts(d['Bb'])
            route = 'Bb+Gt'
        elif all(nonneg(d.get(k)) for k in ('Nb', 'Gb')):
            bb = _watts(d['Nb']) - _watts(d['Gb'])
            route = 'Nb+(Gt-Gb)'
        else:
            return dict(z, reason='缺少已核实的基准或基准全卡')
        if bb < 0:
            return dict(z, reason='基准为负，留待诊断')
        z['Bb'] = _reported_watts(bb)
        if number(d.get('dB')):
            delta = _watts(d['dB'])
            route += '+dB'
        elif all(number(d.get(k)) for k in ('dC', 'dR')):
            dc, dr = _watts(d['dC']), _watts(d['dR'])
            # Each baseline component must fund its own decrease. A rise in
            # the other component cannot offset an impossible starting split.
            if max(0, -dc) + max(0, -dr) > bb:
                return dict(z, reason='基准 B 不足以覆盖各分项下降量，无非负分解')
            delta = dc + dr
            route += '+dC+dR'
        else:
            return dict(z, reason='没有完整增量')
        if present('Cb', 'Rb'):
            cb = _watts(d['Cb']) if present('Cb') else bb - _watts(d['Rb'])
            rb = _watts(d['Rb']) if present('Rb') else bb - cb
            if not (0 <= cb <= bb and 0 <= rb <= bb) or abs(cb + rb - bb) > Fraction(1, 10**9):
                return dict(z, reason='基准不闭合')
            z.update(Rb=_reported_watts(rb))
            if present('dC'):
                if cb + dc < 0 or rb + dr < 0:
                    return dict(z, reason='目标态分项为负')
                z.update(Ct=_reported_watts(cb + dc), Rt=_reported_watts(rb + dr))
        z.update(Bt=_reported_watts(bb + delta), path=route)
    if not nonneg(z['Bt']):
        return dict(z, reason='目标态非卡为负')
    if not number(gt+z['Bt']):
        raise ValueError('整机功率越界')
    return dict(z, Nt=gt+z['Bt'], accepted=True, reason='')



_ABSOLUTE = {'Gt', 'G_all_W', 'G_active_group_W'}
_RATIO = {'ratio', 'reference_W', 'ratio_scope', 'ratio_contract', 'ratio_definition', 'prediction_key',
          'ratio_matched', 'numerator', 'denominator', 'api', 'reference_window_id', 'reference_reading_key'}
_POWER = {'Nb','Gb','Cb','Bb','Rb','Bt','Ct','Rt','dB','dC','dR'}
_SPARE = {'inactive_W','inactive_gpu_ids','inactive_host_id','inactive_window_id'}
_BOUNDARY = {'boundary','N_boundary','B_boundary','R_boundary','C_boundary','G_boundary',
             'reference_boundary','target_boundary'}
_CARDS = {'physical_gpu_ids','active_gpu_ids'}
_FIELDS = (_ABSOLUTE | _RATIO | _POWER | _SPARE | _BOUNDARY | _CARDS |
           {'installed','active','host_id','deployment_id','window_id','same_boundary','count_unit','unit'})


def _context(d, q):
    if set(d)-_FIELDS:
        raise ValueError('单机分项包含未声明字段或重复基载')
    if any(d.get(k,v)!=v for k,v in [('count_unit','node'), ('unit','W/台')]):
        raise ValueError('分项仅按物理单机 W 核算')
    if any(not number(d[k]) for k in (_POWER|_ABSOLUTE|{'ratio','reference_W'}) & d.keys()):
        raise ValueError('功率或比值必须为有限数')
    for k in _BOUNDARY & d.keys():
        if not known(d[k]):
            raise ValueError('显式指定了未知的计量边界')
    contexts=[d]
    if q is not None:
        if not valid_config(q) or q.get('count_unit','node')!='node' or not known(q.get('boundary')):
            raise ValueError('无有效单机请求')
        if d.get('same_boundary') is not True:
            raise ValueError('未声明相同单机边界')
        if d.get('installed')!=q.get('installed_gpus') or d.get('active')!=q.get('active_gpus'):
            raise ValueError('顶层与分项卡数不一致')
        if any(k in q and q[k]!=d.get(k) for k in ('host_id','window_id','deployment_id')):
            raise ValueError('顶层与分项主机、部署或目标窗不一致')
        if (_RATIO|_POWER|_ABSOLUTE|_SPARE) & q.keys():
            raise ValueError('顶层重复声明核算项')
        contexts.append(q)
        if 'ratio' in d and 'time_scale_s' in q and (
                not isinstance(d.get('numerator'),dict) or q['time_scale_s']!=d['numerator'].get('duration_s')):
            raise ValueError('顶层与目标时间尺度不一致')
    if len({v[k] for v in contexts for k in _BOUNDARY & v.keys()})>1:
        raise ValueError('顶层、基准与目标计量边界冲突')


def _ids(devices, n):
    if not integer(n) or not isinstance(devices,(list,tuple)) or len(devices)!=n:
        raise ValueError('物理卡数或卡号清单不全')
    def code(x):
        if integer(x):
            return str(x)
        if not known(x):
            raise ValueError('卡号不明')
        k=x.strip()
        return str(int(k)) if k.isdecimal() else k
    result = {code(x) for x in devices}
    if len(result)!=n:
        raise ValueError('物理卡重复或存在同号别名')
    return result


def _cards(d, required):
    n,a=d.get('installed'),d.get('active')
    if not required and not ((_CARDS|(_SPARE-{'inactive_W'})) & d.keys()):
        return None
    if not integer(n,1) or not integer(a) or a>n:
        raise ValueError('实装或参与卡数缺失或越界')
    cards = _ids(d.get('physical_gpu_ids'),n)
    active = _ids(d.get('active_gpu_ids'),a)
    if active - cards:
        raise ValueError('参与卡清单超出实装范围')
    return cards, active


def _combine(d, live, sets):
    n,a=d.get('installed'),d.get('active')
    if not integer(n,1) or not integer(a,1) or a>n or not nonneg(live):
        raise ValueError('参与卡组功率或卡数非法')
    extra=d.get('inactive_W',[])
    if not isinstance(extra,(list,tuple)) or len(extra)!=n-a or not all(nonneg(v) for v in extra):
        raise ValueError('未参与卡功率缺失、多报、为负或类型错误')
    if sets is not None and (a<n or _SPARE & d.keys()):
        if _ids(d.get('inactive_gpu_ids'),n-a)!=sets[0]-sets[1]:
            raise ValueError('未参与卡与实装清单差集不符')
        for key in ['host_id','window_id']:
            if not known(d.get(key)) or d.get('inactive_'+key)!=d[key]:
                raise ValueError('未参与卡与预测主机或目标窗不一致')
    return live+fsum(extra)


def _valid_gpu_output(d, group):
    # This validates the contract of an externally supplied result only.
    # No upstream model is imported, trusted for eligibility, fitted, or run here.
    api=d.get('api')
    if not isinstance(api,dict) or not known(api.get('prediction_key')):
        raise ValueError('缺 GPU 输出回查键')
    # The frozen predictor returns the candidate, k, optional watts, support,
    # warnings and transfer status. The caller binds this result to a trace,
    # input regime and physical group. Never infer the physical IDs by count.
    count = len(group)
    if 'prediction_key' in d and d['prediction_key'] != api['prediction_key']:
        raise ValueError('GPU 输出 prediction_key 与回查键不符')
    if 'gpu_ids' in api and _ids(api['gpu_ids'], count) != group:
        raise ValueError('GPU 输出 gpu_ids 与实际卡组不符')
    expected = {k: d[k] for k in ('host_id','deployment_id','ratio_contract','ratio_scope',
                                  'ratio_definition','window_id','reference_window_id',
                                  'reference_reading_key','reference_W')}
    expected.update(target_window_id=d['window_id'], measured_reference_power_W=d['reference_W'],
                    duration_s=d['numerator']['duration_s'], reference_duration_s=d['denominator']['duration_s'],
                    unit='W', statistic='steady_mean', transfer_validation_status='not_yet_validated')
    for key, value in expected.items():
        if key in api and (api[key] != value or (number(value) and not number(api[key]))):
            raise ValueError(f'GPU 输出 {key} 与分子、分母或冻结契约不符')
    other = set(api) - expected.keys() - {
        'prediction_key','gpu_ids','gpu_count','regime','relative_request_load','candidate_id',
        'predicted_power_ratio','predicted_power_W','support_status','warnings'}
    if other:
        raise ValueError('GPU 输出存在未约定的映射字段')
    if api.get('candidate_id')!='B3_extra_trees' or not integer(api.get('gpu_count'),1) or api['gpu_count']!=count:
        raise ValueError('GPU 候选或卡数与声明不一致')
    if not number(api.get('predicted_power_ratio')) or api['predicted_power_ratio']!=d['ratio']:
        raise ValueError('GPU 输出与比值不一致')
    if api.get('predicted_power_W') is not None and (
            not number(api['predicted_power_W']) or api['predicted_power_W'] <= 0 or not isclose(api['predicted_power_W'],
            d['reference_W']*d['ratio'],rel_tol=0,abs_tol=1e-6)):
        raise ValueError('GPU 输出的功率与同一参考不一致')
    rho=api.get('relative_request_load')
    if api.get('regime')=='variable_load':
        if d['window_id'] == d['reference_window_id']:
            raise ValueError('同一时段不能声明不同请求负荷')
        if not number(rho) or not 0<rho<1 or api.get('support_status')!='observed_neighbourhood':
            raise ValueError('GPU 变负荷请求超出契约或训练支持')
    elif api.get('regime')=='backlogged_reference':
        if ((rho is not None and (not number(rho) or rho!=1)) or d['ratio']!=1 or
                api.get('support_status')!='defined_reference_anchor'):
            raise ValueError('GPU 参考点定义错误')
    else:
        raise ValueError('GPU 契约未定义该工况')


def _relative(d):
    scope=d.get('ratio_scope')
    contract=d.get('ratio_contract')
    if scope not in ('all','active') or d.get('ratio_definition')!='G_target_W/G_reference_W':
        raise ValueError('缺少唯一作用域或分子分母定义')
    if d.get('ratio_matched',True) is not True or contract not in ('arithmetic_v1','step8_exp_1_2'):
        raise ValueError('相对功率契约不明或冲突')
    if not all(nonneg(d.get(k)) and d[k]>0 for k in ('ratio','reference_W')):
        raise ValueError('相对值或绝对参考功率缺失、非正')
    sets=_cards(d,True)
    group=sets[0 if scope=='all' else 1]
    if not group or not all(known(d.get(k)) for k in ('host_id','deployment_id','window_id')):
        raise ValueError('缺物理主机、部署、卡组或目标时段')
    for key in ('numerator','denominator'):
        side=d.get(key)
        if not isinstance(side,dict) or not known(side.get('window_id')):
            raise ValueError('缺分子或分母的时段')
        if any(side.get(k)!=d[k] for k in ('host_id','deployment_id','ratio_contract','ratio_scope')):
            raise ValueError('主机、部署、契约或卡组作用域不一致')
        side_keys={'host_id','deployment_id','ratio_contract','ratio_scope','unit','statistic',
                   'window_id','gpu_ids','duration_s'}
        if key=='denominator':
            side_keys.update({'W','measured','reading_key'})
        if set(side)!=side_keys:
            raise ValueError('分子或分母字段有缺失或冲突')
        if side.get('unit')!='W' or side.get('statistic')!='steady_mean':
            raise ValueError('需同定义的卡组稳态平均 W')
        if _ids(side.get('gpu_ids'),len(group)) != group:
            raise ValueError('比值与声明卡组不一致')
        if not nonneg(side.get('duration_s')) or side['duration_s']==0:
            raise ValueError('未声明有效时长')
        if key=='numerator' and side['window_id']!=d['window_id']:
            raise ValueError('分子与目标窗不一致')
        if key=='denominator' and (d.get('reference_window_id')!=side['window_id'] or
                                  d.get('reference_reading_key')!=side.get('reading_key') or
                                  side.get('measured') is not True or
                                  not known(side.get('reading_key')) or not number(side.get('W')) or
                                  side['W']!=d['reference_W']):
            raise ValueError('缺可回查的实测绝对参考 W 或锚点不一致')
    if d['numerator']['window_id']==d['denominator']['window_id'] and (
            d['ratio']!=1 or d['numerator']['duration_s']!=d['denominator']['duration_s']):
        raise ValueError('同一时段不能有矛盾比值或有效时长')
    if contract=='step8_exp_1_2':
        _valid_gpu_output(d,group)
    elif 'api' in d or 'prediction_key' in d:
        raise ValueError('算术试算不能同时声明预测契约')
    live=d['ratio']*d['reference_W']
    if scope=='active':
        return _combine(d,live,sets)
    if _SPARE & d.keys():
        raise ValueError('全卡比值已含未参与卡，不能再次传入')
    return live


def _gpu(d):
    if len((_ABSOLUTE|{'ratio'}) & d.keys())!=1:
        raise ValueError('全卡、参与卡组、相对值必须三选一')
    if 'ratio' in d:
        return _relative(d)
    if _RATIO & d.keys():
        raise ValueError('绝对功率不能再传相对量信息')
    sets=_cards(d,False)
    if 'G_active_group_W' in d:
        return _combine(d,d['G_active_group_W'],sets)
    if _SPARE & d.keys():
        raise ValueError('绝对全卡功率已含未参与卡')
    return d.get('Gt',d.get('G_all_W'))


def account(d, request=None):
    """Single physical-node arithmetic. The caller scales a successful result exactly once."""
    bad=dict(accepted=False,invalid_input=True,Gt=None,Bt=None,Ct=None,Rt=None,Nt=None,Bb=None,Rb=None)
    try:
        row=_node(d, request)
        return dict(row,invalid_input=not row['accepted'])
    except (ValueError,OverflowError,TypeError) as exc:
        return dict(bad,reason=str(exc))
