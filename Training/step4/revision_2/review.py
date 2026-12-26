"""Offline check for this public snapshot only. Standard library, Python 3.10+."""
import csv, hashlib, json, math, sys, statistics
from collections import Counter,defaultdict
from fractions import Fraction
from pathlib import Path
V=Path(__file__).resolve().parent
def read(p):
    with (V/p).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def keyed(p):
    rows=read(p); d={r['path']:r for r in rows}
    assert len(d)==len(rows)
    return d
def check():
    if not __debug__:raise RuntimeError("Please enable assertions")
    m=keyed('PUBLIC_MANIFEST.csv')
    assert len(m)==900
    for n,z in m.items():
        p=V/n
        assert p.resolve().is_relative_to(V) and not p.is_symlink(),n
        b=p.read_bytes()
        assert len(b)==int(z['bytes']) and hashlib.sha256(b).hexdigest()==z['sha256'],n
    old=keyed('web/local_outputs.csv'); cur=keyed('audit/outputs.csv');scope=keyed('PUBLIC_SCOPE.csv')
    assert set(old)==set(cur) and set(scope)==set(old)|{'audit/outputs.csv'} and len(scope)==889
    assert m['web/local_outputs.csv']['sha256']=='a194749f8cff7bc180da7a45d1a6ef4e89bb26049b9ae75ea18135c575c82ad0'
    changed=set()
    for n,row in scope.items():
        for k in ('bytes','sha256'):
            assert row['public_'+k]==m[n][k]
            if n in old:
                assert old[n][k]==row['local_'+k] and cur[n][k]==m[n][k]
            else:assert row['local_'+k]==m['web/local_outputs.csv'][k]
        if row['public_sha256']!=row['local_sha256']:changed.add(n)
    assert changed=={'README.md','audit/protected.csv','audit/outputs.csv'}
    assert len(read('audit/protected.csv'))==4583
    for z in read('audit/compare.csv'):
        assert z['formal_sha256']==z['replay_sha256']==scope[z['path']]['local_sha256']
    for src,dest,k,v in [('selection','changed','changed','1'),('cohorts','scores','weighting','job'),
                          ('cases','cases44','version','corrected'),('paired_jobs','jobs11','common11','1'),
                          ('reg/annual','annual','calendar','2027')]:
        assert [r for r in read('results/'+src+'.csv') if r[k]==v]==read('web/'+dest+'.csv'),dest
    candidates=defaultdict(list)
    for z in read('results/m/history.csv'):
        candidates[z['split_id']].append((Fraction(z['source_W_card'])*4,z['donor']))
    selections=read('results/selection.csv')
    assert len(selections)==50 and len(candidates)==36 and len(read('web/changed.csv'))==7
    for z in selections:
        a=candidates.get(z['split_id'],[])
        assert len(a)==int(z['n_candidates']) and all(t[1]!=z['run_id'] for t in a)
        if not a:
            assert not z['corrected_rep']
            continue
        med=statistics.median([p for p,n in a])
        mn=min(abs(p-med) for p,n in a)
        best=sorted(n for p,n in a if abs(p-med)==mn)
        assert best==z['tied_ids'].split('|') and best[0]==z['corrected_rep']
    def wid(z):return tuple(z[f] for f in ('protocol','run_id','origin_s','start_s','end_s'))
    ws=read('web/windows.csv');w={wid(z):z for z in ws}
    assert len(w)==len(ws)==352
    windows=defaultdict(list)
    for z in ws:windows[(z['protocol'],z['run_id'])].append(z)
    seen=set()
    for z in read('results/paired_windows.csv'):
        if z['eligible']!='1':continue
        k=wid(z);q=w[k];key=(k,z['method'])
        assert key not in seen
        seen.add(key)
        for f in ('cards','actual_W4','valid_s'):assert q[f]==z[f]
        for v in ('frozen','corrected'):
            assert q[v+'_'+z['method']+'_W4']==z[v+'_pred_W4']
            if z['method']=='blocks':assert q[v+'_rep']==z[v+'_rep']
    assert len(seen)==1056
    data=defaultdict(dict)
    for z in read('results/paired_jobs.csv'):
        a=windows[(z['protocol'],z['run_id'])]
        secs=math.fsum(float(t['valid_s']) for t in a)
        assert int(z['n_windows'])==len(a) and abs(secs-float(z['valid_s']))<=1e-6
        for v in ('frozen','corrected'):
            col=v+'_'+z['method']+'_W4'
            integral=math.fsum(abs(float(t['actual_W4'])-float(t[col]))*float(t['valid_s']) for t in a)
            mae=integral/secs
            assert abs(mae-float(z[v+'_mae_W4']))<=1e-5
            assert abs(integral*int(z['cards'])/14400000-float(z[v+'_group_abs_kWh']))<=1e-9
            groups=['prior11'] if z['protocol']=='prior' else ['same25']+(['same11'] if z['common11']=='1' else [])
            for g in groups:data[v,g,z['method']][z['run_id']]=mae
    def avg(v,g,m):return statistics.mean(data[v,g,m].values())
    for z in read('web/scores.csv'):
        v,g,method=z['rule'],z['cohort'],z['method']
        assert len(data[v,g,method])==int(z['n_jobs']) and abs(avg(v,g,method)-float(z['mae_W4']))<1e-5
        gain=[data[v,g,'matched'][n]-data[v,g,'blocks'][n] for n in data[v,g,method]]
        assert sum(x>1e-5 for x in gain)==int(z['wins'])
        assert abs(statistics.mean(gain)-float(z['matched_minus_blocks_W4']))<=1e-5
    tests=read('web/cases44.csv'); reg=read('results/regression.csv')
    assert Counter(z['family'] for z in tests)=={'M':8,'I':28,'B':8} and all(z['verdict']=='PASS' for z in tests)
    assert len(reg)==5510 and all(z['status']=='PASS' for z in reg)
    assert {z['task']:z['status'] for z in read('audit/acceptance.csv')}==dict.fromkeys(['M','I','B','REG'],'PASS')
    print(json.dumps(dict(status='PASS',public_files=len(m)+1,formal=889,identical=889-len(changed),
          selections=len(selections),protocol_windows=len(w),cases=len(tests),regression=len(reg),
          prior_minus_same_blocks_W4={v:avg(v,'prior11','blocks')-avg(v,'same11','blocks') for v in ('frozen','corrected')}),indent=2))
if __name__=='__main__':check()
