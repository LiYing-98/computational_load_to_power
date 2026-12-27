"""Step 5 revision, R3. Metadata-only history selection and offline audit.

The platform split is a research filter. A trusted study manifest can attest
comparability of a history to the current target. No planning parameters or
planning requests are read here. Importing this module performs no file I/O.
"""

from datetime import datetime
import importlib.util
import json
import os
from pathlib import Path
import sys


SCHEMES = ('leave', 'prior', 'disjoint', 'prior_disjoint', 'size', 'prior_size',
           'readable', 'platform')
TIMED = ('prior', 'prior_size', 'prior_disjoint', 'readable',
         'readable_prior_disjoint', 'strict_edges')


def _identified(value):
    """Use canonical non-empty labels, never quietly coerce a missing identity."""
    return (isinstance(value, str) and value == value.strip()
            and value.casefold() not in {'', 'unknown', 'none', 'null', 'na', 'n/a', '?'})


def known(row):
    hosts = row.get('hosts')
    return bool(isinstance(hosts, (list, tuple)) and hosts
                and all(_identified(x) for x in hosts)
                and len(hosts) == len(set(hosts)) == row.get('n', len(hosts)))


def reasons(t, h, scheme):
    """Return all failed tests. The empty list indicates a selected candidate."""
    if scheme not in (*SCHEMES, 'readable_prior_disjoint', 'strict_edges'):
        raise ValueError(scheme)
    failures = []
    for key in ('group', 'platform', 'domain'):
        if not _identified(t.get(key)):
            failures.append('missing_target_' + key)
        if not _identified(h.get(key)):
            failures.append('missing_history_' + key)
    if _identified(t.get('group')) and t['group'] == h.get('group'):
        failures.append('same_group')
    if (_identified(t.get('domain')) and _identified(h.get('domain'))
            and t['domain'] != h['domain']):
        failures.append('different_domain')

    platform_known = _identified(t.get('platform')) and _identified(h.get('platform'))
    if scheme == 'platform':
        if platform_known and t['platform'] == h['platform']:
            failures.append('held_platform')
        # The Boolean is supplied for this pair by an external study manifest.
        # Numbers, nonempty strings, absence and null provide no evidence.
        if h.get('comparable') is not True:
            failures.append('comparability_unverified')
    elif platform_known and t['platform'] != h['platform']:
        failures.append('different_platform')

    if scheme in TIMED:
        end, start = h.get('ends'), t.get('starts')
        if scheme == 'strict_edges':
            end, start = h.get('latest', end), t.get('earliest', start)
        if (end is None or start is None or not h.get('clock_ok', True)
                or not t.get('clock_ok', True)):
            failures.append('unknown_clock')
        elif end >= start:
            failures.append('equal_end' if end == start else 'not_earlier')
    if 'disjoint' in scheme:
        if not known(t) or not known(h):
            failures.append('unknown_host')
        elif set(t['hosts']).intersection(h['hosts']):
            failures.append('shared_host')
    if scheme in ('size', 'prior_size'):
        if h.get('n') is None or t.get('n') is None:
            failures.append('unknown_size')
        elif h['n'] == t['n']:
            failures.append('held_size')
    if scheme in ('readable', 'readable_prior_disjoint'):
        if h.get('readable') is None:
            failures.append('availability_missing')
        elif t.get('starts') is None or h['readable'] > t['starts']:
            failures.append('not_yet_readable')
    return failures


def select(t, history, scheme):
    history = list(history)
    ids = [h['id'] for h in history]
    if len(ids) != len(set(ids)):
        raise ValueError('duplicate run')
    return sorted(h['id'] for h in history if not reasons(t, h, scheme))


def from_row(a):
    """Only use the fields bound in the original Step 5 fold construction."""
    def dt(name):
        return datetime.fromisoformat(a[name]) if a[name] else None

    return dict(id=a['run_id'], group=a['group_id'], starts=dt('start_local'),
                ends=dt('end_local'), readable=dt('readable_at'),
                earliest=dt('earliest_stream'), latest=dt('latest_stream'),
                hosts=a['host_set'].split('|'), n=int(a['node_count']),
                platform=a['platform'], domain=a['domain'])


def _baseline(root):
    """Import the verified original selectors, never their cache-dependent main."""
    def module(name):
        spec = importlib.util.spec_from_file_location('fixed_' + name, root / 'src' / (name + '.py'))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    previous = sys.modules.get('common')
    try:
        sys.modules['common'] = module('common')
        old = module('groups')
    finally:
        if previous is None:
            sys.modules.pop('common', None)
        else:
            sys.modules['common'] = previous
    assert old.S == root and SCHEMES == old.SCHEMES
    return old


def _cases(kit):
    """Build selectors' inputs independently from comparison tables."""
    def load(name):
        return json.loads((kit / name).read_bytes())

    x = load('fixtures/research.json')
    for name in ('X01', 'X02', 'X03', 'X04'):
        yield name, x[name]['target'], x[name]['history'], ('platform', 'prior', 'leave')

    sample = load('examples/cases.json')['H01']
    tag = {'platform': 'TEST', 'domain': 'synthetic'}
    assert all(tag.keys().isdisjoint(r) for r in [sample['target'], *sample['history']])
    yield ('H01', dict(sample['target'], **tag),
           [dict(h, **tag) for h in sample['history']],
           ('prior', 'disjoint', 'prior_disjoint', 'readable_prior_disjoint'))

    t = dict(id='T', group='g0', platform='A', domain='D', hosts=['m0'], n=1,
             starts=100, earliest=95)
    valid = dict(platform='B', group='g1', domain='D', comparable=True, hosts=['m1', 'm2'],
                 n=2, ends=90, latest=92, readable=100)
    history = [dict(valid, id='other'), dict(valid, id='local', platform='A'),
               dict(valid, id='blank_platform', platform='  '),
               dict(valid, id='unknown_platform', platform='unknown'),
               dict(valid, id='space_alias', platform='A '),
               dict(valid, id='blank_domain', domain=''),
               dict(valid, id='missing_group', group=None),
               dict(valid, id='number_evidence', comparable=1),
               dict(valid, id='text_evidence', comparable='true'),
               dict(valid, id='missing_evidence')]
    del history[-1]['comparable']
    all_rules = (*SCHEMES, 'readable_prior_disjoint', 'strict_edges')
    yield 'Y01', t, history, all_rules
    yield 'Y02', dict(t, domain=None), history[:2], ('platform', 'prior')
    yield 'Y03', dict(t, group=None), history[:2], ('platform', 'prior')
    yield 'Y04', dict(t, platform=' '), history[:2], ('platform', 'prior')

    local = dict(valid, platform='A')
    temporal = [
        dict(local, id='before'), dict(local, id='equal', ends=100, latest=100),
        dict(local, id='future', ends=101, latest=101, readable=101),
        dict(local, id='bad_clock', clock_ok=False), dict(local, id='no_time', ends=None, latest=None),
        dict(local, id='shared', hosts=['m0', 'm1']),
        dict(local, id='empty_host', hosts=[]), dict(local, id='repeated_host', hosts=['m1', 'm1']),
        dict(local, id='same_group', group='g0'), dict(local, id='same_size', hosts=['m1'], n=1),
        dict(local, id='no_read', readable=None), dict(local, id='late_read', readable=101),
        dict(local, id='edges_touch', latest=95)]
    yield 'Y05', t, temporal, all_rules


def _audit_pairs(old, scope, scheme, fold, t, history, pairs, frozen=None):
    before = old.select(t, history, scheme)
    after = select(t, history, scheme)
    assert select(t, reversed(history), scheme) == after
    for h in history:
        key = h['id']
        old_fail, new_fail = old.reasons(t, h, scheme), reasons(t, h, scheme)
        assert (key in before) == (not old_fail)
        assert (key in after) == (not new_fail)
        reference = None
        if frozen is not None:
            row = frozen[fold, key]
            reference = int(row['allowed'])
            assert reference == int(key in before)
            assert row['exclusion'] == '|'.join(old_fail)
            assert (row['scheme'], row['target_run'], row['target_group'], row['history_group']) == (
                scheme, t['id'], t['group'], h['group'])
            assert int(row['hosts_shared']) == len(set(t['hosts']) & set(h['hosts']))
            assert int(row['identity_known']) == int(known(t) and known(h))
            assert row['readable_at'] == '' and row['time_basis'] == 'conditional_local_us_TZ_unknown'
            assert row['history_end'] == str(h['ends']) and row['target_start'] == str(t['starts'])
        accept = 'different_platform_same_domain_verified' if scheme == 'platform' else 'same_platform_domain_and_scheme_pass'
        pairs.append(dict(
            scope=scope, scheme=scheme, fold=fold, target_id=t.get('id', fold + '_target'),
            candidate_id=key, included=int(key in after), reason='|'.join(new_fail) or accept,
            comparability_evidence=json.dumps(h['comparable']) if 'comparable' in h else None,
            old_included=int(key in before), old_reason='|'.join(old_fail) or 'accepted',
            frozen_included=reference, changed=int((key in after) != (key in before)),
            target_group=t['group'], candidate_group=h['group'], target_platform=t['platform'],
            candidate_platform=h['platform'], target_domain=t['domain'], candidate_domain=h['domain']))
    return dict(scheme=scheme, fold=fold, target_id=t.get('id', fold + '_target'),
                old_history='|'.join(before), new_history='|'.join(after),
                old_n=len(before), new_n=len(after),
                added='|'.join(sorted(set(after) - set(before))),
                removed='|'.join(sorted(set(before) - set(after))),
                changed=int(before != after), status='supported' if after else 'no_history')


def _synthetic(kit, old, pairs):
    actual, log, summary = {}, {}, []
    for name, t, history, schemes in _cases(kit):
        log[name] = dict(target=t, history=history, schemes=schemes)
        for scheme in schemes:
            row = _audit_pairs(old, 'synthetic', scheme, name, t, history, pairs)
            summary.append(row)
            if scheme == 'platform' and name.startswith('X'):
                actual[name] = select(t, history, scheme)

    target, donor = log['Y01']['target'], log['Y01']['history'][0]
    duplicate = {}
    for version, picker in [('fixed', old.select), ('revised', select)]:
        try:
            picker(target, [donor, donor], 'platform')
        except ValueError as exc:
            duplicate[version] = str(exc)
    assert duplicate == dict(fixed='duplicate run', revised='duplicate run')
    return actual, summary, log, duplicate


def _check_synthetic(summary, pairs):
    index = {(row['fold'], row['scheme']): row for row in summary}
    assert len(index) == len(summary)
    for r in summary:
        name, mode = r['fold'], r['scheme']
        if mode == 'platform':
            assert r['old_n'] == 0
        if name == 'Y01':
            assert r['new_history'] == ('other' if mode == 'platform' else 'local')
        if name in ('Y02', 'Y03', 'Y04'):
            assert r['new_n'] == 0
        if name in ('Y05', 'H01'):
            assert not r['changed']
    # Confirm actual admissions with the same supplied history in both branches.
    for name in ('X01', 'X04'):
        assert index[name, 'platform']['new_n'] == 1
        assert index[name, 'prior']['new_n'] == index[name, 'leave']['new_n'] == 1
        assert index[name, 'platform']['new_history'] != index[name, 'prior']['new_history']
    assert index['X01', 'platform']['new_history'] == index['X04', 'platform']['new_history']
    assert index['X02', 'platform']['new_n'] == index['X03', 'platform']['new_n'] == 0
    for r in pairs:
        if not r['included']:
            continue
        assert r['target_group'] != r['candidate_group']
        assert r['target_domain'] == r['candidate_domain'] and r['target_domain']
        assert r['target_platform'] and r['candidate_platform']
        if r['scheme'] == 'platform':
            assert r['target_platform'] != r['candidate_platform']
            assert r['comparability_evidence'] == 'true'
        else:
            assert r['target_platform'] == r['candidate_platform']
    y = {(r['scheme'], r['candidate_id']): r for r in pairs if r['fold'] == 'Y05'}
    for mode, candidate, cause in [
        ('prior', 'equal', 'equal_end'), ('prior', 'future', 'not_earlier'),
        ('prior', 'bad_clock', 'unknown_clock'), ('prior', 'no_time', 'unknown_clock'),
        ('disjoint', 'shared', 'shared_host'), ('disjoint', 'empty_host', 'unknown_host'),
        ('disjoint', 'repeated_host', 'unknown_host'), ('leave', 'same_group', 'same_group'),
        ('size', 'same_size', 'held_size'), ('readable', 'no_read', 'availability_missing'),
        ('readable', 'late_read', 'not_yet_readable'), ('strict_edges', 'edges_touch', 'equal_end')]:
        assert cause in y[mode, candidate]['reason'].split('|') and not y[mode, candidate]['included']
    assert y['readable_prior_disjoint', 'before']['included']


def _real(audit, old, pairs, rows):
    def index(name, key):
        raw = rows(audit / name)
        mapped = {key(r): r for r in raw}
        assert len(raw) == len(mapped), name
        return mapped

    raw = rows(audit / 'groups.csv')
    history = [from_row(r) for r in raw]
    assert history == [old.from_row(r) for r in raw]
    assert len(history) == len(set(h['id'] for h in history)) == len(set(h['group'] for h in history)) == 46
    assert all(h['platform'] == old.PLATFORM and h['domain'] == old.DOMAIN and known(h)
               and h['readable'] is None for h in history)
    assert all(r['start_is_application_verified'] == '0' and r['tz'] == 'unknown' for r in raw)
    locked = index('folds.csv', lambda r: r['fold'])
    split = index('splits.csv', lambda r: (r['fold'], r['history_run']))
    edges = index('clock_check.csv', lambda r: r['run_id'])
    assert len(locked) == 368 and len(split) == 368 * 46 and len(edges) == 46
    folds, clock = [], []
    for t in history:
        run_id = t['id']
        for scheme in SCHEMES:
            fold = scheme + '-' + run_id
            original = locked[fold]
            assert (original['scheme'], original['run_id']) == (scheme, run_id)
            item = _audit_pairs(old, 'real', scheme, fold, t, history, pairs, split)
            assert original['history'] == item['old_history']
            assert int(original['n_history']) == item['old_n']
            item.update(frozen_history=original['history'], frozen_n=original['n_history'],
                        frozen_status=original['status'], match=int(original['history'] == item['new_history']))
            selected = set(item['new_history'].split('|')) if item['new_history'] else set()
            hosts = {x for h in history if h['id'] in selected for x in h['hosts']}
            shared = sorted(set(t['hosts']) & hosts)
            assert len(hosts) == int(original['history_hosts'])
            assert len(shared) == int(original['shared_hosts'])
            assert '|'.join(shared) == original['shared_codes']
            assert t['n'] == int(original['target_hosts'])
            assert len(shared) / t['n'] == float(original['shared_fraction'])
            assert item['status'] == original['status']
            folds.append(item)

        tests = ('prior', 'strict_edges', 'readable_prior_disjoint')
        earlier, strict, readable = (select(t, history, name) for name in tests)
        assert [earlier, strict, readable] == [old.select(t, history, name) for name in tests]
        assert not readable and set(strict) <= set(earlier)
        checked = dict(run_id=run_id, as_recorded=str(len(earlier)),
                       earliest_start_latest_end=str(len(strict)),
                       removed='|'.join(sorted(set(earlier) - set(strict))),
                       strictly_before_and_disjoint_and_readable=str(len(readable)))
        assert checked == edges[run_id]
        clock.append(dict(**checked, strict_history='|'.join(strict), readable_at=t['readable'],
                          start_is_application_verified=0, match=1))
    summary = []
    for mode in SCHEMES:
        part = [r for r in folds if r['scheme'] == mode]
        count = sum(r['new_n'] > 0 for r in part)
        if mode in ('platform', 'readable'):
            assert count == 0
        summary.append(dict(scheme=mode, folds=len(part), supported=count, no_history=len(part) - count,
                            pairs=len(part) * len(history), frozen_members=sum(int(r['frozen_n']) for r in part),
                            old_members=sum(r['old_n'] for r in part), new_members=sum(r['new_n'] for r in part),
                            changed_folds=sum(r['changed'] for r in part),
                            frozen_disagreements=sum(1 - r['match'] for r in part),
                            cross_platform_MAE_W=None, selection_only=1))
    return folds, summary, clock


def _report(synthetic, schemes, n_synthetic):
    selections = {(r['fold'], r['scheme']): r for r in synthetic}

    def fmt(name, mode, field):
        value = selections[name, mode][field]
        return value.replace('|', '、') or '∅'

    def compare(name, mode):
        return fmt(name, mode, 'old_history') + ' → ' + fmt(name, mode, 'new_history')

    tests = '\n'.join(
        f"| {name} | {compare(name, 'platform')} | {compare(name, 'prior')} | {compare(name, 'leave')} |"
        for name in ('X01', 'X02', 'X03', 'X04'))
    folds = '\n'.join(
        f"| {r['scheme']} | {r['supported']} | {r['no_history']} | {r['old_members']} "
        f"| {r['new_members']} | {r['changed_folds']} |" for r in schemes)
    return f"""# 留平台分组复核

**R3 程序核验通过。外部验证 T06 仍为 BLOCKED。** 合成题 X01 在留出平台 A 后仅保留平台 B 的 h2。交回普通预测分支，同一批历史仅保留 A 上的 h1。真实数据全来自 Kestrel，46 次留平台均无历史，跨平台误差留空。程序修订没有给陌生平台增加参数。

## 候选集如何变化

旧版先要求平台相同，随后在留平台分支又剔除同平台。两个条件互斥。修订后，所有分支先核实双方平台、计量域与作业组标识，要求同域、不同组。普通分支仍要求同平台，并按原分组分别检验时间、代号、规模或可读性。只有 `platform` 分支要求异平台，且必须有针对这对记录的独立可比性证明。该分支按原设计检验空间隔离，不附加先后时序，不能据此假定历史在预测时可读。

表中箭头左侧为实际调用旧版的结果，右侧为修订版，∅ 表示空集。

| 题号 | 留平台 platform | 严格先结束 prior | 留组 leave |
|---|---|---|---|
{tests}

X01 的 h1 属于被留平台，h3 与目标同组，h4 计量域不同，h5 缺平台，h6 可比性为否，h7 缺计量域，h8 无可比性记录。只有 h2 满足全部条件。X02 只有同平台记录。X03 缺目标平台，旧版普通分支把缺值与缺值当作相同平台，误收 h5，修订后不再放行。X04 将 X01 倒序，集合与编号升序均保持一致。

合成题共记录 {n_synthetic} 条目标、历史与规则组合。Y01 对比本地与异平台正例，检查平台空白、占位标识、前后空格、缺域或组、数值 1、文本 true 和缺失的可比性标记。只有布尔真可作研究证明。Y02 至 Y04 分别检查目标缺域、缺组和空白平台。Y05 复查严格结束边界、无效时钟、主机交集、空或重复主机、同规模留出和可读时间。结束等于目标开始不可入选，可读时间等于目标开始且作业已先结束可通过可读性检查。两版都拒绝同一历史编号出现两次。

H01 只考查时间和主机。测试适配层给目标和各历史记录统一补入虚构平台 `TEST`、计量域 `synthetic`，其余字段不变，`H01_target` 仅作表内索引。四种规则下的新旧结果一致。测试补值未进入实际身份判定。所有题的[输入和代码摘要](../audit/platform/sources.json)、[新旧成员](../audit/platform/synthetic.csv)、[逐条理由](../audit/platform.csv)与[平台题实际输出](../tests/platform_actual.json)可交叉查阅。

## 原 46 次作业，8 种分组

隔离加载审查提交的 `src/common.py` 与 `src/groups.py`，仅调用分组函数。复核原分组锁的五项摘要。逐一对比两版解析及 368 折排序后的完整成员，并查验原 `audit/folds.csv`、`audit/splits.csv` 的 16,928 条判定、旧版理由和主机交集。各折均与原表一致。成员数为各折入选次数之和，同一次历史可在不同折重复出现。支持折仅指有合格历史，具体模型仍需对应业务参数。

| 分组 | 有历史折 | 无历史折 | 原成员数 | 修订成员数 | 变化折 |
|---|---:|---:|---:|---:|---:|
{folds}

严格先结束时，N10742795、N10742796 无历史。再排除共用主机代号，N10742766、N10742797 也无历史。按最早起点与最晚终点收紧时间边界没有再删除历史。各作业时区未知，均缺历史可读时间和真实开工核验，不能从时间先后推断上线可用性。详见[逐折差异](../audit/platform/folds.csv)、[分组总表](../audit/platform/schemes.csv)、[时钟复核](../audit/platform/clock.csv)和[数据归属与许可](../audit/NLR_NOTICE.md)。

## 仍需补充的外部证据

1. 至少增加一个可独立辨认的平台，提供设备资产映射、主机代号复用、独占状态及作业角色记录。代号无交集只说明源标签不同。
2. 逐机核实双路 CPU、RAPL 顶层 0 与 2 对应测点、计数器范围、同域校准和时间同步。提供同任务、同配置、同规模与相同计量口径的重复对照，避免把整机功率或嵌套域混作当前代理量。
3. 统一时区并记录入库版本、首次可读时间、调度、训练进程、首批处理和观测起点。共同观测起点只能用于条件回放。
4. 预先确定迁移方法、允许误差与验证范围。用新日期、整组隔离的作业和独立保留的实物主机进行盲测。训练与推理共用还需分别提供独立样本。

可比性标记仅来自研究元数据。规划接口没有该授权字段，陌生平台继续按 `unknown` 处理。规划调用见[边界回归](../tests/regression.csv)。本次未估计跨平台误差，也未改变任何在用参数。
"""


def main():
    if not __debug__ or sys.version_info[:2] != (3, 12) or not sys.dont_write_bytecode or os.getenv('STEP5_OUT'):
        raise RuntimeError('Use Python 3.12 -B, enable assertions and unset STEP5_OUT.')
    from guard import B, FIX, K, O, P, rows, save, sha, table

    assert O == B or B / '.runtime' in O.parents
    assert Path(__file__).resolve() == B / 'src/groups.py'
    dest = O / 'audit/platform'
    for directory in (dest, O / 'tests', O / 'reports'):
        assert directory.resolve().is_relative_to(O)
    listed = {r['repo_path'].removeprefix('Training/step5/'): r['sha256']
              for r in rows(K / 'inputs/files.csv')}
    inputs = ('src/groups.py', 'src/common.py', 'audit/groups.csv', 'audit/folds.csv',
              'audit/splits.csv', 'audit/clock_check.csv')
    pinned = {p: sha(P / p) for p in inputs}
    assert all(listed[p] == d for p, d in pinned.items())
    lock = json.loads((P / 'audit/split_lock.json').read_bytes())
    assert len(lock) == 5 and all(sha(P / 'audit' / p) == d for p, d in lock.items())
    old = _baseline(P)
    pairs = []
    actual, synthetic, cases, duplicate = _synthetic(K, old, pairs)
    save(O / 'tests/platform_actual.json', actual)
    table(dest / 'synthetic.csv', synthetic)
    _check_synthetic(synthetic, pairs)
    n_synthetic = len(pairs)
    folds, schemes, clock = _real(P / 'audit', old, pairs, rows)
    assert len(pairs) - n_synthetic == 16928
    assert len(pairs) == len({(r['scope'], r['fold'], r['scheme'], r['target_id'], r['candidate_id'])
                              for r in pairs})
    table(O / 'audit/platform.csv', pairs)
    table(dest / 'folds.csv', folds)
    table(dest / 'schemes.csv', schemes)
    table(dest / 'clock.csv', clock)
    save(dest / 'sources.json', dict(
        fixed_commit=FIX, fixed_sha256=pinned, split_lock=lock, revised_file='src/groups.py',
        revised_sha256=sha(B / 'src/groups.py'), fixed_import='src/groups.py and src/common.py, no main',
        kit_sha256={p: sha(K / p) for p in ('fixtures/research.json', 'examples/cases.json')},
        synthetic_pairs=n_synthetic, real_pairs=len(pairs) - n_synthetic, duplicate_id_test=duplicate,
        h01_adaptation='Only set platform=TEST and domain=synthetic in the test adapter. H01_target is an audit label.',
        selector_inputs=cases))
    assert all(not r['changed'] and r['match'] for r in folds)
    assert all(sha(P / p) == d for p, d in pinned.items())
    (O / 'reports').mkdir(parents=True, exist_ok=True)
    (O / 'reports/platform.md').write_bytes(_report(synthetic, schemes, n_synthetic).encode())
    print('R3 PASS', actual, 'real folds', len(folds), 'changed', sum(r['changed'] for r in folds),
          'real pairs', len(pairs) - n_synthetic, 'synthetic pairs', n_synthetic, 'T06 BLOCKED')


if __name__ == '__main__':
    main()

