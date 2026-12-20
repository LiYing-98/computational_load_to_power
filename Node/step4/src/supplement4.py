"""Independent C1–C4 recomputation. Only the published CSVs, Python 3.12 stdlib.

All computation starts with decimal source columns. No kit outputs, GPU inputs to
CPU estimators, private caches, imputation or hyperparameter selection.
"""
from collections import Counter, defaultdict
from decimal import Decimal as D, ROUND_HALF_UP, localcontext
import json

from common4 import read, out, save


MODES = ('rate', 'finite', 'offline')
CN = dict(zip(MODES, ('在线定时', '在线有限请求', '离线批量')))
THRESHOLDS = (5, 10, 15)
FILES = ('kestrel/windows.csv', 'kestrel/joint_errors.csv', 'kestrel/predictions.csv',
         'kestrel/metrics.csv', 'audit/blackwell.csv', 'parameters/orfeo_serving.csv')
EPS = D('0.000001')


def require(test, label):
    if not test:
        raise ValueError(label)


def near(x, y, label):
    require(abs(D(x) - D(y)) <= EPS, label)


def mean(xs):
    values = list(xs)
    require(values, '空分母')
    return sum(values, D(0)) / len(values)


def lower(values):
    a = sorted(values)
    require(a, '无标定供体')
    return a[(len(a) - 1) // 2]


def by_id(rows, key):
    rows = list(rows)
    result = {r[key]: r for r in rows}
    require(len(result) == len(rows) and '' not in result, f'{key} 重复或缺失')
    return result


def stats(errors):
    """Absolute-error distribution; count exceedances strictly greater than k W."""
    ae = [abs(x) for x in errors]
    return dict(n=len(ae), MAE_W=mean(ae), max_W=max(ae),
                over_W={str(k): sum(x > k for x in ae) for k in THRESHOLDS})


def diagnostic(method, errors, ids):
    a = stats(errors)
    ranking = sorted(map(abs, errors))
    j, frac = divmod(9 * (len(ranking) - 1), 10)
    p90 = ranking[j] if frac == 0 else ranking[j] + (ranking[j + 1] - ranking[j]) * frac / 10
    return dict(method=method, n=a['n'], MAE_W=a['MAE_W'], bias_W=mean(errors),
                P90_W=p90, max_W=a['max_W'], worst_id=ids[max(range(len(errors)), key=lambda i: abs(errors[i]))],
                **{f'over_{k}W': v for k, v in a['over_W'].items()})


def value(r):
    return D(r['cpu_proxy_W'])


def summarize_training(rows):
    """Only explicitly selected development windows can contribute to C1/C2."""
    dev = [r for r in rows if r['assignment'] == 'development']
    require(len(dev) >= 5, '开发集不足五窗')
    first = dev[:5]
    # The only odd-size early training set has five windows. Median = third.
    return dict(first=first, early=lower(map(value, first)), own=lower(map(value, dev)),
                end=max(D(r['to_ts']) for r in first), dev=dev)


def run_input():
    source = read(FILES[0])
    by_id(source, 'window_id')
    clusters = defaultdict(list)
    for r in source:
        role = r['assignment']
        if role not in ('development', 'holdout'):
            require(r['state'] != 'S2' and not role, '未知运行划分')
            continue
        key = (r['host_id'], r['session_id'], r['mode'])
        require(all(key) and r['state'] == 'S2' and r['status'] == 'proxy_only', r['window_id'])
        require(value(r).is_finite() and D(r['to_ts']) > D(r['from_ts'])
                and D(r['covered_s']) > 0, '无效功率或时长 ' + r['window_id'])
        clusters[key].append(r)
    require(len(clusters) == len({k[0] for k in clusters}) == 3
            and {k[2] for k in clusters} == set(MODES), '异机或会话范围变化，应单独分组')
    data = {}
    for (_, _, mode), rows in clusters.items():
        data[mode] = sorted(rows, key=lambda r: (D(r['from_ts']), r['window_id']))
        dev, held = ({D(r['demand']) for r in rows if r['assignment'] == kind}
                     for kind in ('development', 'holdout'))
        require(dev and held and dev.isdisjoint(held), '训练与留出需求重叠 ' + mode)
        require(len({r['clock_origin'] for r in rows}) == 1, '会话计时起点不唯一 ' + mode)
    return source, data


def nlr(tables):
    source, data = run_input()
    training = {m: summarize_training(data[m]) for m in MODES}
    # Perturb every holdout label. Neither early nor full-dev estimates may move.
    for mode in MODES:
        masked = [dict(r, cpu_proxy_W='') if r['assignment'] == 'holdout' else r for r in data[mode]]
        require(summarize_training(masked) == training[mode], '标定受留出值影响')
    a2 = by_id((r for r in read(FILES[1]) if r['model_id'] == 'M0'), 'window_id')
    pred = read(FILES[2])
    historical = {name: by_id((r for r in pred if r['model_id'] == 'M0' and r['evaluation_id'] == name
                               and r['target'] == 'C2_proxy'), 'test_window_ids')
                  for name in ('K_hold_load', 'K_host_out')}
    held_ids = {r['window_id'] for r in source if r['assignment'] == 'holdout'}
    require(set(historical['K_hold_load']) == held_ids and set(a2) <= held_ids, '留出键不一致')
    pairs = defaultdict(list)
    for r in a2.values():
        pairs[r['pair']].append(r)
    for key, rows in pairs.items():
        require(len(rows) == 2 and len({r['scan'] for r in rows}) == 1
                and {r['window_id'] for r in rows} == set(key.split('__')), 'A2 配对键 ' + key)
    require(set(historical['K_host_out']) == {r['window_id'] for m in MODES for r in data[m]},
            '原全窗留一主机键不一致')

    c1, c2 = {}, {}
    pooled, old_all, old_by_host, pooled_ids = defaultdict(list), [], [], []
    # Original leave-one-host-out test ONLY. These all-window medians never
    # enter the 495-window comparison. The difference is visible in c2_donors.
    old_medians = {m: lower(map(value, data[m])) for m in MODES}
    excluded = Counter((r['state'], r['mode']) for r in source if not r['assignment'])
    for (state, mode), n in sorted(excluded.items()):
        tables['c1_scope'].append(dict(mode=mode, state=state, assignment='', n=n,
                                       reason='非 S2，未分配至开发或留出，不标定、不评分'))
    for mode in MODES:
        rows = data[mode]
        part = training[mode]
        first, dev, end = part['first'], part['dev'], part['end']
        early, own = part['early'], part['own']
        held = [r for r in rows if r['assignment'] == 'holdout']
        others = [m for m in MODES if m != mode]
        borrowed = mean(training[m]['own'] for m in others)
        old = mean(old_medians[m] for m in others)
        prefix = dict(mode=mode, host_id=rows[0]['host_id'], session_id=rows[0]['session_id'])
        ref_ids = [r['window_id'] for r in first]
        ids = [r['window_id'] for r in held]
        t0 = D(first[0]['from_ts'])
        covered = sum(D(r['covered_s']) for r in first)
        require(all(D(b['from_ts']) >= D(a['to_ts']) for a, b in zip(first, first[1:])), '标定窗交叠')
        elapsed = end - t0
        for rank, r in enumerate(first, 1):
            tables['c1_anchors'].append(dict(**prefix, rank=rank, window_id=r['window_id'],
                clock_origin=r['clock_origin'], from_ts=r['from_ts'], to_ts=r['to_ts'], covered_s=r['covered_s'],
                demand=r['demand'], load_unit=r['load_unit'], scan=r['scan'], cpu_proxy_W=r['cpu_proxy_W']))
        for m in others:
            d = data[m][0]
            require(d['host_id'] != prefix['host_id'], '供体不得与测试机相同')
            tables['c2_donors'].append(dict(**prefix, donor_mode=m, donor_host_id=d['host_id'],
                donor_session_id=d['session_id'], donor_dev_n=len(training[m]['dev']),
                donor_dev_lower_W=training[m]['own'], weight='0.5', borrowed_W=borrowed,
                historical_all_n=len(data[m]), historical_all_lower_W=old_medians[m],
                historical_borrowed_W=old))
        c1_errors, c2_errors = defaultdict(list), defaultdict(list)
        c1_ids, old_errors = [], []
        rank = 0
        for r in rows:
            wid = r['window_id']
            in_dev = r['assignment'] == 'development'
            after = D(r['from_ts']) >= end
            if in_dev:
                rank += 1
                why = '最早五窗标定，同时属于全开发集' if rank <= 5 else '全开发集标定'
            else:
                why = '在截止时刻或之后开始，纳入共同留出' if after else '早于五窗标定完成，C1 排除，C2 保留'
            y = value(r)
            old_error = old - y
            old_errors.append(old_error)
            near(old, historical['K_host_out'][wid]['prediction_W'], '原留一主机预测 ' + wid)
            key = dict(**prefix, window_id=wid, from_ts=r['from_ts'], to_ts=r['to_ts'],
                       scan=r['scan'], demand=r['demand'], load_unit=r['load_unit'], truth_proxy_W=y)
            tables['c2_membership'].append(dict(**key, assignment=r['assignment'], dev_rank=rank if in_dev else '',
                C1_use_early=wid in ref_ids, C1_test=not in_dev and after, C2_donor_dev=in_dev,
                C2_test=not in_dev, A2_pair=a2.get(wid, {}).get('pair', ''), C1_reason=why,
                historical_prediction_W=old, historical_error_W=old_error, historical_abs_W=abs(old_error)))
            if in_dev:
                continue
            near(own, historical['K_hold_load'][wid]['prediction_W'], '原本机预测 ' + wid)
            valid = dict(**key, cutoff_s=end, accepted=after, reason=why)
            if after:
                c1_ids.append(wid)
                for method, p in (('early', early), ('full', own)):
                    e = p - y
                    c1_errors[method].append(e)
                    valid.update({method + '_W': p, method + '_error_W': e, method + '_abs_W': abs(e)})
            tables['c1_cases'].append(valid)
            case = dict(**key, donor_modes=' '.join(others))
            for method, p in (('own', own), ('borrowed', borrowed)):
                e = p - y
                c2_errors[method].append(e)
                pooled[method].append(e)
                case.update({method + '_W': p, method + '_error_W': e, method + '_abs_W': abs(e)})
                case.update({f'{method}_over_{k}W': abs(e) > k for k in THRESHOLDS})
            tables['c2_cases'].append(case)
        require(len(c1_ids) > 0 and not set(c1_ids).intersection(ref_ids), 'C1 留出与早期标定隔离')
        c1[mode] = dict(early_windows=ref_ids, covered_s=covered, elapsed_s=elapsed,
                        early=stats(c1_errors['early']), full=stats(c1_errors['full']))
        tables['c1_summary'].append(dict(**prefix, n=len(c1_ids), original_holdout=len(held),
            time_excluded=len(held)-len(c1_ids), early_n=len(first), full_n=len(dev),
            covered_s=covered, elapsed_s=elapsed, start_s=t0, end_s=end,
            full_covered_s=sum(D(r['covered_s']) for r in dev), full_end_s=max(D(r['to_ts']) for r in dev),
            full_uses_later_than_first_test=any(D(r['to_ts']) > min(D(x['from_ts']) for x in held if D(x['from_ts']) >= end) for r in dev),
            early_windows=' '.join(ref_ids), levels=' '.join(r['demand'] for r in first), load_unit=first[0]['load_unit'],
            early_constant_W=early, full_constant_W=own, early_MAE_W=c1[mode]['early']['MAE_W'],
            full_MAE_W=c1[mode]['full']['MAE_W'], early_max_W=c1[mode]['early']['max_W'],
            full_max_W=c1[mode]['full']['max_W'], MAE_penalty_W=c1[mode]['early']['MAE_W']-c1[mode]['full']['MAE_W'],
            early_bias_W=mean(c1_errors['early']), full_bias_W=mean(c1_errors['full'])))
        for role, n, reason in [('development', len(dev), '只用于标定，前五窗按时间排序'),
                                ('holdout',len(c1_ids),'满足时间条件，C1 与 C2 共用'),
                                ('holdout',len(held)-len(c1_ids),'不满足时间条件，仅 C2 使用')]:
            tables['c1_scope'].append(dict(mode=mode, state='S2', assignment=role, n=n, reason=reason))
        c2[mode] = {}
        pooled_ids.extend(ids)
        for method, p in (('own', own), ('borrowed', borrowed)):
            errors = c2_errors[method]
            c2[mode][method] = dict(constant_W=p, **stats(errors))
            tables['c2_summary'].append(dict(**prefix, constant_W=p, **diagnostic(method, errors, ids)))
        old_all.extend(old_errors)
        old_by_host.append(stats(old_errors)['MAE_W'])
        tables['c2_historical'].append(dict(**prefix, n=len(old_errors), prediction_W=old,
            MAE_W=old_by_host[-1], weighting='本机全运行窗等权'))
    c2['pooled'] = {method: stats(errors) for method, errors in pooled.items()}
    for method, errors in pooled.items():
        tables['c2_summary'].append(dict(mode='pooled', **diagnostic(method, errors, pooled_ids)))
    c2['original_host_equal_MAE_W'] = mean(old_by_host)
    old_aggregates = {'host_equal': (mean(old_by_host), '三台主机均权', 'host_equal_MAE_W'),
                      'window_equal': (stats(old_all)['MAE_W'], '全部运行窗均权', 'MAE_W')}
    prior = [r for r in read(FILES[3]) if r['evaluation_id'] == 'K_host_out' and r['method'] == 'M0'
             and r['target'] == 'C2_proxy' and r['family'] == 'all']
    require(len(prior) == 1 and int(prior[0]['n']) == len(old_all), '原留一主机分母')
    for key, (number, label, field) in old_aggregates.items():
        near(number, prior[0][field], '留一主机 ' + key)
        tables['c2_historical'].append(dict(mode=key, n=len(old_all), MAE_W=number, weighting=label))
    require(sum(r['n'] for r in tables['c1_scope']) == len(source), 'C1 筛选缺行')
    require(len(pooled_ids) == len(set(pooled_ids)) == len(held_ids), 'C2 分母')
    return c1, c2


def blackwell(tables):
    rates = (1, 2, 4, 8, 16)
    source = read(FILES[4])
    rows = [r for r in source if r['version'] == 'v2']
    by_id(rows, 'summary_id')
    models = list(dict.fromkeys(r['model'] for r in rows))
    cells = {(r['model'], int(r['req_s'])): r for r in rows}
    require(len(models) == 2 and len(cells) == len(rows) == 2 * len(rates)
            and all((model, k) in cells for model in models for k in rates), 'Blackwell 版本或档位变化')
    for r in rows:
        require(r['table_id'] == 'III' and r['primary_version'] == 'True'
                and r['record_level'] == 'literature_summary', '表 III 原报版本')
    means = {}
    calibrations, changes = [], []
    for level in rates:
        # Only CPU values at this one level are allowed for fitting.
        ref = {m: cells[m, level] for m in models}
        own = {m: D(ref[m]['C_reported_W']) for m in models}
        shared = mean(own.values())
        fitted = ' '.join(ref[m]['summary_id'] for m in models)
        cases = []
        for m in models:
            for k in rates:
                r = cells[m, k]
                included = k != level
                row = dict(rate=level, model=m, deployment=r['deployment'], test_rate=k,
                           summary_id=r['summary_id'], shared_ids=fitted,
                           separate_id=ref[m]['summary_id'], included=included,
                           role='同批留出' if included else '该档标定，不计分')
                if included:
                    y = D(r['C_reported_W'])
                    row.update(truth_W=y, shared_W=shared, separate_W=own[m],
                               shared_error_W=shared-y, separate_error_W=own[m]-y,
                               shared_abs_W=abs(shared-y), separate_abs_W=abs(own[m]-y))
                    cases.append(row)
                tables['c3_cases'].append(row)
        require(len(cases) == 8 and not {r['summary_id'] for r in cases}.intersection(fitted.split()),
                'Blackwell 标定与留出重合')
        rec = dict(rate=level, shared_MAE_W=mean(r['shared_abs_W'] for r in cases),
                   separate_MAE_W=mean(r['separate_abs_W'] for r in cases))
        calibrations.append(rec)
        tables['c3_calibrations'].append(dict(**rec, n=len(cases), shared_ids=fitted,
            shared_constant_W=shared, reduction_W=rec['shared_MAE_W']-rec['separate_MAE_W'],
            shared_bias_W=mean(r['shared_error_W'] for r in cases),
            separate_bias_W=mean(r['separate_error_W'] for r in cases),
            shared_max_W=max(r['shared_abs_W'] for r in cases),
            separate_max_W=max(r['separate_abs_W'] for r in cases)))
    # GPU / node readings enter only the ex-post accounting below.
    for m in models:
        means[m] = mean(D(cells[m, k]['C_reported_W']) for k in rates)
        for i, j in zip(rates, rates[1:]):
            u, v = cells[m, i], cells[m, j]
            require(u['deployment'] == v['deployment'], '跨部署差值')
            n, g, c = [D(v[field])-D(u[field]) for field in ('system_reported_W','G_reported_W','C_reported_W')]
            residual = n-g-c
            z = dict(model=m, start=str(i), end=str(j), N=n, G=g, C=c, R=residual)
            changes.append(z)
            tables['c3_changes'].append(dict(**z, from_id=u['summary_id'], to_id=v['summary_id'],
                deployment=u['deployment'], N_minus_G_W=n-g, abs_N_minus_G_W=abs(n-g),
                abs_residual_W=abs(residual), closure_W=n-(g+c+residual),
                scope='W/台，后档减前档，R 为同表倒算，不作独立真值'))
    summary = dict(means_W=means, calibrations=calibrations, changes_W=changes,
                   mean_abs_N_G=mean(abs(z['N']-z['G']) for z in changes),
                   mean_abs_R=mean(abs(z['R']) for z in changes))
    first, second = models
    tables['c3_summary'].append(dict(first=first, first_mean_W=means[first], second=second,
        second_mean_W=means[second], first_minus_second_W=means[first]-means[second],
        original_v2_rows=len(rows), excluded_non_v2=len(source)-len(rows), folds=len(calibrations),
        adjacent=len(changes), mean_abs_N_G_W=summary['mean_abs_N_G'],
        mean_abs_R_W=summary['mean_abs_R'], mean_abs_C_W=mean(abs(z['C']) for z in changes)))
    return summary


def orfeo(tables):
    original = read(FILES[5])
    by_id(original, 'id')
    require(len(original) == 8, 'ORFEO 表 VI 行数变化')
    rows = []
    conversion, half, example = D('3.6'), D('0.005'), D(474)
    for r in original:
        e, t = D(r['CPU_Wh']), D(r['output_tok_s'])
        require('Table VI' in r['reference'] and r['denominator'] == '1000 generated tokens'
                and min(e,t) > half, '表 VI 单位或分母 ' + r['id'])
        p = conversion * e * t
        lower_w = conversion * (e - half) * (t - half)
        upper_w = conversion * (e + half) * (t + half)
        for key, v in [('CPU_est_W',p),('CPU_lo_W',lower_w),('CPU_hi_W',upper_w)]:
            near(v, r[key], r['id'] + ' ' + key)
        implied = example / (conversion * t)
        displayed = implied.quantize(D('0.01'), rounding=ROUND_HALF_UP)
        z = dict(id=r['id'], lo=lower_w, hi=upper_w, matches_474=displayed == e)
        rows.append(z)
        tables['c4_intervals'].append(dict(**z, model=r['model'], active=r['active'], inactive=r['inactive'],
            CPU_Wh=e, output_tok_s=t, CPU_est_W=p, span_W=upper_w-lower_w,
            implied_474_Wh=implied, displayed_474_Wh=displayed, in_interval=lower_w <= example <= upper_w,
            denominator=r['denominator'], source=r['reference'],
            scope='同口径假设，含两列末位半单位，非统计置信带'))
    a = max(rows, key=lambda x: x['lo'])
    b = min(rows, key=lambda x: x['hi'])
    common = [a['lo'], b['hi']]
    tables['c4_summary'].append(dict(n=len(rows), common_lo_W=common[0], common_hi_W=common[1],
        nonempty=common[0] <= common[1], intersection_width_W=max(D(0), common[1]-common[0]),
        lo_from=a['id'], hi_from=b['id'], example_W=example,
        matching_474=sum(z['matches_474'] for z in rows), admitted=False))
    return dict(rows=rows, intersection_W=common)



def report(tables):
    """Render the scientific interpretation from the recomputed detail tables."""
    early = tables['c1_summary']
    members = tables['c2_membership']
    held = [r for r in members if r['C2_test']]
    excluded = [r['window_id'] for r in held if not r['C1_test']]
    unpaired = [r['window_id'] for r in held if not r['A2_pair']]
    a2_n = len(held) - len(unpaired)
    early_n = len(held) - len(excluded)
    stats2 = {(r['mode'], r['method']): r for r in tables['c2_summary']}
    historical = {r['mode']: r for r in tables['c2_historical']}
    h, w = historical['host_equal'], historical['window_equal']
    b = tables['c3_summary'][0]
    ds = tables['c3_changes']
    penalties = [r['MAE_penalty_W'] for r in early]
    reductions = [r['reduction_W'] for r in tables['c3_calibrations']]
    o = tables['c4_summary'][0]
    txt = [f"""# Node_step4 专项复算｜本机标定、跨机借值与调档核账

三次既有会话中，用最早五个开发窗估算后续运行功率，CPU 代理量 MAE 为 {min(r['early_MAE_W'] for r in early):.3f}～{max(r['early_MAE_W'] for r in early):.3f} W。另在全部留出窗上比较本机和跨机标定，借用其他主机常量时，绝对误差超过 10 W 的窗口从本机标定的 {stats2['pooled','own']['over_10W']} 个增至 {stats2['pooled','borrowed']['over_10W']} 个。Blackwell 的两个部署即使在同一硬件平台上，CPU 五档平均值也相差 {b['first_minus_second_W']:.1f} W。规划时应按主机、部署与状态标注参数，优先安排本地标定。

以下误差为估算减观测，MAE 为逐窗或逐档绝对误差的算术平均。功率单位为 W。NLR 采用两个 RAPL 顶层通道 cpu-0 与 cpu-1 的和，未另加子域，逐机拓扑和计量边界仍待核实。所有 NLR 误差只衡量这一代理量。CPU 标定不使用 GPU 功率，实测 GPU 仅用于 C3 事后核账。

## C1　何时可以结束早期标定

在 [NLR 312](https://data.nlr.gov/submissions/312) 的[窗口表](../kestrel/windows.csv)内按主机、会话和工况分组，按开始时间递增取前五个开发窗，以这五个功率值的中位数为早期常量。只在开始时间不早于第五窗结束的原留出窗上评分。全开发集对照采用下中位数，三组均包含首次评分之后才结束的开发窗，只作回顾对照。

|工况|后续窗|早期常量|全开发集常量|早期 MAE|全开发集 MAE|早期最大绝对误差|
|---|---:|---:|---:|---:|---:|---:|"""]
    for r in early:
        txt.append(f"|{CN[r['mode']]}|{r['n']}|{r['early_constant_W']:.3f}|{r['full_constant_W']:.3f}|"
                   f"{r['early_MAE_W']:.3f}|{r['full_MAE_W']:.3f}|{r['early_max_W']:.2f}|")
    txt.append("""
|工况|五窗有效观测 s|首窗开始至末窗结束 s|按时间的档位|五个窗口 ID（与档位同序）|
|---|---:|---:|---|---|""")
    for r in early:
        unit = '计划请求/秒' if r['mode'] != 'offline' else '条/批'
        txt.append(f"|{CN[r['mode']]}|{r['covered_s']:.3f}|{r['elapsed_s']:.3f}|{r['levels']} {unit}|"
                   f"{'、'.join(r['early_windows'].split())}|")
    txt.append(f"""
有效观测时长合计各窗实际覆盖秒数，跨时含间隔。五窗方案的 MAE 比全开发集高 {min(penalties):.3f}～{max(penalties):.3f} W，能够提前出值。离线批量仍有单窗误差超过 10 W。三个会话的时长、负荷顺序和重复档位各异，无法推出通用最低窗数或跨日稳定性。

[筛选分母](c1_scope.csv) · [五窗观测](c1_anchors.csv) · [逐窗结果与排除原因](c1_cases.csv) · [同窗比较](c1_summary.csv)

## C2　借用其他主机常量的风险有多大

本机取当前会话开发窗功率升序后零基位置 (n−1)//2 的值。借用方案先分别求另两台主机各自的开发集下中位数，再各按一半权重平均。遮蔽全部留出功率后重算，早期、本机和供体标定值均保持不变。

下表各格均按本机 / 借用排列，阈值列统计绝对误差严格超过指定值的窗数。10 W 为示例容差，5 W 与 15 W 显示结论对容差的敏感性。

|目标工况|窗数|常量 W|MAE W|>5 W|>10 W|>15 W|
|---|---:|---:|---:|---:|---:|---:|""")
    for mode in (*MODES, 'pooled'):
        own, other = stats2[mode,'own'], stats2[mode,'borrowed']
        const = '各组分别标定' if mode == 'pooled' else f"{own['constant_W']:.3f} / {other['constant_W']:.3f}"
        counts = '|'.join(f"{own[f'over_{k}W']} / {other[f'over_{k}W']}" for k in THRESHOLDS)
        txt.append(f"|{CN.get(mode, '按窗汇总')}|{own['n']}|{const}|{own['MAE_W']:.3f} / {other['MAE_W']:.3f}|{counts}|")
    txt.append(f"""
C2 使用全部 {len(held)} 个留出窗。A2 要求同扫描完整配对，{', '.join(unpaired)} 无配对，故为 {a2_n} 窗、{a2_n//2} 对。C1 只排除标定结束前已开始的 {'、'.join(excluded)}，保留 {early_n} 窗。三者的筛选规则相互独立。

另按原留一主机方法，用其他两机全部运行窗各自的下中位数等权平均，预测目标机所有运行窗。逐一核对原预测键与功率。三组 MAE 依上表顺序为 {'、'.join(format(historical[m]['MAE_W'], '.3f') for m in MODES)} W，主机等权为 {h['MAE_W']:.3f} W，{w['n']:,} 窗等权为 {w['MAE_W']:.3f} W。该历史复核的供体范围更宽，其常量不参与上述留出对照。

借值在在线定时明显偏高，在离线批量明显偏低。即便在线有限请求没有超过 10 W 的记录，按 5 W 检查也有 {stats2['finite','borrowed']['over_5W']} 窗超限。主机、工况和采集日期混杂，无法据此分离纯硬件效应。异机借值只宜做有来源和误差说明的情景试算。

[全窗归属与历史误差](c2_membership.csv) · [供体及权重](c2_donors.csv) · [相同留出逐窗比较](c2_cases.csv) · [阈值汇总](c2_summary.csv) · [历史留一主机复核](c2_historical.csv)

## C3　部署变化与调档漏算

[Blackwell v2 表 III](https://arxiv.org/pdf/2609.29707v2#page=5) 的[两部署五档原报均值](../audit/blackwell.csv)中，{b['first']}（{ds[0]['deployment']}）与 {b['second']}（{ds[-1]['deployment']}）的 CPU 五档等权均值分别为 {b['first_mean_W']} 与 {b['second_mean_W']} W，相差 {b['first_minus_second_W']} W。每轮只读该标定档两部署各一个 CPU 值，分别拿两者平均值和各自读数预测其余八个均值。

|标定请求/秒|留出均值数|共用常量 MAE|分部署 MAE|MAE 降幅 W|
|---:|---:|---:|---:|---:|""")
    for r in tables['c3_calibrations']:
        txt.append(f"|{r['rate']}|{r['n']}|{r['shared_MAE_W']:.3f}|{r['separate_MAE_W']:.3f}|{r['reduction_W']:.3f}|")
    txt.append(f"""
分部署标定各轮均降低 MAE，降幅为 {min(reductions):.3f}～{max(reductions):.3f} W。共重复使用 {b['original_v2_rows']} 个原报均值，不能当作 40 个独立试验。模型、精度、用卡、并行和后台因素无法单独识别。

同部署内按后档减前档。N 为整机，G 为 GPU 合计，C 为 CPU，余项 ΔR＝ΔN−ΔG−ΔC，以下各差值单位均为 W。

|部署|请求/秒|ΔN|ΔG|ΔC|ΔN−ΔG|ΔR|
|---|---|---:|---:|---:|---:|---:|""")
    for r in ds:
        txt.append(f"|{r['model']}|{r['start']}→{r['end']}|{r['N']}|{r['G']}|{r['C']}|{r['N_minus_G_W']}|{r['R']}|")
    u, v = ds[-2:]
    txt.append(f"""
八个相邻档的平均绝对差 |ΔN−ΔG| 为 {b['mean_abs_N_G_W']:.2f} W，扣除 CPU 后的平均 |ΔR| 为 {b['mean_abs_R_W']:.3f} W。差值可相互抵消，两项均值之差不能代表平均 |ΔC|（{b['mean_abs_C_W']:.3f} W）。以 {u['model']} 为例，4→8 档若忽略 CPU，会把 {u['C']} W 错计入余项，使其由 {u['R']} W 变成 {u['N_minus_G_W']} W。8→16 档 CPU 只增加 {v['C']} W，仍剩 {v['R']} W。倒算余项包含其他组件、计量边界与舍入影响，无法单独识别部件功率，也无法用作独立真值。端点比较没有响应时序，不能证明限时调节能力。

[标定与留出键](c3_cases.csv) · [逐档标定](c3_calibrations.csv) · [调档明细](c3_changes.csv) · [部署汇总](c3_summary.csv)

## C4　原表精度能否识别 ORFEO 差异

取 [ORFEO 表 VI](https://arxiv.org/pdf/2611.22160v1#page=9) 的[八行转录](../parameters/orfeo_serving.csv)。假设每千输出词元 CPU 能耗 E（Wh）与输出速率 T（词元/秒）计量口径一致，则平均功率为 3.6 × E × T。两列各允许末位半单位 0.005 的舍入，因均为正，分别将两者同时减去、加上半单位求上下界。末列固定示例 474 W，按原报 T 反求 474 / (3.6 × T)，四舍五入至两位小数。

|键|模型|活动卡|E|T|反算 W|舍入范围 W|示例还原 E|
|---|---|---:|---:|---:|---:|---:|---:|""")
    for r in tables['c4_intervals']:
        txt.append(f"|{r['id']}|{r['model']}|{r['active']}|{r['CPU_Wh']:.2f}|{r['output_tok_s']:.2f}|"
                   f"{r['CPU_est_W']:.3f}|{r['lo']:.5f}～{r['hi']:.5f}|{r['displayed_474_Wh']:.2f}|")
    txt.append(f"""
八个区间的交集为 **{o['common_lo_W']:.5f}～{o['common_hi_W']:.5f} W**，下界来自 {o['lo_from']}，上界来自 {o['hi_from']}。示例值还原 {o['matching_474']}/{o['n']} 行。原表精度容许共同功率，也容许各行真实值不同，无法据此辨明组间差异。舍入范围只反映显示精度，不具置信水平。474 W 不予参数准入，另时段约 456.35 W 不能作为本次待机基线相减。

[逐行换算](c4_intervals.csv) · [交集及示例还原](c4_summary.csv)

## 使用边界与复现

上述常量限于 S2 推理运行。S0 裸空闲到 S1 服务就绪、S1 到 S2、S0 到 S2 仍缺同机同口径完整证据，不能用跨机值、间隙或另时段值填补。S2 到 S2 仅支持给定部署下的档间比较。后续核算如缺同步 CPU 变化量，应把 ΔN−ΔG 明确标为含 CPU 的未拆分差额，保留未知项，避免将 CPU 变化全归给其他部件。

在 Node/step4 目录执行以下命令，直接从公开 CSV 生成明细、汇总和本报告。

~~~text
python -B -X utf8 src/supplement4.py
~~~

[生成程序](../src/supplement4.py) 以十进制 38 位有效数字运算，CSV 保留计算精度，[机器可读汇总](supplement.json) 使用 JSON 数值。表内展示舍入不回流计算。除三份来源表外，[配对键](../kestrel/joint_errors.csv)、[历史预测](../kestrel/predictions.csv) 和[历史指标](../kestrel/metrics.csv) 仅用于对照。外部核验脚本及其输出不参与标定、筛选或求值。
""")
    return '\n'.join(txt)


def main():
    with localcontext() as ctx:
        ctx.prec = 38
        tables = defaultdict(list)
        c1, c2 = nlr(tables)
        summary = dict(C1=c1, C2=c2, C3=blackwell(tables), C4=orfeo(tables))
        for name, rows in tables.items():
            out('revision/' + name + '.csv', rows)
        save('revision/supplement.json', json.dumps(summary, default=float, ensure_ascii=False,
                                                   allow_nan=False, indent=2) + '\n')
        save('revision/supplement.md', report(tables))
        print('C1–C4', {k: len(v) for k,v in tables.items()})


if __name__ == '__main__':
    main()
