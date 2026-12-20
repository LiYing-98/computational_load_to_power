"""Offline sensitivity audit of the original SERT L3 Huber platform folds.

Run python -B -X utf8 src/host_revision.py. Only writes host_revision* outputs.
No downloads, raw response files, new grouping or new hyperparameters.
"""
import csv
import json
import math
from collections import Counter
from hashlib import sha256

from host_model import ALL, ROOT, by, read, regress, weights, write

BASE = '3f402d2234c57507cd2950ad13029f95e24f3d85'
CASES = {'original': '原始', 'score_only': '仅评分排疑', 'refit': '训练及评分排疑'}
STRATA = {'all': '全部', '1': '单路', '2': '双路', '4': '四路'}
# Reference numbers enter the diagnostic comparison only, never the fit or selection.
REFERENCE = {('original', 'all'): 76.27, ('score_only', 'all'): 69.35,
             ('refit', 'all'): 69.69, ('original', '4'): 237.36,
             ('score_only', '4'): 193.11, ('refit', '4'): 193.27}

SOURCES = {
    'EPA': ('ENERGY STAR Enterprise Servers, qifb-fcj2',
            'https://data.energystar.gov/resource/qifb-fcj2.json?pd_id=4441881',
            '按 pd_id 查各档实装数、申报插槽、核心数及 SERT idle。逐行链接在疑点表，数值以原版 host_rows.csv 为准。'),
    'EPA4441881': ('ENERGY STAR, Cisco 4441881',
            'https://www.energystar.gov/productfinder/product/certified-enterprise-servers/details/4441881/export/pdf/download#page=1',
            '第 1 页，UCSX-X210C-M8，Rack-mount，插槽 2，典型配置 4 颗 6737P，核心字段 128。'),
    'X210': ('Cisco UCS X210c M8 Compute Node',
            'https://www.cisco.com/c/en/us/products/collateral/servers-unified-computing/ucs-x-series-modular-system/ucs-x210c-m8-compute-node-ds.html',
            '产品概述及表 1–2，计算节点支持 1 或 2 颗处理器，X9508 最多可容纳 8 个节点。'),
    'X9508': ('Cisco UCS X9508 Chassis Overview',
            'https://www.cisco.com/c/en/us/td/docs/unified_computing/ucs/x/hw/x9508/install/b-ucs-x9508-install/m-ucsx-9508-chassis-overview.html',
            'Power supplies，机箱配电，支持 2–6 个 2800 W 电源。'),
    'C225': ('Cisco UCS C225 M8 Rack Server',
            'https://www.cisco.com/c/en/us/td/docs/unified_computing/ucs/c/hw/c225m8/install/b-cisco-ucs-c225-m8/m_overview.html',
            'Overview，单插槽 1RU 服务器。'),
    'C240': ('Cisco UCS C240 M8 Rack Server',
            'https://www.cisco.com/c/en/us/products/collateral/servers-unified-computing/ucs-c-series-rack-servers/ucs-c240-m8-rack-server-ds.html',
            '表 2，1 或 2 颗处理器。'),
    'DELL': ('Dell PowerEdge 17th Generation Rack Server Portfolio',
            'https://www.dell.com/en-us/infohub/articles/dell-poweredge-17th-generation-rack-server-portfolio-performance-vs-optimized-vs-specialized',
            '技术规格表 4、5 及前列双路系列，R4715/R5715/R6715/R7715 为单路，R6725/R7725 系列支持双路。'),
    'DELLXD': ('Dell PowerEdge R7725xd',
            'https://www.dell.com/en-us/shop/ipovw/poweredge-r7725xd',
            'Tech Specs / Processor，系列支持两颗 AMD EPYC。'),
    'SSG': ('Supermicro SSG-121E-NES24R',
            'https://www.supermicro.com/en/products/system/datasheet/ssg-121e-nes24r#page=1',
            '第 1 页，Dual Socket E。核查首列型号，不推定别名实装情况。'),
    'XEON6': ('Intel Xeon 6 Processors',
            'https://www.intel.com/content/www/us/en/ark/products/series/240357/intel-xeon-6-processors.html',
            'Total Cores，6505P、6737P、6787P 单颗依次为 12、32、86 核。'),
    'G6530': ('Intel Xeon Gold 6530',
            'https://www.intel.com/content/www/us/en/products/sku/237249/intel-xeon-gold-6530-processor-160m-cache-2-10-ghz/specifications.html',
            'CPU Specifications / Total Cores，单颗 32 核。'),
}


def review_row(r):
    """Product-level capability does not prove the certified measurement unit."""
    pid, model = r['pd_id'], r['model_number'].strip()
    if pid == '4441881':
        return ('node_chassis_unresolved', '计算节点与整机箱待核',
                '单节点至多两颗，三档均填四颗。供电、核心数可能混用机箱及节点粒度。待测试清单、节点数与功率分摊规则。',
                'EPA4441881 X210 X9508 XEON6')
    if pid == '3627026':
        return ('single_node_count', '单节点实装数冲突',
                '产品单路，型号注明实装一颗。低档填两颗，需原配置单。', 'C225')
    if pid == '4437499':
        return ('socket_field', '申报插槽字段待核',
                '型号注明实装两颗，系列支持双路。三档均填两颗，申报插槽为一，需确认字段含义。', 'C240')
    if pid == '3543887':
        return ('single_node_count', '单节点实装数冲突',
                '首列型号双路，高档填四颗。核心字段 64 为单颗 32 的两倍，需核对别名、实装及字段口径。', 'SSG G6530')
    if model in {'PowerEdge R4715', 'PowerEdge R5715', 'PowerEdge R6715', 'PowerEdge R7715'}:
        return ('single_node_count', '单节点实装数冲突',
                '单路系列，高档填两颗。需核对高档实装记录及是否沿用其他型号的申报字段。', 'DELL')
    if model in {'PowerEdge R6725-1P', 'PowerEdge R7725-1P', 'PowerEdge R7725xd-1P'}:
        return ('variant_field', '1P 变体与系列字段待核',
                '认证型号后缀为 1P，申报一插槽，高档填两颗。系列的双路能力不证明该变体实装。', 'DELLXD' if 'xd' in model else 'DELL')
    raise ValueError('Unreviewed conflict ' + r['reference_id'])


def main_platform(r):
    return r['pool'] == 'main' and r['split'] == 'platform'


def original_model(r):
    return main_platform(r) and r['features'] == 'L3_full' and r['method'] == 'Huber'


def digest(path):
    return sha256((ROOT / path).read_bytes()).hexdigest()


def audit():
    checks = []

    def check(name, actual, expected, tolerance=None):
        ok = actual == expected if tolerance is None else abs(actual - expected) <= tolerance
        checks.append(dict(check=name, actual=actual, expected=expected, tolerance=tolerance, passed=bool(ok)))
        if not ok:
            raise ValueError(f'{name} failed, observed {actual}, expected {expected}')

    for r in read('validation/host_freeze.csv'):
        check('freeze ' + r['path'], digest(r['path']), r['sha256'])
    rows = [r for r in read('audit/host_rows.csv') if r['eligible'] == 'True']
    check('eligible rows', len(rows), 969)
    idx = {r['reference_id']: r for r in rows}
    check('unique configuration', len(idx), len(rows))
    screen, flags = [], []
    for r in rows:
        r['point_W'] = float(r['point_W'])
        n, sockets = int(r['n_cpu']), int(r['sockets_supported'])
        if min(n, sockets) <= 0 or not math.isfinite(r['point_W']):
            raise ValueError('Invalid input ' + r['reference_id'])
        r['flag'] = n > sockets
        base = {k: r[k] for k in ['reference_id', 'pd_id', 'platform', 'same_hardware', 'configuration',
                                  'n_cpu', 'sockets_supported', 'sert_idle_W']}
        screen.append(dict(**base, cpu_exceeds_sockets=r['flag']))
        if r['flag']:
            category, issue, reason, sources = review_row(r)
            extra = {k: r[k] for k in ['brand_name', 'model_name', 'model_number', 'product_form_factor',
                                       'declaration_single', 'multi_node_count', 'processor', 'cores',
                                       'n_psu', 'psu_rating_W', 'locator', 'source_url']}
            flags.append(dict(**base, **extra, issue_code=category, issue=issue, reason=reason,
                              source_ids='EPA ' + sources, disposition='保留申报值，单列敏感性复核，待补证'))
    check('flag rows', len(flags), 22)
    check('flag certification IDs', len(by(flags, 'pd_id')), 18)
    check('flag platform count', len(by(flags, 'platform')), 5)
    check('flags by CPU count', dict(Counter(r['n_cpu'] for r in flags)), {'2': 18, '4': 4})
    check('flags with known sources', all(set(r['source_ids'].split()) <= SOURCES.keys() for r in flags), True)

    with (ROOT / 'validation/host_predictions.csv').open(encoding='utf-8-sig', newline='') as handle:
        original = [r for r in csv.DictReader(handle) if original_model(r)]
    old = {r['reference_id']: r for r in original}
    check('original predictions', len(original), len(rows))
    check('original keys', old.keys() == idx.keys(), True)
    tests = [r for r in read('validation/host_folds.csv') if main_platform(r)]
    train_map = {r['train_id']: r for r in read('validation/host_train.csv') if main_platform(r)}
    check('each row held out once', Counter(r['reference_id'] for r in tests) == Counter(idx.keys()), True)
    check('fixed test and train folds', len(by(tests, 'fold')), len(train_map))
    check('five platform folds', len(train_map), 5)
    folds = []
    for f, group in by(tests, 'fold').items():
        key = group[0]['train_id']
        plan = train_map[key]
        train_ids = plan['train_ids'].split()
        train = [idx[i] for i in train_ids]
        test = [idx[t['reference_id']] for t in group]
        clean_train = [r for r in train if not r['flag']]
        clean_test = [r for r in test if not r['flag']]
        check(f + ' identity', all(t['train_id'] == key and old[t['reference_id']]['fold'] == f
              and all(t[k] == r[k] for k in ('platform', 'same_hardware', 'pd_id'))
              and float(old[t['reference_id']]['actual_W']) == r['point_W'] for t, r in zip(group, test)), True)
        check(f + ' partition', Counter(train_ids + [r['reference_id'] for r in test]) == Counter(idx.keys()), True)
        check(f + ' held-out platforms', set(by(test, 'platform')) == set(plan['test_groups'].split()), True)
        check(f + ' training platforms', set(by(train, 'platform')) == set(plan['train_groups'].split()), True)
        check(f + ' no platform leakage', len(by(train, 'platform').keys() & by(test, 'platform').keys()), 0)
        for case, fit, score in [('original', train, test), ('score_only', train, clean_test),
                                 ('refit', clean_train, clean_test)]:
            if case == 'score_only':
                pred = [r['original'] for r in score]
            else:
                pred = regress(fit, score, ALL, ['Huber'])[0]['Huber']
            for r, y in zip(score, pred):
                r[case] = float(y)
                r['fold'] = f
            folds.append(dict(case=case, fold=f, train_id=key, train_n=len(fit), score_n=len(score),
                              train_platforms=len(by(fit, 'platform')), score_platforms=len(by(score, 'platform')),
                              dropped_train_n=len(train)-len(fit), dropped_score_n=len(test)-len(score),
                              train_exclusions=' '.join(r['reference_id'] for r in train if case == 'refit' and r['flag']),
                              score_exclusions=' '.join(r['reference_id'] for r in test if case != 'original' and r['flag'])))
    check('max absolute deviation from archived predictions W',
          round(max(abs(r['original'] - float(old[i]['pred_W'])) for i, r in idx.items()), 10), 0, 1e-6)
    check('identical predictions for score-only subset', all(r['score_only'] == r['original'] for r in rows if not r['flag']), True)
    check('same scoring subset in both exclusions',
          all(('score_only' in r) == ('refit' in r) == (not r['flag']) for r in rows), True)
    metrics, predictions, diagnostic = [], [], []
    for case in [*CASES, 'drop_4441881_score_only']:
        mode = 'original' if case not in CASES else case
        selection = [r for r in rows if mode in r and (case in CASES or r['pd_id'] != '4441881')]
        for count in STRATA:
            group = [r for r in selection if count == 'all' or r['n_cpu'] == count]
            w = weights(group)
            check(f'{case} {count} weights sum', round(math.fsum(w), 12), 1.0, 1e-10)
            errors = [r[mode] - r['point_W'] for r in group]
            mae = math.fsum(a*abs(e) for a, e in zip(w, errors))
            bias = math.fsum(a*e for a, e in zip(w, errors))
            ref = REFERENCE.get((case, count))
            record = dict(case=case, n_cpu=count, n=len(group), platforms=len(by(group, 'platform')),
                          MAE_W=round(mae, 8), bias_W=round(bias, 8), nonpositive_n=sum(r[mode] <= 0 for r in group),
                          reference_MAE_W=ref, delta_vs_reference_W=None if ref is None else round(mae-ref, 8))
            if case not in CASES:
                diagnostic.append(record)
                continue
            metrics.append(record)
            if ref is not None:
                check(f'{case} {count} reference W', round(mae, 8), ref, 0.005)
            for r, a, e in zip(group, w, errors):
                predictions.append(dict(case=case, stratum=count, fold=r['fold'], reference_id=r['reference_id'],
                                        platform=r['platform'], same_hardware=r['same_hardware'], n_cpu=r['n_cpu'],
                                        flag=r['flag'], actual_W=r['point_W'], pred_W=round(r[mode], 9),
                                        bias_W=round(e, 9), weight=round(float(a), 15)))
    archive, = (r for r in read('validation/host_metrics.csv') if original_model(r)
                and r['subset'] == 'all' and r['weighting'] == 'platform')
    for k in ['MAE_W', 'bias_W']:
        check('archived overall ' + k, metrics[0][k], float(archive[k]), 1e-5)
    sources = [dict(source_id=k, source=s[0], url=s[1], locator_and_scope=s[2], reviewed='2026-12-20')
               for k, s in SOURCES.items()]
    write('evidence/host_revision_sources.csv', sources)
    write('audit/host_revision_screen.csv', screen)
    write('audit/host_revision_flags.csv', flags)
    for name, data in [('folds', folds), ('predictions', predictions), ('metrics', metrics),
                       ('diagnostic', diagnostic), ('checks', checks)]:
        write('validation/host_revision_' + name + '.csv', data)
    report(metrics, diagnostic, rows)
    paths = ['audit/host_rows.csv', 'validation/host_freeze.csv', 'validation/host_predictions.csv',
             'validation/host_metrics.csv', 'src/host_model.py', 'src/host_revision.py']
    status = dict(baseline=BASE, checks=len(checks), passed=all(c['passed'] for c in checks),
                  eligible=len(rows), flagged=len(flags), suspect_ids=len(by(flags, 'pd_id')),
                  inputs={path: digest(path) for path in paths})
    (ROOT / 'validation/host_revision_checks.json').write_text(
        json.dumps(status, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"Host revision passed {len(checks)} checks on {len(rows)} eligible configurations.")


def report(metrics, diagnostic, rows):
    def link(k, label):
        return f'[{label}]({SOURCES[k][1]})'

    stats = {(r['case'], r['n_cpu']): r for r in metrics}
    a, b, c = [stats[key, 'all']['MAE_W'] for key in CASES]
    x, y, z = [stats[key, '4']['MAE_W'] for key in CASES]
    table = '\n'.join(f"| {CASES[r['case']]} | {STRATA[r['n_cpu']]} | {r['n']} | {r['platforms']} | "
                     f"{r['MAE_W']:.2f} | {r['bias_W']:+.2f} |" for r in metrics)
    cisco = [r for r in rows if r['pd_id'] == '4441881']
    detail = '\n'.join(f"| {r['configuration']} | {r['processor'].split()[-1]} | {r['cores']} | "
                      f"{r['point_W']:.1f} | {r['original']:.2f} | {r['original'] - r['point_W']:+.2f} |"
                      for r in cisco)
    text = f"""# 认证主机实装数冲突及 L3 Huber 复核

在 969 条入选配置中，22 条的实装 CPU 颗数超过申报插槽，涉及 18 个认证编号和 5 个原分组平台。原始字段、入选标记和历史结果全部保留。仅在评分时排除疑点，总体 MAE 降低 {a-b:.2f} W。保持这批评分对象不变并从训练集移出疑点，MAE 又增加 {c-b:.2f} W。误差下降主要源于评分对象与权重改变，不能据此宣布模型精度提高。

## 一、核对对象与判定

按 [原配置表](../audit/host_rows.csv) 的 eligible=True 筛选，逐条比较 n_cpu 与 sockets_supported。[全量检查](../audit/host_revision_screen.csv) 包含未触发项，未触发只说明该项检查通过。[疑点表](../audit/host_revision_flags.csv) 保留各档认证原值和逐编号 API 地址。产品规格用于核对可能的硬件范围，实装情况和测量位置仍需原测试材料。

| 认证编号或系列 | 配置数 | 原填颗数 / 申报插槽 | 证据与处理 |
|---|---:|---:|---|
| Cisco 3627026 低档 | 1 | 2 / 1 | {link('C225', 'C225 M8')} 为单路，申报型号写明实装一颗。单节点实装数冲突。 |
| Cisco 4437499 三档 | 3 | 2 / 1 | {link('C240', 'C240 M8')} 支持双路，申报型号注明双路。待核插槽字段。 |
| Cisco 4441881 三档 | 3 | 4 / 2 | 计算节点与机箱计量范围待核，见下节。 |
| Dell 与 Dell EMC R4715、R5715、R6715、R7715 高档 | 8 | 2 / 1 | {link('DELL', '厂商规格')} 为单路，需核实高档实装。 |
| Dell 与 Dell EMC R6725-1P、R7725-1P、R7725xd-1P 高档 | 6 | 2 / 1 | {link('DELL', 'R6725 与 R7725')} 和 {link('DELLXD', 'R7725xd')} 系列支持双路。1P 变体另核，不能用系列能力替代实装证据。 |
| Supermicro 3543887 高档 | 1 | 4 / 2 | 首列型号 {link('SSG', 'SSG-121E-NES24R')} 支持双路。核心字段 64 为 {link('G6530', '6530 单颗 32 核')} 的两倍，别名、实装和字段含义均待核。 |

## 二、Cisco 4441881 的计量范围

{link('EPA4441881', 'ENERGY STAR 认证页第 1 页')} 给出 UCSX-X210C-M8、机架式、插槽 2、典型配置 4 颗。{link('X210', 'Cisco X210c M8 规格表 1–2')} 指出该型号是支持 1 或 2 颗处理器的计算节点，X9508 机箱可容纳至多 8 个节点。原表三档均记 3 个 2800 W 电源，与 {link('X9508', 'X9508 机箱供电规格')} 相容，无法据此得出实际在测节点数。

| 档位 | CPU | 认证核心字段 | 原 SERT idle W | 原折外预测 W | 有符号误差 W |
|---|---|---:|---:|---:|---:|
{detail}

{link('XEON6', 'Intel 单颗核心数')} 依次为 12、32、86。认证核心字段均为相应单颗的四倍，可能混用了汇总值与单颗值。原表 declaration_single 为 Yes，multi_node_count 空缺。需补测量接线、机箱实装、原始 SERT 报告和共享功耗分配规则。不得把三档直接当作四路单节点、认定为整机箱总功率，或按 2、4、8 等假定数量折算。

## 三、保持原平台分折的三种对照

原 main 池按平台留出 P0–P4，每个配置恰好评分一次。复用 L3_full 的全部变量、预处理、Huber 算法与参数。每一训练折及每个评分层各自重算权重，先使平台等权，再令平台内不同 same_hardware 键等权，最后平分同键重复记录。14 条 Dell 疑点在本版共用一个平台及一个硬件键，不能按 14 个独立平台计数。各路按原填 n_cpu 分层，平台可跨层，因此平台数不可直接相加。汇总按全部折外预测一起计分，未剔除非正预测。平均有符号误差为预测减记录值，负值表示低估。

| 对照 | 层别 | 配置数 | 平台数 | MAE / W | 平均有符号误差 / W |
|---|---|---:|---:|---:|---:|
{table}

六个核对值与任务书参考均在 0.005 W 以内。仅评分排疑沿用全部原预测，训练及评分排疑只对相同折内的剩余训练配置重拟合。四路 MAE 的样本与权重效应为 {y-x:+.2f} W，同一评分集上重新拟合的效应为 {z-y:+.2f} W。双路仅评分排疑后 MAE 略升，同一排疑规则对各层影响不同。单路未移出评分对象，其变化全部来自重拟合。

另做 [单编号诊断](../validation/host_revision_diagnostic.csv)，保留原拟合，仅在评分中移出 Cisco 4441881 三档。其余 {diagnostic[0]['n']} 条的总体 MAE 为 {diagnostic[0]['MAE_W']:.4f} W，四路 {diagnostic[-1]['n']} 条为 {diagnostic[-1]['MAE_W']:.4f} W。两项取两位小数均与上表训练及评分排疑结果相同，但后者对应另一次拟合，总体与四路分别为 {c:.4f}、{z:.4f} W。该平台对结果影响较大，诊断结果不能用作删除依据，也不能按多组结果简单相减推算单条因果贡献。

## 四、规划使用与复算

C 配置估算保留认证主机同口径的条件试算。四路清除疑点后的评分仅余 17 个平台，仍有较大误差和低估，需实机或同配置依据补证。疑点原值只作对照，不直接填入单节点规划参数。该分析不新增 A 整机参考或 B 同步差额证据。

基线 {BASE}。在 Node/step3 下执行 `python -B -X utf8 src/host_revision.py`，使用公开原表、原折清单和归档预测离线复算，无需原始网页副本。程序核对分折文件摘要、训练及评分身份、原预测和指标。原始三档以冻结快照为准，在线页面可能更新。人工核查的来源和字段定位见 [证据表](../evidence/host_revision_sources.csv)。

- [折内拟合与评分构成](../validation/host_revision_folds.csv) 记录训练清单键、排除项和各自数量。
- [逐条评分](../validation/host_revision_predictions.csv) 每个配置在全部及所属层各列一次，汇总前按 case 和 stratum 筛选。
- [分层误差](../validation/host_revision_metrics.csv) 给出与任务书参考的未取整差额。另见 [检查明细](../validation/host_revision_checks.csv) 和 [输入摘要](../validation/host_revision_checks.json)。
"""
    (ROOT / 'reports').mkdir(exist_ok=True)
    (ROOT / 'reports/host_revision.md').write_bytes(text.encode('utf-8'))


if __name__ == '__main__':
    audit()
