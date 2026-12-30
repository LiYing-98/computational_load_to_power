"""F + C1/C0 coupling only. No allocation, duration, AC residual, or scheduling in this module."""
from __future__ import annotations
import csv
from collections import defaultdict
import hashlib
import io
import json
import math
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
PLATFORM = 'Kestrel_EPYC9554x2_H100x4'
DOMAIN = 'RAPL_top0+2_proxy'
F = 'Training/step4/revision/registry/parameters.csv'
CP = 'Training/step5/revision/registry/candidates.csv'
SCOPE = 'Training/step5/revision/registry/applicability.csv'
STEP7 = 'Training/step7/revision/prototype/run.py'
FROZEN = 'Training/step7/revision/parameters/frozen.csv'
PINS = {
    F: 'a5fdedf0753bd77d68b1f62e68d875126e1c3bbde15b9e23ad2339d408ee8110',
    CP: '36c4bc1f5197489801584d1b16ba5d2922f4aa0e7bd30bc2a022b93533952d0c',
    SCOPE: '3f2a223526c0c0b0733edd9356a922a61a1af1781021d94a89e27e3ba2fa5814',
    FROZEN: '7fbf73ebcc23c34343789d9f6ed9cc3d8e9bd0ee147ffb487d9a3591e630154c',
    STEP7: 'b0f7136da677bbb20d1a656a3b30a72b01c8f7e6815d4750478babda29f5fcd9',
}


def require(ok, field):
    if not ok:
        raise ValueError('training: ' + field)


def number(v, field, *, positive=False):
    require(type(v) in (int, float) and math.isfinite(v) and (v > 0 if positive else v >= 0), field)
    return float(v)


def _load():
    def table(file):
        raw = (ROOT / file).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == PINS[file], 'digest: ' + file)
        return csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    bands = defaultdict(dict)
    cp = {}
    for row in table(F):
        if (row['split_id'], row['model_id'], row['domain'], row['parameter']) != (
                'candidate_all_S01_v1', 'F', 'card_share', 'base_W'):
            continue
        template = row['business'] or row['tier']
        n = int(row['cards'])
        require(row['gpu'] == 'H100' and row['unit'] == 'W/card' and
                row['registry_id'] == f'S01_{template}_{n}_full' and n not in bands[template], F)
        bands[template][n] = dict(W=number(float(row['value']), F), ref=row['registry_id'],
                                  samples=int(row['n_groups']))
    for row in table(CP):
        if row['model'] not in ('C0', 'C1') or row['parameter'] != 'full_W':
            continue
        template = 'B0' if row['business'] == 'pooled' else row['business']
        require(row['cpu_scope'] == DOMAIN and row['unit'] == 'W/node' and row['platform'] == PLATFORM
                and row['state'] == 'running' and template not in cp, CP)
        cp[template] = dict(W=number(float(row['value']), CP), ref=row['params_id'],
                            samples=int(row['jobs']), SD=int(row['SD']), LoRA=int(row['LoRA']))
    scope = {row['params_id']: row for row in table(SCOPE) if row['parameter'] == 'full_W'}
    require(set(bands) == set(cp) == {'B0', 'SD', 'LoRA'} and sum(map(len, bands.values())) == 14, 'registry')
    for item in cp.values():
        rule = scope[item['ref']]
        require(rule['cpu_scope'] == DOMAIN and float(rule['value']) == item['W'], SCOPE)
    versions = {r['configuration']: r for r in table(FROZEN)}
    require(len(versions) == 9, 'native configurations')
    return dict(bands), cp, versions


BANDS, CPU, NATIVE = _load()


def band(template, N):
    require(type(N) is int and N > 0, 'N')
    require(template in BANDS, 'template')
    lib = BANDS[template]
    a = max((k for k in lib if k <= N), default=min(lib))
    b = min((k for k in lib if k >= N), default=max(lib))
    method = 'exact' if N in lib else 'below' if N < a else 'above' if N > b else 'interpolation'
    p, q = lib[a]['W'], lib[b]['W']
    w = (N-a)/(b-a) if a < b else 0.
    value = p + (N-a)*(q-p)/(b-a) if a < b else p
    return dict(lower_cards=a, upper_cards=b, weight=w, lower=lib[a].copy(), upper=lib[b].copy(),
                method=method, card_W=value, sample_scope='S01 F full-run mean')


def _native(job, layout, cfg):
    """No scenario or built-in cap, so G/Cp are known while N is intentionally absent."""
    duration = job.get('duration_s', 1)
    age = job.get('age_s', 0)
    require(type(duration) is int and 0 < duration <= 366*86400, 'duration_s')
    require(type(age) is int and age >= 0, 'age_s')
    span = dict(job=job['job_id'], start_s=0, end_s=duration)
    request = dict(op='series', midnight_date='2027-01-01', utc_offset_min=480, start_s=0,
                   end_s=duration, inventory=sorted(layout), platform=PLATFORM,
                   jobs=[dict(**span, configuration=cfg, gpu_mode='F', cpu_mode='C1', age_s=age)],
                   deployments=[dict(**span, host=h, state='active', active=sorted(layout[h]),
                                     exclusive=True) for h in sorted(layout)])
    data = json.dumps(request, sort_keys=True, allow_nan=False).encode()
    require(hashlib.sha256((ROOT/STEP7).read_bytes()).hexdigest() == PINS[STEP7], 'Step7 digest')
    result = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(ROOT/STEP7), '-'],
                            input=data, check=True, capture_output=True, timeout=60)
    reply = json.loads(result.stdout)
    require(reply['status'] == 'partial' and reply['program_version'] == 'Step7/revision-1' and
            reply['parameter_version'] == 'Step7/eb61b7c2', 'Step7: ' + str(reply.get('reason')))
    task, = reply['jobs']
    segs = task['gpu_limit']['segments']
    row = NATIVE[cfg]
    require(task['known_job_s'] == duration and task['hosts_per_job'] == len(layout)
            and task['model_ids'] == [row['g_id'], row['cp_id']] and
            all(s['gpu_branch'] == 'F' and s['cpu_branch'] == 'C1' and s['raw_N_W'] is None
                and s['raw_card_W'] == float(row['card_W']) and s['Cp_W'] == float(row['Cp_W'])
                for s in segs) and sum(s['end_s']-s['start_s'] for s in segs) == duration,
            'Step7 coverage/parameters')
    require(('NO_COMPLETED_RUN' in task['warning_codes']) == (row['restriction'] == 'NO_COMPLETED_RUN'),
            'Step7 restriction')
    return dict(entry=STEP7, request_sha256=hashlib.sha256(data).hexdigest(), request=request,
                configuration=cfg, restriction=row['restriction'], status=reply['status'],
                parameter_version=reply['parameter_version'], program_version=reply['program_version'],
                warnings=task['warning_codes'], model_ids=task['model_ids'], segments=segs)


def _tdp_sum(values, key):
    if values is None:
        return None
    require(isinstance(values, list) and values, key)
    for x in values:
        if x is not None:
            number(x, key, positive=True)
    return None if None in values else math.fsum(values)


def transfer(policy, base, target, source, direct, field):
    """Source and target are either per-card TDP or sums of all CPU socket TDPs."""
    require(policy in ('keep', 'ratio', 'direct'), field + '_policy')
    if policy == 'direct':
        return number(direct, field + '_direct_W'), None, None
    require(direct is None, field + '_direct_W conflicts with policy')
    if base is None:
        return None, None, field + '_missing_template'
    if policy == 'keep':
        return base, 1., None
    if source is None or target is None:
        return None, None, field + ('_missing_source_tdp' if source is None else '_missing_target_tdp')
    ratio = number(target, field, positive=True) / number(source, field, positive=True)
    return number(base * ratio, field), ratio, None


def _limits(machine, slot):
    v = machine.get('limit_W')
    if isinstance(v, list):
        require(len(v) == machine['cards'], 'limit_W by slot')
        v = v[slot]
    tdp = machine.get('gpu_tdp_W')
    if tdp is not None:
        number(tdp, 'gpu_tdp_W', positive=True)
    if v is not None:
        return number(v, 'limit_W', positive=True), 'limit_W'
    return (tdp, 'gpu_tdp_W') if tdp is not None else (None, 'unknown')


def _layout(job, hosts):
    n, jid, slots = job.get('N'), job.get('job_id'), job.get('slots')
    require(type(n) is int and n > 0, 'N')
    require(isinstance(jid, str) and jid.strip(), 'job_id')
    require(isinstance(slots, (tuple, list)) and len(slots) == n, 'slots/N')
    layout = defaultdict(set)
    for pair in slots:
        require(isinstance(pair, (tuple, list)) and len(pair) == 2, 'slots')
        h, slot = pair
        require(isinstance(h, str) and h in hosts, 'host_id')
        m = hosts[h]
        require(m.get('host_id', h) == h, 'host_id mismatch')
        require(type(m.get('cards')) is int and type(slot) is int and
                0 <= slot < m['cards'] and slot not in layout[h], 'duplicate/invalid slot')
        for key in ('gpu_model', 'cpu_model'):
            require(m.get(key) is None or (isinstance(m[key], str) and m[key].strip()), 'ambiguous ' + key)
        if m.get('platform') == PLATFORM:
            require(m['cards'] == 4 and m.get('gpu_model') in ('H100', 'H100 SXM 80GB') and
                    m.get('cpu_model') == 'EPYC9554' and
                    (m.get('cpu_tdps_W') is None or len(m['cpu_tdps_W']) == 2),
                    'Kestrel platform conflict')
        layout[h].add(slot)
    return layout


def _complete(values):
    vals = list(values)
    return math.fsum(vals) if None not in vals else None


def predict(job, hosts):
    """Predict one running job over its full physical placement, retaining per-card details."""
    layout = _layout(job, hosts)
    n = job['N']
    kind = job.get('template')
    if kind == 'S01_B0':
        kind = 'B0'
    workload = job.get('business', kind)
    gp, cp = job.get('gpu_policy', 'keep'), job.get('cpu_policy', 'keep')
    require(isinstance(kind, str) and kind.strip(), 'template')
    require(not (workload in ('SD', 'LoRA') and kind != workload), 'business/template conflict')
    if kind not in ('SD', 'LoRA') or workload != kind or 'direct' in (gp, cp):
        require(isinstance(job.get('basis'), str) and job['basis'].strip(), 'basis')
    if kind not in BANDS:
        require(gp == 'direct', 'unsupported template')
        power = dict(method='direct', lower_cards=None, upper_cards=None, card_W=None)
    else:
        power = band(kind, n)
    cfg = f'{kind}-{n//4:02d}'
    if 'configuration' in job:
        require(cfg in NATIVE and n == int(NATIVE[cfg]['total_cards']) and job['configuration'] == cfg,
                'configuration/N/template conflict')
    eligible = (cfg in NATIVE and n == int(NATIVE[cfg]['total_cards']) and
                workload == kind and all(hosts[h].get('platform') == PLATFORM and
                len(layout[h]) == 4 for h in layout) and
                len({_limits(hosts[h], k)[0] for h in layout for k in layout[h]}) == 1)
    native = _native(job, layout, cfg) if eligible else None
    cpu_source = CPU.get(kind, {}).copy()
    if native:
        seg = native['segments'][0]
        require(seg['raw_card_W'] == power['card_W'] and seg['Cp_W'] == cpu_source['W'], 'S01 drift')
        power['card_W'] = seg['raw_card_W']
        cpu_source['W'] = seg['Cp_W']
    src_gpu = job.get('source_gpu_tdp_W')
    if src_gpu is not None:
        number(src_gpu, 'source_gpu_tdp_W', positive=True)
    src_cpu = _tdp_sum(job.get('source_cpu_tdps_W'), 'source_cpu_tdps_W')
    if job.get('source_cpu_tdps_W') is not None:
        require(len(job['source_cpu_tdps_W']) == 2, 'source_cpu_tdps_W: two sockets')
    out = {}
    for h in sorted(layout):
        machine = hosts[h]
        dst_gpu = machine.get('gpu_tdp_W')
        dst_cpu = _tdp_sum(machine.get('cpu_tdps_W'), 'cpu_tdps_W')
        wp, gr, ge = transfer(gp, power['card_W'], dst_gpu, src_gpu, job.get('card_W'), 'gpu')
        wc, cr, ce = transfer(cp, cpu_source.get('W'), dst_cpu, src_cpu, job.get('Cp_W'), 'cpu')
        cards = []
        for slot in sorted(layout[h]):
            limit, origin = _limits(machine, slot)
            used = min(wp, limit) if wp is not None and limit is not None else None
            cards.append(dict(slot=slot, precap_W=wp, limit_W=limit, limit_source=origin, used_W=used,
                              capped=(used < wp) if used is not None else None))
        gpu = _complete(c['used_W'] for c in cards)
        warnings = [e for e in (ge, ce) if e]
        if any(c['limit_W'] is None for c in cards):
            warnings.append('gpu_limit_unknown')
        out[h] = dict(G_W=gpu, Cp_W=wc, K_W=_complete([gpu, wc]), cards=cards,
                      gpu_ratio=gr, cpu_ratio=cr, target_gpu_tdp_W=dst_gpu, target_cpu_total_W=dst_cpu,
                      warnings=warnings, gpu_model=machine.get('gpu_model'), cpu_model=machine.get('cpu_model'))
    return dict(job_id=job['job_id'], N=n, template=kind, business=workload, basis=job.get('basis'),
                route='Step7' if native else 'extension', native=native, cpu_source=cpu_source,
                cpu_domain=DOMAIN, gpu_policy=gp, cpu_policy=cp, source_gpu_tdp_W=src_gpu,
                source_cpu_total_W=src_cpu, job_gpu_W=_complete(m['G_W'] for m in out.values()),
                hosts=out, validated_on_target=False, **power)


def facts(segment):
    """Sufficient interval facts for merging interrupted windows without double counting hosts."""
    rows = []
    for job in segment['training']:
        for h, part in job['hosts'].items():
            gm, cm = part['gpu_model'], part['cpu_model']
            tags = []
            if ((gm is not None and gm not in ('H100', 'H100 SXM 80GB')) or
                    (cm is not None and cm != 'EPYC9554')):
                tags.append('migrated')
            elif gm is None or cm is None:
                tags.append('unknown_hardware')
            if 'ratio' in (job['gpu_policy'], job['cpu_policy']):
                tags.append('ratio')
            for card in part['cards']:
                add = ['capped'] if card['capped'] else ['cap_unknown'] if card['capped'] is None else []
                rows.append([job['job_id'], h, card['slot'], job['method'], tags + add, card['used_W']])
    return rows


def summarize(rows):
    """Group by exclusive card band and overlapping hardware/cap tags over the complete history."""
    methods = ('exact', 'below', 'interpolation', 'above', 'direct')
    labels = ('migrated', 'ratio', 'capped', 'cap_unknown', 'unknown_hardware')
    buckets = {key:dict(jobs=set(), card_s=0, known_card_s=0, host_s=0, energy=[])
               for key in ('total', *methods, *labels)}
    for segment in rows:
        seconds = segment['duration_s']
        hosts_seen = defaultdict(set)
        data = segment['train_facts'] if 'train_facts' in segment else facts(segment)
        occupied = set()
        for name, host, slot, method, tags, watts in data:
            require((host, slot) not in occupied, 'duplicate occupied training slot')
            occupied.add((host, slot))
            for key in ('total', method, *tags):
                group = buckets[key]
                group['jobs'].add(name)
                group['card_s'] += seconds
                if host not in hosts_seen[key]:
                    group['host_s'] += seconds
                    hosts_seen[key].add(host)
                if watts is not None:
                    group['known_card_s'] += seconds
                    group['energy'].append(watts * seconds)
    def result(group):
        energy = math.fsum(group['energy'])/3600000
        known = group['known_card_s']
        missing = group['card_s'] - known
        return dict(jobs=len(group['jobs']), card_h=group['card_s']/3600, host_h=group['host_s']/3600,
                    unknown_card_h=missing/3600, known_GPU_kWh=energy,
                    GPU_kWh=None if missing else energy,
                    known_mean_card_W=energy*3600000/known if known else None)
    return dict(total=result(buckets['total']), methods={k:result(buckets[k]) for k in methods},
                tags={k:result(buckets[k]) for k in labels},
                scope='Active cards. Tags overlap. Hosts and jobs are unique within each group.')

