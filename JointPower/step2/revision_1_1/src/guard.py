"""Versioned input receipts, append-only checkpoints and sealed readback."""
from .bridge import *
import uuid,platform
STATIC='binding.json input.json binding_ledger.csv effective.json selection.json.gz deployments.json.gz training.json training.csv.gz inference.csv.gz weather.csv.gz'.split()
def hashes(d,names):
    vals={}
    for k in names:
        p=d/k
        need(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(d.resolve()),'missing or foreign '+k)
        vals[k]=sha(p)
    return vals
def verify(d,vals):
    for k,v in vals.items():
        actual=hashes(d,[k])[k]
        need(actual==v,'integrity '+k+' expected '+str(v)+' found '+actual)
def dependencies(groups):
    deps=jp.dependencies()
    for f in [*sorted((N/'src').glob('*.py')),N/'__init__.py',N/'run.py',N/'configs/precision.json',plant.SOURCE,R/hosts.REF]:
        deps[f.relative_to(R).as_posix()]=sha(f)
    # Re-check just the selected estimator bytes, even in an already warm process.
    models={d[k] for d in groups.values() for k in ('L','B')}
    for level in sorted(models):
        if level in gpu.LS:
            pin=gpu.ref.PINS[level]
            path=gpu.S8/pin['relative_dir']/'full_fit/model_pipeline.joblib'
        else:
            pin=gpu.binding(level)
            path=R/pin['path']
        need(path.is_file(),'dependency missing '+level)
        identity=sha(path)
        need(identity==pin['sha256'] and not gpu.readiness(level),'dependency artifact changed '+level)
        deps[path.relative_to(R).as_posix()]=identity
    return deps
def options(run,stress,design):
    need(type(run)==str and 0<len(run)<=128 and not set(run)&set('/\\\r\n') and run.strip()==run,'run: nonempty single name expected')
    if stress is None:
        need(design is None,'design requires --stress low/high')
        need(run not in ('high','low','stress_low750','stress_high750'),'reserved experiment requires --stress')
        return None
    need(stress in ('low','high') and (run not in ('low','high','stress_low750','stress_high750') or stress in run),'stress tier conflict')
    path=Path(design) if design is not None else N/'configs/stress.json'
    s=hosts.stress(path,stress)
    return dict(tier=stress,parameters=s,sha256=sha(path),factor=s[stress])
def inputs(config):
    p,c=opt(config)
    return {'binding':sha(p),'hardware':sha(p.parent/c['hardware']),'site':sha(p.parent/c['site'])}
def effective(b,C,P,cfg,sel,end,lock,T,experiment,config):
    raw=hosts.ledger(P,cfg,C,sel,b,end)
    raw.extend(dict(x,path='site.'+x['path'],evidence='binding.json#site') for x in plant.ledger(C['site']))
    def one(k,v,who,status='used',why='selected',proof='binding.json',**info):
        raw.append(dict(path=k,raw=v,effective=v,consumer=who,status=status,reason=why,source=k,unit='native',evidence=proof,**info))
    for k,v in hosts.leaves(cfg):
        if k.startswith('profiles.'):continue
        if k.startswith('groups.'):
            g,field=k.split('.')[1:]
            chosen=field in ('profile','L','B','pool_mode')
            one(k,v,'profiles.estimate' if chosen else 'business.validate_groups','used' if chosen else 'validated','group selection' if chosen else 'upstream fact','deployments.json.gz#'+g)
        elif k=='basis' or k.startswith('notes.'):one(k,v,'binding.json','recorded','metadata')
        else:one(k,v,'bridge.view','used' if k in ('hardware','site','source') else 'validated','binding identity')
    for k in ('end','cuts','run','detail','scenario','weather','history','dependencies'):
        one('runtime.'+k,lock[k],'engine.simulate_annual',why='effective runtime identity')
    if experiment:
        for k,v in experiment['parameters'].items():
            one('stress.'+k,v,'profiles.train_profile' if k==experiment['tier'] else 'hosts.stress','used' if k==experiment['tier'] else 'validated',experiment['tier'],'training.json')
    for n,q in T.items():
        one('training.'+str(n),q['scenario_W'],'engine.dispatch','clipped' if q['scenario_capped'] else 'used',q['method'],'training.json#table/'+str(n),pre_W=q['scenario_pre_W'],post_W=q['scenario_W'],limit_W=q['limit_W'],factor=q['factor'])
    p,_=opt(config)
    wanted=set(k for k,v in hosts.leaves(cfg))
    for group in ('hardware','site'):
        wanted.update(group+'.'+k for k,v in hosts.leaves(read(p.parent/cfg[group])))
    from .paramledger import refine
    raw=refine(raw,b,C,P,cfg,sel,end,lock,T,experiment,config)
    missing=wanted-{x['path'] for x in raw}
    need(not missing,'unaccounted settings '+str(sorted(missing)))
    for x in raw:
        x.setdefault('scope','site');x.setdefault('version',cfg['version']);x.setdefault('evidence','binding.json')
        x.update(run_id=lock['id'],start=b.start,end=b.iso(end))
    return dict(run_id=lock['id'],rows=raw,user_fields=len(wanted),evidence=dict(inference='inference.csv.gz: sample_meter, precap_W, used_W, capped',events='segments.csv.gz',training='training.json'))
def seal_static(d,lock):
    table=hashes(d,STATIC);save(d/'static.json',dict(run_id=lock['id'],entries=table))
    return sha(d/'static.json')
def static(d,h,lock):
    verify(d,{'static.json':h});z=read(d/'static.json')
    need(z['run_id']==lock['id'] and set(z['entries'])==set(STATIC),'static membership')
    verify(d,z['entries'])

def pending(d,cp,path):
    from . import recovery
    need(recovery.read_checkpoint(d,path)==cp,'uncommitted or altered checkpoint')
    return True

EXPORTS={'quarter.csv','hour.csv','day.csv','month.csv','summary.json'}

def receipt(lock,z,sealdigest):
    from .recovery import VERSION
    return dict(version=VERSION,run_id=lock['id'],lock=sig(lock),seal=sealdigest,
                status='complete',energy_complete=z['energy_complete'])

def verified_seal(d):
    """No successful lookup, including short windows, bypasses whole-chain checks."""
    from . import recovery
    vals=read(recovery.file(d,'seal.json'))
    required=set(STATIC+['static.json','segments.csv.gz'])|EXPORTS
    need(type(vals) is dict and required<=set(vals),'seal membership')
    verify(d,vals)
    lock=read(d/'binding.json')['lock'];summary=read(d/'summary.json')
    need(lock['id']==summary['run_id'] and lock['run']==summary['run'],'run identity')
    need(lock['state_version']==recovery.VERSION,'checkpoint version')
    need(summary['duration_s']==lock['end'] and summary['quarters']*900==lock['end'],'sealed end mismatch')
    need(type(summary['energy_complete']) is bool and
         summary['energy_complete']==(summary['center_valid_s']==lock['end']),'energy coverage')
    if summary['thermal_complete']:
        names={'committed.json','checkpoints/'+str(lock['end'])+'.json'}
        need(names<=set(vals),'checkpoint seal membership')
        tip=read(d/'checkpoints'/f"{lock['end']}.json")
        need(tip['cursor']==lock['end'] and tip['lock']==lock,'checkpoint identity')
        items=recovery.final_hashes(d,tip)
        need(all(vals.get(k)==h for k,h in items.items()),'checkpoint sealed history')
        for cp in recovery.checkpoints(d,tip):pass
    else:
        need(not summary['energy_complete'],'incomplete thermal state')
    need(not (d/'next.json').exists(),'uncommitted checkpoint intent')
    return lock,summary

def finish(d,lock,z,records):
    from . import recovery
    verify(d,records)
    seal=d/'seal.json'
    if seal.exists():
        verify(d,{'seal.json':recovery.digest(json_bytes(records))})
    else:
        save(seal,records)
        recovery.boundary('after_seal',d,lock['end'])
    expected=recovery.digest(json_bytes(records))
    verify(d,{'seal.json':expected})
    bound,summary=verified_seal(d)
    need(bound==lock and summary==z,'final readback')
    save(d/'complete.json',receipt(lock,z,expected))
    recovery.boundary('after_complete',d,lock['end'])
    sealed(d,diagnostic=True)

def sealed(d,diagnostic=False):
    from . import recovery
    need((d/'complete.json').is_file(),'no final receipt')
    completed=read(recovery.file(d,'complete.json'))
    need(isinstance(completed,dict) and completed.get('version')==recovery.VERSION,'completion version')
    verify(d,{'seal.json':completed.get('seal')})
    lock,z=verified_seal(d)
    need(completed==receipt(lock,z,sha(d/'seal.json')),'completion identity')
    need(diagnostic or z['energy_complete'],'incomplete: request diagnostic=True')
    return lock

