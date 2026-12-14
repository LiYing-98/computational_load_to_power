"""Isolated table reproduction from fixed A/D, excluding charts. No parameter changes."""
from common import *
import sys,subprocess as sp,tempfile,shutil
def rebuild():
    import association as c,simplify as e
    e.register()
    x,t=c.compute()
    t['condition_influence']=c.influence(x)
    t['field_dictionary']=c.dictionary(x,t)
    x.to_parquet(C/'scan_points.parquet',index=False)
    for k,v in t.items():csv(v,C/(k+'.csv'))
    e.forecast()
    e.score()
def check():
    with tempfile.TemporaryDirectory(dir=R/'.runtime',prefix='ce_replica_') as tmp:
        b=Path(tmp)
        for base in [P,A,C,D,E,R/'scripts',E/'parameters',E/'splits',D/'multiscale_profiles']:
            (b/base.relative_to(R)).mkdir(parents=True,exist_ok=True)
        files=[A/k for k in ['design.csv','measurement_gate.json','cohort_manifest.json','window_power.parquet','run_master.parquet']]
        files.extend([D/'multiscale_profiles/paired.parquet',*P.glob('*.json')])
        files.extend([R/'scripts'/s for s in ['common.py','association.py','simplify.py','replay_ce.py']])
        for p in files:shutil.copy2(p,b/p.relative_to(R))
        cp=sp.run([sys.executable,'-B','-X','utf8','scripts/replay_ce.py','--replica'],cwd=b,check=True,capture_output=True,text=True)
        checks={}
        for stage in [C,E]:
            for p in sorted((b/stage.name).rglob('*')):
                if not p.is_file():continue
                key=p.relative_to(b).as_posix()
                here=sha(R/key);there=sha(p)
                if here!=there:
                    if p.suffix=='.json':
                        x,y=read(p),read(R/key)
                        for v,origin in [(x,b),(y,R)]:
                            for k in ['frozen_utc','prediction_frozen_utc','earliest_registration']:v.pop(k,None)
                            for k in list(v.get('sha256',{})):
                                assert sha(origin/k)==v['sha256'][k],k
                                if k.endswith(('candidate_registry.json','candidate_lock.json','training_parameters.json','prediction_receipt.json')):del v['sha256'][k]
                        assert x==y,key
                    elif p.suffix=='.csv':pd.testing.assert_frame_equal(pd.read_csv(p),pd.read_csv(R/key))
                    else:pd.testing.assert_frame_equal(pd.read_parquet(p),pd.read_parquet(R/key))
                checks[key]=dict(original=here,rebuilt=there,match='byte' if here==there else 'semantic')
        save(REP/'replay_ce.json',dict(scope='Isolated C numerical outputs and E registration, fitting, predictions and scores. Uses fixed A data, D paired profiles and original settings. Excludes publication, verdict and images. Semantic comparison ignores receipt times and hashes of time-bearing receipts.',utc=now(),checks=checks,stdout=cp.stdout))
        print(len(checks),sum(v['match']=='byte' for v in checks.values()),flush=True)
if __name__=='__main__':
    if '--replica' in sys.argv:
        assert R.name.startswith('ce_replica_') and R.parent.name=='.runtime'
        rebuild()
    else:
        try:check()
        except sp.CalledProcessError as ex:print(ex.stdout,ex.stderr);raise
