"""Training_step3 revision. Offline, read-only checks on released CSVs, Python >=3.9.
From this directory: python -B science_checks.py
From another location: python -B science_checks.py --root PATH_TO_REVISION
Checks derived tables, not the unavailable raw streams or event logs.
"""
import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median


def require(ok, label):
    if not ok:
        raise ValueError(label)


def close(value, expected, tolerance=1e-6):
    require(math.isclose(value, expected, abs_tol=tolerance, rel_tol=1e-10),
            f'数值不符 {value} vs {expected} (tol={tolerance})')


def indexed(rows, key):
    data = {}
    for row in rows:
        k = key(row)
        require(k not in data, f'重复键 {k}')
        data[k] = row
    return data


def check(root: Path):
    root = Path(root)

    def read(name):
        with (root / (name + '.csv')).open(encoding='utf-8-sig', newline='') as f:
            yield from csv.DictReader(f)

    def results(name):
        return read('results/' + name)

    def num(row, key):
        return float(row[key])

    answer = {'scope': '仅复核公开衍生表之间的数值与证据状态，不能替代原始测量重建或科研审批'}
    acceptance = {k: v['status'] for k, v in indexed(read('audit/acceptance'), lambda r: r['task']).items()}
    require(acceptance == {f'R0{i}': ('BLOCKED' if i == 5 else 'PASS') for i in range(9)}, '验收状态')
    unresolved = sorted(r['inherited_id'] for r in read('audit/issues') if r['task'] == 'R05' and r['status'] == 'BLOCKED')
    require(unresolved == ['P04-3', 'P04-4'], 'R05 activity anchors')
    answer['R05_blocked'] = unresolved
    counts = Counter(r['status'] for r in read('audit/rechecks'))
    require(counts == {'PASS': 5400}, '历史独立检查汇总')
    answer['recorded_checks'] = dict(counts)
    jobs = indexed(results('jobs'), lambda r: r['run_id'])
    main = {k for k, j in jobs.items() if j['quality'] != 'PASS_LIMITED'}
    s01 = {k for k in main if jobs[k]['source'] == 'S01'}
    obs = list(results('observations'))
    require((len(jobs), len(main), len(s01), len(obs)) == (297, 168, 46, 686), 'R01 支持')
    require({r['run_id'] for r in obs if r['level'] == 'full' and r['viewed_state'] == '实际查看'} == main, 'R01 全程')
    answer['R01'] = dict(primary=len(main), limited=len(jobs)-len(main), observations=len(obs))

    # R02. Integrate only eligible valley intervals, then compare with affected bins.
    events = list(results('omit/events'))
    short = [v for v in events if v['run_id'] in s01 and v['rule'] == 'local70' and v['size'] == 'short']
    isolated = [v for v in short if v['near60'] == 'isolated']
    eligible = [v for v in isolated if v['reason'] == 'eligible']
    require((len(events), len(short), len(isolated), len(eligible)) == (15368, 10829, 17, 11), 'R02 事件分母')
    costs = defaultdict(float)
    for v in eligible:
        length = num(v, 'end_s') - num(v, 'start_s')
        require(0 < length < 5 and v['censored'] == 'False', 'R02 时长或截断')
        costs[v['run_id']] += length * (num(v, 'median_W') - num(v, 'observed_W')) / 3600
    affected = defaultdict(list)
    for v in results('omit/affected'):
        k = v['run_id']
        if k in s01:
            close(num(v, 'delta_W') * num(v, 'valid_s') / 3600, num(v, 'delta_Wh'))
            affected[v['family'], int(v['scale_s']), k].append(v)
    for k, value in costs.items():
        for d in (60, 900):
            close(math.fsum(num(r, 'delta_Wh') for r in affected['isolated', d, k]), value)
    largest_pct = max(abs(v) / (10 * num(jobs[k], 'group_kWh') / int(jobs[k]['nodes'])) for k, v in costs.items())
    close(largest_pct, .0130, .00005)
    peaks = {}
    for fam, d, expected in [('isolated', 900, 3.14), ('isolated', 60, 29.55),
                             ('cluster', 900, 178.27), ('short60', 900, 66.41), ('short60', 60, 1506.33)]:
        pool = [v for (family, scale, k), group in affected.items() if family == fam and scale == d
                and (fam == 'isolated' or jobs[k]['task'] == 'SD') for v in group
                if (v['common'] == 'True' if d == 900 else v['tail'] == 'False' and num(v, 'valid_s') >= 57 - 1e-7)]
        peaks[f'{fam}_{d}s'] = max(abs(num(r, 'delta_W')) for r in pool)
        close(peaks[f'{fam}_{d}s'], expected, .0051)
        if fam == 'cluster':
            require(len(pool) == 208, 'R02 扩散邻近受影响刻钟')
    answer['R02_S01'] = dict(short=len(short), isolated=len(isolated), eligible=len(eligible),
                              runs=len(costs), max_pct=largest_pct, max_abs_W=peaks)

    # R03. Reconstruct group energy at each of three supports before job averaging.
    levels = indexed(results('scale/levels'), lambda v: (v['run_id'], v['scope']))
    require(set(levels) == {(k, scope) for k in main for scope in ('full', 'head', 'both')}, 'R03 支持')
    by_size = defaultdict(list)
    for (k, scope), v in levels.items():
        cards = int(jobs[k]['active_cards'])
        power = cards * num(v, 'per_card_W')
        energy = power * num(v, 'valid_s') / 3.6e6
        close(num(v, 'domain_W'), 4 * num(v, 'per_card_W'))
        close(num(v, 'group_W'), power)
        close(num(v, 'group_kWh'), energy)
        if scope == 'full':
            close(num(jobs[k], 'group_kWh'), energy)
            if k in s01:
                by_size[jobs[k]['task'], cards].append(energy)
    group_kwh = {f'{t}_{n}': mean(x) for (t, n), x in sorted(by_size.items())}
    for name, value in {'LoRA_8': 7.12, 'LoRA_64': 19.46, 'SD_8': 16.90, 'SD_64': 12.65}.items():
        close(group_kwh[name], value, .0051)
    require(len(group_kwh) == 9, 'R03 分档')
    answer['R03_mean_group_kWh'] = group_kwh

    # R04. Sum disjoint per-rule episode intervals and recover chain support.
    stage = indexed(results('stage/jobs'), lambda r: r['run_id'])
    require(set(stage) == {k for k in s01 if jobs[k]['task'] == 'SD'}, 'R04 扩散分母')
    counts = Counter()
    before = defaultdict(float)
    for e in sorted(results('episodes'), key=lambda r: num(r, 'start_s')):
        k, rule = e['run_id'], e['rule']
        if rule not in ('short60', 'long60'):
            continue
        require(k in stage and num(e, 'start_s') >= before[k, rule] and int(e['n_valleys']) >= 10, 'R04 分段条件')
        before[k, rule] = num(e, 'end_s')
        counts[k, rule] += 1
        close(num(e, 'end_s') - num(e, 'start_s') - num(e, 'gap_s'), num(e, 'valid_s'))
        close(num(e, 'stage_W') * num(e, 'valid_s') / 3.6e6, num(e, 'energy4_kWh'))
    for k in stage:
        for rule in ('short60', 'long60'):
            require(counts[k, rule] == int(stage[k][rule + '_episodes']), 'R04 段数')
    n13 = [j for j in stage.values() if j['local70_T_s'] and 12 < num(j, 'local70_T_s') < 14]
    n20 = [j for j in stage.values() if j['local70_T_s'] and 19 < num(j, 'local70_T_s') < 21]
    rhythm = [len(n13), sum(j['local70_stable'] == 'True' for j in n13), len(n20),
              sum(not j['local70_T_s'] for j in stage.values())]
    totals = [sum(counts[k, rule] for k in stage) for rule in ('short60', 'long60')]
    require(totals == [75, 11] and rhythm == [19, 18, 3, 3], 'R04 局部链')
    answer['R04_SD'] = dict(jobs=len(stage), short60=totals[0], long60=totals[1],
                            near13=rhythm[0], stable13=rhythm[1], near20=rhythm[2], no_chain=rhythm[3])

    # R06/R07. Compare paired jobs after checking identical windows and valid seconds.
    def matched(file, protocol, methods, scales):
        table = defaultdict(lambda: defaultdict(dict))
        for r in results(file):
            if (r['protocol'] != protocol or r['method'] not in methods or r['scale_s'] not in scales or
                    'common' not in r['used'].split('|') or r['origin_s'] != '0'):
                continue
            k = (r['run_id'], r['split'], int(r['scale_s']))
            slot = table[k][num(r, 'start_s')]
            key = (num(r, 'end_s'), num(r, 'valid_s'), num(r, 'actual_W'))
            require(key == slot.setdefault('ref', key) and r['method'] not in slot, f'重复或错窗 {k}')
            slot[r['method']] = num(r, 'candidate_W')
            if protocol == 'C' and r['method'] == 'C2':
                slot['overlap'] = num(r, 'd_overlap_s')
        return table

    def mae(windows, method):
        return math.fsum(abs(v[method]-v['ref'][2]) * v['ref'][1] for v in windows.values()) / math.fsum(
            v['ref'][1] for v in windows.values())

    def swing(values):
        return max(values) - min(values)

    b = matched('windows', 'B', {'M0', 'M1', 'M2', 'M4'}, {'900', '60'})
    for (k, split, d), section in b.items():
        if d != 900:
            continue
        minutes = b[k, split, 60]
        require(set(minutes) == {start + 60 * i for start in section for i in range(15)}, 'R06 分钟覆盖')
        for start, v in section.items():
            mm = [minutes[start + 60*i] for i in range(15)]
            require(all(x['ref'][1] >= 57-1e-6 for x in mm), 'R06 覆盖门槛')
            close(sum(x['ref'][1] for x in mm), v['ref'][1])
            for method in set(v)-{'ref'}:
                close(sum(x[method]*x['ref'][1] for x in mm)/v['ref'][1], v[method])
    case = b['N10742981', 'post', 900]
    require(len(case) == 3, 'R06 主例')
    metrics = [mae(case, method) for method in ('M0', 'M1', 'M2')]
    metrics += [swing([x['ref'][2] for x in case.values()]), swing([x['M2'] for x in case.values()])]
    for got, expected in zip(metrics, [147.73, 158.76, 125.20, 273.86, 0.54]):
        close(got, expected, .0051)
    for d, vals in [(60, [159.24, 139.50]), (900, [7.50, 11.19])]:
        for method, expected in zip(('M1', 'M2'), vals):
            close(mae(b['X04_083', 'post', d], method), expected, .0051)
    lora = [q for (k, _, d), q in b.items() if k in s01 and d == 900 and jobs[k]['task'] == 'LoRA']
    require((len(lora), sum(map(len, lora)), sum(len(x) == 1 for x in lora)) == (10, 15, 5), 'B LoRA 分母')
    close(median(mae(x, 'M0') - mae(x, 'M1') for x in lora), 197.31, .0051)
    branches = [v for v in results('branches') if v['protocol']=='B' and v['method']=='M4' and v['feasible']=='True']
    require(len(branches) == 63 and not any(v['true_extrapolation']=='True' for v in branches), 'B M4')
    require(Counter(r['actual_branch'] for r in branches) == {'末段延续':35,'退回主体':28}, 'B M4 分支')
    for r in branches:
        for v in b.get((r['run_id'], 'post', 900), {}).values():
            close(v['M4'], num(r, 'base_W'))
    whole = [v for v in results('ab/m1') if v['scope']=='whole' and v['run_id'] in s01]
    require(len(whole)==46 and sum(num(v, 'wall_error_Wh')>1e-5 for v in whole)==38, 'M1 贴边残差')
    for v in whole:
        close(num(v, 'formula_whole_Wh'), num(v, 'wall_error_Wh'))
        close(num(v, 'active_error_Wh'), 0.)
    answer['R06'] = dict(B_M4_available=len(branches), B_M4_outer=0, A_M1_positive=38,
                         N10742981_W=dict(zip(['M0_MAE','M1_MAE','M2_MAE','actual_swing','M2_swing'], metrics)))

    strict = list(results('scale/strict'))
    require(len(strict)==672 and {r['run_id'] for r in strict}==main and all(v['eligible']=='0' for v in strict), 'R07 严格参照')
    donors = defaultdict(set)
    for v in results('donors'):
        if v['scope']!='same' or v['allowed']!='1':
            continue
        k, ref, split = v['target_id'], v['donor_id'], v['split']
        require(ref in s01 and k in s01 and k != ref and ref not in donors[k, split], 'R07 自参照或重复')
        require(all(jobs[k][a] == jobs[ref][a] for a in ('hardware','task','active_cards')), 'R07 分档')
        if split=='prior':
            require(v['donor_end'] and v['target_start'] and v['donor_end'] < v['target_start'], 'R07 结束时序')
        donors[k, split].add(ref)
    c = matched('scale/windows','C',{'C0','C1','C2'},{'900'})
    require({(k, split) for k,split,d in c}==set(donors), 'R07 C 目标分母')
    scores = defaultdict(list)
    for (k, split, _), group in c.items():
        refs = [jobs[i] for i in sorted(donors[k, split])]
        c0 = 4 * mean(num(v, 'per_card_full_W') for v in refs)
        c1 = 4 * mean(num(v, 'per_card_headless_W') for v in refs)
        width = mean(num(v, 'head_valley_s') for v in refs)
        drop = 3600 * mean(num(v, 'head_deficit_Wh4') for v in refs) / width if width else 0
        for start, v in group.items():
            close(v['C0'], c0)
            close(v['C1'], c1)
            require(0 <= v['overlap'] <= max(width-start, 0)+1e-6, 'R07 首段交叠')
            close(v['C2'], c1 - drop*v['overlap']/v['ref'][1])
        scores[jobs[k]['task'], split].append((len(group), mae(group, 'C1'), mae(group, 'C2')))
    summary = {}
    for key, expected in {('LoRA','loo'):(21,64,222.86,26.38,0), ('SD','loo'):(25,270,147.95,143.35,4),
                          ('LoRA','prior'):(11,36,201.79,36.49,0), ('SD','prior'):(11,82,158.38,192.55,8)}.items():
        group = scores[key]
        values = (len(group), sum(z[0] for z in group), mean(z[1] for z in group),
                  mean(z[2] for z in group), sum(z[2]>z[1]+1e-5 for z in group))
        for got, target in zip(values, expected):
            close(got, target, .0051)
        summary['_'.join(key)] = dict(zip(['jobs','bins','C1_MAE_W','C2_MAE_W','worse'], values))
    answer['R07_C_prior_is_time_proxy'] = summary
    answer['acceptance'] = acceptance
    answer['public_checks'] = 'PASS'
    return answer


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    print(json.dumps(check(args.root), ensure_ascii=False, indent=2, allow_nan=False))
