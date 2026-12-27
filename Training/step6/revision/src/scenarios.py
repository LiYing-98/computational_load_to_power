"""Step6 revision R02/R05. Execute the isolated scenario engine before consulting QA."""
from __future__ import annotations

from copy import deepcopy
import csv
from decimal import Decimal
from fractions import Fraction as Q
import json
import math
import os
from pathlib import Path
import subprocess
import sys

B = Path(__file__).resolve().parents[1]
O = Path(os.environ.get('REVR_OUT', B)).resolve()
K = Path(os.environ.get('REVR_KIT', B/'.runtime/input/Training_step6_revision')).resolve()
F = B/'.runtime/fixed'
H = F/'Training/step6'
assert __debug__ and (O == B or O.is_relative_to(B/'.runtime'))
os.environ['REVR_FIXED'] = str(F)
sys.path.insert(0, str(B/'prototype'))
import scenario
import planner
import meter
from base import load, rows, sha

assert Path(planner.__file__).resolve() == B/'prototype/src/planner.py'
assert planner.GPU == F/'Training/step4/revision/registry/parameters.csv'
assert planner.CPU == F/'Training/step5/revision/registry/applicability.csv'


def save(name, data):
    p = O/name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes((json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + '\n').encode())


def table(name, data):
    p = O/name
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(data[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(data)


def verify(actual, expected, tolerance=1e-12):
    assert type(actual) in (int, float) and math.isclose(
        actual, float(expected), abs_tol=tolerance, rel_tol=1e-13), (actual, expected)


def call(body):
    result = scenario.calculate(deepcopy(body))
    return dict(entry='prototype/scenario.py#calculate', request=body, response=result)


def projection(result):
    """Only here do 'complete' columns denote complete hypothetical scenarios."""
    installed_known = result.get('parts_W', {}).get('G') is not None
    return dict(kind=result['kind'], complete_kW=result['scenario_kW'],
                complete_kWh=result['scenario_kWh'],
                unknown_node_h=result['unknown_node_h'] if result['kind']=='unknown' else None,
                known_kW=result['scenario_known_kW'] if result['kind']=='unknown' and installed_known else None,
                sensitivity_kWh=result['sensitivity_kWh'])


def exercise():
    path = K/'qa/planning/cases.json'
    fixture = load(path)
    assert fixture['scope'] == 'SYNTHETIC_ONLY' and fixture['per_host_watts'] is True
    raw = {key: call(req) for key, req in fixture['cases'].items()}
    save('tests/planning_raw.json', dict(scope=fixture['scope'], source='kit/qa/planning/cases.json',
         source_sha256=sha(path), units='single disjoint homogeneous pool, W/host, s, kW, kWh, node h',
         boundary='hypothetical single AC boundary, never S01 or a registered parameter', cases=raw))
    save('tests/planning.json', {key: projection(r['response']) for key, r in raw.items()})
    # Numeric recheck with unrounded rational arithmetic, independent of the projection.
    arithmetic = []
    for key, pair in raw.items():
        req, out = pair['request'], pair['response']
        assert out['full_kW'] is None and out['full_kWh'] is None
        if out['kind'] == 'reject':
            assert out['reasons'] and out['scenario_kW'] is None
            arithmetic.append(dict(case=key, reasons=out['reasons']))
            continue
        n = req['hosts']
        dt = req['duration_s']
        watts = sum(Q(str(v)) for k, v in req.items() if k.endswith('_W') and v is not None)
        kw = n * watts / 1000
        kwh = kw * dt / 3600 if dt is not None else None
        col = 'sensitivity' if 'delta_W' in req else 'scenario_known'
        verify(out[col+'_kW'], kw)
        if dt is None:
            assert out[col+'_kWh'] is None
        else:
            verify(out[col+'_kWh'], kwh)
        if out['kind']=='unknown':
            verify(out['unknown_node_h'], Q(n * dt, 3600))
        elif out['kind']=='scenario':
            verify(out['scenario_kW'], kw)
            assert out['scenario_kWh'] == out['scenario_known_kWh']
        arithmetic.append(dict(case=key, basis=col, per_host_W=str(watts), kW=str(kw), kWh=str(kwh) if dt else None))
    proc = subprocess.run([sys.executable, '-B', str(K/'qa/planning/check.py'),
                           str(O/'tests/planning.json')], capture_output=True)
    receipt = dict(entry='kit/qa/planning/check.py tests/planning.json', exit=proc.returncode,
                   stdout=json.loads(proc.stdout), stderr=proc.stderr.decode(), independent=arithmetic)
    save('tests/planning_check.json', receipt)
    assert proc.returncode == 0 and receipt['stdout']['checks'] == len(raw) == 9
    return receipt['stdout']


def mutations():
    """Individual interventions and a combined perturbation, as well as a sign change."""
    base = dict(installed_GPU_W=2000, CPU_W=250, R_W=160, hosts=4, duration_s=5400)
    probes = {}
    for name, change in (
        ('base', {}), ('watts', {'installed_GPU_W':2037.5}), ('count', {'hosts':3}),
        ('time', {'duration_s':631.25}), ('combined', dict(CPU_W=229.5, hosts=7, duration_s=103.75)),
        ('missing', {'R_W':None}), ('snapshot', {'duration_s':None})):
        req = dict(base, **change)
        pair = call(req)
        res = pair['response']
        assert res['evidence']=='synthetic_only' and res['full_kW'] is None
        watts = sum(Q(str(req[k])) for k in ('installed_GPU_W','CPU_W','R_W') if req[k] is not None)
        kw = watts * req['hosts'] / 1000
        dt = req['duration_s']
        kwh = kw * Q(str(dt)) / 3600 if dt else None
        verify(res['scenario_known_kW'], kw)
        assert res['kind'] == ('unknown' if req['R_W'] is None else 'scenario')
        if dt is None:
            assert res['scenario_kWh'] is res['scenario_known_kWh'] is None
        else:
            verify(res['scenario_known_kWh'], kwh)
        if req['R_W'] is None:
            assert res['scenario_kW'] is res['scenario_kWh'] is None
            verify(res['unknown_node_h'], Q(dt * req['hosts'], 3600))
        else:
            verify(res['scenario_kW'], kw)
            if dt:
                verify(res['scenario_kWh'], kwh)
        probes[name] = dict(pair, reference_component_kW=float(kw),
                            reference_component_kWh=float(kwh) if kwh else None)
    for sign in (-1,1):
        req = dict(delta_W=sign * 2.25, hosts=17, duration_s=6150.5)
        probe = call(req)
        assert probe['response']['evidence']=='unit_conversion'
        kwh = Q(sign*9*17*12301, 8*3600000)
        verify(probe['response']['sensitivity_kWh'], kwh)
        probes[f'bias_{sign}'] = dict(probe, reference_sensitivity_kWh=float(kwh))
    save('tests/planning_mutations.json', probes)
    return len(probes)


def inputs():
    def old(name):
        return load(H/f'plans/requests/{name}.json')

    sd, lo = old('S01_SD'), old('S01_LoRA')
    h = sd['rows'][0]
    minimal = dict(mode='minimal', platform=h['platform'], hosts=1)
    yield 'minimal', 'type_count', minimal
    yield 'minimal', 'type_count_timed', dict(minimal, duration_s=900)
    yield 'frozen', 'SD', sd
    yield 'frozen', 'LoRA', lo
    yield 'frozen', 'LoRA_one_named', dict(lo, rows=lo['rows'][:1])
    yield 'frozen', 'LoRA_staggered', dict(lo, rows=[
        lo['rows'][0], dict(lo['rows'][1], start_s=450, end_s=900)])
    for style, counts in planner.packing(4, 4, available=4).items():
        name = 'four_dense' if len(counts)==1 else 'four_spread'
        yield 'frozen', name, dict(sd, duration_s=3600, rows=[
            dict(h, host='T'+str(i), job='four_working', job_nodes=len(counts),
                 active=list(range(k))) for i,k in enumerate(counts)])
    # Two complete jobs and one separate physical machine with unsupported partial occupancy.
    yield 'frozen', 'mixed_real', dict(sd, rows=[
        dict(h, host='SD0', job='diffusion'), *lo['rows'],
        dict(h, host='PART0', job='partial', active=[0])])
    yield 'frozen', 'midnight_real', dict(sd, origin_s=86360, duration_s=967.25, grid_s=900, rows=[
        dict(h, start_s=86360, end_s=87260),
        dict(h, start_s=87260, end_s=87327.25, state='resident', active=[])])
    for name in ('mixed_unknown','midnight_900'):
        yield 'synthetic', name, old(name)


def deployment(out):
    """Host counts are a property of each job-atom, never summed over repeated host rows."""
    groups = {}
    for row in out.get('ledger', []):
        if 'declared_hosts' not in row:
            continue
        key = row['job'],row['start_s'],row['end_s']
        r = {k:row[k] for k in ('declared_hosts','named_hosts','missing_hosts','deployment_complete')}
        same, names = groups.setdefault(key,(r,set()))
        assert same == r and row['host'] not in names
        names.add(row['host'])
    for (job,a,b),(r,names) in groups.items():
        assert r['named_hosts'] == len(names) and r['missing_hosts'] == r['declared_hosts']-len(names)
        assert r['deployment_complete'] == (r['missing_hosts']==0)
        yield dict(job=job,start=a,end=b,**r,names='|'.join(sorted(names)))


def balance(name, item, source):
    d = item
    snapshot = 'duration_s' in d and d['duration_s'] is None
    a = d.get('start_s', None if snapshot else 0)
    b = d.get('end_s',d.get('duration_s'))
    fields = ('known_kWh','subtotal_kW','subtotal_kWh','scenario_known_kW','scenario_known_kWh',
              'scenario_subtotal_kW','scenario_subtotal_kWh','pool','job','state','declared_hosts',
              'named_hosts','missing_hosts','deployment_complete','duplicates','cpu_domain')
    return dict(plan=name, start=a, end=b, host=d.get('host'), route=d['route'],
                evidence=d['evidence'], known_kW=d['known_kW'], unknown_node_h=d['unknown_node_h'],
                full_kW=d['full_kW'], full_kWh=d['full_kWh'],
                scenario_kW=d['scenario_kW'], scenario_kWh=d['scenario_kWh'],
                source=source, note=' | '.join(d['reasons']), hosts=d.get('hosts',1),
                unknown_hosts=d.get('unknown_hosts',int(bool(d.get('missing')))),
                **{k:d.get(k) for k in fields},
                **{k:json.dumps(d[k], separators=(',',':')) if d.get(k) is not None else None
                   for k in ('parts_W','slots','active','other_cards')},
                parameter_or_assumption='|'.join(d.get('parameter_ids',[])),
                missing='|'.join(d['missing']))


def examples():
    records = {'frozen':{},'synthetic':{},'minimal':{}}
    summary, details, coverage = [], [], []
    for kind, name, req in inputs():
        pair = call(req)
        out = pair['response']
        assert out['kind'] != 'reject', (name,out.get('reasons'))
        assert out['full_kW'] is out['full_kWh'] is None
        if kind != 'synthetic':
            assert out['scenario_kW'] is out['scenario_kWh'] is None
        records[kind][name] = pair
        path = f'plans/requests/{name}.json'
        save(path,req)
        items = out.get('ledger',[out])
        coverage.extend(dict(plan=name,**r) for r in deployment(out))
        details.extend(balance(name, item, path) for item in items)
        n = req['hosts'] if kind=='minimal' else len({row['host'] for row in items})
        # A single common placement count is meaningful only if static and all slots are known.
        def cards(field):
            if any(d.get(field) is None for d in items):
                return None
            by_start = {}
            for d in items:
                by_start.setdefault(d['start_s'], []).append((d['host'],d[field]))
            first = next(iter(by_start.values()))
            return sum(len(c) for _,c in first) if all(x==first for x in by_start.values()) else None
        nh = out['unknown_node_h']
        duration = req.get('duration_s')
        # Average power sensitivity applies only to the affected host intervals.
        if duration is None:
            avg = out['unknown_hosts']
        elif kind=='minimal':
            avg = n
        else:
            seconds = sum(Q(str(d['end_s'])) - Q(str(d['start_s'])) for d in items if d['missing'])
            verify(nh,seconds/3600)
            avg = float(seconds/Q(str(duration)))
        summary.append(dict(plan=name, evidence=out['evidence'], duration_s=duration,
                            hosts=n, working_cards=cards('active'), other_cards=cards('other_cards'),
                            **{k:out[k] for k in scenario.TOTALS if not k.startswith('sensitivity')},
                            unit_kW_per_W=avg/1000, unit_kWh_per_W=nh/1000 if nh is not None else None,
                            source=path, note=' | '.join(out['reasons'])))
    for group, results in records.items():
        save(f'plans/{group}.json',results)
    table('plans/balance.csv',details)
    table('plans/summary.csv',summary)
    table('plans/deployment.csv',coverage)
    return records, dict(plans=len(summary), atoms=len(details), job_spans=len(coverage))


def literature():
    """Only reported means, no conversion into planner inputs or assumed run durations."""
    data = []
    for r in rows(H/'audit/paper_columns.csv'):
        n = Decimal(r['source_N_W'])
        g = sum(Decimal(w) for w in r['gpu_values_or_total'].split('|'))
        c = Decimal(r['source_C_W']) if r['source_C_W'] else None
        data.append(dict(family=r['family'], source='Training/step6/audit/paper_columns.csv',
                         locator=r['report_locator'], host=r['host'], condition=r['condition'],
                         active=r['active_cards'], installed=r['installed_cards'],
                         N_W=n, G_W=g, C_report_W=c, B_table_W=n-g,
                         remainder_table_W=n-g-c if c is not None else None,
                         evidence='reported_means_only', planner_input=False))
    assert len(data)==23
    table('plans/literature.csv',data)


def verify_examples(records):
    all_examples = {k:pair for group in records.values() for k,pair in group.items()}
    results = {k:pair['response'] for k,pair in all_examples.items()}
    assert results['type_count']['unknown_node_h'] is None
    assert results['type_count_timed']['unknown_node_h'] == 0.25
    checks = {}
    # Use the decimal registry text directly, independently of planner._registry.
    for name, g_key, c_key, n in [('SD','S01_SD_4_full','candidate.C1.SD.all',1),
                                  ('LoRA','S01_LoRA_8_full','candidate.C1.LoRA.all',2)]:
        [g] = [r for r in rows(planner.GPU) if r['registry_id']==g_key]
        [c] = [r for r in rows(planner.CPU) if r['params_id']==c_key]
        kw = (4*Q(g['value']) + Q(c['value'])) * n/1000
        d = results[name]
        verify(d['known_kW'], kw)
        verify(d['known_kWh'], kw/4)
        verify(d['unknown_node_h'], Q(n,4))
        assert d['subtotal_kW']==0 and all(x['missing']==['R_proxy'] for x in d['ledger'])
        checks[name] = dict(components=[g_key,c_key], gpu_W_per_card=g['value'],
                            cpu_proxy_W_per_host=c['value'], hosts=n,
                            reference_kW=float(kw),reference_kWh=float(kw/4))
    missing = results['LoRA_one_named']
    [info] = list(deployment(missing))
    assert [info[k] for k in ('declared_hosts','named_hosts','missing_hosts','deployment_complete')] == [2,1,1,False]
    assert missing['known_kW'] is None and missing['unknown_hosts']==1 and missing['unknown_node_h']==0.25
    staggered = results['LoRA_staggered']
    assert [r['named_hosts'] for r in deployment(staggered)] == [1,2]
    verify(staggered['known_kWh'],checks['LoRA']['reference_kWh']/2)
    assert sum(r['state']=='unreported' for r in staggered['ledger'])==1
    assert results['four_dense']['unknown_node_h']==1 and results['four_spread']['unknown_node_h']==4
    assert results['four_spread']['known_kW'] is None
    verify(results['mixed_real']['known_kW'],sum(c['reference_kW'] for c in checks.values()))
    assert results['mixed_real']['unknown_hosts']==4
    cross = results['midnight_real']
    verify(cross['known_kWh'],checks['SD']['reference_kWh'])
    verify(cross['unknown_node_h'],Q(3869,14400))
    assert cross['grid'][-1]['kind']=='tail' and cross['grid'][-1]['known_kWh'] is None
    assert cross['grid'][-1]['end_s'] - cross['grid'][-1]['start_s'] == 67.25
    hypothetical = results['midnight_900']
    energy = (2600 * Q('1010.25') + 2900 * Q('2661.25'))/3600000
    verify(hypothetical['scenario_kWh'],energy)
    assert hypothetical['known_kW'] is None
    assert results['mixed_unknown']['scenario_subtotal_kW']==1
    assert results['mixed_unknown']['scenario_kW'] is None
    checks['midnight_900'] = dict(reference_scenario_kWh=float(energy), watts=[2600,2900],
                                  seconds=[1010.25,2661.25])
    probes = {}
    for name,pair in all_examples.items():
        p = subprocess.run([sys.executable, '-B', str(B/'prototype/scenario.py'),
                            str(O/f'plans/requests/{name}.json')], capture_output=True)
        assert p.returncode == 0 and json.loads(p.stdout)==pair['response'], (name,p.stderr)
        probes[name] = dict(exit=p.returncode, equal=True)
    extras = extra_checks(all_examples['SD']['request'])
    save('tests/prototype_checks.json',dict(entry='prototype/scenario.py', cli=probes,
         references=checks, registries={'GPU':sha(planner.GPU),'CPU':sha(planner.CPU)},
         extra=extras, status='PASS'))


def extra_checks(sd):
    out = {}
    host = dict(host='A', all_gpu_W=600, B_W=400)
    pool = dict(pool='P', members=['A'], independent=True, homogeneous=True, all_gpu_W=600, B_W=400)
    for label, req in (
        ('pool_versus_host',dict(rows=[pool,host])),
        ('pools_overlap',dict(rows=[pool,dict(pool,pool='P2')])),
        ('bool_card',dict(rows=[dict(host='A',slots=[0],active=[0],gpu_W=[1],B_W=400),
                                dict(host='A',slots=[0],active=[0],gpu_W=[True],B_W=400)])),
        ('one_ulp',dict(rows=[host,dict(host,B_W=math.nextafter(400,math.inf))])),
        ('inject_top',dict(sd,R_W=170)),
        ('inject_row',dict(sd,rows=[dict(sd['rows'][0],R_proxy_W=170)])),
        ('inject_exposure',dict(sd,delta_W=1)),
        ('inject_scenario',dict(mode='S01',installed_GPU_W=600,B_W=400,hosts=1))):
        response = call(req)
        r = response['response']
        assert r['kind']=='reject' and r['reasons'] and r['grid']==r['ledger']==[]
        out[label] = response
    req = dict(rows=[pool,dict(pool,members=['B'],B_W=400.0)])
    assert planner.plan(req)['total_kW']==2
    out['pool_numeric_equivalence'] = call(req)
    for label,t in (('unix_subsecond',1.23456789),('unix_100ns',1e-7)):
        req = dict(rows=[host],duration_s=t,origin_s=1780000000)
        response = planner.plan(req)
        verify(response['total_kW'],1)
        verify(response['total_kWh'],Q(str(t))/3600,1e-24)
        assert response['end_exact_s']==str(Decimal(req['origin_s'])+Decimal(str(t)))
        out[label] = dict(entry='prototype/src/planner.py#plan', request=req, response=response,
                          reference_kW=1, reference_kWh=float(Q(str(t))/3600))
    from collections import UserDict
    req = dict(port='ac',slots=[0],active=[0],cpu='package',duration_s=900,channels=UserDict())
    [result] = meter.measure(req)['windows']
    assert result['status']=='unknown' and result['NG_s']==0
    out['empty_mapping'] = dict(type='collections.UserDict',status=result['status'])
    # A programming error inside a nominal mapping must not be swallowed as a bad container.
    class BrokenMapping(dict):
        def get(self,*args):
            raise AttributeError('injected channel reader defect')
    try:
        meter.measure(dict(req,channels=BrokenMapping()))
    except AttributeError as e:
        assert str(e)=='injected channel reader defect'
        out['internal_error'] = dict(propagated=type(e).__name__,trigger=str(e))
    else:
        raise AssertionError('internal failure hidden')
    return out


def main():
    print(exercise())
    print('mutations', mutations())
    records, counts = examples()
    print(counts)
    literature()
    verify_examples(records)


if __name__=='__main__':
    main()
