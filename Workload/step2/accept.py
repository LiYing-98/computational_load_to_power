"""Reproduce, re-read from disk and audit the delivered research cases."""
import sys
sys.dont_write_bytecode=True
import argparse,contextlib,traceback,time
from engine.base import *
from engine.driver import plan,digests

def run(bundle):
    if not __debug__:raise ValueError('Do not run tests with -O')
    audit=ROOT/'audit'
    scenes={}; proof=[]
    for key,hours in [('C72',72),('template',None),('B',None),('A',None)]:
        config=ROOT/'configs'/(key+'.json')
        inp=load(config)
        name='C' if hours else key
        out=output_path(inp.get('output','results/'+inp['scenario_id']))
        if not out.exists():plan(config,bundle,test_hours=hours)
        first=digests(out)
        assert plan(config,bundle,test_hours=hours)==out
        second=digests(out)
        assert first==second,(key,[p for p in first.keys()|second.keys() if first.get(p)!=second.get(p)])
        proof.extend(dict(case=name,path=k,before=v,reproduced=second[k],same=True) for k,v in first.items())
        scenes[name]=out
    table(audit/'repeatability.csv',proof)
    from checks.controls import controls
    from checks.reconcile import check_scene
    ref=load(ROOT/'source/checks/acceptance_reference.json')
    checks=[('controls',controls(bundle),'controls.csv')]
    daily=scenes['C'].name+'/daily_checks.csv'
    checks.append(('daily',len(list(read_csv(audit/daily))),daily))
    for k,root in scenes.items():
        print('validating',k,flush=True)
        checks.append((k,check_scene(root,audit/root.name,bundle,k,ref),root.name+'/acceptance.csv'))
    from checks.cohorts import verify
    for k,root in scenes.items():
        checks.append((k+'_cohorts',verify(root,audit/root.name),root.name+'/cohorts.csv'))
    rows=[]
    for k,n,p in checks:
        detail=list(read_csv(audit/p))
        assert n==len(detail) and all(v['status']=='通过' for v in detail),p
        rows.append(dict(suite=k,passed=n,failed=0,evidence=p))
    table(audit/'validation_summary.csv',rows)
    from engine.figures import render
    render(ROOT)
    print('validated',rows,flush=True)
    return dict(passed=sum(v['passed'] for v in rows),failed=0,verified_files=len(proof),
       site_read=load(audit/scenes['C'].name/'jp_reader.json')['reader_ok'],power_binding='pending',
       annual_power='out_of_scope',review='pending')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle',type=Path,default=BUNDLE)
    args=parser.parse_args()
    logs=ROOT/'logs';logs.mkdir(exist_ok=True)
    start=time.perf_counter()
    status=ROOT/'audit/run_status.json'
    status.parent.mkdir(exist_ok=True)
    print('Log:',logs/'accept.log',flush=True)
    stamp0=datetime.now(TZ).isoformat(timespec='seconds')
    save(status,dict(status='running',start=stamp0))
    with (logs/'accept.log').open('w',encoding='utf8',buffering=1) as log,contextlib.redirect_stdout(log):
        try:
            print('start',stamp0,'python',sys.version)
            result=run(args.bundle.resolve())
        except BaseException as e:
            traceback.print_exc(file=log)
            save(status,dict(status='failed',start=stamp0,reason=str(e)))
            raise
        result.update(status='passed',start=stamp0,end=datetime.now(TZ).isoformat(timespec='seconds'),seconds=round(time.perf_counter()-start,3))
        save(status,result)
    print(result)
