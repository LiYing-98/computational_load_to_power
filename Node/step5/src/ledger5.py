"""Node 5 accounting primitives. W unless specified. No inference from missing telemetry.

Summary accounting emits conditional arithmetic only. Publication or transfer requires
an independent review event bound to the exact evidence record. Never import upstream code.
"""
from collections import defaultdict
from hashlib import sha256
from math import fsum, isclose, isfinite
from statistics import mean, median
import json


def number(x):
    return type(x) in (float, int) and isfinite(x)


def nonneg(x):
    return number(x) and x >= 0


def integer(x, minimum=0):
    return type(x) is int and x >= minimum


def known(x):
    return isinstance(x, str) and x.strip().casefold() not in (
        '', '?', 'unknown', 'na', 'n/a', 'none', 'null', '未知', '无', '不详', '待核', '-')


def valid_config(d):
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
    if d.get('fleet') not in (None, '') and d.get('active_nodes') not in (None, '') and d['active_nodes'] > d['fleet']:
        return False
    return all(nonneg(d[k]) for k in ('hours', 'from_req_s', 'to_req_s') if d.get(k) not in (None, ''))


def scale(d):
    """One physical count, including shared services. Bias is directional and may be negative."""
    out = dict(accepted=False, subtotal_kW=None, single_W=None, energy_MWh=None, reason='数量、范围或功率非法')
    if not valid_config(d):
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
    total = 0 if n == 0 else power*n/1000
    h = d.get('hours')
    return dict(out, accepted=True, subtotal_kW=total, power_kW=total, single_W=power, reason='',
                count_unit='rack' if rack else 'node', energy_MWh=total*h/1000 if nonneg(h) else None)


def _gpu(d):
    if sum(k in d for k in ('Gt', 'G_all_W', 'ratio', 'G_active_group_W')) != 1:
        return None
    if 'ratio' in d:
        r, w = d['ratio'], d.get('reference_W')
        if d.get('ratio_matched') is True and nonneg(r) and nonneg(w) and w > 0:
            return r*w
        return None
    if 'G_active_group_W' not in d:
        return d.get('Gt', d.get('G_all_W')) if 'inactive_W' not in d else None
    active, installed = d.get('active'), d.get('installed')
    extras, live = d.get('inactive_W'), d['G_active_group_W']
    if (integer(active, 1) and integer(installed, 1) and isinstance(extras, (list, tuple))
            and installed-active == len(extras) and all(nonneg(v) for v in extras) and nonneg(live)):
        return live+fsum(extras)
    return None


def account(d):
    """Select exactly one route. Gt/G_all_W denotes all installed physical cards."""
    z = dict(accepted=False, reason='缺少完整路径', Gt=None, Bt=None, Ct=None, Rt=None, Nt=None, Bb=None, Rb=None)
    if not valid_config(d) or d.get('same_boundary', True) is not True:
        return dict(z, reason='配置非法或计量范围不一致')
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
            bb = d['Bb']
            route = 'Bb+Gt'
        elif all(nonneg(d.get(k)) for k in ('Nb', 'Gb')):
            bb = d['Nb']-d['Gb']
            route = 'Nb+(Gt-Gb)'
        else:
            return dict(z, reason='缺少已核实的基准或基准全卡')
        if not nonneg(bb):
            return dict(z, reason='基准为负，留待诊断')
        z['Bb'] = bb
        if number(d.get('dB')):
            delta = d['dB']
            route += '+dB'
        elif all(number(d.get(k)) for k in ('dC', 'dR')):
            delta = d['dC']+d['dR']
            route += '+dC+dR'
        else:
            return dict(z, reason='没有完整增量')
        if present('Cb', 'Rb'):
            cb = d.get('Cb') if present('Cb') else bb-d['Rb']
            rb = bb-cb
            if not nonneg(rb) or not nonneg(cb) or (present('Rb') and not isclose(d['Rb'], rb, abs_tol=1e-9)):
                return dict(z, reason='基准不闭合')
            z.update(Rb=rb)
            if present('dC'):
                z.update(Ct=cb+d['dC'], Rt=rb+d['dR'])
                if min(z['Ct'], z['Rt']) < 0:
                    return dict(z, reason='目标态分项为负')
        z.update(Bt=bb+delta, path=route)
    if not nonneg(z['Bt']):
        return dict(z, reason='目标态非卡为负')
    return dict(z, Nt=gt+z['Bt'], accepted=True, reason='')


def fingerprint(record):
    return sha256(json.dumps(record, sort_keys=True, separators=(',', ':'), allow_nan=False, ensure_ascii=False).encode()).hexdigest()


def grants(records, events, request, scope='planning'):
    """Return all exact matches. A caller must reject ambiguous or absent matches.

    Event scope is one permission. A later revocation invalidates only that permission.
    """
    if scope not in ('local', 'planning') or not valid_config(request):
        return []
    records_by_id = defaultdict(dict)
    for r in records:
        if known(r.get('record_id')):
            records_by_id[r['record_id']][fingerprint(r)] = r
    events_by_id = defaultdict(list)
    for e in events:
        if e.get('scope') == scope and known(e.get('record_id')):
            events_by_id[e['record_id']].append(e)
    matches = []
    for key, items in records_by_id.items():
        history = events_by_id.get(key)
        if len(items) != 1 or not history or not all(integer(e.get('revision'), 1) for e in history):
            continue
        sig, r = next(iter(items.items()))
        latest = max(e['revision'] for e in history)
        decisions = {fingerprint(e): e for e in history if e['revision'] == latest}
        if len(decisions) != 1:
            continue
        e = next(iter(decisions.values()))
        if e.get('status') != 'approved' or not known(e.get('reviewer')) or e.get('fingerprint') != sig:
            continue
        if not valid_config(r) or not all(known(r.get(k)) for k in ('source_id', 'version', 'host_id', 'evidence_id')):
            continue
        if r.get('provenance') != 'derived' or r.get('verified_NG') is not True or not nonneg(r.get('value_W')):
            continue
        if r.get('component') not in ('B', 'R') or r.get('state') not in ('S0', 'S1', 'S2'):
            continue
        if r['component'] == 'R' and r.get('verified_C') is not True:
            continue
        if not integer(r.get('installed_gpus'), 1):
            continue
        fields = ['target_id', 'component', 'boundary', 'gpu_sku', 'installed_gpus', 'state', 'policy']
        if scope == 'local':
            fields.append('host_id')
        else:
            if not known(r.get('transfer_basis')) or not integer(r.get('sockets'), 1):
                continue
            fields.extend(['cpu_sku', 'sockets'])
        if r['state'] in ('S1', 'S2'):
            fields.extend(['deployment_id', 'active_gpus', 'service_mode'])
        if r['state'] == 'S2':
            fields.append('planned_level')
        if not all((known(r.get(k)) or nonneg(r.get(k))) and request.get(k) == r[k] for k in fields):
            continue
        if not all(request.get(k) in (None, '') or request[k] == r.get(k) for k in (
                'platform', 'cpu_sku', 'sockets', 'active_gpus', 'model', 'instances', 'dimm_count',
                'memory_GB', 'cooling', 'power_limit_W', 'deployment_id', 'service_mode', 'planned_level')):
            continue
        matches.append(r)
    return sorted(matches, key=lambda x: x['record_id'])


def coverage(target_ids, records, events, requests, scope='planning'):
    targets = set(target_ids)
    covered = {q['target_id'] for q in requests if q['target_id'] in targets and len(grants(records, events, q, scope)) == 1}
    return dict(denominator=len(targets), covered=len(covered), rejected=len(targets-covered))


def resolve_topology(host, domain, ids, inventory, mapping):
    """Aliases are supplied by an authenticated experiment manifest, never string guessed."""
    if not isinstance(mapping, dict) or mapping.get('host') != host or mapping.get('domain') != domain:
        return None
    if not known(host) or not known(mapping.get('proof')) or not isinstance(mapping.get('aliases'), dict):
        return None
    alias = mapping['aliases']
    try:
        canonical = [alias[str(j)] for j in ids]
    except (TypeError, KeyError):
        return None
    return canonical if complete_ids(canonical, inventory, len(inventory)) else None


def complete_ids(ids, inventory, n):
    if not integer(n, 1) or not isinstance(ids, (list, tuple)) or not isinstance(inventory, (list, tuple)):
        return False
    if len(ids) != n or len(inventory) != n:
        return False
    def canonical(v):
        if integer(v):
            return str(v)
        if known(v):
            v = v.strip()
            return str(int(v)) if v.isdecimal() else v
        return ''
    a, b = {canonical(x) for x in ids}, {canonical(x) for x in inventory}
    return a == b and '' not in a and len(a) == n


def decompose(d):
    """One approved measurement basis per call, no joining disjoint NG and NGC masks."""
    z = dict(G_W=None, C_W=None, B_W=None, R_W=None, R_without_DRAM_W=None, B_raw_W=None, R_raw_W=None,
             subtract_DRAM_again=False, flag_negative=False, approved=False, qualified_for_AC=False, reason='')
    def reject(why):
        return dict(z, reason=why)
    if not valid_config(d):
        return reject('非法设备数')
    if d.get('count_unit') != 'node':
        return reject('机柜或未知边界')
    if d.get('measured') != d.get('requested') or d.get('measured') not in ('AC', 'DC'):
        return reject('输入输出边界不符')
    if not all(d.get(k) is True for k in ('independent_N', 'synced', 'full_gpu_domain')):
        return reject('缺独立总表、全卡边界或同步证据')
    if d.get('statistic') not in ('time_mean', 'energy_over_time'):
        return reject('非共同时间均值')
    if not known(d.get('mask_N')) or d['mask_N'] != d.get('mask_G'):
        return reject('整机与全卡时段不一致')
    if not known_host(d.get('N_host')) or d['N_host'] != d.get('G_host'):
        return reject('整机与全卡主机不一致')
    if not integer(d.get('feeds_installed'), 1) or d.get('feeds_measured') != d.get('feeds_installed'):
        return reject('整机供电路缺失')
    if not nonneg(d.get('N_W')):
        return reject('缺整机输入')
    n = d.get('gpu_installed')
    if not complete_ids(d.get('physical_gpu_ids'), d.get('inventory_gpu'), n):
        return reject('全卡覆盖不足')
    if d.get('gpu_W') is not None:
        gpu = d['gpu_W']
        if not isinstance(gpu, (list, tuple)) or len(gpu) != n or not all(nonneg(x) for x in gpu):
            return reject('全卡覆盖不足')
        if d.get('G_W') is not None:
            return reject('组功率与逐卡重复')
        g = fsum(gpu)
    elif nonneg(d.get('G_W')) and d.get('group_verified') is True:
        g = d['G_W']
    else:
        return reject('全卡覆盖不足')
    b = d['N_W']-g
    z.update(G_W=g, B_raw_W=b, flag_negative=b < 0)
    if b < 0:
        return reject('非卡合计负差，未截零')
    z.update(B_W=b, qualified_for_AC=d['measured']=='AC')
    cpu = d.get('cpu_W')
    if not isinstance(cpu, (tuple, list)) or len(cpu) != d.get('sockets') or not all(nonneg(x) for x in cpu):
        return reject('缺全封装，仅可算 B')
    if (d.get('scope') != 'all_packages' or d.get('separate_domains') is not True or
            d.get('mask_C') != d['mask_N'] or d.get('C_host') != d['N_host'] or
            not complete_ids(d.get('physical_cpu_ids'), d.get('inventory_cpu'), d.get('sockets'))):
        return reject('CPU 边界、拓扑或有效时窗不匹配')
    c = fsum(cpu)
    r = b-c
    z.update(C_W=c, R_raw_W=r, flag_negative=r < 0)
    if r < 0:
        return reject('余项负差，未截零')
    z['R_W'] = r
    dram = d.get('DRAM_separate_W')
    if nonneg(dram) and d.get('DRAM_in_CPU_W') is None and d.get('separate_DRAM') is True and dram <= r:
        z['R_without_DRAM_W'] = r - dram
    return z


def known_host(x):
    return known(x) or integer(x)


def change(before, after):
    if not number(before) or not number(after):
        raise ValueError('缺端点')
    return dict(delta=after-before, cut=before-after)


def endpoint(d):
    return dict(endpoint_cut_W=change(d['start_mean'], d['end_mean'])['cut'], guaranteed_cut_W=None)


def state(d):
    """Aggregate service-event proof over a whole interval, never infer from a single sample."""
    if d.get('stable') is not True or d.get('background_clean') is not True or d.get('events_complete') is not True:
        return None
    zeros = all(nonneg(d.get(k)) and d[k] == 0 for k in ('arrivals', 'waiting', 'inflight', 'decoding'))
    no_calls = d.get('overlaps_call') is False
    if zeros and no_calls and d.get('engine_loaded') is False and d.get('resident') is False:
        return 'S0'
    if not (d.get('engine_loaded') is True and d.get('resident') is True and d.get('warm') is True):
        return None
    if zeros and no_calls and d.get('ready') is True and d.get('service_mode') in ('online', 'online_timed', 'online_finite'):
        return 'S1'
    if (nonneg(d.get('arrivals')) and d['arrivals'] > 0 and nonneg(d.get('completed'))
            and d['completed'] > 0 and known(d.get('deployment_id'))):
        return 'S2'
    return None


def scenario(d):
    return dict(scenario_allowed=d.get('allow_scenario') is True, measured=d.get('provenance') == 'raw_measured')


def quantile(xs, q):
    if not xs or not all(number(v) for v in xs) or not nonneg(q) or q > 1:
        raise ValueError('分位数输入非法')
    xs = sorted(xs)
    pos = q*(len(xs)-1)
    j = int(pos)
    return xs[j]+(pos-j)*(xs[min(j+1, len(xs)-1)]-xs[j])


def difference_quantile(d):
    if d.get('method') != 'linear':
        raise ValueError('仅支持线性插值')
    differences = [n-g for n,g in zip(d['N_W'], d['G_W'], strict=True)]
    return dict(B_W=differences, B_p90_W=quantile(differences,d['q']))


def pair_summary(rows, q=0.9):
    """Validate both endpoints before collapsing the duplicated directional error."""
    group, endpoints = defaultdict(list), set()
    for r in rows:
        k = tuple(r.get(v) for v in ('mode', 'model_id', 'pair_id'))
        w = r.get('window_id')
        if not all(known(x) for x in (*k, w, r.get('scan'))) or not nonneg(r.get('abs_error_W')):
            raise ValueError('配对键、窗口键或误差非法')
        if (*k, w) in endpoints:
            raise ValueError('重复端点')
        endpoints.add((*k, w))
        if 'truth_W' in r or 'prediction_W' in r:
            t, p = r.get('truth_W'), r.get('prediction_W')
            if not (number(t) and number(p) and isclose(abs(t-p), r['abs_error_W'], rel_tol=0, abs_tol=1e-8)):
                raise ValueError('端点绝差与调档真值和预测不一致')
        group[k].append(r)
    if len({k[:2] for k in group}) != 1:
        raise ValueError('按工况和模型分别评分')
    errors = []
    for k, pair in group.items():
        if len(pair) != 2:
            raise ValueError('配对缺端或多端')
        a,b = pair
        if any(a.get(f) != b.get(f) for f in ('scan', 'truth_W', 'prediction_W', 'abs_error_W')):
            raise ValueError('端点不一致')
        errors.append(a['abs_error_W'])
    return dict(pairs=len(errors), MAE_W=mean(errors), P90_W=quantile(errors,q))


def valid_split(d):
    if d.get('regime') not in ('P','K','X'):
        return False
    if 'train_parent' not in d or 'test_parent' not in d:
        return False
    if d['regime']=='P' and (d.get('held_level') not in ('host','family','configuration') or not d.get('train_host') or not d.get('test_host')):
        return False
    for scope in ('parent','baseline','family','host','session','window','run','configuration'):
        a,b = d.get('train_'+scope, []), d.get('test_'+scope, [])
        if not all(isinstance(x, (list,tuple)) and all(known(i) for i in x) for x in (a,b)):
            return False
        if scope == 'parent' and (not a or not b):
            return False
        if scope in ('family', 'host', 'session','configuration') and scope != d.get('held_level') and not (scope=='host' and d['regime']=='P'):
            continue
        if scope == d.get('held_level') and (not a or not b):
            return False
        if set(a) & set(b):
            return False
    if d['regime']=='K':
        t, end = d.get('test_start'), d.get('calibration_end')
        if not number(t) or not number(end) or end > t:
            return False
    if d['regime']=='P' and 'calibration_end' in d:
        return False
    return True


def feature_allowed(d):
    permitted = {'installed_gpus','active_gpus','gpu_sku','sockets','cpu_sku','deployment_id','plan_req_s',
                 'planned_level','batch','input_tokens_plan','output_tokens_plan','policy','dimm_count',
                 'memory_GB','cooling','service_mode','precision','TP','model','instances'}
    k = d.get('feature')
    if d.get('component')=='C' and k in ('gpu_hat_W','gpu_measured_W','G_pred_W','G_W'):
        return False
    if d.get('regime')=='X':
        return known(k)
    if d.get('regime')=='K' and k=='calibration_W':
        return valid_split(d)
    return d.get('regime') in ('P','K') and k in permitted


def conditional_error(d):
    return dict(conditional_node_error_W=d['G_observed']+d['Bhat']-d['N'], end_to_end=False)


def operator_identity(d):
    c,r = d['C'],d['R']
    b = [x+y for x,y in zip(c,r,strict=True)]
    result = dict(B_mean=mean(b), CR_mean=mean(c)+mean(r), median_B=median(b),
                  median_C_plus_median_R=median(c)+median(r))
    if 'x' not in d:
        return result
    x, test, alpha = d['x'], d['test_x'], d.get('ridge',0)
    w = d.get('weights',[1]*len(x))
    if len(x)!=len(b) or len(w)!=len(x) or not all(nonneg(a) and a>0 for a in w) or not nonneg(alpha):
        raise ValueError('非法权重或长度')
    def project(ys, train):
        if not train or any(not integer(i) or i>=len(x) for i in train):
            raise ValueError('训练键非法')
        ave = lambda y: fsum(w[i]*y[i] for i in train)/fsum(w[i] for i in train)
        xm, ym = ave(x),ave(ys)
        spread = fsum(w[i]*(x[i]-xm)**2 for i in train) + alpha
        if not spread:
            raise ValueError('负荷无变化')
        slope = fsum(w[i]*(x[i]-xm)*(ys[i]-ym) for i in train)/spread
        return ym+(test-xm)*slope
    fits = [d.get('train_'+s,list(range(len(x)))) for s in ('B','C','R')]
    direct,c_fit,r_fit = (project(y,t) for y,t in zip((b,c,r),fits))
    same = fits[0]==fits[1]==fits[2]
    return dict(result, direct=direct, split=c_fit+r_fit, same_support=same,
                equal_predictions=isclose(direct,c_fit+r_fit,rel_tol=0,abs_tol=1e-9),atol=1e-9)


def mse_terms(d):
    pairs=list(zip(d['eC_W'],d['eR_W'],strict=True))
    a = mean((c+r)**2 for c,r in pairs)
    c2,r2 = mean(c*c for c,r in pairs),mean(r*r for c,r in pairs)
    cross = 2*mean(c*r for c,r in pairs)
    return dict(B_MSE=a, C_MSE=c2, R_MSE=r2, twice_mean_product=cross, gap=a-c2-r2-cross)


def score_support(d):
    ids = set(d['demands'])
    a,b = set(d['direct']),set(d['split'])
    if not (a|b)<=ids or not ids:
        raise ValueError('预测键不在需求内')
    return dict(demands=len(ids), common=len(a&b), direct_coverage=len(a)/len(ids), split_coverage=len(b)/len(ids),
                only_direct=len(a-b), only_split=len(b-a), ignored=len(ids-(a|b)))
