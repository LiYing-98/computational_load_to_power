"""Synthetic topology regressions. No input is inserted into the evidence catalogue.

Run with --baseline once, against the isolated unmodified public snapshot, before
editing the ledger. Normal runs use the current module and write separate results.
"""
import argparse
import csv
import hashlib
import importlib.util
import json
import math
from pathlib import Path

R = Path(__file__).resolve().parents[1]
LEGACY = '94ba2aa601f7a0c3ca3daa97da4114d9a8fe4293f7bbed15c9a7bb7e2df526c4'
H = 'SYN-H1'
T = dict(host_id=H, domain='package', verified=True, installed_ids=[0, 1],
         aliases={'socket0': 0, 'socket1': 1, 'socket-1': 1, 'pkg-A': 0, 'CPU-A': 0, 'CPU-B': 1, '0': 0, '1': 1})
def cases():
    # Each expected result is pre-declared. Only the input dictionary reaches the ledger.
    def case(label, ids, target, **edits):
        sample = dict(socket_ids=ids, package_J=[15000, 18000], seconds=300, common_seconds=300,
                      verified_package=True, unresolved_reset=False, installed=2,
                      host_id=H, domain='package', topology=T)
        sample.update(edits)
        return label, sample, target
    yield case('distinct', ['socket0', 'socket1'], 110)
    yield case('same_socket_alias', ['socket1', 'socket-1'], None)
    yield case('proven_distinct_similar_names', ['socket1', 'socket-1'], 110,
               topology=dict(T, aliases={'socket1': 0, 'socket-1': 1}))
    yield case('numeric', [0, 1], 110)
    yield case('numeric_padded', ['000', '01'], 110)
    yield case('numeric_duplicate', ['0001', 1], None)
    yield case('numeric_fullwidth_duplicate', ['０１', 1], None)
    yield case('mixed_duplicate', ['socket-1', '001'], None)
    yield case('numeric_alias_crosswalk', [0, 1], None, topology=dict(T, aliases={'0': 1, '1': 1, 'B': 0}))
    yield case('numeric_not_mapped', [0, 1], None, topology=dict(T, aliases={'a': 0, 'b': 1}))
    yield case('prefix_distinct', ['pkg-A', 'CPU-B'], 110)
    yield case('prefix_duplicate', ['pkg-A', 'CPU-A'], None)
    yield case('same_suffix_distinct', ['pkg1', 'cpu1'], 110, topology=dict(T, aliases={'pkg1': 0, 'cpu1': 1}))
    yield case('named_zero_confirmed_distinct', ['socket01', 'socket1'], 110, topology=dict(T, aliases={'socket01': 0, 'socket1': 1}))
    yield case('unmapped_name', ['socket0', 'socket_1'], None)
    yield case('unknown_mapping', ['socket0', 'socket1'], None, topology=None)
    yield case('numeric_unverified', [0, 1], None, topology=None)
    yield case('unreviewed_topology', [0, 1], None, topology=dict(T, verified=False))
    yield case('string_verified', [0, 1], None, topology=dict(T, verified='True'))
    yield case('ambiguous_alias_key', ['0', '1'], None, topology=dict(T, aliases={'0': 0, '1': 1, '01': 0}))
    yield case('empty_alias_map', [0, 1], None, topology=dict(T, aliases={}))
    yield case('missing_host', [0, 1], None, host_id=None)
    yield case('unknown_host_even_if_same', [0, 1], None, host_id='unknown', topology=dict(T, host_id='unknown'))
    yield case('different_host', [0, 1], None, topology=dict(T, host_id='SYN-H2'))
    yield case('different_domain', [0, 1], None, topology=dict(T, domain='dram'))
    yield case('wrong_domain_even_if_same', [0, 1], None, domain='core', topology=dict(T, domain='core'))
    yield case('absent_domain', [0, 1], None, domain=None)
    yield case('unidentified_device', [0, 'unknown'], None)
    yield case('invalid_device', [1, False], None)
    yield case('incomplete_physical_list', [0, 1], None, topology=dict(T, installed_ids=[0]))
    yield case('duplicate_physical_id', [0, 1], None, topology=dict(T, installed_ids=['1', '01']))
    yield case('unresolved_physical_id', [0, 1], None, topology=dict(T, installed_ids=[0, 'unknown']))
    yield case('nonzero_physical_indices', [0, 1], 110, topology=dict(T, installed_ids=['11','07'], aliases={'0': 7,'1': '011'}))
    yield case('invalid_target', [0, 1], None, topology=dict(T, aliases={'0': 0, '1': 2}))
    yield case('unknown_target', [0, 1], None, topology=dict(T, aliases={'0': 0, '1': None}))
    yield case('missing_channel', [0], None, package_J=[15000])
    yield case('inventory_count_conflict', [0, 1], None, installed=3)
    yield case('extra_channel', [0, 1, 'socket-1'], None, package_J=[15000,18000,18000])
    yield case('two_independent_hosts_forbidden', ['SYN-H1:0', 'SYN-H2:1'], None)
    yield case('single_socket', ['pkg-A'], 50, installed=1, package_J=[15000], topology=dict(T, installed_ids=[3], aliases={'pkg-A': 3}))
    yield case('possible_child_not_a_package', ['socket0', 'core1'], None)
    yield case('same_energy_independent', ['CPU-A','CPU-B'], 100, package_J=[15000,15000])
    yield case('malformed_inventory', [0, 1], None, topology=dict(T, installed_ids='01'))
    yield case('nonmapping_topology', [0, 1], None, topology=[])
    yield case('alias_map_not_dictionary', [0, 1], None, topology=dict(T, aliases=['0', '1']))
    # Explicit anti-bypass checks for legacy unnamed-host APIs and test fixtures.
    yield case('socket_names_without_context', ['socket1', 'socket-1'], None,
               topology=None, host_id=None, domain=None)
    yield case('fixture_names_without_context', ['a', 'b'], None,
               topology=None, host_id=None, domain=None)
    yield case('fixture_names_same_socket', ['a', 'b'], None,
               topology=dict(T, aliases={'a': 0, 'b': 0}))
    yield case('fixture_names_proven_distinct', ['a', 'b'], 110,
               topology=dict(T, aliases={'a': 0, 'b': 1}))

def evaluate(m, old):
    rows=[]
    def check(label, fn, evidence, target, output):
        ok = output is None if target is None else type(output) in (float,int) and math.isclose(output,target,rel_tol=0,abs_tol=1e-6)
        rows.append(dict(id='B2_'+label+'_'+fn,version='b4a9213' if old else 'revised',
                         inputs=json.dumps(evidence,ensure_ascii=False,sort_keys=True,separators=(',',':')),
                         expected=json.dumps(target),actual=json.dumps(output),tolerance=1e-6,passed=ok))
    for label,d,target in cases():
        # Baseline accepted additional d fields but did not use them. For series
        # use the function signature actually available at the time.
        res=m.energy(d)
        check(label,'energy_W',d,target,res['cpu_W'])
        meta={k:d[k]for k in ('host_id','domain','topology')}
        series={k:[(0,0,None),(300,j,'valid')] for k,j in zip(d['socket_ids'],d['package_J'],strict=True)}
        assert len(series)==len(d['socket_ids'])
        out=m.common_energy(series,d['installed'],300,**({} if old else meta))
        check(label,'series_W',d,target,None if out is None else out['cpu_W'])
    for label,d,w in [('cpu_no_context',['socket1','socket-1'],None),('numeric_no_context',['0','1'],None)]:
        ids=m.devices(d)
        check(label,'devices',d,w,len(ids) if ids else None)
    check('GPU_preserved','gpu_total',{'cards':['GPU-0','GPU-1'],'W':[70,160]},230,
          m.gpu_total(['GPU-0','GPU-1'],{'GPU-0':70,'GPU-1':160}))
    d=dict(host_ids=['SYN-H1','SYN-H1'],tasks=['A','B'],base_by_host_W={'SYN-H1':100})
    check('shared_preserved','shared',d,100,m.shared(d)['base_total_W'])
    return rows
def run(old):
    source=(R/'.runtime/revision_before/public' if old else R)/'src/ledger4.py'
    digest=hashlib.sha256(source.read_bytes()).hexdigest()
    if old:assert digest==LEGACY
    spec=importlib.util.spec_from_file_location('isolated_ledger',source)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    rows=evaluate(m,old)
    for r in rows:r['ledger_sha256']=digest
    failed=[x['id'] for x in rows if not x['passed']]
    assert len({x['id']for x in rows})==len(rows)
    if old:
        assert 'B2_same_socket_alias_energy_W' in failed and 'B2_same_socket_alias_series_W' in failed
    output=R/'revision'/('b2_baseline.csv' if old else 'b2_results.csv')
    output.parent.mkdir(exist_ok=True)
    with output.open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader();w.writerows(rows)
    print(output.name,len(rows),'passed',len(rows)-len(failed),'differences',len(failed))
    if not old and failed:raise AssertionError(failed)
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Do not use -O')
    args=argparse.ArgumentParser()
    args.add_argument('--baseline',action='store_true')
    run(args.parse_args().baseline)
