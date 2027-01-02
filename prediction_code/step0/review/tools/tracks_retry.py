"""Retry missing/failed trajectories in a fresh rebuild. Leaves the original program's failure record intact.
Reuses only already sealed, successful live phase-0 jobs; no archive is used as prediction.
Inspect --dry-run first. If a source trajectory itself failed an independent test, name it with --repeat.
"""
import argparse, csv, sys, time, contextlib, platform, shutil, importlib.util, json, traceback
from pathlib import Path
from tracks_history import sha,read,REV
from tracks_run import gated,put
from tracks_audit import sealed,csvrows,SIX

def run(lab,kit,jobs,resume,repeat,dry):
    old=jobs/resume
    if old.resolve().parent!=jobs or not old.name.startswith('job_'):
        raise ValueError('Supply the exact source job name only.')
    prev=read(old/'launcher.json')
    rev=lab/REV
    src=rev/'local'/prev['rebuild']
    if src.resolve().parent!=rev/'local' or not src.name.startswith('rebuild_'):
        raise ValueError('unrecognized source')
    plan={r['轨迹']:r for r in csvrows(kit/'handover/tables/验收基准_16轨.csv')}
    if set(repeat)-set(plan) or len(plan)!=16:
        raise ValueError('unexpected trajectory label or baseline')
    matched={'/'.join(t.split()[1:]) for t in (old/'stdout.log').read_text('utf8').splitlines() if t.startswith('matched ')}
    matched.update(prev.get('reused',{}))
    keep={}
    for tag in (matched & plan.keys())-set(repeat):
        d=src/'results'/tag
        try:
            s=read(d/'summary.json');seal,_,_=sealed(d,s)
            if s['run_id']==read(rev/'results'/tag/'summary.json')['run_id']:continue
            if any(seal[name]!=sha(rev/'results'/tag/name) for name in SIX):continue
            if any(read(src/'logs'/tag/(str(n)+'.json'))['exit']!=0 for n in range(len(json.loads(plan[tag]['依次暂停_s']))+1)):continue
            keep[tag]=dict(run_id=s['run_id'],seal=sha(d/'seal.json'),source=prev['rebuild'])
        except (FileNotFoundError,KeyError,ValueError):
            continue
    todo=[tag for case in 'CDBA' for tag in plan if tag.startswith(case+'/') and tag not in keep]
    print('Previous script exit',prev['exit'],'keep',sorted(keep),'retry',todo,flush=True)
    if dry:return 0
    if prev['exit'] is None:
        import psutil
        if psutil.pid_exists(prev['pid']):
            raise RuntimeError('The original launcher may still be active. Wait until it has exited.')
    if not todo and prev['exit']==0:
        print('No missing trajectories. Nothing to do.');return 0
    gated(lab,kit)
    name=rev/'review/replicate.py'
    assert sha(name)==read(rev/'manifest.json')['files']['review/replicate.py']['sha256']
    spec=importlib.util.spec_from_file_location('replicate',name)
    rep=importlib.util.module_from_spec(spec);spec.loader.exec_module(rep)
    stamp=str(time.time_ns())
    job=jobs/('job_'+stamp); job.mkdir()
    d=rev/'local'/('rebuild_'+stamp);d.mkdir()
    head=dict(type='supplemental_original_track_calls',cwd='LAB/'+REV.as_posix(),rebuild=d.name,
              command=['python','-B','-X','utf8','tools/tracks_retry.py','--lab','LAB','--kit','KIT','--jobs','JOBS','--resume',resume],
              previous_job=resume,previous_exit=prev['exit'],previous_rebuild=prev['rebuild'],reused=keep,recomputed=todo,
              JP_WORKERS=1,version=platform.python_version(),script_sha256=sha(Path(__file__)),
              original_module_sha256=sha(name),interpreter_sha256=sha(Path(sys.executable)),start_ns=time.time_ns(),exit=None)
    for tag in repeat:
        head['command']+=['--repeat',tag]
    import os
    head['pid']=os.getpid()
    put(job/'launcher.json',head)
    print('Supplemental job',job.name,flush=True)
    issues=[]
    with (job/'stdout.log').open('w',encoding='utf8') as out,(job/'stderr.log').open('w',encoding='utf8') as err, \
         (job/'progress.jsonl').open('w',encoding='utf8') as log,contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
        def snapshot(label):
            print(json.dumps(dict(timestamp_ns=time.time_ns(),free_bytes=shutil.disk_usage(lab).free,
                                  label=label,elapsed_s=(time.time_ns()-head['start_ns'])*1e-9)),file=log,flush=True)
        snapshot('start')
        for tag in sorted(keep):
            for sub in ('logs','results'):
                shutil.copytree(src/sub/tag,d/sub/tag)
            sealed(d/'results'/tag,read(d/'results'/tag/'summary.json'))
            print('carried_forward',prev['rebuild'],tag,keep[tag]['run_id'],flush=True)
        for tag in todo:
            scenario,label=tag.split('/')
            r=plan[tag];cuts=json.loads(r['cuts_s']);paused=json.loads(r['依次暂停_s'])
            try:
                rep.track((d,scenario,label,int(r['hours']),cuts,bool(paused),r['stress'] or None))
            except Exception:
                traceback.print_exc();issues.append(tag)
            snapshot(tag)
        for label,w,control,opts in (
            ('independent','','check_runs',['--original',rev.parent,'--runs',d/'results']),
            ('reference','_1_1','compare_physical',['--base',rev.parent/'revision','--candidate',d]),
            ('locked111','_1_1_1','compare16',['--base',rev.parent/'revision_1_1','--candidate',d])):
            try:
                rep.invoke(d,label,rev/('JointPower_step2_revision'+w+'_执行包/controls/'+control+'.py'),opts,True)
            except Exception:
                traceback.print_exc();issues.append(label)
            snapshot(label)
    head.update(exit=int(bool(issues)),issues=issues,end_ns=time.time_ns(),elapsed_s=(time.time_ns()-head['start_ns'])*1e-9)
    put(job/'launcher.json',head)
    return head['exit']

if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    for name in ('lab','kit','jobs'):
        a.add_argument('--'+name,type=Path,required=True)
    a.add_argument('--resume',required=True)
    a.add_argument('--repeat',action='append',default=[])
    a.add_argument('--dry-run',action='store_true')
    v=a.parse_args()
    raise SystemExit(run(v.lab.resolve(),v.kit.resolve(),v.jobs.resolve(),v.resume,v.repeat,v.dry_run))

