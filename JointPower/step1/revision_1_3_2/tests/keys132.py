"""Stable physical-key projection adapted from task131, with retired fields removed."""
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
            'ratio_input_sha256','slots','limits','card_meter')}
        val['_error_present'] = bool(raw.get('error'))
        cards = val['_cards'] = Index()
        require('weights' not in raw and 'basis' not in raw,'legacy weights leaked')
        for slot, limit, card in zip(raw['slots'],raw['limits'],raw['card_meter'],strict=True):
            host,number=slot
            require(type(host) is str and type(number) is int and (host,number) not in cards,'duplicate slot')
            require([card['host_id'],card['slot']]==slot,'slot mapping')
            require([card['limit_W'],card['limit_source']]==limit,'limit mapping')
            cards[host,number]=dict(limit=limit,**{k:v for k,v in card.items() if k not in ('host_id','slot','limit_W','limit_source')})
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
                facility=facility,layout=layout,coverage_by_path=r['coverage_by_path'])


