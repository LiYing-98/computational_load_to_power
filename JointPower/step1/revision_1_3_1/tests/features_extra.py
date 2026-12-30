"""S05/S06. Capture the actual resolver first. review(out) uses only stdlib."""
import argparse
import ast
import csv
import hashlib
import json
import math
from copy import deepcopy
from pathlib import Path
from statistics import median, pstdev

N=Path(__file__).resolve().parents[1]
P='transformers4571_modeling_qwen3_moe'
M='moe_intermediate_size'
A='active_expert_count'
STEP3='step3/scripts/reconstruct_planned_workload.py'
STEP3_SHA='16a6dae4a307770b2f7a8c54bd454567ee4781592fac727f41c5ae9ade5df4c8'
LEVELS=('L0','L0A','L1','L2','L3','L4')


def read(p):
    def unique(pairs):
        if len(dict(pairs))!=len(pairs):
            raise ValueError('duplicate key '+p.name)
        return dict(pairs)
    def invalid(v):
        raise ValueError(v)
    return json.loads(p.read_bytes(),object_pairs_hook=unique,parse_constant=invalid)


def columns():
    with (N/'contracts/rules.csv').open(encoding='utf-8-sig',newline='') as h:
        return {int(r['id']):r['key'] for r in csv.DictReader(h)}


def scenarios():
    # BASE fixtures are raw inputs, not the frozen 1.3 answers.
    raw=read(N/'task13/inputs/resolution.json')
    source={r['case_id']:r['source'] for r in raw}
    assert len(raw)==len(source)==23
    F=columns()
    def fixture(name='base_L4',L='L4',B='B5',fields=None,remove=(),ctx=None):
        x=dict(deepcopy(source[name]),L=L,B=B)
        for i in remove:
            del x['features'][F[i]]
        for i,v in (fields or {}).items():
            x['features'][F[i]]=v
        if ctx:
            x.setdefault('context',{}).update(ctx)
        return x
    def shift(x,**kwargs):
        y=deepcopy(x)
        y.setdefault('context',{}).update(kwargs)
        return y
    cases={}
    def add(key,x):
        assert key not in cases
        cases[key]=deepcopy(x)
    u=fixture()
    del u['context']['model_type']
    for l,b in [('L0','B1'),('L3','B5'),('L4','B5')]:
        add('m_pending_'+l,dict(u,L=l,B=b))
    add('m_type_null',shift(u,model_type=None))
    add('m_type_confirmed',shift(u,model_type='qwen3_moe'))
    add('m_type_conflict',shift(dict(u,L='L0',B='B1'),model_type='gemma3_text'))
    add('m_profile_repair',shift(u,model_profile=source['profile_route']['context']['model_profile']))
    add('m_profile_conflict',fixture('profile_route',ctx={'model_type':'gemma3_text'}))
    for k in ('missing_p90','explicit_null_p90'):
        add('m_'+k,fixture(k,'L1','B5'))
    for k,l,b in [('base_L0','L0','B1'),('unsupported_peak','L3','B5'),('no_KV','L3','B1'),
                  ('no_expert_basis','L3','B5'),('strip_six','L4','B5'),('direct_hardware','L1','B4')]:
        add('m_'+k,fixture(k,l,b))
    fp32=fixture('base_L0','L0','B1',{3:'fp32',8:32,7:125})
    add('m_peak_missing',fp32)
    for k,v in [('known',77.5),('null',None),('zero',0),('bool',True)]:
        x=deepcopy(fp32)
        x['features'][F[14]]=v
        add('m_peak_'+k,x)
    add('m_peak_mismatch',fixture('base_L0','L0','B1',{14:77.5}))
    add('m_peak_combined',fixture(fields={3:'fp32',8:32,7:125}))
    for k,v in [('high',[256,128,350,370,50,384,100]),('low',[178,306,350,370,50,384,100]),
                ('old',[256,128,128,128,50,384,10]),('boundary',[200,128,300,350,50,384,72]),
                ('inside',[200,128,300,350,50,384,72-1e-10]),
                ('outside',[200,128,300,350,50,384,72-1e-6]),
                ('unknown',[200,128,300,350,50,384,None])]:
        add('t_'+k,fixture(fields=dict(enumerate(v,47))))
    for b in ('approximate','different_population'):
        z=shift(cases['t_high'],length_summary_basis=b)
        add('t_defer_'+b,z)
        add('t_low_tier_'+b,dict(z,L='L0',B='B1'))
    add('t_list_precedence',shift(cases['t_defer_approximate'],planned_lengths=[17,19,77,79,113]))
    for label,seq in [('one',[71]),('const',[69,69,69,69]),('two',[11,299]),
                      ('even',[7,50,241,320,1700,37]),('odd',[31,57,21,23,327]),
                      ('duplicates',[121,121,121,1800,121,3,3])]:
        for count in (1,5):
            add('t_raw_'+label+'_'+str(count),fixture(remove=range(47,54),
                ctx={'planned_lengths':seq,'repeat_count':count}))
    # Recalculate mixed-layer external matrices, varying both g and D.
    def external(dense,total_expert_product,gate):
        x=fixture('legacy_ready')
        v=x['features']
        layers=int(v[F[29]])
        h,mean=v[F[30]],v[F[47]]
        new_mlp=2*gate*h*(dense*v[F[31]]+(layers-dense)*total_expert_product)
        attention=4*layers*v[F[34]]*v[F[32]]
        v.update({F[5]:'gated' if gate==3 else 'non_gated',F[36]:dense,F[37]:layers-dense,
                  F[42]:(layers-dense)/layers,F[43]:dense/layers,F[59]:new_mlp*mean,
                  F[63]:v[F[57]]/mean+new_mlp+attention*(mean+1)})
        if dense==layers:
            v[F[2]]='Dense Transformer'
        return x
    proof=dict(model_type='qwen3_moe',shared_absence_basis=P)
    for k,d,j,e,g in [('moe',0,1536,8,3),('mixed',13,640,5,2),('gated',35,768,4,3)]:
        x=shift(external(d,j*e,g),**proof)
        for name,params in [('width',{M:j}),('active',{A:e}),('both',{M:j,A:e}),
                            ('bad_width',{M:j-1}),('bad_active',{A:e-1 if e!=5 else 7}),
                            ('bad_both',{M:j,A:e+1})]:
            # 768*4 also permits 3 active experts. Test 5 instead.
            if k=='gated' and name=='bad_active':
                params[A]=5
            add('e_'+k+'_'+name,shift(x,**params))
    add('e_dense',shift(external(94,0,2),model_type='gemma3_text',active_expert_count=7))
    add('e_legacy',fixture('legacy_ready'))
    for name,context in [('unconfirmed',dict(model_type='unverified')),('no_proof',dict(model_type='qwen3_moe')),
                         ('pending',dict(shared_absence_basis=P)),('kv',dict(deployment_dtype={'dtype':'bfloat16'}))]:
        add('e_'+name,fixture('legacy_ready',ctx=dict(context,active_expert_count=7)))
    add('e_unsupported',fixture('legacy_ready',fields={5:'unknown'},ctx=dict(proof,active_expert_count=7)))
    add('e_kv_bad',fixture('legacy_ready',ctx=dict(proof,active_expert_count=8,deployment_dtype={'dtype':'fp8'})))
    add('e_both_recomputed',fixture('legacy_ready',ctx=dict(source['base_L4']['context'])))
    for key,delta in [('inside',2e-11),('outside',2e-9)]:
        x=deepcopy(cases['e_moe_active'])
        # Omit one external field so this remains a partial feasibility test.
        del x['features'][F[63]]
        x['features'][F[59]]*=1+delta
        add('e_tol_'+key,dict(x,L='L0',B='B1'))
    return cases


def collect(out):
    from ..src import gpu
    from ..src.schema import save
    from .guard import protect
    import numpy as np
    protect()
    # Execute the actual hash-pinned pure function isolated from dataset loaders.
    code=(N.parents[2]/STEP3).read_bytes()
    assert hashlib.sha256(code).hexdigest()==STEP3_SHA
    fn,=[t for t in ast.parse(code).body if isinstance(t,ast.FunctionDef) and t.name=='aggregate_planned_lengths']
    sandbox={'np':np}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),STEP3,'exec'),sandbox)
    rows=[]
    for key,x in scenarios().items():
        r=dict(id=key,scope='S05' if key.startswith('m_') else 'S06',input=deepcopy(x))
        ctx=x.get('context',{})
        try:
            y=gpu.resolve(x)
        except ValueError as exc:
            r.update(status='rejected',actual={'error':str(exc)})
        else:
            info={k:y[k] for k in ('available','available_pairs','missing','missing_inputs','all_missing_inputs',
                'values','auxiliary','rule_version','source_sha256','values_sha256')}
            info['sources']={k:v['source'] for k,v in y['ledger'].items()}
            r.update(status='returned',actual=info)
        if 'planned_lengths' in ctx:
            r['step3']=sandbox[fn.name](ctx['planned_lengths'],ctx.get('repeat_count',1))
        assert r['input']==x
        rows.append(r)
    save(out/'evidence/features_extra.json',dict(tested=len(rows),passed=len(rows),
         expected_rejections=sum(r['status']=='rejected' for r in rows),rows=rows,
         function=fn.name,source=STEP3,sha256=STEP3_SHA))
    print(review(out))


def recompute(lengths,repeat):
    x=sorted(lengths)
    n=len(x)
    def q(p):
        rank=p*(n-1)
        k=int(rank)
        return x[k]+(x[min(k+1,n-1)]-x[k])*(rank-k)
    return dict(planned_request_count=n*repeat,planned_unique_prompt_count=len(set(x)),
                planned_total_input_tokens=sum(x)*repeat,planned_sum_input_tokens_squared=sum(i*i for i in x)*repeat,
                planned_input_tokens_min=x[0],planned_input_tokens_max=x[-1],planned_input_tokens_mean=sum(x)/n,
                planned_input_tokens_p50=median(x),planned_input_tokens_p90=q(.9),
                planned_input_tokens_p95=q(.95),planned_input_tokens_std=pstdev(x))


def independently_derive(v,ctx,stats):
    mean=stats['planned_input_tokens_mean']
    moment=stats['planned_sum_input_tokens_squared']/stats['planned_request_count']
    projection=4*v[29]*v[30]*v[32]*(v[34]+v[35])
    attention=4*v[29]*v[34]*v[32]
    mlp=2*(3 if v[5]=='gated' else 2)*v[30]*(v[36]*v[31]+v[37]*ctx[M]*ctx[A])
    kv=4*v[29]*v[35]*v[32]  # bfloat16 used by the source fixtures
    z=[stats['planned_input_tokens_'+k] for k in ('mean','p50','p90','p95','min','max','std')]
    z.extend([moment,math.sqrt(moment),z[-1]/mean,projection*mean,attention*moment,mlp*mean,
              kv*mean,kv*z[3],kv*z[5],projection+mlp+attention*(mean+1)])
    return dict(enumerate(z,47))

def signature(x):
    return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),
                                     allow_nan=False).encode('utf8')).hexdigest()


def review(out):
    doc=read(Path(out)/'evidence/features_extra.json')
    assert __debug__ and doc['sha256']==STEP3_SHA and doc['source']==STEP3 and doc['function']=='aggregate_planned_lengths'
    inputs=scenarios()
    rows={r['id']:r for r in doc['rows']}
    assert len(rows)==len(doc['rows'])==len(inputs)==doc['passed']==doc['tested'] and set(rows)==set(inputs)
    metrics={k:dict(tested=0,passed=0,expected_rejections=0,max_abs_diff=0.,max_rel_diff=0.,
                    checks=0,by_unit={}) for k in ('S05','S06')}
    F=columns()
    errors={'m_type_conflict':['shared_absence_basis','context.model_type',P,'gemma3_text'],
            'm_profile_conflict':['profile conflict','context.model_type','context.model_profile','qwen3_moe','gemma3_text'],
            'm_peak_mismatch':[F[14],'Step8.reference_profile','supplied','77.5','2250'],
            'm_peak_zero':['invalid sign',F[14]],'m_peak_bool':['invalid number',F[14]],
            'e_kv_bad':['external conflict',F[60],'independent','supplied']}
    for k in ('t_high','t_low','t_old','t_outside'):
        errors[k]=['abs(mean-p50) <= std','excess','gap','tolerance']
    dims={'m_base_L0':(1,2),'m_direct_hardware':(3,5),'m_no_KV':(5,6),'m_no_expert_basis':(5,6),
          'm_missing_p90':(4,5),'m_explicit_null_p90':(4,6),'m_unsupported_peak':(5,6),
          'm_peak_missing':(0,0),'m_peak_combined':(0,0),'m_peak_known':(1,2),'m_peak_null':(1,2),
          'm_type_null':(5,6),'t_unknown':(4,6),'e_unsupported':(5,6),'e_tol_inside':(5,6)}
    prompts={'m_type_null':['context.model_type'],'m_pending_L4':['context.model_type'],
             'm_peak_missing':[F[14]],'m_peak_combined':[F[14]],'m_missing_p90':[F[49]],'t_unknown':[F[53]]}
    for key in inputs:
        if key.startswith('m_pending_'):
            dims[key]=(5,6)
        if key.startswith(('t_defer_','t_low_tier_')):
            dims[key]=(4,5)
            if key.startswith('t_defer_'):
                prompts[key]=['context.planned_lengths']
        if key.startswith('e_') and ('_bad_' in key or key=='e_tol_outside'):
            errors[key]=['external conflict',F[59]]
            errors[key]+= (['independent','supplied'] if key.endswith('both')
                          else ['no compatible positive integer','residual','tolerance','known_value'])
    for key,x in inputs.items():
        row=rows[key]
        scope='S05' if key.startswith('m_') else 'S06'
        assert row['scope']==scope and signature(row['input'])==signature(x),key
        stat=metrics[scope]
        stat['tested']+=1
        def compare(a,b,unit):
            assert type(a) in (int,float) and type(b) in (int,float) and math.isfinite(a) and math.isfinite(b)
            delta=abs(a-b)
            scale=max(abs(a),abs(b))
            assert delta<=max(1e-12,1e-10*scale),(key,a,b)
            stat['checks']+=1
            stat['max_abs_diff']=max(stat['max_abs_diff'],delta)
            stat['max_rel_diff']=max(stat['max_rel_diff'],delta/scale if scale else 0.)
            stat['by_unit'][unit]=max(stat['by_unit'].get(unit,0.),delta)
        y=row['actual']
        ctx=x.get('context',{})
        v={i:x['features'][f] for i,f in F.items() if f in x['features']}
        if key.startswith(('e_moe_','e_mixed_','e_gated_','e_tol_')):
            # Independent bounded search, not the backend's inverse formula.
            assert ctx['model_type']=='qwen3_moe' and ctx['shared_absence_basis']==P
            g={'gated':3,'non_gated':2}[v[5]]
            unit=2*g*v[30]*v[47]
            floor=v[36]*v[31]*unit
            slope=v[37]*unit*ctx.get(M,1)*ctx.get(A,1)
            assert slope>0 and floor<v[59]
            limit=1 if M in ctx and A in ctx else int((v[59]-floor)/slope)+2
            assert 1<=limit<10000
            compatible=any(math.isclose(floor+j*slope,v[59],rel_tol=1e-10,abs_tol=1e-12)
                           for j in range(1,limit+1))
            assert compatible==(key not in errors),key
        if key in errors:
            assert row['status']=='rejected' and all(word in y['error'] for word in errors[key]),(key,y.get('error'))
            if key.startswith('t_'):
                detail=ast.literal_eval(y['error'].split('violated ',1)[1])
                gap=abs(v[47]-v[48])
                tol=max(1e-12,1e-10*max(gap,v[53]))
                assert gap-v[53]>tol
                assert detail==dict(mean=v[47],p50=v[48],std=v[53],gap=gap,excess=gap-v[53],
                                    tolerance=tol,unit='token',method='linear',ddof=0)
            stat['expected_rejections']+=1
        else:
            assert row['status']=='returned',key
            assert y['source_sha256']==signature(x) and y['values_sha256']==signature(y['values'])
            z={i:y['values'][f] for i,f in F.items() if f in y['values']}
            aux=y['auxiliary']
            assert y['rule_version']==aux['rule_version']=='JP1.3.1/static.2' and aux['source_context']==ctx
            n,m=dims.get(key,(6,6))
            pairs=[l+'+B'+str(b) for l in LEVELS[:n] for b in range(m)]
            assert y['available_pairs']==pairs and y['available'] is (x['L']+'+'+x['B'] in pairs),key
            assert [r['key'] for r in y['missing_inputs']]==prompts.get(key,[]),key
            for r in y['missing_inputs']:
                assert r in y['all_missing_inputs'] and set(r['levels'])&{x['L'],x['B']}
                assert all(isinstance(r[f],str) and r[f].strip() for f in ('name_zh','unit','reason','condition','alternative'))
            if key.startswith('m_pending_') or key=='m_type_null':
                assert aux.get('model_type') is None and 'expert_proof' not in aux
                assert aux['expert_basis_status']=='pending_model_type' and aux['shared_absence_basis']==P
                assert aux['physics_blockers']==['requires_model_type']
                assert [r['key'] for r in y['all_missing_inputs']]==['context.model_type']
            if key in ('m_type_confirmed','m_profile_repair'):
                assert aux['expert_proof']['id']==P and aux['physics_derived']
            if key in ('m_peak_missing','m_peak_combined'):
                assert F[14] in y['missing'] and 14 not in z and y['missing_inputs'][0]['unit']=='TFLOP/s/GPU'
            if key=='m_peak_known':
                compare(z[14],77.5,'TFLOP/s/GPU')
                assert y['sources'][F[14]]=='supplied'
            if key in ('m_peak_null','m_unsupported_peak'):
                assert z[14] is None and y['sources'][F[14]]==('explicit_unknown' if key=='m_peak_null' else 'Step8.reference_profile')
            if key=='m_missing_p90':assert 49 not in z
            if key=='m_explicit_null_p90':assert z[49] is None
            if key=='t_unknown':assert z[53] is None and z[54] is None
            if key in ('t_boundary','t_inside'):
                assert 0<=abs(z[47]-z[48])-z[53]<=1e-10*max(abs(z[47]-z[48]),z[53])
            if 'length_summary_basis' in ctx:
                withheld=aux['length_summary']
                assert withheld['basis']==ctx['length_summary_basis'] and withheld['reason']
                assert withheld['withheld']=={F[i]:v[i] for i in v if i>=47}
                if 'planned_lengths' not in ctx:assert max(z)<47
            if 'planned_lengths' in ctx:
                seq=ctx['planned_lengths']
                stats=recompute(seq,ctx.get('repeat_count',1))
                assert set(row['step3'])==set(stats) and aux['length_stats']['planned_base_request_count']==len(seq)
                for k,val in stats.items():
                    assert row['step3'][k]==aux['length_stats'][k]
                    unit='count' if 'count' in k else 'token²' if 'squared' in k else 'token'
                    compare(row['step3'][k],val,unit)
                assert aux['physics_derived']
                for i,value in independently_derive(z,ctx,stats).items():
                    unit='token' if i<=53 or i==55 else 'token²' if i==54 else 'ratio' if i==56 else 'byte' if i in (60,61,62) else 'FLOP'
                    compare(z[i],value,unit)
            if key.startswith('e_'):
                assert all(z[i]==a and y['sources'][F[i]]=='supplied' for i,a in v.items())
                assert aux['physics_derived'] is (key=='e_both_recomputed')
                assert all(aux.get(k)==ctx.get(k) and (k in aux)==(k in ctx) for k in (M,A))
                checks=aux.get('external_checks',{})
                if key.startswith(('e_moe_','e_mixed_','e_gated_','e_tol_')) and not key.endswith('_both'):
                    info=aux['expert_feasibility']
                    assert info['compatible'] and not info['derived'] and not F[59] in checks
                    assert info['known_value']==ctx[M if M in ctx else A] and info['supplied']==v[59]
                    assert 0<=info['residual']<=info['tolerance'] and info['proof']==P
                else:
                    assert 'expert_feasibility' not in aux
                if key=='e_kv':
                    assert set(checks)=={F[i] for i in (60,61,62)}
                if key in ('e_moe_both','e_mixed_both','e_gated_both'):
                    compare(checks[F[59]]['independent'],v[59],'FLOP')
        stat['passed']+=1
    assert doc['expected_rejections']==len(errors)==sum(item['expected_rejections'] for item in metrics.values())
    return metrics


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--review',action='store_true')
    opt=ap.parse_args()
    out=opt.out.resolve()
    if opt.review:
        print(review(out))
    else:
        if not __debug__ or not out.is_relative_to(N/'local') or (out/'evidence/features_extra.json').exists():
            raise ValueError('use a fresh output directory under local with assertions enabled')
        collect(out)
