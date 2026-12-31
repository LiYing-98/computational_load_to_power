"""Read-only JP-1.3.2 bindings and exact compression for homogeneous B0/C0 studies."""
from copy import deepcopy
from pathlib import Path
from collections.abc import Mapping
from JointPower.step1.revision_1_3_2.src import schema, train

BASE = Path(__file__).resolve().parents[1]
need = schema.need
KEYS = ('hardware_id', 'cards', 'platform', 'gpu_model', 'gpu_tdp_W', 'limit_W',
        'cpu_model', 'cpu_tdps_W', 'states_W', 'states_source')
PLACEHOLDER = {'hardware_id': 'scenario_host', 'cpu_model': 'scenario_cpu',
               'gpu_model': 'scenario_gpu', 'power_profile_id': 'pending_profile'}


def read(code_or_path):
    f = Path(code_or_path)
    if len(str(code_or_path)) == 1:
        f = BASE / 'configs' / ('hosts_' + str(code_or_path) + '.json')
    p = schema.read(f)
    _validate(p)
    return p


def _validate(p):
    need(p.get('version') == 'JP2-host-1' and p.get('source') == 'synthetic'
         and p.get('formal') is False, 'host version or planning scope')
    for k in (*KEYS, 'power_profile_id', 'limit_basis', 'hardware_source', 'cooling',
              'business_version', 'sockets_placeholder', 'inference', 'residual', 'training'):
        need(k in p, 'missing host parameter ' + k)
    for k in (*PLACEHOLDER, 'platform', 'cooling', 'business_version', 'states_source',
              'limit_basis', 'hardware_source'):
        need(type(p[k]) is str and p[k].strip() and
             p[k] not in ('unspecified', PLACEHOLDER.get(k)), 'unresolved host ' + k)
    need(type(p['cards']) is int and p['cards'] > 0, 'cards')
    need(type(p['sockets_placeholder']) is bool, 'sockets_placeholder')
    need(type(p['cpu_tdps_W']) is list and p['cpu_tdps_W'], 'cpu_tdps_W')
    for v in p['cpu_tdps_W']:
        schema.num(v, 'cpu_tdps_W', True)
    schema.num(p['gpu_tdp_W'], 'gpu_tdp_W', True)
    if p['limit_W'] is not None:
        schema.num(p['limit_W'], 'homogeneous limit_W', True)
    for k in ('idle', 'standby', 'off', 'bare', 'inactive'):
        schema.num(p['states_W'].get(k), 'states_W.' + k)
    for k in ('C_W', 'R_W'):
        schema.num(p['inference'].get(k), 'inference.' + k)
    need(set(p['inference']) == {'C_W', 'R_W', 'source'} and
         p['inference'].get('source'), 'inference split AC')
    r = p['residual']
    need(set(r) == {'donor','difference'} and r.get('donor') == 'inference' and
         r.get('difference'), 'Rp requires exclusive inference donor and difference')
    t = p['training']
    need(set(t) == {'template','gpu_policy','cpu_policy','source_gpu_tdp_W',
                    'source_cpu_tdps_W','basis'} and t.get('template') == 'B0'
         and t.get('basis') and all(t[k] in ('keep','ratio') for k in ('gpu_policy','cpu_policy')),
         'annual fast path requires justified B0+C0 and keep or ratio policies')
    schema.num(t['source_gpu_tdp_W'], 'source_gpu_tdp_W', True)
    need(type(t['source_cpu_tdps_W']) is list and len(t['source_cpu_tdps_W']) == 2,
         'source_cpu_tdps_W')
    for v in t['source_cpu_tdps_W']:
        schema.num(v, 'source_cpu_tdps_W', True)


def job(p, N, template_id=None):
    """Only pending or explicitly matched templates. Preserve their actual identities."""
    need(type(N) is int and N > 0, 'training N')
    key = 'pending_training_' + str(N)
    tid = key if template_id is None else template_id
    need(tid == key or tid in ('SD', 'LoRA'), f'template_id={tid!r} conflicts with N={N}')
    t = deepcopy(p['training'])
    if tid != key:
        t.update(template=tid, basis='Known class supplied: S01 F + C1. ' + p['hardware_source'])
    return dict(t, business=tid)


def _hw(p):
    return {k: deepcopy(p[k]) for k in KEYS}


def _donors(p):
    return {'inference': dict(hardware=schema.signature(_hw(p)), state='active',
                              source=p['inference']['source'], boundary='host_AC_minus_G_C',
                              donor_host=p['power_profile_id'], R_W=p['inference']['R_W'])}


def _power(p, pool):
    q = dict(path='split', boundary='host_AC')
    if pool == 'inference':
        return dict(q, **p['inference'])
    need(pool == 'training', 'unknown pool ' + str(pool))
    return dict(q, source=p['training']['basis'], borrow=p['residual']['donor'],
                allow_engineering=True, difference=p['residual']['difference'])


def bind(p, inventory):
    """Materialize manual split profiles only after checking each non-placeholder field."""
    _validate(p)
    out = dict(hosts={}, catalog=[], donors=_donors(p))
    if isinstance(inventory, Mapping):
        need(all(r.get('host_id') == h for h, r in inventory.items()), 'host_id mapping')
        inventory = inventory.values()
    for row in inventory:
        h = row['host_id']
        need(type(h) is str and h.strip() and h not in out['hosts'], 'duplicate host ' + str(h))
        effective = {k:p[k] for k in (*PLACEHOLDER, 'cooling')}
        effective.update(installed_gpus=str(p['cards']), sockets=str(len(p['cpu_tdps_W'])))
        for k, v in effective.items():
            orig = str(row.get(k))
            if k == 'sockets' and p['sockets_placeholder'] and orig == '1':
                continue
            if k in (*PLACEHOLDER, 'cooling') and orig in ('unspecified', PLACEHOLDER.get(k)):
                continue
            need(orig == v, f'host {h} conflict {k}={orig!r}, requires {v!r}')
        pool = row['pool']
        out['hosts'][h] = dict(_hw(p), power=_power(p,pool))
        schema.profile(out,h,pool,'')  # profile never time-dependent in this fast path
    need(out['hosts'], 'empty inventory')
    return out


def rates(p):
    """Use the same profile resolution as the public chain. All values in W."""
    _validate(p)
    c = dict(hosts={k:dict(_hw(p), power=_power(p,k)) for k in ('training','inference')},
             catalog=[], donors=_donors(p))
    i = schema.profile(c,'inference','inference','')
    t = schema.profile(c,'training','training','')
    w, source = schema.limit(c['hosts']['inference'],0)
    return dict(**p['states_W'], C_W=i['C_W'], R_W=i['R_W'], Rp_W=t['Rp_W'],
                limit_W=w, limit_source=source, gpu_tdp_W=p['gpu_tdp_W'])


def table(p, Ns, b=None):
    """Call the frozen expert per N. All B0 per-slot replies must be identical before reuse."""
    _validate(p)
    Ns = tuple(Ns)
    need(all(type(v) is int and v > 0 for v in Ns), 'training sizes')
    selected = set(Ns)
    samples = {}
    if b is not None:
        need(p['business_version'] == b.binding['business_version'], 'training business_version')
        need(p['sockets_placeholder'] is b.binding['sockets_placeholder'],
             'training sockets_placeholder conflict with binding')
        bound = bind(p, b.hosts)['hosts']
        for jid, row in b.jobs.items():
            if row['N'] not in selected:
                continue
            need(row['template_id'] == 'pending_training_' + str(row['N']),
                 'mixed known-class jobs require explicit per-class path: ' + jid)
            samples.setdefault(row['N'], jid)
        need(set(samples) == selected, 'missing training N in source')
    result = {}
    for N in sorted(selected):
        if b is not None:
            jid = samples[N]
            row = b.jobs[jid]
            slots = b.slots(jid)
            t = max(row['start'], b.start)
            duration = min(schema.stamp(row['end']),schema.stamp(b.end)) - schema.stamp(t)
            need(duration > 0, 'training representative outside period ' + jid)
            age = schema.stamp(t)-schema.stamp(row['start'])
            hardware = {h:bound[h] for h, _ in slots}
            need(all(b.hosts[h]['pool'] == 'training' for h in hardware), 'training pool ' + jid)
        else:
            jid = 'parameter-query-' + str(N)
            slots = [['query-' + str(i//p['cards']), i%p['cards']] for i in range(N)]
            hardware = {h:_hw(p) for h in {z[0] for z in slots}}
            age, duration = 0, 1
        request = dict(job(p,N), job_id=jid,N=N,slots=slots,age_s=age,duration_s=duration)
        reply = train.predict(request,hardware)
        need(reply['route'] == 'extension' and reply['template'] == 'B0', 'B0 extension only')
        fields = ('precap_W','limit_W','limit_source','used_W','capped')
        cards = {tuple(z[k] for k in fields) for m in reply['hosts'].values() for z in m['cards']}
        cpu = {(m['Cp_W'],m['cpu_ratio'],m['gpu_ratio']) for m in reply['hosts'].values()}
        need(len(cards)==len(cpu)==1, 'heterogeneous prediction cannot be compressed')
        unit = dict(zip(fields,next(iter(cards))))
        cp,cr,gr = next(iter(cpu))
        need(cp is not None and unit['used_W'] is not None, 'incomplete training ' + jid)
        meta = {k:v for k,v in reply.items() if k != 'hosts'}
        result[N] = dict(meta, **unit, Cp_W=cp,cpu_ratio=cr,gpu_ratio=gr,
                         calls=1, age_s=age, duration_s=duration, hosts_n=len(hardware),
                         slots_sha256=schema.digest(slots), request_sha256=schema.digest(request),
                         reply_sha256=schema.digest(reply), host_profile_sha256=schema.digest(p),
                         template_query=b is None)
    return result
