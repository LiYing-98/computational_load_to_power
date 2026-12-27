"""Independent PDF extraction and integer-microsecond support checks for Step 6.
Python 3.12 -B with pdfplumber. Run --columns for unscored checks only.
"""
from base import B, O, R, T, rows, sha, table
from collections import defaultdict, Counter
from datetime import datetime
from decimal import Decimal as D
from fractions import Fraction as Q
from pathlib import Path
from statistics import median
import argparse
import re
import pdfplumber

VIN = R / 'Node/step3/.runtime/hwrev/N03.pdf'
LAT = R / 'Node/step5/.runtime/raw/cooling'
CHECKS = []
SCALE = 1000000
WIN = 900 * SCALE


def check(key, origin, target, expected, obtained, unit='', tol=0):
    if isinstance(expected, (int, float, D, Q)):
        delta = abs(D(str(obtained)) - D(str(expected)))
        ok = delta <= D(str(tol))
    else:
        delta = ''
        ok = expected == obtained
        tol = ''
    assert ok, (key, expected, obtained)
    CHECKS.append(dict(check_id=key, origin=origin, target=target,
                       independent=expected, recorded=obtained, unit=unit,
                       abs_diff=delta, tolerance=tol, status='PASS'))


def index(records, *fields):
    d = {tuple(r[k] for k in fields): r for r in records}
    assert len(records) == len(d)
    return d


def papers():
    # Derive readings before opening any transcriptions or prior results.
    assert sha(VIN) == '05925cf384a9f404f5f697907d29499acbc0197a3ef4e4419aa15bd6ec496383'
    assert sha(LAT) == 'f6f8be0bb695dab9224ac7bc50ecf64c361bd1d858c0572dd3062fe6b3cfffa6'
    sources = []
    with pdfplumber.open(VIN) as doc:
        t1, t2, t3 = doc.pages[10].extract_tables() + doc.pages[11].extract_tables()
        assert t1[1][1:] == ['1GPU', '2GPUs', '4GPUs'] and t2[1][1:] == ['1+8', '2+16', '4+32']
        assert len(t3) == 6 and t3[0][1] == 'Idlepowerdraw'
        n, c, g, gap = (t3[j][1] for j in (2, 3, 4, 5))
        assert D(n) - D(c) - D(g) == D(gap)
        sources.append(('VIN', 'Table 3 p12', 'idle', 'idle', 'vinnana', '', 0, 4, n, g, c, '', ''))
        for ti, t in enumerate((t1, t2), 1):
            assert len(t) == 16 and 'Resultsfrom10runs' in t[1][0]
            labels = ['Yokogawa', 'CPUs'] + [f'GPU:{j}' for j in range(4)]
            assert [t[i][0] for i in range(4, 16, 2)] == [f'({k})Avg.powerdraw[W]' for k in labels]
            for i, cards in enumerate((1, 2, 4), 1):
                n, c, *gpus = [t[j][i] for j in range(4, 16, 2)]
                combo = (ti == 2)
                condition = ('mixed' if combo else 'plain') + str(cards)
                processes = int(t[1][i].split('+')[1]) if combo else 0
                sources.append(('VIN', f'Table {ti} p{ti+10}', condition,
                                'ep.D.x+Xception' if combo else 'Xception', 'vinnana', 10,
                                cards, 4, n, '|'.join(gpus), c, t[2][i], processes))
    with pdfplumber.open(LAT) as doc:
        for pn, models in ((6, ['Mistral-7B-v0.3', 'Llama-3.1-8B', 'Mistral-Nemo-Base-2407',
                                'Gemma-2-27B', 'Qwen2.5-32B']),
                           (7, ['X-CLIP', 'EVL', 'Vita-CLIP'])):
            caption = 'Table I p6' if pn == 6 else 'Table II p7'
            text = doc.pages[pn-1].crop((0, 50, 612, 220)).extract_text()
            assert 'Avg.NodePower' in text and 'Avg.8×GPU' in text and 'Power(W)' in text
            lines = [x for x in text.splitlines() if '-Cooled' in x]
            assert len(lines) == 2 * len(models)
            for i, model in enumerate(models):
                # Some task names are split across lines, or centered between two rows.
                for j, cooling in enumerate(('Liquid', 'Air')):
                    line = lines[2*i+j].split()
                    assert cooling + '-Cooled' in line
                    duration, util, total, node, perf = line[-5:]
                    assert all(D(s) > 0 for s in (duration, util, total, node, perf))
                    sources.append(('S02', caption, model, 'LLM_QLoRA' if pn == 6 else 'VLM_DDP',
                                    'CML' if j == 0 else 'CMA', '', 8, 8, node, total, '', duration, ''))
            # Read the left column alone to verify row identity and order against rendered pages.
            names = doc.pages[pn-1].crop((55, 90, 145 if pn == 6 else 128, 220)).extract_text()
            names = re.sub(r'\s|\[\d+\]', '', names)
            assert ''.join(models) == names, (pn, names)
    fields = ('family', 'report_locator', 'condition', 'group', 'host', 'repeats',
              'active_cards', 'installed_cards', 'source_N_W', 'gpu_values_or_total',
              'source_C_W', 'nominal_s', 'extra_processes')
    result = []
    for values in sources:
        r = dict(zip(fields, map(str, values), strict=True))
        n = D(r['source_N_W'])
        gs = list(map(D, r['gpu_values_or_total'].split('|')))
        k = int(r['active_cards'])
        # Check inverse endpoints of rounding intervals, not the central value's formatted digits.
        half = D('0.0005') if r['family'] == 'VIN' else D('0.5')
        low = (n-half) - sum(x+half for x in gs)
        high = (n+half) - sum(x-half for x in gs)
        b = n - sum(gs)
        r.update(G_total_W=sum(gs), B_mean_gap_W=b, B_lo_W=low, B_hi_W=high,
                 R_mean_gap_W='', R_lo_W='', R_hi_W='', wrong_active_only_R_W='',
                 omitted_idle_W=sum(gs[k:], D(0)), R_share_N_pct='', B_share_N_pct=b*100/n)
        if r['source_C_W']:
            c = D(r['source_C_W'])
            r.update(R_mean_gap_W=b-c, R_lo_W=low-(c+half), R_hi_W=high-(c-half),
                     wrong_active_only_R_W=n-c-sum(gs[:k]) if k else '', R_share_N_pct=(b-c)*100/n)
        result.append(r)
    assert len(result) == 23
    return result, fields


def paper_checks(result, fields):
    data = index(result, 'family', 'condition', 'host')
    trans = index(rows(O / 'audit/paper_columns.csv'), 'family', 'condition', 'host')
    values = index(rows(O / 'results/published.csv'), 'family', 'condition', 'host')
    assert set(data) == set(trans) == set(values)
    for key, r in data.items():
        ident = '/'.join(key)
        for f, v in r.items():
            if f in fields:
                assert trans[key][f] == values[key][f]
                target = 'audit/paper_columns.csv + results/published.csv'
            else:
                target = 'results/published.csv'
            tol = D('1e-20') if f.endswith('_pct') else 0
            check(ident+'/'+f, r['report_locator'], target, v, values[key][f], tol=tol)
        assert values[key]['role'] == 'mean_only_no_label'
    vin = {c: v for (fam, c, _), v in data.items() if fam == 'VIN'}
    assert vin['plain1']['R_hi_W'] < vin['plain4']['R_lo_W']
    assert vin['plain1']['wrong_active_only_R_W'] > vin['plain4']['wrong_active_only_R_W']
    lat = {(r['condition'], r['host']): r for r in result if r['family'] == 'S02'}
    differences = {}
    for (model, host), r in lat.items():
        if host == 'CMA':
            l = lat[model, 'CML']
            dn = D(r['source_N_W']) - D(l['source_N_W'])
            dg = r['G_total_W'] - l['G_total_W']
            differences[model] = dn - dg
            check('pair/'+model, r['report_locator']+' (N_air-N_liq) - (G_air-G_liq)',
                  'results/published.csv B_air-B_liq', dn-dg,
                  D(values['S02', model, 'CMA']['B_mean_gap_W']) -
                  D(values['S02', model, 'CML']['B_mean_gap_W']), 'W')
    assert len(differences) == 8 and [x for x, d in differences.items() if d < 0] == ['X-CLIP']
    return lat


def old_tables():
    pins = {r['locator']: r['sha256'] for r in rows(T / 'step2/revision/audit/inputs.csv')
            if r['layer'] == 'Step2'}
    def read2(name):
        path = T / 'step2' / name
        assert sha(path) == pins[name]
        return rows(path)
    # Rebuild three separate inventories before comparing their union with the Step 2 census.
    physical = {}
    for r in read2('node/windows.csv'):
        physical[r['run_id'], r['hardware_id']] = (r['source_version_id'], r['port'],
            r['mean_W'], '', '', '', r['valid_s'])
    assert len(physical) == 1910
    channels = {}
    for r in read2('nlr/nodes.csv'):
        if r['position'] == 'full':
            channels[r['run_id'], r['host_id']] = ('S01', 'NVML+RAPL', '', r['G4_W'],
                                                 '', r['proxy_W'], r['valid_s'])
    packages = {}
    for r in read2('survey/x09_runs.csv'):
        if r['cpu_reported_package_W'] and r['gpu_on_CPU_common_W'] and D(r['cpu_common_s']) > 0:
            packages[r['run_id'], 'source-'+r['run_id']] = ('X09', 'source package',
                '', '', r['gpu_on_CPU_common_W'], r['cpu_reported_package_W'], r['cpu_common_s'])
    all_recs = physical | channels | packages
    orig = index(read2('results/components.csv'), 'run_id', 'node_id')
    assert len(physical)+len(channels)+len(packages) == len(all_recs) == len(orig) == 2245
    assert all_recs.keys() == orig.keys()
    by_port = defaultdict(list)
    for key, expected in all_recs.items():
        row = orig[key]
        labels = ('source_version_id', 'port', 'N_W', 'G4_observed_W', 'G_observed_W', 'proxy_W', 'valid_s')
        assert expected == tuple(row[q] for q in labels), key
        assert all(not row[field] for field in ('G_W', 'C_W', 'B_W', 'R_W'))
        assert not (row['N_W'] and (row['G4_observed_W'] or row['G_observed_W']))
        by_port[expected[:2]].append((key, expected))
    census = index(rows(O / 'audit/component_census.csv'), 'source', 'port')
    assert census.keys() == by_port.keys()
    for key, items in by_port.items():
        cols = dict(records=len(items), run_ids=len({k[0] for k, _ in items}),
                    node_keys=len({k[1] for k, _ in items}), NG=0, NGC=0, NG_proxy=0)
        for i, field in enumerate(('N_present', 'GPU4_present', 'GPU_other_present',
                                   'CPU_indicator_present'), 2):
            cols[field] = sum(bool(v[i]) for _, v in items)
        for name, count in cols.items():
            check('component/'+'/'.join(key)+'/'+name, 'Step2 node/windows + nlr/nodes + survey/x09_runs',
                  'audit/component_census.csv', count, census[key][name])
    return channels


def kestrel(channels):
    pins = {r['path']: r['sha256'] for r in rows(T / 'step5/reproducibility/files.csv')}
    def read5(name):
        p = T / 'step5' / name
        assert sha(p) == pins[name]
        return rows(p)
    groups = index(read5('audit/groups.csv'), 'run_id')
    observations = defaultdict(list)
    for r in read5('results/meter/channels.csv'):
        observations[r['run_id'], r['host_id']].append((r['channel'], r['scope']))
    assert observations.keys() == channels.keys() and len(channels) == 299
    assert len({k[1] for k in observations}) == 62
    assert all(sorted(v) == [('nvml', 'GPU0-3 linear'), ('rapl', 'top0+2 cumulative')]
               for v in observations.values())
    joint = defaultdict(list)
    for r in read5('results/meter/masks.csv'):
        if r['mask'] == 'joint':
            lo, hi = int(r['start_us']), int(r['end_us'])
            assert hi-lo == D(r['valid_s'])*SCALE
            joint[r['run_id']].append((lo, hi))
    # Recreate scheduled duration from observation edges. Explicitly exclude every partial tail.
    counts, task_q, host_q, tails = {}, {}, {}, []
    for (run,), group in groups.items():
        hosts = set(group['host_set'].split('|'))
        n = len(hosts)
        assert n == int(group['node_count']) and group['domain'] == 'RAPL_top0+2_proxy'
        assert hosts == {h for r, h in observations if r == run}
        a, b = (datetime.fromisoformat(group[k]) for k in ('start_local', 'end_local'))
        dt = b-a
        span = (dt.days*86400 + dt.seconds)*SCALE + dt.microseconds
        segments = sorted(joint[run])
        assert all(0 <= l < u <= span for l, u in segments)
        assert all(x[1] <= y[0] for x, y in zip(segments, segments[1:]))
        total = sum(u-l for l, u in segments)
        eligible = 0
        for start in range(0, span, WIN):
            end = min(span, start+WIN)
            us = sum(max(0, min(end, u) - max(start, l)) for l, u in segments)
            if us < 855*SCALE:
                continue
            if end-start != WIN:
                tails.append((run, us))
                continue
            key_s = start // SCALE
            task_q[run, key_s] = D(us) / SCALE
            for host in hosts:
                host_q[run, host, key_s] = D(us) / SCALE
            eligible += 1
        counts[run] = dict(business=group['business'], host_codes=n, pairs=n, GC_proxy_valid_s=D(total)/SCALE,
                           GC_proxy_node_h=D(n*total)/(3600*SCALE), GC_proxy_q15=eligible,
                           GC_proxy_host_q15=eligible*n, N_count=0, NG_windows=0, NGC_windows=0,
                           NG_node_h=0, NGC_node_h=0)
    assert (len(counts), len(task_q), len(host_q), len(tails)) == (46, 334, 1013, 2)
    for name, expected in [('windows.csv', task_q), ('meter/host_windows.csv', host_q)]:
        compared = {}
        for r in read5('results/'+name):
            if r['scale_s'] == '900' and r['eligible'] == '1':
                k = (r['run_id'],) + ((r['host_id'],) if 'host_id' in r else ()) + (int(D(r['start_s'])),)
                assert k not in compared and D(r['end_s']) - D(r['start_s']) == 900
                compared[k] = D(r['valid_s'])
        assert compared == expected
        check('microseconds/'+name, 'Step5 meter/masks joint + audit/groups, 900 s, >=855 s',
              'Step5 results/'+name, sum(expected.values()), sum(compared.values()), 's')
    current = index(rows(O / 'audit/kestrel.csv'), 'run_id')
    assert set(current) == set(groups)
    for run, result in counts.items():
        for k, v in result.items():
            check('Kestrel/'+run+'/'+k, 'Step5 audit/groups + meter/channels + meter/masks',
                  'audit/kestrel.csv', v, current[run,][k], tol=D('1e-12') if k.endswith('_h') else 0)
    print('Step2 union 2245, Kestrel 46 runs, 299 pairs, 334/1013 full windows, rejected tails', tails)


def unscored():
    data, names = papers()
    lat = paper_checks(data, names)
    kestrel(old_tables())
    assert len(CHECKS) == len({r['check_id'] for r in CHECKS})
    print('Unscored PASS', len(CHECKS), 'checks. No historical means or folds used as raw inputs.')
    return lat



def as_decimal(v):
    return D(v.numerator) / v.denominator


def heldout(lat):
    # Two nodes with the same task are always excluded together. Class-specific donors.
    # An optional overall score pools the existing errors; it never mixes training classes.
    reported = {(r['condition'], r['host']): r for r in rows(O / 'results/published.csv')
                if r['family'] == 'S02'}
    errors = defaultdict(list)
    preds = {}
    for group in ('LLM_QLoRA', 'VLM_DDP'):
        tasks = sorted({k[0] for k, v in lat.items() if v['group'] == group})
        assert len(tasks) == (5 if group == 'LLM_QLoRA' else 3)
        for name in tasks:
            for receiver, other in (('CML', 'CMA'), ('CMA', 'CML')):
                for mode, host in (('same', receiver), ('cross', other)):
                    # Filter out both target rows before any statistics. Even n -> middle pair.
                    donors = [(t, host) for t in tasks if t != name]
                    assert len(donors) in (2, 4) and all(key[0] != name for key in donors)
                    vals = sorted(Q(lat[k]['B_mean_gap_W']) for k in donors)
                    mean = sum(vals) / len(vals)
                    mid = (vals[len(vals)//2 - 1] + vals[len(vals)//2]) / 2
                    # Second calculation uses published B, subtracting the removed row from
                    # a complete column sum, or statistics.median of the remaining column.
                    column = {t: D(reported[t, host]['B_mean_gap_W']) for t in tasks}
                    withheld = column.pop(name)
                    assert withheld == lat[name, host]['B_mean_gap_W']
                    full = sum(D(reported[t, host]['B_mean_gap_W']) for t in tasks)
                    alt = {'mean': (full-withheld)/len(column), 'median': median(column.values())}
                    for func, pred in (('mean', mean), ('median', mid)):
                        # The held-out value is opened only for scoring this fixed prediction.
                        err = pred - Q(lat[name, receiver]['B_mean_gap_W'])
                        label = '/'.join(('LOO', name, receiver, mode, func))
                        check(label, 'Latif pp6-7 donors '+','.join(t+'@'+h for t, h in donors),
                              'results/published.csv, independent column reduction',
                              as_decimal(pred), alt[func], 'W')
                        for g in (group, 'pooled_errors'):
                            errors[g, mode, func].append(err)
                        preds[name, receiver, mode, func] = (pred, err, donors)
    assert len(preds) == 64
    stats = {}
    for key, vals in errors.items():
        m = len(vals)
        stats[key] = dict(n=m, mae=as_decimal(sum(map(abs, vals))/m),
                          bias=as_decimal(sum(vals)/m), worst=as_decimal(max(map(abs, vals))))
    return stats, preds



def report(stats):
    lines = []
    for key in ('LLM_QLoRA', 'VLM_DDP', 'pooled_errors'):
        for stat in ('mean', 'median'):
            a, b = (stats[key, how, stat] for how in ('same', 'cross'))
            title = dict(LLM_QLoRA='语言模型', VLM_DDP='视觉语言模型', pooled_errors='合并已评分行')[key]
            name = '均值' if stat == 'mean' else '中位数'
            lines.append(f"| {title} | {name} | {a['n']} | {a['mae']:.2f} | {b['mae']:.2f} | "
                         f"{a['bias']:.2f} | {b['bias']:.2f} | {a['worst']:.2f} | {b['worst']:.2f} |")
    text = """# 论文原表与历史计量独立复核

**只能确认已发表均值的算术差额。** 两篇论文可核算 23 条工况级记录，不能据此恢复逐窗数据。历史组件清单中未找到可用的同机整机输入和全卡联合观测。本复核不增加真实标签，不将旧主机代号视为实物身份，也不替代对新来源的审查。

## 原表与读数边界

逐页目视核对，并用 pdfplumber 按表格线或列位置提取原始数值，再对照 Step6 的 [录入表](../audit/paper_columns.csv) 和 [差额表](../results/published.csv)。页号从 PDF 首页起算。[复核明细](../audit/paper_verify.csv) 以 check_id 为唯一键，按字段或算式列出双侧值。空白保留原缺项，差额的上下界仅考虑各原报值按末位半单位取整。没有把表内标准差当作同步误差界。

**Vinnana。** Koszczał 等论文（DOI 10.2298/CSIS240722023K）第 7–12 页。双路 Xeon Silver 4210、384 GB 内存、四张 Quadro RTX 5000。整机用 Yokogawa 外部功率计，CPU 取原报 RAPL，GPU 取 NVML，文中将三个接口采样设为 10 Hz。接口设定不能证明各传感器同步刷新，也无法由均值还原所有插槽的测量边界。本处 R 仅指扣原报 CPU 后的绝对均值差额。原文第 8 页式（1）的偏移量还须减去空闲差额，不能与 R 数值互换。

| 条件 | 全卡合计 G（W） | B（W） | 扣原报 CPU 后的差额（W） | 忽略闲卡时的错误差额（W） |
|---|---:|---:|---:|---:|
| 空闲，表 3 | 50.255 | 264.438 | 217.471 | — |
| Xception，1 卡 | 209.676 | 301.969 | 246.615 | 286.728 |
| Xception，2 卡 | 341.891 | 324.066 | 256.703 | 282.543 |
| Xception，4 卡 | 545.396 | 359.845 | 278.475 | 278.475 |
| 混部，1 卡加 8 进程 | 211.215 | 349.834 | 250.121 | 290.173 |
| 混部，2 卡加 16 进程 | 342.239 | 398.948 | 263.442 | 289.498 |
| 混部，4 卡加 32 进程 | 454.150 | 461.807 | 298.464 | 298.464 |

单训练 1 卡与 4 卡的差额相减为 −31.860 W。漏计三张闲卡的 40.113 W 后变为 +8.253 W，排序反转。对运行工况，B 和扣 CPU 后的差额仅由表值取整引起的最大偏移分别为 0.0025、0.003 W。表 3 空闲仅给全卡合计，按一个读数计算。第 11、12 页表 1、2 各列是十次运行的平均值，平均时长均不足 134 秒，无法还原逐次运行或完整刻钟。混部增加 ep.D.x 进程并在较短基准完成时停止。第 12 页另测移除两个电源后的约 40 W 整机差异，不能用作本表固定修正。

**Latif。** Cooling Matters 第 4–7 页。双机各有八张 H100。CML 为 EPYC 9474F、4 个风扇，CPU 和 GPU 直接液冷。CMA 为 EPYC 9534、8 个风扇，风冷配背门换热器。内存和存储均风冷。机房共用冷冻水系统。整机 IPMI 每 20 秒记录，GPU 指标另由 W&B 和 CodeCarbon 跟踪，原表已给八卡合计。缺少同步原流、完整 CPU 和独立校准依据，不能分离 CPU、风扇和冷却方式效应，也未核算机房冷源用电。

按表 I、II 顺序，风冷减液冷的 B 差分别为 929、1,070、1,083、1,047、923、−30、360、1,274 W。逐对用整机差减八卡差复核。X-CLIP 的整机差 +85 W 低于八卡差 +115 W，B 的方向因而相反。整数 W 原报值取整对单个 B 的影响至多 1 W，对一对差至多 2 W。差的方向对这一取整假设稳健，仪表与采样时差仍未量化。

## 均值留一核算

五个语言模型为 Alpaca 单轮微调，三个视觉语言模型为 UCF101 训练 50 轮，均采用八卡数据并行。按类别分别把同名模型的两台记录同时留出，同机或对侧机器仅用该类别其余 4 或 2 个模型。均值按模型等权，中位数取排序后中间两项均值。用精确分数计算每折预测，再与原表转录值的独立算法对照。下表单位为 W，偏差按预测减观测，最差指最大绝对误差。合并行按 16 个目标等权汇总类别内误差，不额外跨类别借值。

| 类别 | 方法 | 目标行 | 同机 MAE | 跨机 MAE | 同机偏差 | 跨机偏差 | 同机最差 | 跨机最差 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
""" + '\n'.join(lines) + """

[64 项逐例预测](../audit/latif_verify.csv)以任务、目标机器、同机或跨机、统计方法四项定位。视觉语言模型每折只有两项供体，均值与中位数按定义相同。均值法在双向等权汇总时正负偏差可以完全抵消，仍须看绝对误差及最差项。两台机器和八个模型的回顾性对照不足以证明跨平台泛化，也不能把跨机误差解释为液冷节电量。此处无法核实目标之前的历史可读性，未作真实刻钟预测评估。

## 历史组件与共同有效时间

核对 Step2 修订审计和 Step5 归档清单中的文件摘要。由 Step2 的 node/windows、nlr/nodes 全段及 survey/x09_runs 中 CPU 与 GPU 共时记录独立重组，以运行和节点键与 results/components.csv 一一核对。1,910 条节点侧记录、299 条四卡及代理记录和 36 条其他 GPU 与 CPU 记录合计 2,245 条。逐条检查同一行中 N 与任一种 GPU 观测能否同时成立，结果为零。原 AC 与 DC 端口分列，数量不能解释为独立主机数。见[分来源对照](../audit/component_census.csv)。

Kestrel 的 46 次运行涉及 62 个主机代号、299 个运行与代号组合。Step5 的 598 条通道登记逐对均只有 NVML 和 RAPL。按 audit/groups 的共同观测跨度，从 results/meter/masks 的 3,940 个 joint 区间，以整数微秒重新切窗、按实际相交时间累加。只看至少 855 秒有效时会有 336 窗。N10742971、N10742977 各有一段尾窗，虽分别有效 877.410437、867.406010 秒，但观测段均未满 900 秒，单列后剩 334 个完整作业刻钟、1,013 个完整主机刻钟。逐键有效秒总计 299,908.941413 作业秒、906,885.267103 主机秒，与 Step5 两张窗口表逐项一致。它们只支持四卡与 CPU 代理的共同口径，缺少整机 N。见[逐作业对照](../audit/kestrel.csv)。

## 独立复跑

在本阶段根目录使用带 pdfplumber 0.11.9 的 Python 3.12 执行 `python -B src/paper_verify.py`。仅核无评分部分可加 `--columns`，此时不写验收文件。原始 PDF 在项目根下 Node/step3/.runtime/hwrev/N03.pdf 和 Node/step5/.runtime/raw/cooling。历史明细及 PDF 依赖本地留存，未将原件或原始遥测随本复核再发布。
"""
    out = O / 'reports/paper_verify.md'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(text.encode('utf-8'))



def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--columns', action='store_true')
    args = ap.parse_args()
    lat = unscored()
    if args.columns:
        return
    if not (B / 'audit/visual.md').is_file():
        raise RuntimeError('Save first observations before running the scored checks.')
    stats, preds = heldout(lat)
    assert len(CHECKS) == len({r['check_id'] for r in CHECKS})
    table('audit/latif_verify.csv', [dict(condition=name, host=node,
          regime='same_host' if mode == 'same' else 'other_host', model=func,
          prediction_W=as_decimal(pred))
          for (name, node, mode, func), (pred, _, _) in sorted(preds.items())])
    table('audit/paper_verify.csv', CHECKS)
    report(stats)
    print('PASS', len(CHECKS), 'checks,', len(preds), 'independent held-out predictions')


if __name__ == '__main__':
    main()
