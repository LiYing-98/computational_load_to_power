"""Round-trip observations to the query, target and interface ledgers without writing any fixtures."""
import contextlib,io,sys
from pathlib import Path
from unittest.mock import patch
R=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(R/'src'),str(R),str(R/'tests')]
import b_revision as br
import observations as ob, coverage3 as cov, lookup
from common3 import read,sha,save,out,Counter

def table(rows):
    return [{k:str(v) if v is not None else '' for k,v in r.items()} for r in rows]

files=['parameters/whole.csv','parameters/non_gpu.csv','evidence/observations.csv','results/step4_interface.csv']
def probe(key,case,changes,corrupt):
    a=br.example(case)
    a.update(changes)
    memo={}
    def emit(k,rows):memo[k]=table(rows)
    with patch.object(ob,'out',emit),contextlib.redirect_stdout(io.StringIO()):
        ob.materialize([a])
    whole,part,obs,link=[memo[p][0] for p in files]
    assert all(x['reference_id']==br.S for x in [whole,part,obs,link])
    for f in ['can_derive_B','can_connect_gpu','B_method','B_gap','can_use_N0','N0_W']:
        assert len({r[f]for r in (whole,part,obs,link)})==1,(key,f)
    assert part['B_b_W']==link['B_b_W']==obs['B_b_W']
    assert link['eligible']==link['can_connect_gpu']
    assert bool(link['interface_gap'])==(link['eligible']=='False')
    assert bool(part['B_gap'])==(part['can_derive_B']=='False')
    # An unexpected edit after derivation must be rejected by both consumers.
    part.update(corrupt)
    def source(k):
        items=read(k)
        if k in files:items+=memo[k]
        return items
    targets={}
    with patch.object(cov,'out',lambda k,r:targets.update({k:list(r)})),patch.object(cov,'read',source),contextlib.redirect_stdout(io.StringIO()):
        cov.build()
    c={x['target_id']:x for x in targets['parameters/coverage.csv']}
    assert len(c)==184
    z=c['CN12_B_b']
    # Explicit fixture database. The production loader intentionally rejects synthetic references.
    joined=lookup.by_reference([obs],[part])
    q=dict(reference_id=br.S,target='B_b',state=obs['state'],boundary=obs['N_port'],unit='node')
    ans,=lookup.query(q,db=joined)
    allowed=key in ('T1','T2','no_gpu_connection','derived_T2')
    connect=allowed and key!='no_gpu_connection'
    expected=310 if allowed else None
    v=lambda x:float(x) if x not in ('',None) else None
    assert (z['reliable_B'],z['can_connect_gpu'],v(z['formal_B_W']))==(allowed,connect,expected),(key,z['note'])
    assert (v(ans['mid_W']),ans['can_connect_gpu'])==(expected,connect),(key,ans)
    assert (c['CN12_N0']['value_kind']=='point')==(case=='strict_only')
    if not corrupt:
        assert v(link['B_b_W'])==expected and (link['eligible']=='True')==connect
        if not allowed and case!='only_T3':assert ans['missing']==part['B_gap'],(key,ans['missing'],part['B_gap'])
    else:
        assert z['note']==ans['missing'] and z['note']
    return dict(test=key,stage='模拟写后冲突，检查两端拒绝' if corrupt else '从来源到接口',formal_W=z['formal_B_W'],query_W=ans['mid_W'],connectable=connect,N0=c['CN12_N0']['value_kind'],reason=ans['missing'],passed=True)

def main():
    pre={f:sha(R/f)for f in files+['parameters/coverage.csv']}
    checks=[probe(k,k,{}, {})for k in ['T1','T2','no_gpu_connection','strict_only','seven_of_eight','different_window','different_state','foreign_meter','different_device','not_approved','P85','not_closed','only_T3','only_T4']]
    for k,x in [('estimate',dict(estimate='True')),('D_grade',dict(grade='D')),('unknown_grade',dict(grade='')),('non_W',dict(power_unit='kW')),('no_state',dict(state='')),('no_feeds',dict(complete_feeds='unknown')),('not_measured',dict(direct_measured='no')),('bad_port',dict(port='not_a_meter')),('derived_T2',dict(B_b_W=''))]:
        checks.append(probe(k,'T2' if k=='derived_T2' else 'T1',x,{}))
    for k,x in [('foreign_key',dict(reference_id='UNMATCHED')),('meter',dict(N_port='DC_input')),('model',dict(model='unrelated')),('cards',dict(cards='7')),('G_meter',dict(G_port='module')),('altered_pair',dict(G_b_W='401',B_b_W='309')),('stat',dict(statistic='P85')),('permission',dict(can_derive_B='False')),('unit',dict(power_unit='kW'))]:
        checks.append(probe('conflict_'+k,'T1',{},x))
    assert pre=={f:sha(R/f)for f in pre}
    old={x['target_id']:x for x in read('reproducibility/baseline/coverage.csv')}
    new={x['target_id']:x for x in read('parameters/coverage.csv')}
    assert len(old)==len(new)==184 and set(old)==set(new)
    assert Counter(x['target']for x in new.values())=={'N_b':60,'B_b':52,'N0':52,'S1':20}
    for k,t in new.items():
        for f in ('target','state','boundary','unit','grade','value_kind','reliable_B','reference_ids','parameter_ids'):
            assert old[k][f]==t[f],(k,f,old[k][f],t[f])
    z=lookup.database()
    assert len(z)==67 and not any(r['can_derive_B'] or r['can_connect_gpu'] or r['B_b_W'] or not r['B_gap'] for r in z)
    assert all(not x['formal_B_W'] and x['reliable_B']=='False' for x in new.values())
    assert all(x['eligible']=='False'and x['interface_gap']and not x['B_b_W']for x in read(files[-1]))
    assert all('synthetic'not in str(x).lower()for f in files for x in read(f))
    out('validation/revision_pipeline.csv',checks)
    save('validation/revision_pipeline.json',dict(result='PASS',cases=len(checks),restored=pre,targets=len(new),real_references=len(z)))
    print('PASS',len(checks),'pipeline probes, 184 target and 67 interface records restored')
if __name__=='__main__':main()
