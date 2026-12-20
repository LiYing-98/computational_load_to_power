"""CN12 mutation tests. All injected records, lookups and generated tables remain in memory."""
from pathlib import Path
import contextlib, sys, csv, io, json
from unittest.mock import patch
R=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(R/'src'),str(R)]
from common3 import read,out,save
import coverage3,lookup
S='SYNTHETIC_CN12_SYNC'
cases=['T1','T2','seven_of_eight','different_window','different_state','foreign_meter','wrong_port',
       'different_device','not_approved','P85','not_closed','bad_join','only_T3','only_T4',
       'duplicate_family','formal_and_estimate','no_gpu_connection','strict_only','withdraw']
qualified={'T1','T2','duplicate_family','formal_and_estimate','no_gpu_connection'}

def example(case):
    a=next(x for x in read('evidence/observations.csv') if x['reference_id']=='S11')
    t2=case=='T2'
    a.update(reference_id=S,synthetic='True',source_id='TestOnly',family='TestOnly',physical_config='TestOnly',
             statistic='mean' if t2 else 'aligned_mean',B_method='T2' if t2 else 'T1',G_port='board',
             complete_feeds='yes',G_b_source='same_equipment',G_state='reported_idle',G_cards='8',
             window='mean_same_weights' if t2 else 'aligned_intervals',B_b_W='310',G_b_W='400',
             can_derive_B='True',can_connect_gpu='True',B_gap='',B_summary_W='',N0_W='',can_use_N0='False')
    if case in ('seven_of_eight','strict_only'):a['G_cards']='7'
    if case=='different_window':a['window']='no_overlap'
    if case=='different_state':a['G_state']='S1'
    if case=='foreign_meter':a['G_port']='total_system'
    if case=='different_device':a['G_b_source']='external'
    if case=='not_approved':a['can_derive_B']='False'
    if case=='P85':a['statistic']='P85'
    if case=='not_closed':a['B_b_W']='311'
    if case=='only_T3':a.update(B_method='T3',B_summary_W='310',B_b_W='',can_derive_B='False',can_connect_gpu='False')
    if case=='only_T4':a.update(B_method='T5',G_b_W='',B_b_W='',can_derive_B='False',can_connect_gpu='False')
    if case=='no_gpu_connection':a['can_connect_gpu']='False'
    if case=='strict_only':
        a.update({f:'yes' for f in lookup.STRICT_FACTS})
        a.update(confirmed_state='S0',can_use_N0='True',N0_W='710')
    return a

def run(case):
    paths=['parameters/whole.csv','parameters/non_gpu.csv','parameters/estimates.csv',
           'scope/targets_v1.csv','scope/scope_v1.csv','evidence/seed_review.csv']
    data={k:read(k)for k in paths}
    a=example(case)
    if case!='withdraw':
        for i in range(2 if case=='duplicate_family'else 1):
            x=dict(a,reference_id=S+('_DUP'if i else ''))
            data[paths[0]].append(x)
            b=dict(x,grade='A',power_unit='W',evidence_type='同步推导')
            if case=='wrong_port':b.update(N_port='DC_input')
            if case=='bad_join':b.update(reference_id='NO_SUCH_OBSERVATION')
            data[paths[1]].append(b)
    if case in ('only_T4','formal_and_estimate'):
        data[paths[2]].append(dict(reference_id=S,seed_id='CN12',target='B_b',state='reported_idle',
            boundary='AC_input',grade='C',mid_W='333',value_kind='point',parameter_id='EXTERNAL_ONLY',
            B_method='T4',evidence_type='异源假设',unit='W/node'))
    dest={}
    def record(p,rows):
        dest[p]=[dict(row) for row in rows]
    with patch.object(coverage3,'out',record),patch.object(coverage3,'read',side_effect=data.__getitem__),contextlib.redirect_stdout(io.StringIO()):
        coverage3.build()
    t=dest['parameters/coverage.csv'];k={x['target_id']:x for x in t}
    z=k['CN12_B_b'];v=k['CN12_N_b'];n=k['CN12_N0']
    count=sum(x['reliable_B'] for x in t if x['target']=='B_b')
    # Also exercise the lookup with the same isolated joined fields when the key is present.
    if case in ('bad_join','wrong_port','withdraw'):point=''
    else:
        q=dict(reference_id=S,target='B_b',state='reported_idle',boundary='AC_input',unit='node')
        point=lookup.query(q,db=[a])[0]['mid_W']
    return dict(test=case,targets=len(t),Nb=v['value_kind'],N0=n['value_kind'],reliable_B=int(z['reliable_B']),
        total_B=count,kind=z['value_kind'],grade=z['grade'],can_connect_gpu=int(z.get('can_connect_gpu',False)),
        lookup_B_W=point,formal_value=z.get('formal_B_W',''),estimated_ids=z.get('conditional_ids',''),
        reference_count=len(z['reference_ids'].split()),explanation=z['note'])
def main():
    rows=[run(k) for k in cases]
    if '--record-before' in sys.argv:
        from hashlib import sha256
        base=R/'reproducibility/baseline/public_manifest.csv'
        old=next(x['sha256']for x in read(base)if x['path']=='src/coverage3.py')
        assert sha256((R/'src/coverage3.py').read_bytes()).hexdigest()==old
        f='reproducibility/baseline/b_before.csv'
        assert not (R/f).exists()
        out(f,rows);print(rows[0],rows[1]);return
    before={r['test']:r for r in read('reproducibility/baseline/b_before.csv')}
    assert before['T1']['Nb']=='point'and before['T1']['reliable_B']=='0'
    for r in rows:
        k=r['test'];ok=k in qualified
        expected=dict(targets=184,Nb='point',N0='point'if k=='strict_only'else'missing',reliable_B=int(ok),
                      total_B=int(ok),kind='point'if ok or k=='only_T4'else'missing',
                      grade='A'if ok else'C'if k=='only_T4'else'D',can_connect_gpu=int(ok and k!='no_gpu_connection'),
                      lookup_B_W='310'if ok else'',formal_value='310'if ok else'',
                      estimated_ids='EXTERNAL_ONLY'if k in ('formal_and_estimate','only_T4')else'',
                      reference_count=int(ok or k=='only_T4'))
        diff=[f for f,v in expected.items()if str(r[f])!=str(v)]
        r.update(before_B=before[k]['reliable_B'],before_lookup_W=before[k]['lookup_B_W'],expected=json.dumps(expected,ensure_ascii=False),tolerance=0,mismatch=','.join(diff),passed=not diff)
    out('validation/b_revision.csv',rows)
    bad=[(r['test'],r['mismatch'])for r in rows if not r['passed']]
    save('validation/b_revision.json',dict(status='FAIL'if bad else'PASS',cases=len(rows),mismatches=bad))
    assert not bad,bad
    print('CN12',len(rows),'PASS')
if __name__=='__main__':main()
