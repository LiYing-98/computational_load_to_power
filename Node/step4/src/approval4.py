"""Shared evidence and review gates. Standard library only, no upstream imports or writes."""
import csv
import hashlib
import io
import json
from collections import defaultdict
from datetime import date
from functools import lru_cache
from pathlib import Path

from ledger4 import count, identity, number, package_devices

TABLES = ('evidence/sources.csv', 'evidence/hosts.csv', 'evidence/windows.csv',
          'evidence/socket_readings.csv', 'evidence/pairs.csv',
          'scope/targets_v1.csv', 'approval/reviews.csv')
SCOPES = ('original', 'planning', 'delta', 'node', 'residual')
DELTAS = ('dC01', 'dC12', 'dC02', 'dC22')
OUTCOMES = ('review_id', 'record_id', 'scope', 'target_id', 'revision', 'state',
            'source_id', 'source_version', 'evidence_sha256', 'effective', 'reason')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def known(row, names):
    return all(identity(row.get(k)) for k in names.split())


def unpack(payload):
    reader = csv.DictReader(io.StringIO(payload.decode('utf-8-sig'), newline=''), strict=True)
    fields = reader.fieldnames or []
    require(len(fields) == len(set(fields)), '重复表头')
    for row in reader:
        require(None not in row and None not in row.values(), 'CSV 列数不符')
        yield row


def index(rows, key):
    """Exact duplicate imports are idempotent. Reject ambiguous keys."""
    result = {}
    for row in rows:
        k = row[key]
        require(identity(k) and result.setdefault(k, row) == row, '空键或冲突键 '+key)
    return result


def unique(items):
    require(len(dict(items)) == len(items), '拓扑键冲突')
    return dict(items)


def compact(row):
    return {k: v for k, v in row.items() if v}


class Register:
    def __init__(self, sources, hosts, windows, readings, pairs, targets, events):
        self.sources = index(sources, 'source_id')
        self.hosts = index(hosts, 'host_id')
        self.windows = index(windows, 'window_id')
        self.pairs = index(pairs, 'pair_id')
        self.targets = index(targets, 'target_id')
        self.readings = defaultdict(list)
        for r in index(readings, 'row_id').values():
            if r['domain'] == 'package':
                self.readings[r['window_id']].append(r)
        self.grants = {key: {} for key in SCOPES}
        self.outcomes = []
        histories = defaultdict(list)
        for e in index(events, 'review_id').values():
            histories[e['record_id'], e['scope'], e['target_id']].append(e)
        for (record, scope, target), history in histories.items():
            # An invalid latest decision must never fall through to a previous approval.
            for e in history:
                try:
                    rev = count(e['revision'])
                    require(rev == max(count(x['revision']) for x in history), '历史版本')
                    require(sum(count(x['revision']) == rev for x in history) == 1, '版本冲突')
                    require(e['state'] == 'approved', '已撤销或未批准')
                    grant = self._check(e)
                    self.grants[scope][(target, record) if scope == 'planning' else record] = grant
                    reason, effective = '审核及证据同时通过', True
                except (ValueError, TypeError, KeyError, ArithmeticError) as err:
                    reason, effective = str(err), False
                row = {key: e.get(key, '') for key in OUTCOMES}
                self.outcomes.append(dict(row, effective=effective, reason=reason))

    def fingerprint(self, event):
        """Canonical content binding for an explicit review. Never update the ledger here."""
        e = {k: str(v) for k, v in event.items() if k != 'evidence_sha256' and v != ''}
        parts = [e, compact(self.sources[e['source_id']]), compact(self.hosts[e['host_id']])]
        if e.get('target_id'):
            parts.append(compact(self.targets[e['target_id']]))
        ids = [e['record_id']]
        if e['target'] in DELTAS:
            pair = self.pairs[e['record_id']]
            parts.append(compact(pair))
            ids = [pair['from_window_id'], pair['to_window_id']]
        for key in ids:
            parts.append(compact(self.windows[key]))
            parts.extend(compact(r) for r in sorted(self.readings[key], key=lambda r: r['row_id']))
        data = json.dumps(parts, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
        return hashlib.sha256(data.encode()).hexdigest()

    def _window(self, e, h, key):
        w = self.windows[key]
        state = w['state']
        require((w['host_id'], w['source_id']) == (h['host_id'], h['source_id']), '主机/来源冲突')
        require(w['status'] in ('formal_summary', 'formal_observed') and
                w['state_quality'] == '已确认' and state in ('S0', 'S1', 'S2') and
                known(w, 'state_proof background stat CPU_scope CPU_port') and
                number(w['duration_s']) > 0, '状态或时间证据不全')
        require((w['meter_class'], w['meter_scope_key'], w['raw_unit'], w['display_unit']) ==
                ('已核实全机封装', 'all_packages', 'W', 'W/台') and
                not w.get('cpu_proxy_W') and not w.get('cpu_est_W'), '非全机封装实测')
        if state in ('S0', 'S1'):
            require(all(not w.get(k) or number(w[k]) == 0 for k in
                        ('plan_rate_req_s', 'actual_admitted_req_s', 'in_flight', 'requests')),
                    '空闲状态有请求')
        if state == 'S0':
            require(w['mode'] == 'idle' and not w.get('model'), '裸空闲有驻留或非空闲')
        else:
            require(known(w, 'deployment_id model engine mode') and w['mode'] != 'idle', '缺部署')
            if state == 'S1':
                require(w.get('ready') == w.get('queue_empty') == 'True' and
                        number(w['in_flight']) == number(w['actual_admitted_req_s']) == 0, '未证实就绪无请求')
            else:
                require(count(w['requests']) > 0, '无运行请求')
        if e['scope'] != 'original' or state != 'S0' or w.get('policy') or h.get('bios_policy'):
            require(known(w, 'policy') and w['policy'] == h['bios_policy'], '策略未证实或冲突')
        readings = self.readings[key]
        topology = json.loads(e['topology'], object_pairs_hook=unique)
        resolved = package_devices([r['socket_id'] for r in readings], host_id=h['host_id'],
                                   domain='package', topology=topology)
        require(len(readings) == len(resolved or ()) == count(h['sockets_installed']), '实装插槽或拓扑不符')
        require(all(r['unit'] == 'W' and r['meter_port'] == w['CPU_port'] and
                    r['read_status'] in ('汇总', '已核实') and number(r['value']) > 0
                    for r in readings), '逐路单位、端口或读数不符')
        require(number(w['CPU_mean_W']) == number(w['cpu_raw_value']) ==
                sum(number(r['value']) for r in readings), '逐路合计不符')
        return w

    def _check(self, e):
        scope, target, identifier = e['scope'], e['target'], e['record_id']
        require(scope in SCOPES and bool(e['target_id']) == (scope == 'planning') and
                known(e, 'record_id reviewer reviewed_on source_version topology_proof basis host_id'),
                '审核范围或依据不全')
        date.fromisoformat(e['reviewed_on'])
        s, h = self.sources[e['source_id']], self.hosts[e['host_id']]
        require(e['source_version'] == s['version'] and h['source_id'] == s['source_id'] and
                known(s, 'url locator') and known(h, 'cpu_model platform host_evidence_id') and
                h['host_id_quality'] in ('原文单机', '已核实单机') and h['node_unit'] == 'server',
                '来源版本或机器身份不明')
        first = ''
        if target in DELTAS:
            require(scope in ('delta', 'planning'), '增量需独立授权')
            pair = self.pairs[identifier]
            require(pair['from_window_id'] != pair['to_window_id'] and
                    pair['host_id'] == h['host_id'] and pair['source_id'] == h['source_id'] and
                    pair['valid_controls'] == 'True' and pair['state_quality'] == '已确认' and
                    pair['unit'] == pair['from_unit'] == pair['to_unit'] == 'W/台' and
                    not pair['boundary_gap'] and pair['meter_class'] == '已核实全机封装' and
                    number(pair['time_gap_s']) >= 0 and pair.get('chronology') == 'verified',
                    '配对身份、边界、时序或控制不全')
            a = self._window(e, h, pair['from_window_id'])
            w = self._window(e, h, pair['to_window_id'])
            first = a['state']
            require(target == 'dC'+first[-1]+w['state'][-1] and
                    all(a[k] == w[k] for k in ('CPU_port', 'CPU_scope', 'background', 'DRAM_scope')),
                    '增量状态、后台或计量边界不一致')
            if target in ('dC12', 'dC22'):
                require(all(a[k] == w[k] for k in ('deployment_id', 'model', 'engine')), '部署变化')
            if target == 'dC22':
                require(number(a['plan_rate_req_s']) > 0 and number(w['plan_rate_req_s']) > 0 and
                        number(a['plan_rate_req_s']) != number(w['plan_rate_req_s']), '未证实两档')
            power = number(w['CPU_mean_W']) - number(a['CPU_mean_W'])
        else:
            require(scope != 'delta', '增量缺配对')
            w = self._window(e, h, identifier)
            require(target == 'C'+w['state'][-1], '状态与批准对象不符')
            power = number(w['CPU_mean_W'])
        if scope == 'planning':
            t = self.targets[e['target_id']]
            require(known(e, 'transfer_basis') and t['applicability'] == 'server' and
                    t['meter_scope'] == 'all_installed_packages' and
                    known(t, 'platform cpu_model sockets policy deployment_id') and
                    all(t[k] == h[k] for k in ('platform', 'cpu_model')) and
                    count(t['sockets']) == count(h['sockets_installed']) and t['policy'] == w['policy'] and
                    t['deployment_id'] == w['deployment_id'] and
                    (t['target'], t['from_state'], t['to_state']) == (target, first, w['state']),
                    '缺迁移依据或指定目标不匹配')
        if scope in ('node', 'residual'):
            # Optional independently audited boundary fields, absent in the frozen data.
            require(known(w, 'N_port G_port sync_proof') and w['meter_alignment'] == 'same_window_weight' and
                    w['N_scope'] == 'whole_server_AC' and w['G_scope'] == 'all_installed_cards' and
                    count(w['gpu_count']) == count(h['gpu_installed']) and w['no_overlap'] == 'True'
                    and number(w['N_measured_W']) >= number(w['G_measured_W']) + power
                    and number(w['G_measured_W']) >= 0, '整机与全卡计量不全或重叠')
            if scope == 'node':
                require(known(w, 'independent_residual_proof'), '缺独立余项依据')
                target, power = 'N', number(w['N_measured_W'])
        require(e['evidence_sha256'] == self.fingerprint(e), '审核所绑定内容已变更')
        result = dict(scope=scope, target=target, record_id=identifier, host_id=h['host_id'],
                      cpu_model=h['cpu_model'], platform=h['platform'], sockets=h['sockets_installed'],
                      tdp_per_socket_W=h.get('tdp_per_socket_W', ''), policy=w.get('policy', ''),
                      deployment=w.get('deployment_id', ''), power_W=str(power), proof=w['state_proof'],
                      source_id=s['source_id'], state_ok=True, meter_ok=True, scope_ok=True,
                      from_state=first, to_state=w['state'], review_id=e['review_id'])
        if scope == 'planning':
            result.update(target_id=e['target_id'], proof=e['transfer_basis'])
        if target == 'dC22':
            result.update(rate_before_req_s=a['plan_rate_req_s'], rate_after_req_s=w['plan_rate_req_s'])
        return result

    def hits(self, target):
        tid = target['target_id']
        if self.targets.get(tid) != target:
            return []
        return [record for key, record in self.grants['planning'] if key == tid]

    def apply(self, z):
        """Set permissions and derived values only. Preserve unapproved observations."""
        key = z.get('cpu_record_id')
        w = self.windows.get(key)
        aligned = bool(w and z['unit'] == 'W/台' and
                       z.get('to_state') == w['state'] and z.get('CPU_after_W') == w['CPU_mean_W'] and
                       all(z.get(k) == w.get(k) for k in
                           ('host_id', 'source_id', 'policy', 'meter_scope_key', 'CPU_port', 'CPU_scope')))
        single = z['row_type'] == 'observation' and aligned
        for role, column in [('original', 'eligible_cpu'), ('node', 'eligible_node'),
                             ('residual', 'eligible_residual')]:
            z[column] = single and z['cpu_record_id'] in self.grants[role]
        if z['eligible_node']:
            z['node_gap'] = ''
        if z['eligible_residual']:
            z['R_gap'] = ''
        if z['row_type'] == 'candidate_pair':
            grant = self.grants['delta'].get(z['pair_id'], {})
            pair = self.pairs.get(z['pair_id'], {})
            a = self.windows.get(pair.get('from_window_id'))
            linked = (aligned and a and key == pair['to_window_id'] and
                      z.get('from_state') == a['state'] and z.get('CPU_before_W') == a['CPU_mean_W'] and
                      z.get('window_ids') == a['window_id']+' '+key)
            for k in DELTAS:
                ok = bool(linked and not z.get('boundary_gap') and grant.get('target') == k)
                z['can_'+k] = ok
                z[k+'_W'] = grant['power_W'] if ok else ''


@lru_cache(maxsize=1)
def _parse(contents):
    return Register(*(unpack(data) for data in contents))


def load_register(root):
    # Bytes, not mtime or size, form the cache key. Withdrawal applies in the same process.
    try:
        return _parse(tuple((Path(root)/p).read_bytes() for p in TABLES))
    except (FileNotFoundError, KeyError, ValueError, csv.Error) as err:
        empty = Register([], [], [], [], [], [], [])
        empty.outcomes.append(dict(effective=False, reason='证据或清单缺失/冲突 '+str(err)))
        return empty
