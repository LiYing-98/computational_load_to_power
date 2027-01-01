"""Non-destructive generation-gate probes on an isolated revision copy.
Usage: python -B evidence_counterexample.py path/to/JointPower/step2/revision
Requires originals for judge.py and corecheck.py only. Does not alter any original, 
and does not test bypassing the independently archived package manifest.
"""
import sys, subprocess, json, tempfile, hashlib, shutil, csv
from pathlib import Path
def read(p):return json.loads(p.read_bytes())
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=1),'utf8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def call(p,script,*args,ok=True):
    x=subprocess.run([sys.executable,'-I','-S','-B','-X','utf8','tests/'+script+'.py',*args],capture_output=True,text=True,cwd=p)
    if (x.returncode==0)!=ok:raise ValueError(str(x.args)+' '+x.stderr[:1200]+' '+x.stdout[:180])
    return dict(command=[script,*args],exit=x.returncode,stdout=x.stdout.strip(),stderr=x.stderr.strip().replace(str(p),'COPY')[:220])
def main(src,tmp):
    protected=['audit/core/user_cases.json','audit/core/check.json','audit/tests.json','acceptance_matrix.csv','acceptance.json','audit/test_plan.json']
    h={p:sha(src/p)for p in protected}
    # Copy files only. Never use symlinks or hard links.
    m=read(src/'manifest.json')['files']
    for rel,row in m.items():
        if rel.startswith('results/') and rel.split('/')[-1] not in {'quarter.csv','summary.json','effective.json','static.json','seal.json','complete.json','binding.json','training.json','timing_0.json','259200.json','31536000.json','31622400.json'}:continue
        if rel.endswith('/quarter.csv') and rel!='results/C/compat750/quarter.csv':continue
        if not (src/rel).is_file():continue
        if rel.startswith('audit/biz/') and rel.split('/')[-1]!='check.json' and rel not in ('audit/biz/binding.json','audit/biz/optional.json'):continue
        q=tmp/rel;q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src/rel,q)
    core=tmp/'audit/core/user_cases.json';matches=read(core)
    by_id={x['id']:x for x in matches}
    cpu=by_id['user.CPU'];base=by_id['user.reference'];second=read(tmp/'audit/core/user.json')['CPU']
    assert cpu['actual']==second and abs(second['server']-base['actual']['server']-.08)<1e-9
    summary={}
    summary['pristine']=[call(tmp,'corecheck'),call(tmp,'judge')]
    pristine={p:sha(tmp/p) for p in protected}
    assert pristine==h
    # Even before deriving reports, the two real summaries should agree on the CPU reading.
    users=tmp/'audit/core/user.json'
    live=read(users);original=users.read_bytes()
    assert live['CPU']==cpu['actual']
    live['CPU']['infer_cpu']=live['reference']['infer_cpu']
    live['CPU']['server']=live['reference']['server']
    save(users,live)
    summary['disagreeing_user_reports']=dict(expected_server=cpu['actual']['server'],changed_server=live['CPU']['server'],
                    without_regenerating=[call(tmp,'corecheck'),call(tmp,'judge')])
    users.write_bytes(original)
    for key in ('actual_only','exit_only','missing_actual'):
        work=read(src/'audit/core/user_cases.json')
        x=next(v for v in work if v['id']=='user.CPU')
        if key=='actual_only':
            x['actual']['server']=base['actual']['server']
            x['actual']['infer_cpu']=base['actual']['infer_cpu']
        if key=='exit_only':x['exit']=1
        if key=='missing_actual':x['actual']=None
        save(core,work)
        # Validation-only mode with original receipt correctly catches the mismatch.
        existing=call(tmp,'corecheck',ok=False)
        prim=[call(tmp,'corecheck','--record'),call(tmp,'judge','--record')]
        replay=[call(tmp,'corecheck'),call(tmp,'judge')]
        test=read(tmp/'audit/tests.json')['R3.16/core.user.CPU']
        summary[key]=dict(original_expected_delta_kW=.08,independent_user_cpu_kW=second['infer_cpu'],independent_server_kW=second['server'],status=test['status'],exit=test['exit'],actual=test['actual'],existing_verification=existing,record=prim,replay=replay)
    assert h=={p:sha(src/p)for p in protected}
    assert sha(tmp/'audit/test_plan.json')==h['audit/test_plan.json']
    print(json.dumps(dict(scope='generation gate only, pre-manifest isolated real receipts, no changes to original archive',summary=summary,source_sha256=h),indent=1,ensure_ascii=False))
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:main(Path(sys.argv[1]).resolve(),Path(d))
