"""Compare the original 98 JP1.3 cases in two results directories (stdlib, Python 3.12).
The same directory is allowed only as an explicitly labelled self-test.
A numerical match cannot establish independent model execution. Verify run receipts separately.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys

EXPECTED = dict(cases=98, complete=88, partial=10, segments=1445, quarter=1397,
                hour=407, values=182234, hosts=8184, inference=13479, training=57)
THERMAL = ('complete thermal_complete valid_s center_valid_s reason T0_C T1_C '
           'mode_end DX_s FC_s switches unmet_s out_band_s').split()
RATIOS = set('pue coverage load_factor fraction weight ratio k k_raw k_used rho rho_request '
             'gpu_ratio cpu_ratio endpoint_delta_k eta_IT eta_nonIT supply_efficiency'.split())
NUM = (int, float)
stats, delta, errors = Counter(), Counter(), []


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    obj = {}
    for k, v in pairs:
        require(k not in obj, f'duplicate key {k}')
        obj[k] = v
    return obj


def finite(value):
    x = float(value)
    require(math.isfinite(x), f'non-finite value {value}')
    return x


def read(path):
    return json.loads(path.read_bytes().decode('utf-8-sig'), object_pairs_hook=unique,
                      parse_float=finite, parse_constant=finite)


class Index(dict):
    """Entity sets must match exactly, even though ordinary mappings allow new fields."""


def index(rows, key, name):
    require(type(rows) is list, name + ' must be an array')
    result = Index()
    for r in rows:
        k = key(r)
        require(k not in result, f'duplicate {name} {k}')
        result[k] = r
    return result


def same(a, b, path, bucket='values'):
    if isinstance(a, dict):
        require(isinstance(b, dict), path + ' expected object')
        if isinstance(a, Index):
            require(a.keys() == b.keys(), f'{path} different IDs {str(a.keys() ^ b.keys())[:150]}')
        for k, x in a.items():
            require(k in b, f'{path} missing {k}')
            same(x, b[k], f'{path}/{k}', bucket)
    elif isinstance(a, list):
        require(type(b) is list and len(a) == len(b), path + ' different list structure')
        for i, (x, y) in enumerate(zip(a, b)):
            same(x, y, f'{path}/{i}', bucket)
    else:
        stats[bucket] += 1
        if type(a) in NUM:
            require(type(b) in NUM, path + ' expected number')
            key = path.rsplit('/', 1)[-1]
            ratio = key in RATIOS or key.endswith('_ratio')
            unit = ('ratio' if ratio else 'seconds' if key.endswith('_s') else
                    'energy' if key.endswith('_kWh') else 'other')
            delta[unit] = max(delta[unit], abs(a-b))
            exact = (key in ('duration_s', 'switches', 'cap_missed_segments', 'age_s', 'slot',
                             'N', 'jobs', 'installed', 'instances', 'known_instances', 'objects',
                             'active_slots', 'conflicts', 'lower_cards', 'upper_cards')
                     or (ratio and (a in (0, 1) or b in (0, 1))))
            if exact:
                ok = a == b
            else:
                ok = math.isclose(a, b, rel_tol=1e-10 if ratio else 1e-9,
                                  abs_tol=1e-10 if ratio else 1e-6)
        else:
            ok = type(a) is type(b) and a == b
        require(ok, f'{path} expected {str(a)[:90]}, got {str(b)[:90]}')


def slots(seq):
    require(type(seq) is list and all(type(z) is int and z >= 0 for z in seq)
            and len(set(seq)) == len(seq), 'invalid slot index or duplicate slot')
    return sorted(seq)


def core(r):
    out = {k:r[k] for k in ('start', 'end', 'duration_s', 'power_kW')}
    out['facility'] = {k:r['facility'][k] for k in THERMAL}
    return out


def extended(r):
    # No cache-hit flag, internal key, deployment digest, trace text or JP version lock.
    # Professional prediction IDs and actual numerical terms are retained.
    inf = index(r['inference'], lambda x:(x['group'], x['instance_id']), 'inference')
    for key, raw in inf.items():
        val = {k:v for k,v in raw.items() if k not in (
            'request','cache_key','cache_hit','basis','metering_policy','error',
            'locked_utc','source_sha256','values_sha256','reference_input_sha256',
            'ratio_input_sha256','slots','limits','weights')}
        val['_error_present'] = bool(raw.get('error'))
        cards = val['_cards'] = Index()
        for slot, limit, weight in zip(raw['slots'],raw['limits'],raw['weights'],strict=True):
            host, number = slot
            require(type(host) is str and type(number) is int, 'invalid inference slot')
            require((host,number) not in cards, 'duplicate inference slot')
            cards[(host,number)] = dict(limit=limit,weight=weight)
        inf[key] = val
    hosts = index(r['hosts'], lambda x:x['host_id'], 'host')
    for host in hosts.values():
        def owner(row):
            fields = [k for k in ('job_id','instance_id') if k in row]
            require(len(fields)==1,'allocation owner')
            return (fields[0],row[fields[0]])
        alloc = host['allocation'] = index(host['allocation'],owner,'host allocation')
        for item in alloc.values():
            item['slots'] = slots(item['slots'])
        slots([i for i,_ in host['bare_slots']])
        host['bare_slots'] = sorted(host['bare_slots'])
        if 'cpu_resolution' in host:
            q = host['cpu_resolution']
            q['jobs'] = index(q['jobs'],lambda x:x['job_id'],'CPU candidate')
            for job in q['jobs'].values():
                job.pop('disposition',None)
        host.pop('issue',None)
    train = index(r['training'],lambda x:x['job_id'],'training job')
    for job in train.values():
        job['hosts'] = Index(job['hosts'])
        for h in job['hosts'].values():
            h['cards'] = index(h['cards'],lambda x:x['slot'],'training card')
        native = job['native']
        if native is not None:
            job['native'] = {k:native[k] for k in (
                'configuration','restriction','status','warnings','model_ids','segments')}
    facility = {k:x for k,x in r['facility'].items() if k not in
                (*THERMAL,'versions','events','mode_reasons','substeps_sha256')}
    # Thermal state contents are checked, not the checksum representation.
    if facility.get('thermal'):
        facility['thermal'].pop('diagnostics',None)
    for obj in (facility, facility.get('thermal') or {}):
        if obj.get('next_state'):
            obj['next_state'].pop('checksum',None)
    layout = {k:r['layout'][k] for k in ('objects','active_slots','conflicts')}
    return dict(groups=Index(r['groups']),hosts=hosts,inference=inf,training=train,
                facility=facility,layout=layout)


def check_case(kind, a, b, key):
    if kind == 'summary':
        stats['complete' if a['center_kWh'] is not None else 'partial'] += 1
        for obj in (a,b):
            for name in ('peak_hour_at','peak_quarter_at'):
                if isinstance(obj.get(name),list):
                    obj[name] = sorted(obj[name])
        same(a,b,key)
    elif kind == 'training_stats':
        same({k:a[k] for k in ('total','methods','tags')},b,key,'extra_values')
    else:
        def windows(x):
            return index(x,lambda z:(z['start'],z['end']),kind)
        left,right = windows(a),windows(b)
        stats[kind] += len(left)
        require(left.keys()==right.keys(),key+' missing or extra interval')
        for t,x in left.items():
            path = f'{key}/{t}'
            y = right[t]
            if kind == 'segments':
                same(core(x),core(y),path)
                for group in ('hosts','inference','training'):
                    stats[group] += len(x[group])
                same(extended(x),extended(y),path,'extra_values')
            else:
                same(x,y,path)


def run(args):
    base,actual = args.baseline.resolve(),args.actual.resolve()
    self_test = base.samefile(actual)
    paths = sorted(base.glob('*/summary.json'),key=lambda p:p.parent.name)
    require(len(paths)==98, 'need exactly 98 baseline summaries')
    for path in paths:
        stats['cases'] += 1
        for kind in ('summary','hour','quarter','segments','training_stats'):
            name = Path(path.parent.name)/(kind+'.json')
            try:
                x,y = base/name,actual/name
                require(self_test or not x.samefile(y), 'reused baseline file')
                check_case(kind, read(x), read(y), name.as_posix())
            except (ValueError, KeyError, TypeError, IndexError, OSError, AttributeError, OverflowError) as e:
                stats['file_failures'] += 1
                if len(errors) < 10:
                    errors.append([name.as_posix(), str(e)[:300]])
    for key,v in EXPECTED.items():
        if stats[key]!=v:
            errors.append([key,f'incomplete check {stats[key]} of {v}'])
    return dict(mode='self_test' if self_test else 'regression', independent=not self_test and not errors,
                counts=dict(stats), max_delta_by_group=dict(delta),first_errors=errors, **{'pass':not errors})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline',required=True,type=Path)
    parser.add_argument('--actual',required=True,type=Path)
    try:
        outcome=run(parser.parse_args())
    except (ValueError,OSError) as e:
        outcome={'pass':False,'independent':False,'error':str(e)[:300]}
    print(json.dumps(outcome,ensure_ascii=True,indent=2,allow_nan=False))
    sys.exit(0 if outcome['pass'] else 1)
