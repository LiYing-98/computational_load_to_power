"""Node 5 accounting primitives. W unless specified. No inference from missing telemetry.

Summary accounting emits conditional arithmetic only. Publication or transfer requires
an independent review event bound to the exact evidence record. Never import upstream code.
"""
from collections import defaultdict
from hashlib import sha256
from math import fsum, isclose, isfinite
from statistics import mean, median
import json


from account5r import number,nonneg,integer,known,valid_config,scale,_gpu,account
from admission5 import fingerprint,grants,coverage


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
