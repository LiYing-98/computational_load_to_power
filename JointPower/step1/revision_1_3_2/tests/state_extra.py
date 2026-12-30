"""JP132 supplemental controls. Live business runs are confined to run().
The independent standard-library reader reconstructs each outstanding row from
the actual requests and checks every old/new segment and final integrator state.
"""
import argparse
from copy import deepcopy as copy
from datetime import datetime,timedelta
from pathlib import Path
from hashlib import sha256
import json,runpy
from unittest.mock import patch

N=Path(__file__).resolve().parents[1]
def need(ok,msg):
    if not ok:raise ValueError(msg)
def read(p):
    def unique(items):
        need(len(dict(items))==len(items),'duplicate key')
        return dict(items)
    return json.loads(p.read_bytes(),object_pairs_hook=unique)
def write(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf8') as f:
        json.dump(data,f,allow_nan=False,ensure_ascii=False,indent=1)
        f.write('\n')
def digest(x):
    return sha256(json.dumps(x,sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()
def shift(x,seconds):
    return (datetime.fromisoformat(x)+timedelta(seconds=seconds)).isoformat()

def run(out):
    from ..src import backend as api
    from .guard import protect
    protect()
    d=out/'evidence/state132'
    need(out.is_relative_to(N/'local') and not d.exists(),'fresh local directory')
    source=N.with_name('revision_1_3_1')
    seed=read(source/'boundary/inputs/D02_full.json')
    def at(sec):return shift(seed['schedule']['start'],sec)
    def base(*cuts):
        z=copy(seed)
        z['schedule']['cuts']=sorted({at(317),*(at(i) for i in cuts)})
        return z
    def clip(x,a,b):
        y=copy(x)
        y['schedule'].update(start=at(a),end=at(b))
        return y
    def execute(data,cp=None):
        result=api.simulate_period(**copy(data)) if cp is None else api.resume_simulation(copy(cp),**copy(data))
        return dict(request=data,result=result)
    def write_series(key,full,parts):
        runs=[]
        state=None
        for part in parts:
            r=execute(part,state)
            runs.append(r)
            state=json.loads(json.dumps(r['result']['checkpoint'],allow_nan=False))
        write(d/'allowed'/(key+'.json'),dict(full=execute(full),chain=runs))
    def head(key,req,cp=None):
        row=execute(req,cp)
        write(d/'issued'/(key+'.json'),row)
        return row['result']['checkpoint']
    def reject(key,source,req,corrupt=None,fault=None):
        prior=read(d/'issued'/(source+'.json'))['result']['checkpoint']
        cp=copy(prior) if corrupt is None else corrupt
        calls=[]
        orig=Path.read_bytes
        def reads(p):
            if fault and p.as_posix().endswith('/Training/step7/revision/'+fault['file']):
                calls.append(fault['file'])
                if fault['type']=='absent':raise FileNotFoundError(fault['file'])
                return orig(p)+b'\n'
            return orig(p)
        def fail(*args,**kwargs):
            raise AssertionError('A new power segment was computed before rejecting '+key)
        with patch.object(api,'_compute',fail),patch.object(Path,'read_bytes',reads):
            try:api.resume_simulation(cp,**copy(req))
            except ValueError as ex:issue=str(ex)
            else:raise AssertionError('unexpected acceptance '+key)
        row=dict(request=req,issued=source,checkpoint_sha256=digest(cp),corrupt_state=corrupt,
                 error=issue,fault=fault,intercepted=calls,before_compute=True)
        write(d/'refused'/(key+'.json'),row)

    # Multi-stage declarations and cut precisely at a change of hardware.
    req=base(100,225,420)
    timeline=(0,100,225,420,900)
    parts=[clip(req,a,b) for a,b in zip(timeline,timeline[1:])]
    parts[1]['schedule']['jobs'].reverse()
    parts[2]['schedule']['jobs'][1]['slots'].reverse()
    write_series('chain_cross',req,parts)
    req=base(100)
    req['config']['emit_host_power']=True
    write_series('host_on',req,[clip(req,0,100),clip(req,100,900)])
    first=clip(base(100),0,100)
    latter=clip(base(100),100,900)
    latter['config']['emit_host_power']=False
    write_series('default_explicit_off',base(100),[first,latter])
    # Source and topology are fixed. No policy was provided for the next row.
    direct=dict(cpu_policy='direct',Cp_W=500,basis='deferred cpu observation')
    for cut in (100,317):
        h=clip(base(cut),0,cut)
        h['schedule']['jobs'].pop()
        new=base(cut)
        new['schedule']['jobs'][1].update(direct)
        write_series('defer_'+str(cut),new,[h,clip(new,cut,900)])
    # Different job ID and fixed, pre-registered layout, with future independent policy.
    x=base(100)
    p,q=x['schedule']['jobs']
    p.update(actual_end=at(317))
    q.update(actual_start=at(317),job_id='later')
    slots=x['config']['bindings']
    slots['job/later']=[slots['job/moving'].pop()]
    future=copy(x)
    future['schedule']['jobs'][1].update(direct)
    write_series('independent_job',future,[clip(x,0,100),clip(future,100,900)])
    # A legacy deployment with invalid historical fractions cannot affect the lock.
    old=read(source/'cases/cross.json')
    old['schedule']['cuts']=[at(100)]
    changed=copy(old)
    changed['config']['deployments']['G'].update(slot_weights={'i2':[False,2]},weight_source='')
    write_series('retired_added',old,[clip(old,0,100),clip(changed,100,900)])
    write_series('retired_removed',old,[clip(changed,0,100),clip(old,100,900)])

    x=base(100,200)
    oldcp=head('default',clip(x,0,100))
    early=clip(x,100,200)
    def row_change(key,**changes):
        y=copy(early)
        y['schedule']['jobs'][1].update(changes)
        reject(key,'default',y)
    row_change('change_slots',slots=[['T',2],['T',5],['T',6]])
    row_change('rename',job_id='different')
    row_change('early_end',end=at(890))
    row_change('late_start',start=at(320))
    row_change('change_N',N=2)
    row_change('change_template',template='LoRA')
    row_change('change_gpu',gpu_policy='direct',card_W=240,basis='card power changed')
    row_change('change_cpu',**direct)
    y=copy(early)
    y['schedule']['jobs'].pop()
    reject('missing','default',y)
    y=copy(early)
    jobs=y['schedule']['jobs']
    jobs.append(copy(jobs[-1]))
    reject('duplicate','default',y)
    y=copy(early)
    jobs=y['schedule']['jobs']
    row=jobs.pop()
    jobs.extend([dict(row,end=at(500)),dict(row,start=at(500))])
    reject('split','default',y)
    y=copy(early)
    y['schedule']['jobs'][1].update(direct)
    w,=y['weather']
    y['weather']=[dict(w,end=at(30)),dict(w,start=at(30),end=at(31),T_out_C=34),dict(w,start=at(31))]
    reject('history_first','default',y)
    y=copy(early)
    y['config']['emit_host_power']=True
    reject('mode_switch','default',y)
    cp=copy(oldcp)
    cp['commitments']['moving'][-1].update(direct)
    cp.pop('checksum')
    cp['checksum']=digest(cp)
    reject('rehashed_commitment','default',early,cp)
    y=copy(x)
    y['schedule']['jobs'][1].update(cpu_policy='ratio',source_cpu_tdps_W=[280,280],
                                     gpu_policy='ratio',source_gpu_tdp_W=700,basis='transfer control')
    head('transfer',clip(y,0,100))
    for key,changes in [('source_cpu',dict(source_cpu_tdps_W=[290,280])),
                        ('source_gpu',dict(source_gpu_tdp_W=650)),('source_basis',dict(basis='different'))]:
        q=clip(y,100,200)
        q['schedule']['jobs'][1].update(changes)
        reject(key,'transfer',q)
    # The second row first appears at the 100 s handover, then becomes binding.
    incomplete=clip(x,0,100)
    incomplete['schedule']['jobs'].pop()
    first=head('unknown',incomplete)
    head('newly_issued',early,first)
    z=clip(x,200,900)
    z['schedule']['jobs'][1].update(direct)
    reject('late_change','newly_issued',z)
    # Check a third row beyond an earlier switch, also in a multiple-resume sequence.
    x=base(100,420,630)
    row=x['schedule']['jobs'].pop()
    x['schedule']['jobs'].extend([dict(row,end=at(630)),dict(row,start=at(630),**direct)])
    h=head('three',clip(x,0,100))
    head('after_move',clip(x,100,420),h)
    tail=clip(x,420,900)
    tail['schedule']['jobs'][-1]['Cp_W']=450
    reject('third_row','after_move',tail)

    inventory=api.dependencies()
    write(d/'dependencies.json',dict(files=inventory,joint=api.RULES,signature=api.models()))
    for p in sorted(api.STEP7_PINS):
        reject('tamper_'+Path(p).stem,'default',early,fault=dict(file=p,type='change'))
    reject('absent_flow','default',early,fault=dict(file='prototype/flow.py',type='absent'))
    report=summary(out)
    write(out/'evidence/state_extra.json',report)
    print('JP132 commitment controls',review(out),flush=True)
POS=('chain_cross','host_on','default_explicit_off','defer_100','defer_317','independent_job',
     'retired_added','retired_removed')
EXPECTED={
    'change_slots':'slots','rename':'missing assignment','early_end':'end','late_start':'start',
    'change_N':'N','change_template':'template','change_gpu':'card_W','change_cpu':'Cp_W',
    'missing':'missing assignment','duplicate':'duplicate/overlapping assignment','split':'end',
    'source_cpu':'source_cpu_tdps_W','source_gpu':'source_gpu_tdp_W','source_basis':'basis',
    'late_change':'Cp_W','third_row':'Cp_W',
}
OTHER={'rehashed_commitment':'commitment checksum','mode_switch':'按原诊断模式恢复',
       'history_first':'weather/site'}
FILES=['prototype/'+f+'.py' for f in 'core run flow gpu_limits ledger legacy plan schedule'.split()]
FILES+=['parameters/'+f+'.csv' for f in 'frozen lora profiles rails registry scale_windows templates'.split()]
FILES+=['parameters/version.json']
INJECT={'tamper_'+Path(p).stem:p for p in FILES}|{'absent_flow':'prototype/flow.py'}

def summary(out):
    # Independent, no source imports or package dependencies.
    helpers=runpy.run_path(str(Path(__file__).with_name('history_extra.py')))
    state=helpers['review_state']
    strip=helpers['trajectory']
    d=out/'evidence/state132'
    inventory=read(d/'dependencies.json')
    files=inventory['files']
    step={k.split('/revision/',1)[1]:v for k,v in files.items() if k.startswith('Training/step7/revision/')}
    need(set(step)==set(FILES) and all(len(v)==64 and int(v,16)>0 for v in step.values()),'Step7 file scope')
    need(inventory['signature']==digest([inventory['joint'],files]),'dependency signature')
    def validate(req,res,segments):
        cp=res['checkpoint']
        state(req,cp,segments)
        need(cp['lock']['models']==inventory['signature'],'frozen dependencies')
        need(cp['lock']['emit_host_power'] is req['config'].get('emit_host_power',False),'host detail mode')
        need(cp['version']=='JP132-state-1' and res['rules']==inventory['joint'],'protocol')
    records=[]
    need({f.stem for f in (d/'allowed').glob('*.json')}==set(POS),'positive manifest')
    for k in POS:
        rel='evidence/state132/allowed/'+k+'.json'
        case=read(out/rel)
        full=case['full']
        baseline=full['result']
        validate(full['request'],baseline,baseline['segments'])
        joined=[]
        prev=[]
        pending=[]
        for part in case['chain']:
            req,ans=part['request'],part['result']
            prev.append(ans['previous_segments'])
            need(prev[-1]==len(joined),k+' previous')
            if joined:need(joined[-1]['end']==ans['segments'][0]['start'],k+' clock')
            joined.extend(ans['segments'])
            validate(req,ans,joined)
            pending.append({j:len(v) for j,v in ans['checkpoint']['commitments'].items()})
        need(strip(joined)==strip(baseline['segments']),k+' joined segments')
        for field in ('summary','quarter','hour','training_stats','checkpoint','meta','rules'):
            need(ans[field]==baseline[field],k+' '+field)
        need(ans['summary']['coverage']==1,k+' center incomplete')
        if k=='chain_cross':
            need(pending==[{'moving':2},{'moving':2},{'moving':1},{}],k+' crossing transitions')
        if k.startswith('defer_'):
            need(pending[0]=={'moving':1 if k=='defer_100' else 0},k+' undeclared')
            need(case['chain'][-1]['request']['schedule']['jobs'][1]['Cp_W']==500,k+' future policy')
        if k=='independent_job':
            need(pending==[{'moving':1},{}] and case['chain'][0]['request']['schedule']['jobs'][1]['job_id']=='later',
                 k+' future independent job')
        if k.startswith('retired_'):
            notes=[v['result']['validation']['migration_warnings'] for v in case['chain']]
            idx=0 if k=='retired_removed' else 1
            need(not notes[1-idx] and 'slot_weights' in str(notes[idx]),k+' migration warning')
        rows=[h for seg in joined for h in seg['hosts']]
        need(rows and all(('AC_W' in h)==(k=='host_on') for h in rows),k+' host power mode')
        records.append(dict(id=k,status='returned',input=rel,actual=dict(
            full_kWh=baseline['summary']['center_kWh'],resume_kWh=ans['summary']['center_kWh'],
            previous_segments=prev,pending_by_job=pending,segments=len(joined),
            trajectory_sha256=digest(strip(joined)),checkpoint_sha256=ans['checkpoint']['checksum'])))
    issued={p.stem:read(p) for p in (d/'issued').glob('*.json')}
    need(set(issued)=={'three','after_move','default','unknown','newly_issued','transfer'},'issued states')
    for k,v in issued.items():
        parent={'after_move':'three','newly_issued':'unknown'}.get(k)
        prefix=[] if not parent else issued[parent]['result']['segments']
        validate(v['request'],v['result'],prefix+v['result']['segments'])
    need(len(issued['after_move']['result']['checkpoint']['commitments']['moving'])==2,'third commitment')
    neg=EXPECTED|OTHER|INJECT
    need({p.stem for p in (d/'refused').glob('*.json')}==set(neg),'negative manifest')
    for k,required in neg.items():
        rel='evidence/state132/refused/'+k+'.json'
        pair=read(out/rel)
        old=issued[pair['issued']]['result']['checkpoint']
        cp=pair['corrupt_state'] or old
        need(digest(cp)==pair['checkpoint_sha256'] and cp['time']==pair['request']['schedule']['start'],k+' state')
        issue=pair['error']
        need('checkpoint' in issue and required in issue and '重算' in issue,k+' wrong refusal '+issue)
        need(pair['before_compute'] is True,k+' failure timing')
        if k in INJECT:
            need(pair['intercepted']==[required] and pair['fault']['file']==required,k+' controlled fault')
            need(('dependency unavailable' if k=='absent_flow' else 'Step7 dependency mismatch') in issue,k+' type')
        elif k in EXPECTED:
            effective='10:10:30' if k=='third_row' else '10:05:17'
            need('jobs/moving' in issue and effective in issue and 'commitment' in issue and '补传' in issue
                 and '回退' in issue and cp['time'] in issue,k+' diagnostics')
            oldrows=cp['commitments']['moving']
            supplied=[]
            for r in pair['request']['schedule']['jobs']:
                if r['job_id']=='moving' and r['end']>cp['time']:
                    x=copy(r)
                    x['slots'].sort()
                    supplied.append(x)
            supplied.sort(key=lambda x:x['start'])
            need(oldrows!=supplied,k+' assignment did not actually change')
        elif k=='history_first':
            need('10:00:30' in issue and '10:00:31' in issue,k+' priority')
        elif k=='rehashed_commitment':
            need(digest(cp['commitments'])!=cp['commitment_sha256'] and
                 digest({f:v for f,v in cp.items() if f!='checksum'})==cp['checksum'],k+' isolated fault')
        records.append(dict(id=k,status='rejected',input=rel,actual=dict(error=issue,before_compute=True,
            checkpoint_sha256=digest(cp),issued=pair['issued'],fault=pair['fault']),reason_required=required))
    need(len(set(r['id'] for r in records))==len(records),'distinct state IDs')
    return dict(tested=len(records),passed=len(records),expected_rejections=len(neg),rows=records,
                max_center_abs_diff_kWh=max(abs(r['actual']['full_kWh']-r['actual']['resume_kWh'])
                    for r in records if r['status']=='returned'),step7_files=len(step),
                trajectory_exclusions=['inference.cache_hit'])

def review(out):
    report=summary(Path(out))
    need(report==read(Path(out)/'evidence/state_extra.json'),'state_extra mismatch')
    return {k:v for k,v in report.items() if k!='rows'}

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    run(p.parse_args().out.resolve())

