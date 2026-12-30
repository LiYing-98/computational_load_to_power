"""One entry point for the entire read-only-model regression. Never imports the builder."""
from concurrent.futures import ThreadPoolExecutor
import os
import subprocess
import sys
import time
import traceback

from .core import HERE,ROOT,REPO,E,FIT,LEVELS,read,save,check,sha,utc,original_inventory,status

LOG=E/'validation'
REPLAY=E/'replay'
def worker(command):
    env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    arguments=[sys.executable,'-B','-X','utf8','-m','step8.revision_2.pure',*command.split()]
    run=subprocess.run(arguments,cwd=REPO,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8')
    name=command.replace(' ','_')
    log=run.stdout.replace(str(REPO),'<repo>')
    (LOG/(name+'.log')).write_text(log,encoding='utf8')
    print(command, 'PASS' if run.returncode==0 else 'FAIL',flush=True)
    if run.returncode:
        raise RuntimeError(command+'\n'+log[-2400:])


def model_state():
    return {p.relative_to(HERE).as_posix():sha(p) for p in sorted((HERE/'model').rglob('*')) if p.is_file()}


def run():
    LOG.mkdir(parents=True,exist_ok=True)
    report=E/'acceptance.json'
    start=utc()
    save(report,dict(status='RUNNING',started_at=start))
    errors={}
    stages={}
    def record(cmd,callback):
        try:
            result=callback()
            stages[cmd]='PASS'
            return result
        except Exception:
            stages[cmd]='FAIL'
            errors[cmd]=traceback.format_exc().replace(str(REPO),'<repo>')
    def parallel(commands):
        with ThreadPoolExecutor(3) as pool:
            jobs={cmd:pool.submit(worker,cmd) for cmd in commands}
            for cmd,job in jobs.items():
                record(cmd,job.result)
    before=model_state()
    fingerprint=sha(HERE/'pins.json')
    parallel(['replay '+level for level in LEVELS])
    if not errors:
        record('seal',lambda:worker('replay seal'))
    if 'seal' in stages and stages['seal']=='PASS':
        parallel(['independent','scale','input_tests'])
        if stages['scale']=='PASS':
            record('dependency',lambda:worker('dependency'))
        if stages['scale']=='PASS' and stages['independent']=='PASS':
            record('accuracy',lambda:worker('accuracy'))
    else:
        parallel(['input_tests','scale'])
    def audit():
        check(all(stages.get(key)=='PASS' for key in ('independent','accuracy','scale','input_tests','seal','dependency')),'incomplete regression')
        check(read(E/'issues/dependency/after.json')['unaffected_bindings']==11,'missing-artifact isolation')
        replay=read(REPLAY/'seal.json')
        for k,h in replay['files'].items():
            check(sha(REPLAY/k)==h,'prediction seal mismatch '+k)
        checks=read(E/'input/summary.json')
        independent=read(E/'independent/status.json')
        scores=read(HERE/'analysis/receipt.json')
        check([obj['status'] for obj in (checks,independent,scores)]==['PASS']*3,'worker failure')
        check([independent[k] for k in ['old_rows','unchanged_rows','l3_g_rows','new_rows','new_fit_count']]==
              [596,489,107,596,0],'replay counts')
        for k,h in scores['files'].items():
            check(sha(HERE/k)==h,'score report mismatch '+k)
        check(scores['g_sha256']==sha(FIT/'full_fit/model_pipeline.joblib'),'different G model scored')
        check(checks['original_tests']==8 and checks['old_counterexamples']==3,'test count')
        freeze=read(HERE/'model/freeze.json')
        check(freeze['attempts']==25 and freeze['failed_or_interrupted']==0 and
              read(E/'reuse.json')['new_fits']==0,'fit accounting')
        check(len(read(E/'alternating.json'))==6,'alternate')
        return dict(fit=freeze,inputs=checks['totals'],old_tests=checks['original_tests'],
            added_counterexamples=checks['old_counterexamples'],replay=independent['levels'],
            original_rows=596,new_rows=596,identical_binding_rows=489,new_g_rows=107,
            candidate=independent['selected_candidate_id'],rf_audit=independent['rf_leaf_audit'],
            scale_large=18,scale_additional=4,engineering='PASS',accuracy=scores['metrics'])
    checked=record('joint_checks',audit)
    def integrity():
        old=read(E/'original_sha256.json')
        now=original_inventory()
        diff=[k for k in set(old)|set(now) if old.get(k)!=now.get(k)]
        state=status()
        save(E/'working_after.json',state)
        details=dict(original_count=len(old),end_count=len(now),changed=sorted(diff),
            workspace_unchanged=state==read(E/'working_before.json'),models_and_cv_unchanged=before==model_state(),
            pinned_registration_unchanged=fingerprint==sha(HERE/'pins.json'),
            inventory_sha256=sha(E/'original_sha256.json'))
        save(E/'integrity.json',details)
        check(not diff and all(details[k] for k in ('workspace_unchanged','models_and_cv_unchanged',
            'pinned_registration_unchanged')), 'originals or model changed')
        return details
    integrity_report=record('integrity',integrity)
    result=dict(status='FAIL' if errors else 'PASS',started_at=start,finished_at=utc(),stages=stages,
        predictions_before_scoring=True,failures=errors,evidence=checked,integrity=integrity_report,
        new_fit_count=0,builder_disabled=True,
        code_sha256={p.name:sha(p) for p in HERE.glob('*.py')})
    save(report,result)
    if errors:
        save(E/'issues'/('regression_'+str(time.time_ns())+'.json'),result)
        raise RuntimeError(str(errors)[:3000])
    print('PASS: 596 old, 489+107 new, 18 large, 3 repairs, 0 new fits, unchanged originals',integrity_report['original_count'])


if __name__=='__main__':
    run()
