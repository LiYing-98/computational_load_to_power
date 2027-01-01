"""Live projection and provenance probes. Run through runner.call, after host_layers."""
from pathlib import Path
import sys,os,json,time,uuid,traceback,tempfile
from copy import deepcopy
from runner import N,R,A,read,sha
from stable111 import atomic,compressed,encode,load_json
sys.path.insert(0,str(R))
from JointPower.step2.revision_1_1_1.src import bridge as br,guard,hosts,profiles,paramledger
from JointPower.step2.revision_1_1_1 import query_window,resolve_bindings
from JointPower.step1.revision_1_3_2.src import gpu,catalog
if not __debug__:raise ValueError('assertions required')
F=catalog.F
pin='84a6f880f55249e6fc0b8b0e8af3c70b8c4f3b888f58b3b4ff7edf1e116b8c83'
plan=A/'plan_dep111.json'
assert sha(plan)==pin and br.N==N
sample=A/'choices/layers.json.gz'
target=A/'dep111'
def make_id():
    return 'projection-probe-'+uuid.uuid4().hex
def resolve_book(b,C,P,cfg,q,token):
    # Only profile rows are exported. No synthetic simulation or completion state.
    lock=dict(id=token,end=900,cuts=[],run='static',detail=False,scenario='group_projection',
              weather='not applicable',history=br.sig(cfg),dependencies=br.sig(q))
    ledger=guard.effective(b,C,P,cfg,q,900,lock,{},None,'C')
    return [r for r in ledger['rows'] if r.get('group') in q]

def study():
    b,C,P,cfg=br.data('C')
    z=load_json(sample)
    assert z['fixture']==read(br.O/'configs/L4_B5.json')
    base=z['fixture']['config'];sch=z['fixture']['schedule'];d0=base['deployments']['G']
    slots=sch['loads'][0]['instances']['i1']
    limits=[br.jp.limit(base['hosts'][h],i) for h,i in slots]
    # Only surrounding non-GPU metadata use C. The signed raw row with all
    # fixture inputs is P0010; the selected L/B values come from the fixture.
    P4=dict(P,cards=d0['cards'],gpu_model=base['hosts']['H1']['gpu_model'])
    def adapted(d):
        raw={k:d[k] for k in ('features','gpu_profile_id','cards','context')}
        choice=dict(profile='P0010',L=d['L'],B=d['B'])
        cfg4=dict(cfg,groups={'G':choice},profiles={'P0010':raw})
        supplied=hosts.deployment(cfg4,choice,'G',P4,d['cards'])
        assert supplied==raw
        return cfg4
    ident,source=hosts.source_row(adapted(d0),'P0010')
    assert ident=='P0010' and all(source[k]==v for k,v in d0['features'].items())
    def rows(d,q,token):
        work=dict(C,hosts=base['hosts'],bindings=base['bindings'],deployments={'G':dict(d,version=q['source_sha256'])})
        return resolve_book(b,work,P4,adapted(d),{'G':q},token)
    cases=[]
    for i,(q,rec) in enumerate(zip(z['checks'],z['receipts'],strict=True)):
        d=dict(d0,L=rec['L'],B=rec['B'])
        root=dict(base,deployments={'G':d})
        resolved=br.jp.resolve_models(root,sch)['G']
        assert br.sig(resolved)==br.sig(q)
        for side in ('L','B'):
            assert gpu._validate(q['values'],d[side])==rec['input_'+side]
        token=make_id()
        cases.append(dict(L=d['L'],B=d['B'],run_id=token,fixture_index=i,
                          source_sha256=q['source_sha256'],values_sha256=q['values_sha256'],
                          rows=rows(d,q,token)))
    q0=next(x for x in z['checks'] if x['L']==d0['L'] and x['B']==d0['B'])
    x=q0['values']; probes={}
    def probe(name,d):
        token=make_id()
        v=dict(input=d,run_id=token,start_ns=time.time_ns())
        probes[name]=v
        try:
            adapted(d)
            root=dict(base,deployments={'G':d})
            q=br.jp.resolve_models(root,sch)['G']
            v.update(selection=q,rows=rows(d,q,token))
            if q['available']:
                assert q['readiness']['instance_metering_ready']
                dep=gpu.enrich(d,root,sch)
                v.update(input_L=gpu._validate(q['values'],d['L']),
                         input_B=gpu._validate(q['values'],d['B']))
                cache={}
                v['prediction']=gpu.predict(dep,.501,physical=(slots,limits),cache=cache)
                if name=='cache':
                    v['repeat']=gpu.predict(dep,.501,physical=(slots,limits),cache=cache)
                    v['repeat_rows']=rows(d,br.jp.resolve_models(root,sch)['G'],token)
        except ValueError as exc:
            v.update(error=type(exc).__name__,reason=str(exc),stack=[t.name for t in traceback.extract_tb(exc.__traceback__)])
        v['end_ns']=time.time_ns()
        print(name,v.get('reason',v.get('selection',{}).get('available')),flush=True)
    for name,value in {
        'override':{'dtype':'fp8','kv-cache-dtype':'bfloat16'},
        'auto_fallback':{'dtype':'fp8','kv-cache-dtype':'auto'},
        'registered_auto':{'dtype':'auto'},'no_registration':{'dtype':'auto'},
        'omitted':None,'bad_dtype':{'dtype':'bf61'},'masked_bf61':{'dtype':'bf61','kv-cache-dtype':'fp8'},
        'not_str':{'dtype':True},'static':{'dtype':'bfloat16'}}.items():
        d=deepcopy(d0);ctx=d['context']
        if value is None:del ctx['deployment_dtype']
        else:ctx['deployment_dtype']=value
        if name=='no_registration':del ctx['model_profile']
        if name=='static':ctx['static_deployment']='deployment_gpqa--Qwen--Qwen3-235B-A22B-Thinking-2507--B200.yaml'
        probe(name,d)
    for name in ('external_equal','external_checked','external_missing_dtype','external_conflict','external_mean'):
        d=deepcopy(d0)
        d['features'].update({F[i]:x[F[i]] for i in ((60,) if name=='external_mean' else range(57,64))})
        if name=='external_checked':
            del d['context']['model_profile']
            d['features'].update({F[i]:x[F[i]] for i in catalog.STRUCT})
        if name=='external_missing_dtype':del d['context']['deployment_dtype']
        if name=='external_conflict':d['features'][F[60]]+=1
        probe(name,d)
    for name in ('lookup_validation','lookup_shadow_partial','lookup_no_projection','lookup_conflict'):
        d=deepcopy(d0)
        if name=='lookup_no_projection':
            # An unavailable requested pair has no projection. All fixed
            # available L levels use hardware, while B0 uses none.
            d['B']='B0';del d['context']['deployment_dtype']
        else:
            d['features'].update({F[i]:x[F[i]] for i in (catalog.HW if name=='lookup_validation' else (13,))})
        if name=='lookup_conflict':d['features'][F[13]]+=1
        probe(name,d)
    probe('cache',deepcopy(d0))
    mutations={}
    for name in ('cycle','broken','ambiguous','ledger_source'):
        changed=deepcopy(q0)
        e=changed['ledger'][F[9]]
        if name=='cycle':e['dependencies']=e['candidates'][0]['dependencies']=[F[9]]
        if name=='broken':e['dependencies']=e['candidates'][0]['dependencies']=['x_missing']
        if name=='ambiguous':e['candidates'].append(deepcopy(e['candidates'][0]))
        if name=='ledger_source':e['source']='unknown supplier'
        try:rows(d0,changed,make_id())
        except ValueError as exc:
            mutations[name]=dict(error=type(exc).__name__,reason=str(exc),key=F[9],changed=e,
                                 stack=[t.name for t in traceback.extract_tb(exc.__traceback__)])
        else:raise RuntimeError('accepted '+name)
    # Shared profile in C explicitly serves three different L and B pairs.
    fc=deepcopy(cfg)
    fc['groups']['Live'].update(L='L0',B='B0')
    fc['groups']['Batch'].update(L='L0A',B='B4')
    with tempfile.TemporaryDirectory(dir=N/'local') as td:
        p=Path(td)
        for key in ('hardware','site'):atomic(p/fc[key],(N/'configs'/fc[key]).read_bytes())
        atomic(p/'C.json',encode(fc))
        multi=resolve_bindings(None,p/'C.json')
        bc,cc,pc,obs=br.data(p/'C.json')
        _,receipts,groups,calls=profiles.estimate(bc,cc,obs,multi,1)
        hosts.confirm_projection(cc,multi,groups)
        token=make_id()
        details=dict(run_id=token,explicit=obs,selection=multi,groups=groups,calls=calls,
            receipts=receipts,rows=resolve_book(bc,cc,pc,obs,multi,token))
    return dict(cases=cases,sample=sha(sample),reference_row=ident,
        scope='Group rows from guard.effective, static projection only. C supplies surrounding metadata. G and signed P0010 determine all selected GPU inputs.'),dict(
        probes=probes,mutations=mutations,multi=details,sample=sha(sample))

def main(phase):
    start=time.time_ns()
    assert read(plan)['created_ns']<start
    tracked=[*sorted((N/'src').glob('*.py')),N/'__init__.py',Path(__file__).resolve(),N/'tests/runner.py',
             N/'tests/stable111.py',N/'configs/C.json',N/'configs/site_C.json',N/'configs/hosts_C.json',N/'configs/precision.json']
    def pins():return {s.relative_to(N).as_posix():sha(s) for s in tracked}
    files=pins()
    if phase=='study':
        data,details=study()
        out=[(A/'kv_projection.json',data),(target/'live.json.gz',details)]
    elif phase=='query':
        route='results/C/compat750'
        d=N/route
        before=sha(d/'effective.json')
        result=query_window(None,'C',d,104476,seconds=3,host='H01')
        out=[(target/'query.json',dict(route=route,before=before,after=sha(d/'effective.json'),query=result))]
    else:raise ValueError(phase)
    assert files==pins()
    for path,record in out:
        record.update(start_ns=start,end_ns=time.time_ns(),pid=os.getpid(),ppid=os.getppid(),os_name=os.name,interpreter_sha256=sha(Path(sys.executable)),argv=sys.argv[1:],files=files,plan=pin)
        raw=encode(record)
        if path.suffix=='.gz':raw=compressed(raw)
        atomic(path,raw)
        print(path.relative_to(N).as_posix(),sha(path),flush=True)
if __name__=='__main__':main(*sys.argv[1:])
