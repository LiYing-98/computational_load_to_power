"""JointPower Step1 1.3.2. Public interfaces. All electrical powers referenced to AC as documented."""
from .schema import (N,ROOT,RULES,digest,read,save,num,stamp,iso,active,frame,limit,ratio,
                     intervals,prepare,validate_config,resolve_models,need)
from . import facility,gpu,train
from collections import defaultdict
from math import fsum,isclose
import hashlib
from . import checkpoint as cp_input
from copy import deepcopy

def total(values):
    a=list(values)
    return None if None in a else fsum(a)

# Frozen local Step7 revision. run.py imports legacy, core, flow, gpu_limits,
# ledger, plan and schedule, including indirect imports. No wildcard at runtime.
STEP7_PINS = {'parameters/frozen.csv': '7fbf73ebcc23c34343789d9f6ed9cc3d8e9bd0ee147ffb487d9a3591e630154c',
 'parameters/lora.csv': 'a65d976cb834fdfce582214c39c58f2acda36bc662b4fe36da633409a48103fd',
 'parameters/profiles.csv': '995f88136e36aa457b185cad7289aa065a43ff4cdec675b2efd59b188bc45e31',
 'parameters/rails.csv': '8ef4e862f7c6f80c849d3ef0de29695a33fbbcd2aba93a38cf3bd048f754e191',
 'parameters/registry.csv': 'a6861a08c97523e18f31d7955f55f3699c1aba060c4288473521c573aac699d3',
 'parameters/scale_windows.csv': 'af6fb9db8b5ea0b39f312f110667837728336a385c304e8a9b123d6288594fda',
 'parameters/templates.csv': 'c78abfc50fcd87f2339397780332717145f14d6d61d44646e17648cd91c5a969',
 'parameters/version.json': '069ec0e175bcad05a184d9315a54f0478562ab3c41148e09b314c31ed3618cb0',
 'prototype/core.py': '9a9c295d292d5ced55b08877bdd46644bd67b1f964e0c74928255c54d9e09616',
 'prototype/flow.py': 'd038d9db60a5c3132bf511c23dfc59d654f1e38910609b04bcc3728fbc94113d',
 'prototype/gpu_limits.py': 'd73ee0503c401c3738f3956be046caf1ada317df7dffd0cdd3b4203ce7328170',
 'prototype/ledger.py': '94947ebae637ae274b1d94169e3fcb6d2c0c0d02c54a928d06561349c3db0f3f',
 'prototype/legacy.py': 'af59c493cce76e8b484e312dc878e6ab528108651dcc27c01da9eff39aff386f',
 'prototype/plan.py': '435070a1f942ad09327716f06fbe97a3442f78675becc877424a6e5aef7adf59',
 'prototype/run.py': 'b0f7136da677bbb20d1a656a3b30a72b01c8f7e6815d4750478babda29f5fcd9',
 'prototype/schedule.py': '8eadf55df1c692bbff9c4032aed2eb101a4c594a4a9c982f96b156452a412948'}

def dependencies():
    """Trusted bytes of all coupled modules and tables, including the Step7 graph."""
    files=['Training/step4/revision/registry/parameters.csv','Training/step5/revision/registry/candidates.csv',
           'Training/step7/revision/parameters/frozen.csv','Training/step7/revision/prototype/run.py',
           'step8/revision_2/pins.json','step8_exp_1_2/03_modeling/candidate_lock.json',
           'step8/revision_2/predict.py','step8_exp_1_2/revision_2/raw_ratio_v2.py',
           'step8/scripts/features.py','step8/scripts/master.py','step8/revision_2/validation.py',
           'step8/02_feature_engineering/feature_contract.json',
           'step8/01_data/06_manifests/source_manifest.json','step8/01_data/06_manifests/method_evidence_manifest.json',
           'step8/01_data/01_source_snapshot/step5/config/gpu_hardware_specs.json',
           'step8/01_data/01_source_snapshot/step3/analysis/model_architecture_features.parquet',
           'step3/scripts/reconstruct_planned_workload.py','step8_exp_1_2/00_protocol/model_protocol.json',
           'step8_exp_1_2/revision_2/standard.py','Training/step5/revision/registry/applicability.csv']
    files+=list(facility.ENTRIES)+[p.relative_to(ROOT).as_posix() for p in sorted((N/'src').glob('*.py'))]
    pins={'Training/step7/revision/'+k:v for k,v in STEP7_PINS.items()}
    receipt={}
    for path in sorted(set(files)|set(pins)):
        try:
            receipt[path]=hashlib.sha256((ROOT/path).read_bytes()).hexdigest()
        except OSError as e:
            raise ValueError(f'checkpoint dependency unavailable {path}. 恢复已核验工件或重算') from e
        if path in pins:
            need(receipt[path]==pins[path],f'checkpoint Step7 dependency mismatch {path}. 核对原版模块及参数后重算')
    return receipt

def models():
    return digest([RULES,dependencies()])

from .meter import _cpu,_host,_compute

def _compact(r):
    y=r['facility']
    return dict(start=r['start'],end=r['end'],duration_s=r['duration_s'],power_kW=r['power_kW'],
                train_facts=train.facts(r),thermal_sha256=digest(y['next_state']),facility={k:y.get(k) for k in ('valid_s','center_valid_s','known_cooling_kWh','known_loss_kWh',
                 'known_center_kWh','unmet_s','out_band_s','DX_s','FC_s','switches','cap_missed','reason')})

def _window(rows):
    seconds=sum(x['duration_s'] for x in rows)
    out=dict(start=rows[0]['start'],end=rows[-1]['end'],duration_s=seconds)
    for k in rows[0]['power_kW']:
        valid=0
        known=[]
        ok=True
        for r in rows:
            w=r['power_kW'][k]
            if w is not None:
                known.append(w*r['duration_s']/3600)
                valid+=r['duration_s']
            else:
                ok=False
                if k in ('cooling','center','loss'):
                    y=r['facility']
                    known.append(y['known_'+k+'_kWh'] or 0.)
                    valid+=y['valid_s' if k=='cooling' else 'center_valid_s']
        out[k+'_kWh']=fsum(known) if ok else None
        out['known_'+k+'_kWh']=fsum(known)
        out[k+'_valid_s']=valid
    for field in ('unmet_s','out_band_s','DX_s','FC_s','switches'):
        out[field]=sum(r['facility'][field] or 0 for r in rows)
    out['cap_missed_segments']=sum(bool(r['facility']['cap_missed']) for r in rows)
    out['coverage']=out['center_valid_s']/seconds
    out['mean_kW']=out['center_kWh']*3600/seconds if out['center_kWh'] is not None else None
    out['pue']=out['center_kWh']/out['it_kWh'] if out['it_kWh'] and out['center_kWh'] is not None else None
    return out

def _report(rows):
    summary=_window(rows)
    windows={}
    for name,size in [('quarter',900),('hour',3600)]:
        g=defaultdict(list)
        for r in rows: g[stamp(r['start'])//size].append(r)
        w=windows[name]=[_window(x) for x in g.values()]
        full=[x for x in w if x['duration_s']==size and x['mean_kW'] is not None]
        peak=max([x['mean_kW'] for x in full],default=None) if summary['center_kWh'] is not None else None
        summary['peak_'+name+'_kW']=peak
        summary['peak_'+name+'_at']=[x['start'] for x in full if x['mean_kW']==peak]
    p=summary['peak_quarter_kW']
    summary['load_factor']=summary['mean_kW']/p if p and all(x['duration_s']==900 for x in windows['quarter']) else None
    return dict(**windows,summary=summary)

def _running(s,t):
    jobs=[]
    for j in active(s['jobs'],t):
        left=j.get('actual_start',j['start'])
        if left<t:
            jobs.append(dict(identity=digest({k:v for k,v in j.items() if k not in ('start','end','slots','duration_s')}),
                             job_id=j['job_id'],N=j['N'],slots=sorted(list(k) for k in j['slots']),
                             age_s=stamp(t)-stamp(left),actual_start=left,actual_end=j.get('actual_end',j['end'])))
    instances={r['group']:{i:sorted(list(k) for k in slots) for i,slots in r['instances'].items()}
               for r in active(s['loads'],t) if r['start']<t}
    return dict(jobs=sorted(jobs,key=lambda j:j['job_id']),instances=instances)

def _one(rows,t,default):
    x=active(rows,t)
    need(len(x)<=1,'overlapping forcing '+t)
    return x[0] if x else default

def predict_snapshot(inputs,config,state=None):
    s=inputs['schedule']
    config,_=prepare(config,s)
    w,a=inputs.get('weather',[]),inputs.get('actions',[])
    steps=intervals(config,s,w,a,windows=False)
    need(len(steps)==1,'snapshot requires constant drivers')
    t,u,dt=steps[0]
    r=_compute(config,s,t,u,dt,_one(w,t,None),_one(a,t,{}),state,None)
    return deepcopy(dict(segment=r,next_state=r['facility']['next_state'],scope='center' if r['facility']['complete'] else 'partial',rules=RULES))

def simulate_period(schedule,config,weather,actions,state=None):
    s=schedule
    a=s['start']
    if state is not None:
        need(isinstance(state,dict) and state.get('version')==RULES['checkpoint'],
             'checkpoint time/site/version incompatible. 旧版断点不可续算，请从起点重算')
        need(state.get('checksum')==digest({k:v for k,v in state.items() if k!='checksum'}),'checkpoint checksum')
        need(state.get('time')==a, f"checkpoint time/site/version expected {state.get('time')}, supplied {a}. 校正恢复时钟")
    else:
        c,check=prepare(config,s)
    try:
        lock=cp_input.lock(config,s['meta'],models())
        signature=digest(lock)
        data=cp_input.table(s,weather,actions)
        edges=cp_input.boundaries(data,config,s)
    except (KeyError,AttributeError,TypeError,IndexError) as exc:
        raise ValueError(f"invalid configuration, registration or schedule: {exc}. 补传起点至当前窗末的完整资料") from exc
    if state is None:
        prior=[]
    else:
        if state.get('signature')!=signature or state.get('lock')!=lock:
            old_lock=state.get('lock')
            if isinstance(old_lock,dict) and old_lock.get('emit_host_power') is not lock['emit_host_power']:
                raise ValueError(f'checkpoint {a} emit_host_power incompatible. 按原诊断模式恢复或从起点重算')
            reason=cp_input.difference(old_lock,lock)
            origin=(state.get('history') or [{}])[0].get('start','?')
            raise ValueError(f'checkpoint time/site/version [{origin},{a}) {reason or "signature"} 核对原配置及模型版本，回到起点重算')
        th=state.get('thermal')
        prior=state.get('history')
        need(isinstance(th,dict) and bool(th) and isinstance(prior,list) and prior and prior[-1].get('end')==a,
             'checkpoint state unavailable')
        need(th.get('start')==a and '_origin' in th,'checkpoint clock')
        need(th.get('version')==RULES['cooling'] and digest(th)==prior[-1].get('thermal_sha256'),
             'checkpoint thermal continuity')
        cursor=th['_origin']
        for old in prior:
            need(old['start']==cursor and old['duration_s']==stamp(old['end'])-stamp(cursor)>0 and
                 stamp(cursor)//900==(stamp(old['end'])-1)//900,'checkpoint history')
            cursor=old['end']
        previous=_report(prior)
        need(state.get('partial')=={w:previous[w][-1] for w,d in [('quarter',900),('hour',3600)] if stamp(a)%d},'checkpoint partial')
        try:
            running=_running(s,a)
            # If a job was between two registrations and the next assignment was
            # not supplied, its policy was not promised. Validate that new row in
            # prepare() against its fixed registration and existing job metadata.
            declared=state.get('commitments')
            need(type(declared) is dict,'checkpoint commitments unavailable')
            running['jobs']=[j for j in running['jobs'] if declared.get(j['job_id'])!=[]]
        except (KeyError,TypeError,ValueError) as e:
            raise cp_input.conflict(th['_origin'],a,a,s['end'],f'checkpoint job/instance identity {e}') from e
        running_issue=''
        if state.get('running')!=running:
            running_issue=(f" checkpoint job/instance identity at {a} "
                           f"expected={state.get('running')} supplied={running}")
        cp_input.verify(prior,s,config,weather,actions,data,edges,running_issue)
        cp_input.verify_commitments(state,s,running_issue)
        if running_issue:
            first_end=intervals(config,s,weather,actions)[0][1]
            raise cp_input.conflict(th['_origin'],a,a,first_end,running_issue)
    if state is None:
        th=facility.initial(c['site'],a)
    else:
        c,check=prepare(config,s)
        # Recheck the same physical facts that an unbroken simulation would reuse.
        # A switch after the checkpoint must not silently change one deployment's GPU.
        complete_window=dict(s,start=prior[0]['start'])
        for dep in config['deployments'].values():
            try:
                gpu.enrich(dep,config,complete_window)
            except ValueError as e:
                raise cp_input.conflict(prior[0]['start'],a,a,s['end'],
                                        f"deployment {dep['deployment_id']} {e}") from e
        cp_input.check_weights(prior,s,check)
    rows=[]
    cache={} if c.get('cache',True) else None
    for t,u,dt in intervals(c,s,weather,actions):
        r=_compute(c,s,t,u,dt,_one(weather,t,None),_one(actions,t,{}),th,cache)
        rows.append(r)
        th=r['facility']['next_state']
    history=prior+[cp_input.annotate(_compact(x),data,edges) for x in rows]
    report=_report(history)
    report['training_stats']=train.summarize(history)
    cp=None
    if th is not None:
        pending=cp_input.commitments(s,s['end'])
        cp=dict(commitments=pending,commitment_sha256=digest(pending),time=s['end'],version=RULES['checkpoint'],signature=signature,lock=lock,thermal=th,running=_running(s,s['end']),history=history,
                partial={w:report[w][-1] for w,d in [('quarter',900),('hour',3600)] if stamp(s['end'])%d})
        cp['checksum']=digest(cp)
    return deepcopy(dict(**report,segments=rows,checkpoint=cp,rules=RULES,meta=s['meta'],validation=check,previous_segments=len(prior)))

def resume_simulation(checkpoint,schedule,config,weather,actions):
    need(checkpoint is not None,'no valid checkpoint')
    return simulate_period(schedule,config,weather,actions,checkpoint)


