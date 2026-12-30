"""JP132 split-window experiments. Only run() and invoke() use the local checkout.
review(out) is intentionally independent of site packages, source models and working directory.
"""
import argparse, hashlib, itertools, json, os, subprocess, sys
from copy import deepcopy as copy
from datetime import datetime,timedelta
from decimal import Decimal
from pathlib import Path

N=Path(__file__).resolve().parents[1]
P='JointPower.step1.revision_1_3_2'
def need(ok,msg):
    if not ok: raise ValueError(msg)
def unique(pairs):
    need(len(dict(pairs))==len(pairs),'duplicate key')
    return dict(pairs)
def read(p):
    return json.loads(p.read_bytes(),object_pairs_hook=unique)
def write(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf8') as f:
        json.dump(data,f,ensure_ascii=False,indent=1,allow_nan=False)
        f.write('\n')
def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def filehash(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def shift(x,seconds):
    return (datetime.fromisoformat(x)+timedelta(seconds=seconds)).isoformat()
def changed_cp(x,**changes):
    p={k:v for k,v in x.items() if k!='checksum'}
    p.update(changes)
    return dict(p,checksum=digest(p))

def crossing(base,model):
    x=read(base/'evidence/boundary/inputs/D07_full.json')
    c,s=x['config'],x['schedule']
    t=s['cuts'][0]
    c['hosts']['H2']=dict(copy(c['hosts']['H1']),gpu_model=model)
    c['site'].update(n_hosts=2,n_cards=8)
    del c['deployments']['G']['features']['x_hardware_gpu_model']
    a=s['loads'][0]
    cards=[['H2',j] for j in range(4)]
    s['loads']=[dict(a,end=t),dict(a,start=t,instances={'i1':cards})]
    r=c['bindings']['instance/i1'][0]
    c['bindings']['instance/i1']=[dict(r,end=t),dict(r,start=t,slots=cards)]
    h=s['states'][0]
    s['states']=[dict(h,end=t),dict(h,end=t,host_id='H2',state='idle'),
                 dict(h,start=t,state='idle'),dict(h,start=t,host_id='H2')]
    return x


def released(base):
    x=read(base/'evidence/boundary/inputs/D07_full.json')
    c,s=x['config'],x['schedule']
    t=s['cuts'][0]
    c['deployments']['G']['reuse']={'x_hardware_num_gpus':4,'x_hardware_gpu_model':'B200'}
    s['loads'][0]['end']=t
    c['bindings']['instance/i1'][0]['end']=t
    row=s['states'][0]
    s['states']=[dict(row,end=t),dict(row,start=t,state='idle')]
    return x

def issue_inputs(d):
    base=N.with_name('revision_1_3')
    def load(name):
        return read(base/(name+'.json'))
    pos={}
    def save(name,full,cut,second=None,head=None,tail=None):
        x=copy(head or full)
        x['schedule']['end']=cut
        y=copy(tail or full)
        y['schedule']['start']=second or cut
        requests=dict(full=full,head=x,tail=y)
        if second:
            z=copy(full)
            z['schedule'].update(start=cut,end=second)
            requests['mid']=z
        pos[name]=list(requests)
        for phase,request in requests.items():
            write(d/name/(phase+'.json'),request)
    x=load('boundary/inputs/D01_full')
    cut=x['schedule']['cuts'][0]
    save('D01',x,cut)
    save('D13',x,cut,tail=load('evidence/boundary/inputs/D13'))
    x=load('evidence/boundary/inputs/D07_full')
    cut=x['schedule']['cuts'][0]
    save('D07',x,cut)
    save('release',released(base),cut)
    save('same_hardware_move',crossing(base,'B200'),cut)
    m=crossing(base,'H100')
    write(d/'mixed/full.json',m)
    write(d/'mixed/head.json',dict(m,schedule=dict(m['schedule'],end=cut)))
    write(d/'mixed/tail.json',dict(m,schedule=dict(m['schedule'],start=cut)))
    # An independent drive after the cut can change without changing a running deployment.
    a=x['schedule']['loads'][0]
    x['schedule']['loads']=[dict(copy(a),end=cut),dict(copy(a),start=cut)]
    h=copy(x)
    x['schedule']['loads'][1].update(rho_online_exec='0.51',rho_exec='0.71')
    save('new_load',x,cut,head=h)
    h['schedule']['loads'][0].update(rho_online_exec='0',rho_batch_exec='0',rho_exec='0')
    save('prior_zero',h,cut)
    for name,delta in [('midnight',1256),('filled',380)]:
        x=load('cases/'+name)
        save(name,x,shift(x['schedule']['start'],delta))
    orig=load('boundary/inputs/D02_full')
    cut=orig['schedule']['cuts'][0]
    save('D02',orig,cut)
    x=copy(orig)
    s=x['schedule']
    extra=shift(cut,284)
    s['cuts'].extend([extra,shift(s['start'],87)])
    save('twice',x,cut,extra)
    x=copy(orig)
    x['schedule']['jobs'][0].update(cpu_policy='direct',Cp_W=500,basis='test with direct per-host CPU')
    save('replay_CPU',x,cut)
    x=copy(orig)
    dep=load('cases/cross')['config']['deployments']
    del dep['G']['L'],dep['G']['B']
    x['config']['deployments']=dep
    save('unused',x,cut)
    x=copy(orig)
    row,=x['weather']
    x['weather']=[dict(row,end=cut),dict(row,start=cut)]
    w=copy(x)
    w['weather'][0].update(T_out_C=32)
    save('replay_weather',w,cut)
    w=copy(x)
    w['weather'][1].update(T_out_C=32)
    save('new_weather',w,cut,head=x)
    w=copy(x)
    w['weather'].reverse()
    for r in ('jobs','bare','states'):w['schedule'][r].reverse()
    for r in w['config']['bindings'].values():
        r.reverse()
        for z in r:z['slots'].reverse()
    w['schedule']['jobs'][-1]['slots'].reverse()
    w['config']=dict(reversed(list(w['config'].items())))
    save('permutation',x,cut,tail=w)
    w=copy(x)
    w['actions']=[dict(start=cut,end=x['schedule']['end'],control_mode='B',cap_kW=0.2)]
    save('new_control',w,cut,head=x)
    x=load('evidence/boundary/inputs/J24')
    x['schedule']['cuts']=[cut]
    a=x['schedule']['loads'][0]
    x['schedule']['loads']=[dict(copy(a),end=cut),dict(copy(a),start=cut)]
    y=copy(x)
    y['schedule']['loads'][0]['instances']['i2'].reverse()
    save('slot_order',x,cut,tail=y)
    return pos

def issue_conflicts(d):
    neg={}
    def sample(name='D02'):
        return read(d/name/'tail.json')
    def save(k,x,source='D02',state=None):
        rel=source+'/head_cp.json'
        if state is not None:
            rel='refused/'+k+'_cp.json'
            write(d/rel,state)
        write(d/'refused'/(k+'.json'),x)
        neg[k]=dict(source=source,checkpoint=rel)
    save('model_drift',sample('mixed'),'mixed')
    for k in ('D15','D16'):
        save(k,read(N.with_name('revision_1_3')/('evidence/boundary/inputs/'+k+'.json')))
    x=sample()
    save('prior_version',x,state=read(N.with_name('revision_1_3_1')/'evidence/state131/D02/head_cp.json'))
    cp=read(d/'D02/head_cp.json')
    save('bad_checksum',x,state=dict(cp,checksum='invalid'))
    save('missing_thermal',x,state=changed_cp(cp,thermal=None))
    save('shifted_clock',x,state=changed_cp(cp,thermal=dict(cp['thermal'],start=shift(cp['time'],1))))
    save('partial',x,state=changed_cp(cp,partial={}))
    save('wrong_signature',x,state=changed_cp(cp,signature='other'))
    save('proof_removed',x,state=changed_cp(cp,history=[dict(cp['history'][0],proof={})]))
    x=sample()
    x['schedule']['jobs'][0].update(cpu_policy='direct',Cp_W=500,basis='test with direct per-host CPU')
    save('past_CPU',x)
    x=sample('replay_CPU')
    x['schedule']['jobs'][0].update(basis='amended source')
    save('past_basis',x,'replay_CPU')
    x=sample()
    x['schedule']['jobs'][0]['template']='LoRA'
    save('past_template',x)
    x=sample()
    x['schedule']['jobs'].pop(0)
    save('past_job_absent',x)
    x=sample()
    x['schedule']['jobs'].append(copy(x['schedule']['jobs'][0]))
    save('past_job_duplicate',x)
    x=sample()
    x['schedule']['bare'][0]['state']='resident'
    save('past_bare',x)
    x=sample()
    r=x['schedule']['states'][0]
    x['schedule']['states']=[dict(r,state='idle',end=cp['time']),dict(r,start=cp['time'])]
    save('past_state',x)
    x=sample()
    x['config']['hosts']['T']['power']['source']='amended host source'
    save('host_source',x)
    x=sample('new_load')
    x['schedule']['loads'][0].update(rho_online_exec='0.21',rho_exec='0.41')
    save('past_ratio',x,'new_load')
    x=sample('prior_zero')
    x['schedule']['loads'][0]['rho_online_exec']='NaN'
    save('past_nonfinite',x,'prior_zero')
    x=sample('new_load')
    x['schedule']['loads'][0].update(rho_online_exec='0.13',rho_batch_exec='0.10')
    save('past_mix',x,'new_load')
    x=sample('new_load')
    x['schedule']['loads'][0].update(unit='percent',rho_online_exec=3,rho_batch_exec=20,rho_exec=23)
    save('past_unit',x,'new_load')
    x=sample('new_load')
    x['schedule']['loads'][0]['instances']['i1'][0][1]=7
    save('past_card',x,'new_load')
    x=sample('slot_order')
    # Retired power-share assertions migrate to physical facts in the lock.
    p=x['config']['bindings']['instance/i2'][0]['slots']
    q=x['config']['bindings']['instance/i3'][0]['slots']
    p[0],q[0]=q[0],p[0]
    save('weight_map',x,'slot_order')
    x=sample('slot_order')
    x['config']['hosts']['H2']['limit_W']=1000  # TDP -> explicit, equal W
    save('weights_only',x,'slot_order')
    x=sample('slot_order')
    x['config']['hosts']['H2']['limit_W']=[1000,1000,False,1000,1000,1000,1000,1000]
    save('malformed_weights',x,'slot_order')
    x=sample()
    w=x['weather'][0]
    t=cp['time']
    a,b=[shift(w['start'],i) for i in (150,151)]
    x['actions']=[dict(start=w['start'],end=t,control_mode='B',cap_kW=0.2)]
    save('past_control',x)
    x=sample()
    x['weather']=[dict(w,end=t,T_out_C=32),dict(w,start=t)]
    save('past_temperature',x)
    x=sample()
    x['weather']=[dict(w,start=t)]
    save('weather_missing',x)
    x=sample()
    x['weather']=[dict(w,end=t,source='revised'),dict(w,start=t)]
    save('weather_source',x)
    for k,insert in [('one_second',[dict(w,start=a,end=b,T_out_C=32)]),('gap',[]),
                     ('duplicate',[dict(w,start=a,end=b)]*2),('new_edge',[dict(w,start=a,end=b)])]:
        x=sample()
        x['weather']=[dict(w,end=a),*insert,dict(w,start=b)]
        save(k,x)
    x=sample('midnight')
    x['schedule']['jobs'].pop(0)
    save('finished_job_missing',x,'midnight')
    x=sample('twice')
    x['schedule']['cuts']=[]
    cp=read(d/'twice/mid_cp.json')
    x['schedule']['jobs'][0].update(cpu_policy='direct',Cp_W=500,basis='old segment')
    save('twice_history',x,'twice',cp)
    # A first pass with a pure cut, which is then missing from the resubmission.
    x=sample('twice')
    x['schedule']['cuts']=[]
    save('removed_edge',x,'twice',cp)
    x=sample('twice')
    x['schedule']['start']=shift(cp['time'],1)
    save('clock_gap',x,'twice',cp)
    return neg

def invoke(d,phase,parent):
    import importlib
    jp=importlib.import_module(P+'.src.backend')
    cli=importlib.import_module(P+'.cli')
    need(parent!=os.getpid(),'independent process required')
    actual={}
    plan=read(d/'plan.json')
    for k,parts in plan.items():
        if phase not in parts: continue
        folder=d/k
        cp=None
        if phase=='mid':cp='head'
        if phase=='tail':cp='mid' if 'mid' in parts else 'head'
        cmd='simulate' if not cp else 'resume'
        src=folder/(phase+'.json')
        dest=folder/(phase+'_out.json')
        args=[cmd,str(src),'--out',str(dest)]
        if cp:args.extend(['--checkpoint',str(folder/(cp+'_cp.json'))])
        sys.argv=[P+'.cli',*args]
        cli.main()
        y=read(dest)
        if phase in ('head','mid'):write(folder/(phase+'_cp.json'),y['checkpoint'])
        actual[k]=dict(command=cmd,input=filehash(src),result=filehash(dest),
                       disk_checkpoint=filehash(folder/(cp+'_cp.json')) if cp else None)
    if phase=='full':
        # Diagnostic control only. This code runs outside the production backend.
        old=importlib.import_module('JointPower.step1.revision_1_3.src.backend')
        for k in ('mixed','release'):
            folder=d/k
            before=dict(version=old.RULES['joint'])
            x=read(folder/'full.json')
            try:before['full']=old.simulate_period(**x)['summary']
            except ValueError as e:before['full_error']=str(e)
            head=old.simulate_period(**read(folder/'head.json'))
            before['head']=head['summary']
            try:before['tail']=old.resume_simulation(head['checkpoint'],**read(folder/'tail.json'))['summary']
            except ValueError as e:before['tail_error']=str(e)
            write(folder/'diagnosis_13.json',before)
        try:jp.simulate_period(**read(d/'mixed/full.json'))
        except ValueError as e:write(d/'mixed/full_error.json',dict(error=str(e)))
        else:raise AssertionError('mixed model accepted in unbroken run')
    if phase=='head':
        folder=d/'mixed'
        sys.argv=[P+'.cli','simulate',str(folder/'head.json'),'--out',str(folder/'head_out.json')]
        cli.main()
        write(folder/'head_cp.json',read(folder/'head_out.json')['checkpoint'])
    if phase=='tail':
        # Prove refusals happen before a single new power step.
        original=jp._compute
        def forbidden(*args,**kwargs):
            raise RuntimeError('new segment evaluated despite prefix conflict')
        jp._compute=forbidden
        try:
            for k,item in read(d/'negative_plan.json').items():
                src=d/'refused'/(k+'.json')
                p=d/item['checkpoint']
                sys.argv=[P+'.cli','resume',str(src),'--checkpoint',str(p),'--out',str(d/'refused'/(k+'_out.json'))]
                try: cli.main()
                except ValueError as e:
                    actual[k]=dict(command='resume',input=filehash(src),disk_checkpoint=filehash(p),
                                   error=str(e),before_compute=True)
                else:raise AssertionError('accepted inconsistent '+k)
        finally:jp._compute=original
    write(d/(phase+'_receipts.json'),actual)


def run(out):
    home=N.parents[2]
    d=out/'evidence/state131'
    need(out.is_relative_to(N/'local') and not d.exists(),'fresh local destination')
    write(d/'plan.json',issue_inputs(d))
    def stage(phase):
        subprocess.run([sys.executable,'-B','-X','utf8','-m',P+'.tests.history_extra',
                        '--out',str(out),'--phase',phase,'--parent',str(os.getpid())],check=True,cwd=home)
        print('history',phase,'batch closed',flush=True)
    stage('full')
    stage('head')
    stage('mid')
    write(d/'negative_plan.json',issue_conflicts(d))
    stage('tail')
    data=summary(d)
    write(out/'evidence/history_extra.json',data)
    review(out)
    print('JP132 history, inherited S03',data['tested'],'cases,',data['expected_rejections'],'refused before computation')

POS=set('release same_hardware_move prior_zero D01 D02 D07 D13 midnight filled new_control new_load new_weather permutation replay_CPU replay_weather slot_order twice unused'.split())
REFUSALS={
 'model_drift':'GPU mismatch: mixed physical models dep_G','past_nonfinite':'history loads non-finite execution ratio','D15':'checkpoint job/instance identity','D16':'hosts/T',
 'prior_version':'旧版断点不可续算','bad_checksum':'checkpoint checksum','missing_thermal':'checkpoint state unavailable',
 'shifted_clock':'checkpoint clock','partial':'checkpoint partial','wrong_signature':'signature',
 'proof_removed':'checkpoint history','past_CPU':'jobs/moving','past_basis':'jobs/moving','past_template':'jobs/moving',
 'past_job_absent':'jobs/moving','past_job_duplicate':'jobs/moving','past_bare':'bare/T/3','past_state':'states/T',
 'host_source':'hosts/T','past_ratio':'loads/G','past_mix':'loads/G','past_unit':'loads/G','past_card':'loads/G',
 'weight_map':'bindings/instance/i2','weights_only':'hosts/H2','malformed_weights':'hosts/H2','past_control':'actions/site',
 'past_temperature':'weather/site','weather_missing':'weather/site','weather_source':'weather/site',
 'one_second':'weather/site','gap':'weather/site','duplicate':'weather/site','new_edge':'boundary inserted',
 'finished_job_missing':'jobs/started','twice_history':'jobs/moving','removed_edge':'boundary removed','clock_gap':'time/site/version'
}

def normalized_input(x,t):
    s=x['schedule']
    out={}
    for k in ('jobs','loads','states','bare','weather','actions'):
        by={}
        records=s[k] if k in s else x[k]
        for raw in records:
            if raw['end']<=t or t<raw['start']:continue
            r=copy(raw)
            r.pop('duration_s',None)
            obj='site'
            if k=='jobs':
                obj=r['job_id']
                r['slots'].sort()
            else:
                del r['start'],r['end']
                if k=='loads':
                    obj=r['group']
                    for seq in r['instances'].values():seq.sort()
                    for p in ('rho_exec','rho_batch_exec','rho_online_exec'):
                        value=Decimal(str(r[p]))
                        q=value.normalize().as_tuple()
                        r[p]=[q.sign,list(q.digits),q.exponent] if value else [0,[],0]
                if k=='states':obj=r['host_id']
                if k=='bare':obj=f"{r['host_id']}/{r['slot']}"
            by.setdefault(obj,[]).append(digest(r))
        out[k]={obj:digest(sorted(vals)) for obj,vals in by.items()}
    return out

def review_state(request,cp,segs):
    need(cp and cp['version']=='JP132-state-1','state version')
    need(changed_cp(cp)==cp and cp['signature']==digest(cp['lock']),'state checksum or lock')
    need(cp['time']==cp['thermal']['start']==segs[-1]['end'],'continuation clock')
    need(cp['thermal']==segs[-1]['facility']['next_state'],'thermal boundary')
    need(len(segs)==len(cp['history']),'checkpoint segment count')
    for r,row in zip(segs,cp['history'],strict=True):
        for k in ('start','end','duration_s','power_kW'):
            need(r[k]==row[k],'checkpoint segment '+k)
        need(row['thermal_sha256']==digest(r['facility']['next_state']),'thermal fingerprint')
        need(row['proof']==normalized_input(request,r['start']),'resubmitted inputs')
    cut=cp['time']
    jobs=request['schedule']['jobs']
    live={j['job_id'] for j in jobs if j['start']<cut<j.get('actual_end',j['end'])}
    pending={k:[] for k in live}
    for item in jobs:
        if item['job_id'] not in live or item['end']<=cut:continue
        q=copy(item)
        q.pop('duration_s',None)
        q.setdefault('actual_start',item['start'])
        q.setdefault('actual_end',item['end'])
        q['slots'].sort()
        pending[q['job_id']].append(q)
    for seq in pending.values():seq.sort(key=lambda row:row['start'])
    need(cp['commitments']==pending and cp['commitment_sha256']==digest(pending),'independent commitment mismatch')
    need(cp['time']==request['schedule']['end'],'report end')
    need(segs[0]['start']==cp['thermal']['_origin'],'simulation origin')

def trajectory(rows):
    data=copy(rows)
    for seg in data:
        for item in seg['inference']:item.pop('cache_hit',None)
    return data

def summarize_pair(d,k,receipts):
    a=d/k
    def result(stage,previous):
        f=a/(stage+'_out.json')
        receipt=receipts[stage][k]
        expected='resume' if previous else 'simulate'
        need(receipt['command']==expected and receipt['result']==filehash(f),k+' result')
        need(receipt['input']==filehash(a/(stage+'.json')),k+' input')
        if previous:
            handoff=a/(previous+'_cp.json')
            need(receipt['disk_checkpoint']==filehash(handoff),k+' disk handoff')
            need(read(handoff)==read(a/(previous+'_out.json'))['checkpoint'],'disk content')
        r=read(f)
        need(r['rules']['joint']=='JP-1.3.2',k+' backend version')
        return r
    full=result('full',None)
    review_state(read(a/'full.json'),full['checkpoint'],full['segments'])
    seq=['head','mid','tail'] if k=='twice' else ['head','tail']
    joined=[]
    splits=[]
    prev=None
    for stage in seq:
        partial=result(stage,prev)
        inp=read(a/(stage+'.json'))
        rows=partial['segments']
        need(partial['previous_segments']==len(joined),k+' incorrect previous_segments')
        need(rows[0]['start']==inp['schedule']['start'] and rows[-1]['end']==inp['schedule']['end'],k+' new range')
        if joined:need(rows[0]['start']==joined[-1]['end'],k+' discontinuity')
        joined.extend(rows)
        review_state(inp,partial['checkpoint'],joined)
        splits.append(dict(phase=stage,previous_segments=partial['previous_segments'],new_segments=len(rows),
                           start=rows[0]['start'],end=rows[-1]['end']))
        prev=stage
    need(trajectory(full['segments'])==trajectory(joined),k+' host, training, slot, metering or thermal drift')
    for field in ('summary','quarter','hour','training_stats','checkpoint','meta','rules'):
        need(full[field]==partial[field],k+' '+field)
    need(full['previous_segments']==0 and full['summary']['coverage']==1,k+' coverage')
    eq=digest(trajectory(joined))
    return dict(id=k,status='returned',input='evidence/state131/'+k+'/',actual=dict(
        full_kWh=full['summary']['center_kWh'],resume_kWh=partial['summary']['center_kWh'],
        duration_s=full['summary']['duration_s'],quarters=len(full['quarter']),hours=len(full['hour']),
        trajectory_sha256=eq,checkpoint_sha256=partial['checkpoint']['checksum'],stages=splits))

def summary(d):
    before=read(d/'mixed/diagnosis_13.json')
    mismatch=REFUSALS['model_drift']
    need(before['version']=='JP-1.3' and mismatch in before['full_error'] and before['tail']['coverage']==1,
         'missing 1.3 mixed hardware diagnosis')
    need(mismatch in read(d/'mixed/full_error.json')['error'],'mixed hardware acceptance')
    need(read(d/'mixed/head_out.json')['checkpoint']==read(d/'mixed/head_cp.json'),'mixed checkpoint handoff')
    before=read(d/'release/diagnosis_13.json')
    need(before['version']=='JP-1.3' and 'reuse conflicts' in before['tail_error'] and before['full']['coverage']==1,
         'missing 1.3 release diagnosis')
    pos=read(d/'plan.json')
    neg=read(d/'negative_plan.json')
    need(set(pos)==POS and set(neg)==set(REFUSALS),'test ID set')
    receipts={k:read(d/(k+'_receipts.json')) for k in ('full','head','mid','tail')}
    for stage,batch in receipts.items():
        expected={'twice'} if stage=='mid' else POS|set(REFUSALS) if stage=='tail' else POS
        need(set(batch)==expected,'phase ID set '+stage)
    rows=[summarize_pair(d,k,receipts) for k in sorted(POS)]
    for k,criterion in REFUSALS.items():
        exp=neg[k]
        src='refused/'+k+'.json'
        pair=receipts['tail'][k]
        need(pair['command']=='resume' and pair['before_compute'] is True,k+' refusal stage')
        need(pair['input']==filehash(d/src) and pair['disk_checkpoint']==filehash(d/exp['checkpoint']),k+' negative handoff')
        issue=pair['error']
        need(criterion in issue,k+' cause '+issue)
        if 'checkpoint history' in issue:
            need('回退' in issue and '补传' in issue and '重算' in issue,k+' suggested action')
        if k in {'gap','one_second','duplicate','new_edge'}:
            start=read(d/src)['weather'][0]['start']
            need(f'[{shift(start,150)},{shift(start,151)})' in issue,k+' exact interval')
        rows.append(dict(id=k,status='rejected',input='evidence/state131/'+src,actual=pair,
                         reason_required=criterion,checkpoint='evidence/state131/'+exp['checkpoint']))
    return dict(tested=len(rows),passed=len(rows),expected_rejections=len(REFUSALS),rows=rows,
                max_center_abs_diff_kWh=max(abs(r['actual']['full_kWh']-r['actual']['resume_kWh'])
                    for r in rows if r['status']=='returned'),
                CLI_batches=['full','head','mid','tail'],trajectory_exclusions=['inference.cache_hit'])

def review(out):
    e=Path(out)/'evidence'
    expected=summary(e/'state131')
    need(read(e/'history_extra.json')==expected,'history_extra.json differs from independent review')
    return {k:v for k,v in expected.items() if k!='rows'}
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--phase',choices=['full','head','mid','tail'])
    parser.add_argument('--parent',type=int)
    args=parser.parse_args()
    out=args.out.resolve()
    if args.phase:invoke(out/'evidence/state131',args.phase,args.parent)
    else:run(out)

