"""Exercise the public backend from real execution schedules. No expectations loaded."""
from ..src.examples import *
from ..src.backend import simulate_period,resolve_models,predict_snapshot,resume_simulation,facility,gpu
from ..cli import load_case
from pathlib import Path
import argparse,subprocess,sys,random

def batch(out):
    from .guard import protect
    protect()
    e=out/'evidence/joint'
    idx={}
    def run(name,x,keep=True):
        path=out/'cases'/(name+'.json')
        save(path,x)
        y=load_case(path)
        y['config']['emit_host_power']=True
        z=simulate_period(**y)
        d=out/'results'/name
        for key in ('segments','summary','quarter','hour','checkpoint','training_stats'):
            if key in z: save(d/(key+'.json'),z[key])
        save(d/'receipt.json',{k:z[k] for k in ('meta','rules','validation')})
        if keep: save(d/'resolution.json',resolve_models(y['config'],y['schedule']))
        idx[name]=dict(rows=len(z['segments']),duration=z['summary']['duration_s'],center=z['summary']['center_kWh'])
        print(name,idx[name],flush=True)
        return z
    # First live smoke through the public interface.
    smoke=inference()
    r=predict_snapshot(smoke,smoke['config'],facility.initial(smoke['config']['site'],smoke['schedule']['start']))
    need(r['scope']=='center','single smoke')
    save(e/'snapshot.json',r)
    save(e/'snapshot_no_state.json',predict_snapshot(smoke,smoke['config']))
    old=N.parent/'revision_1_3_1'
    source={}
    from hashlib import sha256
    for path in sorted((old/'cases').glob('*.json'),key=lambda p:p.stem):
        run(path.stem,read(path))
        source[path.name]=sha256(path.read_bytes()).hexdigest()
        assert source[path.name]==sha256((out/'cases'/path.name).read_bytes()).hexdigest()
    assert len(source)==98
    save(e/'original_inputs.json',source)
    migrated={}
    for d in sorted((OLD/'cases').glob('*/business')):
        name=d.parent.name
        try: x=legacy(name)
        except ValueError as exc:
            if name not in ('missing_key','empty_features'): raise
            migrated[name]=dict(status='rejected',reason=str(exc))
            continue
        assert x==read(out/'cases'/('old_'+name+'.json'))
        z=idx['old_'+name]
        migrated[name]=dict(status='converted',center=z['center'],
            reason='same execution and site, S8R2.1 L1, raw_ratio_v2 B3, cooling21 C_winter; JP1.1 replay only')
    save(e/'migration.json',migrated)
    save(e/'index.json',idx)
    for name,offset in [('midnight',1256),('filled',380)]:
        x=read(out/'cases'/(name+'.json'))
        t=iso(stamp(x['schedule']['start'])+offset)
        part=deepcopy(x)
        part['schedule']['end']=t
        first=simulate_period(**part)
        folder=e/name
        save(folder/'first.json',first)
        save(folder/'checkpoint.json',first['checkpoint'])
        x['schedule']['start']=t
        save(folder/'tail.json',x)
        subprocess.run([sys.executable,'-B','-X','utf8','-m','JointPower.step1.revision_1_3_2.cli',
            'resume',str(folder/'tail.json'),'--checkpoint',str(folder/'checkpoint.json'),'--out',str(folder/'resume.json')],check=True)
    calls=[r for name in idx for s in read(out/'results'/name/'segments.json') for r in s['inference']]
    save(e/'calls.json',dict(scope='indexed center cases, excludes snapshot, split-run and exception probes',
        requests=len(calls),unique=len({r['request'] for r in calls}),cache_hits=sum(r['cache_hit'] for r in calls),
        invalid=sum('error' in r for r in calls),live_pairs=sum(not r['cache_hit'] and 'error' not in r for r in calls)))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    batch(p.parse_args().out)
