"""Read-only JP-annual-1.0 interface. The only sources here are the delivered business
files, their manifests, binding and inventory. Never import the upstream scheduler."""
from __future__ import annotations
from array import array
from bisect import bisect_right
from collections import defaultdict
from copy import deepcopy
import csv
from decimal import Decimal
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import sys
import time

from JointPower.step1.revision_1_3_2.src.schema import read, ratio, need, stamp, iso

HEAD = {
    'hosts.csv': 'host_id,hardware_id,gpu_model,installed_gpus,cpu_model,sockets,cooling,power_profile_id',
    'host_states.csv': 'host_id,start,end,state,source',
    'training_jobs.csv': 'job_id,template_id,template_source,submit,start,end,allocated_gpus,source_nodes,source_gpus_per_node,sampled_duration_s',
    'training_slots.csv': 'job_id,host_id,slot,start,end',
    'inference_groups.csv': 'group_id,deployment_id,service_id,pool_mode,model_path,ref_id,features_key,instances,cards_per_instance,start,end',
    'inference_slots.csv': 'group_id,instance_id,host_id,slot',
    'inference_load.csv': 'group_id,start,duration_s,rho_online_exec,rho_batch_exec,rho_exec',
    'card_states.csv': 'host_id,slot,start,end,state,power_key'
}
INDEX = 'file,rows,bytes,sha256,business_version'
INVENTORY = 'host_id,pool,hardware_id,gpu_model,cpu_model,sockets,cooling,power_profile_id,installed_gpus'
STATES = ('training', 'inference', 'idle', 'standby', 'off')
KEYS = (*STATES, 'bare', 'inactive', 'train_gpu', 'infer_gpu', 'whole_gpu')
PROTOCOL = dict(timezone='Asia/Shanghai', source='synthetic', mode='planning', schema_version='JP-annual-1.0',
                policy_version='JP-rho-1', window_s=900, resolution_note='hourly_hold_with_job_events')


# The only supported route is the registered Step8 artifact interface. The
# upstream ID is NOT a direct path or an override of the L/B strategy.
MODEL_ROUTES = {'artifact':'S8R2.1 + raw_ratio_v2'}
CARD_ROUTES = {'pending_bare':'bare','pending_inactive':'inactive'}
GROUP_FACTS = ('features_key','ref_id','deployment_id','service_id','pool_mode')
GROUP_KEYS = (*GROUP_FACTS,'profile','L','B')
L_LEVELS = ('L0','L0A','L1','L2','L3','L4')
B_LEVELS = ('B0','B1','B2','B3','B4','B5')


def strict_fields(record, required, where):
    need(type(record) is dict, f'{where}: require JSON object, got {record!r}')
    missing, extra = set(required)-record.keys(), record.keys()-set(required)
    need(not extra and not missing,
         f'{where}: missing={sorted(missing)} unknown={sorted(extra)} expected={list(required)}')


def validate_groups(b,cfg):
    """Validate caller-facing group selectors before profile resolution."""
    scope = b.meta['scenario_id']
    groups, profiles = cfg.get('groups'), cfg.get('profiles')
    need(type(groups) is dict and b.groups.keys()==groups.keys(), f'{scope}: missing deployment mapping or foreign groups; expected {sorted(b.groups)}')
    need(type(profiles) is dict and profiles, f'{scope}: profiles must be a nonempty object')
    referenced = set()
    for g, fact in b.groups.items():
        name = f'{scope}/groups.{g}'
        request = groups[g]
        strict_fields(request,GROUP_KEYS,name)
        for k in GROUP_KEYS:
            v = request[k]
            need(type(v) is str and bool(v.strip()), f'{name}.{k}={v!r}: require non-empty text')
        for k in GROUP_FACTS:
            need(request[k]==fact[k], f'{name}: deployment conflict {g}/{k}={request[k]!r}; require upstream {fact[k]!r}')
        for level,legal in [('L',L_LEVELS), ('B',B_LEVELS)]:
            need(request[level] in legal, f'{name}.{level}={request[level]!r}: choose from {legal}')
        profile=request['profile']
        need(profile in profiles and type(profiles[profile]) is dict, f'{name}.profile={profile!r}: require an entry in profiles')
        d = profiles[profile]
        need(not (set(d)&set(('L','B'))), f'{scope}/profiles.{profile}: L/B permitted only at groups.{g}')
        need(type(d.get('cards')) is int and d.get('cards')==int(fact['cards_per_instance']),
             f'{name}: instance width {g}={d.get("cards")!r} requires {fact["cards_per_instance"]}')
        referenced.add(profile)
    need(referenced==profiles.keys(), f'{scope}: profiles not selected by any group: {sorted(profiles.keys()-referenced)}')


def sha(p):
    with Path(p).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def table(p, header=None, expected=None):
    with p.open(encoding='utf-8-sig', newline='') as f:
        cols = (header or HEAD[p.name]).split(',')
        rows = csv.reader(f, strict=True)
        need(next(rows, None) == cols, p.name + ' header')
        i = 0
        for i, row in enumerate(rows, 1):
            if len(row) != len(cols) or row == cols or not all(row):
                raise ValueError(f'{p.name}:{i} missing field or duplicate header {row}')
            yield dict(zip(cols, row))
        if expected is not None:
            need(i == expected, f'{p.name} rows {i} expected {expected}')


def keyed(rows, key):
    result = {}
    for row in rows:
        k = row[key]
        need(k.strip() and k not in result, f'duplicate or empty {key}={k}')
        result[k] = row
    return result


def identify(source):
    """Authenticate the version and each byte, even when a derived cache exists."""
    s = Path(source)
    p = s/'business'
    meta = read(p/'manifest.json')
    binding = read(s/'binding.json')
    strict_fields(meta,(*PROTOCOL,'scenario_id','business_version','layout_version','facility_id','site_id','start','end'),'business/manifest.json')
    strict_fields(binding,('business_version','groups','profiles','sockets_placeholder','station','status','training'),'binding.json')
    need(type(binding['sockets_placeholder']) is bool,'binding.sockets_placeholder must be boolean')
    need(binding['status']=='pending','binding.status requires pending planning mapping')
    for k in ('training','station'):
        need(type(binding[k]) is str and binding[k].strip(), f'binding.{k} requires documentation')
    need(type(binding['groups']) is list,'binding.groups requires list')
    for i,group in enumerate(binding['groups']):
        strict_fields(group,('group_id','ref_id','features_key','model_path'),f'binding.groups[{i}]')
        need(all(type(v) is str and v.strip() for v in group.values()), f'binding.groups[{i}] requires text keys')
    profiles=binding['profiles']
    need(type(profiles) is list and all(type(k) is str and k.strip() for k in profiles) and
         len(profiles)==len(set(profiles)),'binding.profiles requires unique text keys')
    for k in ('start','end'):
        need(type(meta[k]) is str,f'manifest {k} requires ISO string')
    for k, v in PROTOCOL.items():
        need(type(meta.get(k)) is type(v) and meta.get(k) == v, f'manifest {k}={meta.get(k)}')
    for k in ('scenario_id', 'business_version', 'layout_version', 'facility_id', 'site_id'):
        need(isinstance(meta.get(k), str) and meta[k].strip(), f'manifest {k}')
    need(meta['business_version'] == binding['business_version'], 'binding business_version')
    a, b = map(stamp, (meta['start'], meta['end']))
    need(a < b and a % 3600 == b % 3600 == 0, 'whole-hour report bounds')
    index = keyed(table(s/'business_index.csv', INDEX), 'file')
    names = {*HEAD, 'manifest.json'}
    actual = {file.name for file in p.iterdir()}
    need(set(index) == names, 'business_index set ' + repr(set(index)^names))
    need(actual == names, 'business file set ' + repr(actual^names))
    files = {}
    for name in ['binding.json', 'business_index.csv', 'inventory.csv', *('business/'+k for k in sorted(names))]:
        file = s/name
        need(file.is_file() and not file.is_symlink(), f'not regular file {name}')
        info = dict(bytes=file.stat().st_size, sha256=sha(file))
        files[name] = info
        if name.startswith('business/'):
            r = index[file.name]
            need(r['business_version'] == meta['business_version'], f'{name} business_version')
            need(info['bytes'] == int(r['bytes']) and info['sha256'] == r['sha256'], f'{name} bytes or sha256')
            need(int(r['rows']) >= 0, f'{name} rows')
            info['rows'] = int(r['rows'])
    need(files['business/manifest.json']['rows'] == 1, 'manifest rows')
    # Only import a delivery inventory, never any other report or audit file.
    if (s/'files.csv').exists():
        delivery = keyed(table(s/'files.csv', 'file,bytes,sha256'), 'file')
        for name, info in files.items():
            d = delivery.get(name, {})
            need(d.get('sha256') == info['sha256'] and d.get('bytes') == str(info['bytes']),
                 f'files.csv mixed input {name}')
    return meta, binding, files


class Business:
    def __init__(self, source):
        self.source = Path(source)
        self.meta, self.binding, self.files = identify(source)
        self.fingerprint = digest(self.files)
        self.start, self.end = self.meta['start'], self.meta['end']
        self.origin = stamp(self.start)
        self.seconds = stamp(self.end) - self.origin
        self.receipt = dict(manifest=self.meta.copy(), files=self.files, fingerprint=self.fingerprint,
                            seconds=self.seconds)
        self.hosts = keyed(table(self.source/'inventory.csv', INVENTORY), 'host_id')
        installed = keyed(self.rows('hosts.csv'), 'host_id')
        need(self.hosts.keys() == installed.keys() and bool(installed), 'inventory/hosts set')
        for h, row in self.hosts.items():
            need(row['pool'] in ('training', 'inference'), f'pool {h} {row["pool"]}')
            need(all(row[k] == v for k, v in installed[h].items()), f'inventory conflict {h} {row} {installed[h]}')
            need(0 < int(row['installed_gpus']) <= 65535 and int(row['sockets']) >= 1, f'hardware {h}')
            if self.binding['sockets_placeholder']:
                need(row['sockets']=='1', f'binding.sockets_placeholder=true conflicts with {h} sockets={row["sockets"]}')
        self.cards = {h:int(v['installed_gpus']) for h,v in self.hosts.items()}
        self._names = list(self.hosts)
        self._hn = {h:i for i,h in enumerate(self.hosts)}
        need(len(self.hosts) < 65536, 'compact index host count exceeds 65535')
        need(set(self.binding['profiles']) == {r['power_profile_id'] for r in self.hosts.values()}, 'profile keys')
        self.jobs = keyed(self.rows('training_jobs.csv'), 'job_id')
        self._times = {}
        for j, r in self.jobs.items():
            n = r['N'] = int(r['allocated_gpus'])
            a, b = self.offset(r['start']), self.offset(r['end'])
            need(self.offset(r['submit']) <= a < b and b > 0 and a < self.seconds and
                 b - a == int(r['sampled_duration_s']), f'job times {j} {r}')
            need(n > 0 and int(r['source_nodes']) * int(r['source_gpus_per_node']) == n, f'source layout {j} {r}')
            need(r['template_id'] == f'pending_training_{n}', f'template N {j}: {r["template_id"]!r}; require pending_training_{n} for annual B0')
            need(r['template_source']=='scenario', f'template_source {j} requires scenario')
            need(int(r['source_nodes'])>0 and int(r['source_gpus_per_node'])>0, f'source layout positive {j}')
            self._times[j] = max(a, 0), min(b, self.seconds)
        self.groups = keyed(self.rows('inference_groups.csv'), 'group_id')
        mapping = keyed(self.binding['groups'], 'group_id')
        need(mapping.keys() == self.groups.keys(), 'binding.groups')
        need(len({r['deployment_id'] for r in self.groups.values()}) == len(mapping), 'deployment_id conflict')
        self.instances, self.loads = {}, {}
        for g, r in self.groups.items():
            need(all(mapping[g][k] == r[k] for k in ('ref_id','features_key','model_path')), f'binding group {g}')
            need(r['model_path'] in MODEL_ROUTES,
                 f'{self.meta["scenario_id"]}/inference_groups.{g}.model_path={r["model_path"]!r}; require registered {tuple(MODEL_ROUTES)}')
            need(r['pool_mode'] in ('shared','online_only','batch_only'), f'pool_mode {g}')
            need(self.offset(r['start']) <= 0 and self.offset(r['end']) >= self.seconds,
                 f'{g} annual adapter requires resident deployment throughout report window')
            self.instances[g], self.loads[g] = {}, [None]*(self.seconds//3600)
        self._infer = defaultdict(dict)
        inst = {}
        for r in self.rows('inference_slots.csv'):
            g, i, h, k = r['group_id'], r['instance_id'], r['host_id'], int(r['slot'])
            need(g in self.groups and h in self.hosts and self.hosts[h]['pool'] == 'inference' and 0 <= k < self.cards[h],
                 f'inference allocation {r}')
            need(inst.setdefault(i, (g,h)) == (g,h) and k not in self._infer[h], f'collision or split instance {r}')
            self.instances[g].setdefault(i, []).append([h,k])
            self._infer[h][k] = i
        for g, d in self.instances.items():
            need(len(d) == int(self.groups[g]['instances']) > 0 and
                 all(len(v) == int(self.groups[g]['cards_per_instance']) for v in d.values()), f'instance count/width {g}')
        for row in self.rows('inference_load.csv'):
            g = row['group_id']
            t = self.offset(row['start'])
            need(g in self.groups and t % 3600 == 0 and 0 <= t < self.seconds and row['duration_s'] == '3600'
                 and self.loads[g][t//3600] is None, f'load interval {row}')
            value = dict(row, unit='fraction', group=g, end=self.iso(t+3600), duration_s=3600)
            try:
                ratio(value)
                mode = self.groups[g]['pool_mode']
                need(mode != 'online_only' or Decimal(row['rho_batch_exec']) == 0, 'online_only')
                need(mode != 'batch_only' or Decimal(row['rho_online_exec']) == 0, 'batch_only')
            except ValueError as e:
                raise ValueError(f'load {row} {e}') from e
            self.loads[g][t//3600] = value
        for g, rows in self.loads.items():
            if None in rows:
                raise ValueError(f'missing load {g} hour {rows.index(None)}')
        self._bare = []
        for r in self.rows('card_states.csv'):
            h, k = r['host_id'], int(r['slot'])
            need(h in self.cards and r['state'] in ('bare','inactive') and 0 <= k < self.cards[h] and
                 0 <= self.offset(r['start']) < self.offset(r['end']) <= self.seconds, f'card_states {r}')
            need(CARD_ROUTES.get(r['power_key'])==r['state'],
                 f'{self.meta["scenario_id"]}/card_states.{h}[{k}].power_key={r["power_key"]!r}; require pending_{r["state"]}')
            self._bare.append(dict(r,slot=k))
        self.receipt['routing'] = dict(
            groups={g:dict(key=[self.meta['business_version'],r['deployment_id'],g],model_path=r['model_path'],
                      consumer=MODEL_ROUTES[r['model_path']],selector=f'groups.{g}.profile/L/B') for g,r in self.groups.items()},
            power_keys={r['power_key']:'states_W.'+CARD_ROUTES[r['power_key']] for r in self._bare},
            template='pending_training_<N> -> S01 F B0 + C0 via hardware.training',
            labels=['binding.station','binding.training','host_states.source'])

    def rows(self, name):
        return table(self.source/'business'/name, expected=self.files['business/'+name]['rows'])

    def offset(self, t):
        return t if type(t) is int else stamp(t)-self.origin

    def iso(self, t):
        return iso(self.origin+t)

    def slots(self, jid):
        return [[self._names[x >> 16], x & 65535] for x in self._slots[jid]]

    def job_hosts(self, jid):
        return self._nodes[jid]

    def bare(self, t):
        key = self.iso(self.offset(t))
        return [dict(r) for r in self._bare if r['start'] <= key < r['end']]

    def host(self, t, host_id):
        t = self.offset(t)
        need(0 <= t < self.seconds, f'host outside interval {t}')
        a, b, modes, _ = self._host_rows[host_id]
        state = STATES[modes[bisect_right(a,t)-1]]
        assigned = dict(self._infer.get(host_id, {}))
        job = None
        if state == 'training':
            for j in self.state(t)[0]:
                k = self._hn[host_id]
                nums = [x & 65535 for x in self._slots[j] if (x >> 16) == k]
                if nums:
                    job = j
                    assigned = dict.fromkeys(nums, j)
                    break
        rest = {r['slot']:r['state'] for r in self.bare(t) if r['host_id'] == host_id}
        return dict(host_id=host_id, state=state, job_id=job,
                    slots=[dict(slot=i,state=rest.get(i,state),owner=assigned.get(i)) for i in range(self.cards[host_id])])

    def schedule(self, site, template, start=None, end=None):
        """Materialize only overlapping rows, retaining original interval, age and ownership."""
        lo = self.offset(start) if start is not None else 0
        hi = self.offset(end) if end is not None else self.seconds
        need(0 <= lo < hi <= self.seconds, 'business slice bounds')
        left, right = self.iso(lo), self.iso(hi)
        need(site['layout_version'] == self.meta['layout_version'], 'layout_version')
        meta = dict(self.meta,site_id=site['site_id'],facility_id=site['facility_id'])
        states, jobs, loads, bindings = [], [], [], {}
        for h, (a,b,modes,sources) in self._host_rows.items():
            for k in range(bisect_right(b,lo),len(a)):
                if a[k] >= hi: break
                states.append(dict(host_id=h,start=self.iso(a[k]),end=self.iso(b[k]),
                                   state=STATES[modes[k]],source=self._origins[sources[k]]))
        for j, r in self.jobs.items():
            a,b = self._times[j]
            if a < hi and b > lo:
                additions = template(dict(r)) if callable(template) else template
                need(not set(additions).intersection((*r,'slots','actual_start','actual_end')), f'template overrides {j}')
                jobs.append(dict(r,**additions,actual_start=r['start'],actual_end=r['end'],slots=self.slots(j)))
                bindings['job/'+j] = [dict(start=r['start'],end=r['end'],slots=self.slots(j))]
        for g, group in self.groups.items():
            for i, pairs in self.instances[g].items():
                bindings['instance/'+i] = [dict(start=group['start'],end=group['end'],slots=deepcopy(pairs))]
            for r in self.loads[g][lo//3600:(hi+3599)//3600]:
                loads.append(dict(r,instances=deepcopy(self.instances[g])))
        bare = [dict(r) for r in self._bare if r['start'] < right and r['end'] > left]
        return dict(meta=meta,start=left,end=right,jobs=jobs,loads=loads,states=states,bare=bare),bindings

    def build(self):
        # Three independent inputs per host: inventory states, registered slots,
        # and the unused-card table. Do not construct one by complementing another.
        times = lru_cache(None)(self.offset)
        signals = defaultdict(lambda: [0]*len(KEYS))
        self._origins = []
        self._host_rows = {}
        self._slots = {j:array('I') for j in self.jobs}
        self._nodes = dict.fromkeys(self.jobs,0)
        self._lines = {j:array('I') for j in self.jobs}
        self._state_lines = {}
        self._host_totals = {}
        idle = defaultdict(list)
        for r in self._bare: idle[r['host_id']].append(r)
        file1, file2 = (self.source/'business'/f for f in ('training_slots.csv','host_states.csv'))
        enum = {k:v for v,k in enumerate(STATES)}
        with file1.open(encoding='utf-8-sig',newline='') as slots, file2.open(encoding='utf-8-sig',newline='') as states:
            allocations, history = csv.reader(slots,strict=True), csv.reader(states,strict=True)
            for reader,p in ((allocations,file1),(history,file2)):
                need(next(reader,None) == HEAD[p.name].split(','), f'{p.name} header')
            tr, st = next(allocations,None), next(history,None)
            trline, stline = 1,1
            for h in sorted(self.hosts):
                n, tag = self.cards[h], self._hn[h] << 16
                pool = self.hosts[h]['pool']
                jobs = {}
                while tr is not None and len(tr) == 5 and tr[1] == h:
                    j, _, raw, left, right = tr
                    job = self.jobs.get(j)
                    slot = int(raw)
                    if not job or job['start'] != left or job['end'] != right or pool != 'training' or not 0 <= slot < n:
                        raise ValueError(f'training_slots {trline} mismatch job/interval/pool/slot {tr}')
                    bit = 1 << slot
                    mask = jobs.get(j,0)
                    if mask & bit: raise ValueError(f'duplicate training slot {trline} {tr}')
                    jobs[j] = mask | bit
                    self._slots[j].append(tag | slot)
                    self._lines[j].append(trline)
                    tr = next(allocations,None)
                    trline += 1
                a, b, modes, src = self._host_rows[h] = (array('I'),array('I'),array('B'),array('H'))
                self._state_lines[h] = stline
                cursor = 0
                totals = [0]*len(KEYS)
                while st is not None and len(st) == 5 and st[0] == h:
                    _,left,right,state,origin = st
                    x,y = times(left),times(right)
                    if x != cursor or y <= x or y > self.seconds or state not in enum or (state in STATES[:2] and state != pool):
                        raise ValueError(f'host_states {stline} coverage/pool {st}, expected {self.iso(cursor)}')
                    if not origin: raise ValueError(f'host_states {stline} source {st}')
                    if origin not in self._origins: self._origins.append(origin)
                    m = enum[state]
                    a.append(x)
                    b.append(y)
                    modes.append(m)
                    src.append(self._origins.index(origin))
                    cursor = y
                    totals[m] += y-x
                    signals[x][m] += 1
                    signals[y][m] -= 1
                    if m >= 2:
                        totals[9] += n*(y-x)
                        signals[x][9] += n
                        signals[y][9] -= n
                    st = next(history,None)
                    stline += 1
                need(cursor == self.seconds, f'host_states {h} missing from {self.iso(cursor)} next={st}')
                # Every execution interval must be covered by a compatible host
                # state. Detect overlapping jobs, then prove that every active
                # slot-second is covered exactly once, including unused slots.
                prev = 0
                ranges = []
                for j in sorted(jobs,key=self._times.get):
                    x,y = self._times[j]
                    lo,hi = bisect_right(b,x),bisect_right(a,y-1)
                    if x < prev or any(modes[lo:hi]):
                        raise ValueError(f'training overlap/state {h} {j} [{self.iso(x)},{self.iso(y)})')
                    mask = jobs[j]
                    ranges.append((x,y,mask,j))
                    prev = y
                    self._nodes[j] += 1
                    k = mask.bit_count()
                    totals[7] += (y-x)*k
                    signals[x][7] += k
                    signals[y][7] -= k
                if self._infer.get(h):
                    need(totals[1] == self.seconds, f'inference state {h}')
                    mask = sum(1<<k for k in self._infer[h])
                    ranges.append((0,self.seconds,mask,'inference'))
                    k = mask.bit_count()
                    totals[8] += self.seconds*k
                    signals[0][8] += k
                    signals[self.seconds][8] -= k
                full = (1<<n)-1
                if idle.get(h) or totals[7]+totals[8]+totals[9] != self.seconds*n:
                    delta = defaultdict(list)
                    for x,y,mask,key in ranges:
                        delta[x].append((1,mask,key))
                        delta[y].append((-1,mask,key))
                    for r in idle[h]:
                        x,y = times(r['start']),times(r['end'])
                        mask, key = 1<<r['slot'],r['state']
                        delta[x].append((1,mask,key))
                        delta[y].append((-1,mask,key))
                        k = KEYS.index(key)
                        totals[k] += y-x
                        signals[x][k] += 1
                        signals[y][k] -= 1
                    occupied = work = 0
                    for x in sorted(set(a)|set(delta)):
                        if x == self.seconds: break
                        for sign, mask,key in sorted(delta[x]):
                            if sign == 1:
                                need(not (occupied & mask), f'card collision {h} {self.iso(x)} {key} mask {mask}')
                                occupied |= mask
                                if key not in ('bare','inactive'): work |= mask
                            else:
                                occupied &= ~mask
                                work &= ~mask
                        mode = modes[bisect_right(a,x)-1]
                        good = (occupied == full and work > 0) if mode < 2 else not occupied
                        need(good, f'card coverage {h} {self.iso(x)} {STATES[mode]} mask {occupied}/{full}')
                need(sum(totals[5:]) == self.seconds*n, f'card balance {h}')
                self._host_totals[h] = dict(zip(KEYS,totals))
            need(tr is None and st is None, f'unordered/unknown/duplicate header training_slots {trline}={tr} host_states {stline}={st}')
            for p, count in ((file1,trline-1),(file2,stline-1)):
                need(count == self.files['business/'+p.name]['rows'], f'{p.name} rows {count}')
        for j, v in self._slots.items():
            need(len(v) == self.jobs[j]['N'], f'training_slots {j} received {len(v)} expected {self.jobs[j]["N"]}')
        enters, exits = defaultdict(list), defaultdict(list)
        for j,(x,y) in self._times.items():
            enters[x].append(j)
            exits[y].append(j)
        current = [0]*len(KEYS)
        self._events = []
        total = sum(self.cards.values())
        for x, delta in sorted(signals.items()):
            current = [u+v for u,v in zip(current,delta)]
            if x == self.seconds:
                need(not any(current), 'final occupied counters')
                break
            need(sum(current[:5])==len(self.hosts) and sum(current[5:])==total and min(current)>=0, f'event balance {x}')
            self._events.append((x,exits[x],enters[x],dict(zip(KEYS,current))))

    def events(self):
        yield from self._events

    def state(self, t):
        t = self.offset(t)
        need(0 <= t < self.seconds, f'business state {t}')
        active = {j for j,(x,y) in self._times.items() if x <= t < y}
        return active, dict(self._events[bisect_right(self._events,t,key=lambda x:x[0])-1][3])


    def job_trace(self, jid):
        return dict(row=dict(self.jobs[jid]), slots=self.slots(jid), rows_1_based=list(self._lines[jid]))

    def host_trace(self, t, host_id):
        t = self.offset(t)
        q = self.host(t, host_id)
        a,b,modes,sources = self._host_rows[host_id]
        k = bisect_right(a,t)-1
        q.update(row_1_based=self._state_lines[host_id]+k, start=self.iso(a[k]), end=self.iso(b[k]),
                 source=self._origins[sources[k]])
        return q

    def _write(self, out):
        def write_segment(data):
            x = json.dumps(data, separators=(',',':'), allow_nan=False).encode()
            out.write(len(x).to_bytes(8,'little'))
            out.write(x)
        write_segment(dict(id=self.fingerprint, state_counts={h:len(x[0]) for h,x in self._host_rows.items()},
                           nodes=self._nodes, states=self._state_lines, origins=self._origins, totals=self._host_totals))
        for h in self._names:
            for seq in self._host_rows[h]:
                seq.tofile(out)
        for j in self.jobs:
            self._slots[j].tofile(out)
            self._lines[j].tofile(out)
        write_segment(self._events)

    def _read(self, inp):
        def read_segment():
            return json.loads(inp.read(int.from_bytes(inp.read(8),'little')))
        def seq(code, count):
            a = array(code)
            a.fromfile(inp,count)
            return a
        info = read_segment()
        need(info['id'] == self.fingerprint, 'business cache source mismatch')
        self._nodes = info['nodes']
        self._state_lines = info['states']
        self._origins = info['origins']
        self._host_totals = info['totals']
        self._host_rows = {h:tuple(seq(c,info['state_counts'][h]) for c in 'IIBH') for h in self._names}
        self._slots, self._lines = {},{}
        for j, job in self.jobs.items():
            self._slots[j] = seq('I',job['N'])
            self._lines[j] = seq('I',job['N'])
        self._events = [tuple(v) for v in read_segment()]
        need(inp.read(1)==b'', 'business cache trailer')


def load(source, cache=None):
    """Build the event index or open a local, regenerable, typed cache (no pickle).
    No cache mode skips the full verification of raw bytes. Never cache a power prediction.
    """
    t0 = time.perf_counter()
    b = Business(source)
    t1 = time.perf_counter()
    root = Path(cache) if cache is not None else None
    hit = False
    identity = dict(source=b.fingerprint, version='JP2R-slot-2', decoder=sha(__file__), endian=sys.byteorder,
                    widths=[array(k).itemsize for k in 'IBH'])
    info = {}
    if root is not None:
        root.mkdir(parents=True,exist_ok=True)
        key = digest(identity)
        data, meta = root/(key+'.idx'),root/(key+'.json')
        if meta.exists():
            info = read(meta)
            need(info['identity']==identity and data.stat().st_size == info['bytes']
                 and sha(data) == info['sha256'], 'business cache integrity')
            with data.open('rb') as inp:
                b._read(inp)
            hit = True
    if not hit:
        b.build()
        if root is not None:
            tmp = data.with_suffix('.tmp'+str(os.getpid()))
            with tmp.open('xb') as out:
                b._write(out)
                out.flush()
                os.fsync(out.fileno())
            info = dict(identity=identity,bytes=tmp.stat().st_size,sha256=sha(tmp))
            tmp.replace(data)
            tm = meta.with_suffix('.meta'+str(os.getpid()))
            tm.write_text(json.dumps(info),encoding='utf8')
            tm.replace(meta)
    b.receipt.update(identify_s=t1-t0,index_s=time.perf_counter()-t1,events=len(b._events),
                     jobs=len(b.jobs),cache_hit=hit,cache=info)
    return b


def restore_parts(base, rows, expected, out):
    """Reassemble one explicitly requested upstream CSV into a NEW work copy.
    rows follow Workload/step2/review/parts.csv, expected follows business_index.csv.
    No automatic fallback from a present but damaged primary file.
    """
    base, out = Path(base).resolve(), Path(out).resolve()
    need(out.is_relative_to(Path(__file__).resolve().parents[1]/'local'), 'restore only in step2/local')
    need(not out.exists(), 'destination occupied')
    out.parent.mkdir(exist_ok=True,parents=True)
    tmp = out.with_suffix('.restore'+str(os.getpid()))
    count, total, header, names = 0, 0, None, set()
    original = None
    h = hashlib.sha256()
    with tmp.open('xb') as f:
        for r in rows:
            if original is None: original = r['original']
            need(r['original']==original and Path(original).name==expected['file'],'parts mixed original')
            src = (base/r['part']).resolve()
            need(src.is_relative_to(base) and src not in names, 'parts duplicate/path '+r['part'])
            names.add(src)
            need(int(r['start_row']) == count+1, 'parts gap/order '+r['part'])
            need(src.is_file(), 'parts missing '+r['part'])
            data = src.read_bytes()
            need(len(data)==int(r['bytes']) and hashlib.sha256(data).hexdigest()==r['sha256'],
                 'parts bytes/sha256 '+r['part'])
            head,sep,body = data.partition(b'\n')
            if header is None: header=head
            need(sep and head==header and body.endswith(b'\n'), 'parts header '+r['part'])
            block = body if count else data
            count += body.count(b'\n')
            need(count==int(r['end_row']), 'parts row count '+r['part'])
            h.update(block)
            total += len(block)
            f.write(block)
    need(count==int(expected['rows']) and total==int(expected['bytes']) and h.hexdigest()==expected['sha256'],
         'parts total mismatch '+expected['file'])
    need(not out.exists(), 'destination occupied')
    tmp.rename(out)
    return dict(parts=len(rows),file=expected['file'],rows=count,bytes=total,sha256=h.hexdigest())

