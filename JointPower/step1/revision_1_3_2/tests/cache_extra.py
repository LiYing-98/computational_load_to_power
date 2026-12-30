"""Exercise both caches, callers and CLI. Replay assertions below use only the standard library."""
from pathlib import Path
import math,hashlib,json,sys,subprocess,argparse
from copy import deepcopy as clone
from unittest.mock import patch
N=Path(__file__).resolve().parents[1]
def sig(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,allow_nan=False).encode()).hexdigest()
def clean(x):
    return {k:v for k,v in x.items() if k not in ('cache_hit','request','group','instance_id','slots','limits','weights','basis','inputs')}
def run(out):
    from .guard import protect
    protect()
    from ..src import gpu as g,backend as m
    from ..src.schema import read,save,prepare,ROOT,ratio
    from ..cli import load_case
    assert out.is_relative_to(N/'local') and __debug__
    e=out/'evidence/cache131'
    x=load_case(N.parent/'revision_1_3/cases/shared.json')
    c,s=x['config'],x['schedule']
    d=c['deployments']['G']
    assert (d['L'],d['B'])==('L3','B3')
    pins=clone(g.ref.PINS)
    other=dict(clone(d),deployment_id='independent',L='L0',B='B1')
    calls=[]
    def put(k,params,actual,status='returned'):
        calls.append(dict(id=k,input=params,actual=actual,status=status))
    for name,query in [('resolve',lambda:g.resolve(d)),('resolve_models',lambda:m.resolve_models(c,s)['G'])]:
        y=query()
        before=sig(y)
        alt=sig(g.resolve(other))
        original=g.predict(other,.23,4000)
        y['levels']['L0']['identity']['fit_id']='changed'
        y['levels']['B3']['identity'].clear()
        y['combinations'][0].clear()
        y['available_pairs'].clear()
        y['ledger'][g.GPU]['candidates'][0].clear()
        y['ledger'][g.GPU]['dependencies'].append('tamper')
        y['auxiliary']['source_context']['model_type']='other'
        after=sig(query())
        put(name,['levels','combinations','available_pairs','ledger','auxiliary'],dict(before=before,after=after,
            alternate=alt,alternate_after=sig(g.resolve(other)),pins=g.ref.PINS==pins,
            prediction=original,prediction_after=g.predict(other,.23,4000)))
    y=m.simulate_period(**x)
    before=sig(y)
    y['rules'].clear()
    y['validation']['models'].clear()
    y['checkpoint']['history'][0]['power_kW'].clear()
    y['segments'][0]['hosts'][0]['allocation'].clear()
    put('response','rules, checkpoint, validation and host',dict(before=before,after=sig(m.simulate_period(**x))))
    def invoke(case,cache,stage):
        c,s=case['config'],case['schedule']
        cc,_=prepare(c,s)
        dep=cc['deployments']['G']
        r=ratio(s['loads'][0])
        if stage=='request':
            slots=s['loads'][0]['instances']['i1']
            from ..src.schema import limit
            lim=[limit(cc['hosts'][h],i) for h,i in slots]
            return g.predict(dep,r,cache=cache,physical=(slots,lim))
        return segment(case,cc,cache)['inference'][0]
    def segment(case,cc,cache):
        s=case['schedule']
        a,b=s['start'],s['end']
        return m._compute(cc,s,a,b,m.stamp(b)-m.stamp(a),case['weather'][0],{},m.facility.initial(cc['site'],a),cache)
    for stage in ['request','segment']:
        cache={}
        for key in ['cold','repeat','source','L','B','rho','limit','projection','rule','again']:
            case=clone(x)
            dep=case['config']['deployments']['G']
            if key=='source':dep.update(version='newly verified source')
            if key=='L':dep.update(L='L1')
            if key=='B':dep.update(B='B1')
            if key=='rho':
                a=str(math.nextafter(.23,1))
                case['schedule']['loads'][0].update(rho_exec=a,rho_online_exec='0',rho_batch_exec=a)
            if key=='limit':case['config']['hosts']['H1']['limit_W']=400
            if key=='projection':dep['features'][g.C]=192;dep['features'].pop('x_p5_max_num_seqs_per_gpu')
            with patch.dict(m.RULES,{'joint':'diagnostic-version'} if key=='rule' else {}):
                z=invoke(case,cache,stage)
                compare=invoke(case,None,stage)
                put(stage+'/'+key,dict(case=case,rules=clone(m.RULES)),dict(live=clone(z),control=compare))
                z['used_W']=-1
                if 'warnings' in z and isinstance(z['warnings'],list):z['warnings'].clear()
    # Redirect both stat and content only for the selected file. Never touch the source.
    original_stat=Path.stat
    original_read=Path.read_bytes
    cc,_=prepare(c,s)
    for level,real,wrong in [('L3',g.reference('L3').model_path,g.reference('L0').model_path),
                             ('B3',ROOT/g.binding('B3')['path'],ROOT/g.binding('B1')['path'])]:
        for kind,repl in [('absent',N/'local/missing_nonexistent.joblib'),('wrong',wrong)]:
            cache={}
            first,second=(segment(x,cc,cache)['inference'][0] for _ in range(2))
            reads=[]
            def stat(p,*a,**kw):
                if p==real:reads.append('stat')
                return original_stat(repl if p==real else p,*a,**kw)
            def content(p):
                if p==real:reads.append('read')
                return original_read(repl if p==real else p)
            with patch.object(Path,'stat',stat),patch.object(Path,'read_bytes',content):
                broken=segment(x,cc,cache)
            restored=segment(x,cc,cache)
            put(level+'/'+kind,dict(selected=real.relative_to(ROOT).as_posix(),changed_to=kind,
                actual_hash=hashlib.sha256(original_read(real)).hexdigest(),
                substitute_hash=hashlib.sha256(original_read(wrong)).hexdigest() if kind=='wrong' else None),
                dict(first=first,second=second,reads=reads,fault=broken['inference'][0],
                     center=broken['power_kW']['center'],restored=restored['inference'][0]),'unavailable')
    # Explicitly include unresolved / advisory conditions alongside normal examples in path_run.
    for name in ['no_limit','missing_feature']:
        src=N.parent/'revision_1_3/cases'/(name+'.json')
        case=load_case(src)
        for cmd,func in [('resolve',m.resolve_models),('validate',m.validate_config)]:
            dest=e/(name+'_'+cmd+'.json')
            expected=func(case['config'],case['schedule'])
            subprocess.run([sys.executable,'-B','-X','utf8','-m','JointPower.step1.revision_1_3_2.cli',
                            cmd,str(src),'--out',str(dest)],cwd=ROOT,check=True)
            put('cli/'+name+'/'+cmd,src.name,dict(python=expected,cli=read(dest)))
    save(out/'evidence/cache_extra.json',dict(tested=len(calls),passed=len(calls),expected_rejections=0,rows=calls))
    print(len(calls),'cache probes')
def review(out):
    data=json.loads((out/'evidence/cache_extra.json').read_bytes())
    rows={x['id']:x for x in data['rows']}
    assert len(rows)==len(data['rows'])==data['tested']==data['passed']==31
    for name in ['resolve','resolve_models','response']:
        y=rows[name]['actual']
        assert y['before']==y['after']
        if name!='response':
            assert y['alternate']==y['alternate_after'] and y['pins'] and y['prediction']==y['prediction_after']
    for stage in ['request','segment']:
        items={}
        for k in ['cold','repeat','source','L','B','rho','limit','projection','rule','again']:
            y=rows[stage+'/'+k]['actual']
            r=y['live']
            assert r['cache_hit']==(k in ('repeat','again')) and not y['control']['cache_hit']
            assert dict(r,cache_hit=False)==y['control'] and r['used_W']>0
            items[k]=r
        assert len({r['cache_key'] for r in items.values()})==8
        if stage=='segment':assert len({r['request'] for r in items.values()})==8
        assert items['rho']['rho']==math.nextafter(items['cold']['rho'],1)
        assert items['cold']['reference_input_sha256']!=items['projection']['reference_input_sha256']
        assert items['source']['values_sha256']==items['cold']['values_sha256']
        assert items['source']['source_sha256']!=items['cold']['source_sha256']
        assert items['limit']['limit_W']==1600
    for level in ('L3','B3'):
        for kind in ('absent','wrong'):
            x=rows[level+'/'+kind]
            y=x['actual']
            assert y['first']['cache_hit']==False and y['second']==dict(y['first'],cache_hit=True)
            assert x['input']['actual_hash']==y['first']['ref_sha256' if level=='L3' else 'sha256']
            assert x['input']['substitute_hash']!=x['input']['actual_hash']
            assert level in y['fault']['error'] and y['center'] is y['fault']['used_W'] is None
            assert 'stat' in y['reads'] and ('read' in y['reads'])==(kind=='wrong')
            assert y['restored']==y['first']
    for name in ('no_limit','missing_feature'):
        for cmd in ('resolve','validate'):
            y=rows['cli/'+name+'/'+cmd]['actual']
            assert y['python']==y['cli']==json.loads((out/'evidence/cache131'/(name+'_'+cmd+'.json')).read_bytes())
            if cmd=='resolve':assert not y['cli']['G']['readiness']['instance_metering_ready']
    return dict(tested=len(rows),passed=len(rows),unavailable=4,cache_paths=2,hits_in_sequences=4,misses_in_sequences=16)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    run(p.parse_args().out.resolve())
