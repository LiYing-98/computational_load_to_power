"""Offline check of the two external receipts and the original synthetic interface examples.
Uses only the Python standard library. Never fits, infers from a model or rebuilds a table.
"""
from collections import Counter
from pathlib import Path
import csv
import hashlib
import json
import sys

V=Path(__file__).resolve().parent
R=V.parent
sys.path.insert(0,str(R/'src'))
from engine6 import solve


def records(file):
    return [json.loads(s) for s in file.read_text('utf-8-sig').splitlines() if s.strip()]


def check():
    if not __debug__:
        raise ValueError('Run without -O')
    before=V/'before'
    fixed=V/'fixed'
    assert (before/'inputs.jsonl').read_bytes()==(fixed/'inputs.jsonl').read_bytes()
    inputs=records(fixed/'inputs.jsonl')
    old=records(before/'cross.jsonl')
    new=records(fixed/'cross.jsonl')
    assert len(inputs)==len(new)==len(old)==len({r['case_id'] for r in inputs})==30
    assert sum(bool(r['issues']) for r in old[:10])==4 and sum(bool(r['issues']) for r in old[10:])==11
    for d,group in [(before,old),(fixed,new)]:
        assert [r['batch'] for r in group]==records(d/'batch.jsonl')
        for r,q in zip(group,inputs,strict=True):
            assert r['agree'] and r['single']==r['batch']==r['memory']
            z=r['single']
            assert z['case_id']==r['code']==q['case_id']
            assert all(z[k] is False for k in ('formal','observed_event','independently_validated'))
            assert all(z[k] is None for k in ('guaranteed_cut_W','delay_s','recovery_s','transition_Wh'))
    data=[]
    for i,(a,b,q) in enumerate(zip(old,new,inputs,strict=True)):
        key=b['code']
        u,z=a['single'],b['single']
        assert a['expected']==b['expected'] and not b['issues']
        assert solve(q)==z
        if a['issues']:
            assert u['status']=='scenario' and z['status']=='rejected'
        else:
            assert u==z,key
        if z['status']=='rejected':
            assert z['reason'].strip()
            assert not any(v is not None and k.endswith(('_W','_kW','_Wh','_MWh')) for k,v in z.items())
        data.append(dict(group='review10' if i<10 else 'variants20',case_id=key,op=q['op'],
                         expected=b['expected']['status'],before=u['status'],after=z['status'],
                         before_N_W=u.get('N_W'),before_N_lo_W=u.get('N_lo_W'),before_N_hi_W=u.get('N_hi_W'),
                         before_fleet_kW=u.get('fleet_kW'),after_N_W=z.get('N_W'),
                         after_N_lo_W=z.get('N_lo_W'),after_N_hi_W=z.get('N_hi_W'),
                         after_fleet_kW=z.get('fleet_kW'),after_G_W=z.get('G_W'),after_on_kW=z.get('on_kW'),
                         after_on_MWh=z.get('on_MWh'),after_energy_MWh=z.get('energy_MWh'),
                         changed=u!=z,entries_agree=b['agree'],reason=z['reason']))
    examples=records(R/'examples/queries.jsonl')
    responses=records(R/'examples/responses.jsonl')
    matched=[]
    for q,r in zip(examples,responses,strict=True):
        assert q['case_id']==r['case_id']
        if q['op']=='scale' or 'calibration' in q:
            assert 'anchor' not in q and solve(q)==r,q['case_id']
            matched.append(q['case_id'])
    assert len(matched)==5
    prior=V/'manifest61.csv'
    assert hashlib.sha256(prior.read_bytes()).hexdigest()=='d6f0e58ac5f38b1db6c31e59ea58a81b367c0b4290bc337cddc3f096c9c55faf'
    with prior.open(encoding='utf-8-sig',newline='') as f:
        entries=list(csv.DictReader(f))
    changed=[r['path'] for r in entries if hashlib.sha256((R/r['path']).read_bytes()).hexdigest()!=r['sha256']]
    assert sorted(changed)==['README.md','audit/engine.md','src/engine6.py']
    print(json.dumps(dict(status='PASS',cases=len(new),changed=sum(r['changed'] for r in data),
                          unchanged=sum(not r['changed'] for r in data),
                          states=Counter(r['after'] for r in data),examples=matched,
                          existing_edits=changed,unchanged_original_files=len(entries)-len(changed))))
    return data


if __name__=='__main__':
    if len(sys.argv)!=1:
        raise SystemExit('No arguments expected')
    expected=check()
    with (V/'comparison.csv').open(encoding='utf-8-sig',newline='') as f:
        assert list(csv.DictReader(f))==[{k:'' if v is None else str(v) for k,v in r.items()} for r in expected]
