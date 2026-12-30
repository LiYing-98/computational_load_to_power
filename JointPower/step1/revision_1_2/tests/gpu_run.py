"""Fresh predictions. No acceptance answers or replay results are read."""
import argparse
from collections import defaultdict,Counter
from decimal import Decimal
from hashlib import sha256
import inspect
import json
import os
import csv
import math
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[4]
N=Path(__file__).resolve().parents[1]
BROOT=ROOT/'step8_exp_1_2/revision_2'
A=N/'task/acceptance'
def read(path):
    return json.loads(path.read_bytes())

def save(path,obj):
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf8')

def table(path,rows):
    with path.open('w',encoding='utf8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def digest(p):
    return sha256(p.read_bytes()).hexdigest()

def isolate(event,args):
    if event=='open' and isinstance(args[0], (str,bytes,os.PathLike)):
        p=os.fsdecode(args[0]).lower().replace('\\','/')
        if (('/acceptance/' in p and not p.endswith('common_features_p0010.json'))
            or '/evidence/replay/' in p or p.endswith(('history_diff.csv','cases_diff.json','_expected.csv','_expected.json'))):
            raise RuntimeError('unexpected acceptance data access')

def legacy(out):
    # Isolated 1.1 control only. Do not import the new adapter in this process.
    from step8_exp_1_2.revision import planning as old
    requests=read(BROOT/'evidence/B3/cases.json')
    origins=read(BROOT/'evidence/B3/boundary_proof.json')['origins']
    rows=[]
    for name,r in requests.items():
        if origins[name]['reference'] not in ('P0010','P0037') or origins[name]['changed_fields']:
            continue
        f=r['reference_pre_features']
        x=r['rho_request']
        bounds=old.get_bounds(f)
        assert bounds['bounds_available']
        applied=max(x,bounds['rho_min'])
        a=old.predict_power_ratio(applied,f)
        assert a['prediction_available']
        rows.append(dict(case=name,ref_id=origins[name]['reference'],rho=x,applied_rho=applied,
                         policy=a['policy_version'],method='zero_proxy' if x==0 else 'low_proxy'
                         if x<applied else a['prediction_method'],support=a['original_support_status'],
                         old_k=a['predicted_power_ratio'],rho_min=bounds['rho_min'],rho_max=bounds['rho_max']))
    table(out/'legacy_control.csv', rows)

def contracts(g,folder):
    path=folder/'contracts'
    path.mkdir(exist_ok=True,parents=True)
    fields=read(g.S8/'02_feature_engineering/feature_contract.json')['features']
    lineage={r['feature_name']:r['raw_source_file'] for r in fields}
    items=[]
    combinations=[]
    for l in g.LS:
        for b in g.BS:
            union=list(dict.fromkeys(g.COLS[l]+g.COLS[b]))
            combinations.append(dict(L=l,B=b,L_order=g.COLS[l],B_matrix_order=g.B_SPEC[b]['columns'],
                                     B_reference_order=g.COLS[b],rho_separate=True,feature_union=union))
    for k in list(g.COLS['L4'])+['rho_request']:
        definition=g.DICT[k] if k!='rho_request' else read(BROOT/'evidence/ordered_features.json')['B1'][0]
        levels=[i for i,j in g.COLS.items() if k in j]
        items.append(dict(business_field='rho_exec' if k=='rho_request' else 'features.'+k,
                          source=lineage.get(k,'execution schedule'),levels='|'.join(levels) if k!='rho_request' else 'B0..B5',
                          **{a:b for a,b in definition.items() if a not in ('level','position')}))
    table(path/'gpu_fields.csv',items)
    save(path/'gpu_combinations.json',combinations)
    save(path/'gpu_profiles.json',dict(source=g.PROFILE.relative_to(ROOT).as_posix(),
              sha256=digest(g.PROFILE),explicit_selector='gpu_profile_id',profiles=g.HARDWARE))

def run(out):
    from ..src import gpu as g
    import pandas as pd
    import numpy as np
    from contextlib import ExitStack
    raw=g.raw
    ref=g.ref
    contracts(g,out.parents[1])
    common=read(A/'common_features_P0010.json')['features']
    dep=dict(L='L3',B='B3',features=common)
    calls=[]
    store={}
    def clean(x):
        return {k:None if pd.isna(v) else v for k,v in x.items()}
    def log(level,inputs,power):
        refs=[]
        for vector in inputs:
            key=g.signature([level,vector])
            store[key]=dict(level=level,x=vector)
            refs.append(key)
        calls.append(dict(call=len(calls)+1,stage=stage,level=level,inputs=refs,outputs=power))
        return refs
    original_l=ref.ReferencePower.predict
    original_b=raw.predict_many
    def trace_l(self,frame):
        assert list(frame.columns)==g.COLS[self.level]
        ans=original_l(self,frame)
        assert ans.index.equals(frame.index)
        log(self.level,[clean(r) for r in frame.to_dict('records')],ans.total_w.to_list())
        return ans
    def trace_b(level,rhos,reference_pre_features=None):
        rhos=list(rhos)
        assert list(reference_pre_features or {})==g.COLS[level]
        ans=original_b(level,rhos,reference_pre_features)
        assert [r['rho_request'] for r in ans]==rhos
        log(level,[dict(rho_request=v,**clean(reference_pre_features or {})) for v in rhos],[r['k'] for r in ans])
        return ans
    with ExitStack() as stack:
        stack.enter_context(patch.object(ref.ReferencePower,'predict',trace_l))
        stack.enter_context(patch.object(raw,'predict_many',trace_b))
        stage='smoke'
        smoke=g.predict(dep,0.501,4000)
        save(out/'smoke.json',smoke)
        print('GPU smoke',smoke['fit_id'],smoke['candidate_id'],smoke['used_W'],flush=True)
        bindings={}
        L={}
        B={}
        limits={}
        sources={}
        def record(p):
            sources[p.relative_to(ROOT).as_posix()]=digest(p)
            return p
        stage='history'
        for l in g.LS:
            r=g.reference(l)
            p=record(g.S8/f'01_data/04_model_inputs/confirmatory/{l}/X_{l}.parquet')
            df=pd.read_parquet(p)
            assert df.paper_row_id.is_unique
            if l=='L0':
                limits=dict(zip(df.paper_row_id,df['x_hardware_aggregate_rated_power_w'],strict=True))
            data=df.sample(frac=1,random_state=167).set_index('paper_row_id')
            result=r.predict(data[g.COLS[l]])
            assert all(result.physically_positive)
            L[l]={k:dict(**a,paper_row_id=k,input_hash=h,sha256=r.sha256,limit_W=limits[k])
                  for (k,a),h in zip(result.to_dict('index').items(),calls[-1]['inputs'],strict=True)}
            bindings[l]=dict(implementation=Path(inspect.getfile(type(r))).relative_to(ROOT).as_posix(),
                model_path=r.model_path.relative_to(ROOT).as_posix(),sha256=digest(r.model_path),
                fit_id=r.fit_id,target=r.target,version=r.version,columns=g.COLS[l])
        table(out/'L_actual.csv',[r for v in L.values() for r in v.values()])
        for b in g.BS:
            data=pd.read_parquet(record(BROOT/f'evidence/{b}/history_inputs.parquet'))
            assert data.pair_id.is_unique
            groups=defaultdict(list)
            for d in data.sample(frac=1,random_state=178).to_dict('records'):
                x=clean(g._project(d,b))
                groups[g.signature(x)].append((d,x))
            B[b]={}
            for group in groups.values():
                predictions=raw.predict_many(b,[d['rho_request'] for d,x in group],group[0][1])
                for (d,x),a,h in zip(group,predictions,calls[-1]['inputs'],strict=True):
                    assert a['rho_request']==d['rho_request'] and a['prediction_available'] and a['k']>0
                    B[b][d['pair_id']]=dict(pair_id=d['pair_id'],ref_id=d['ref_paper_row_id'],input_hash=h,**a)
            bind=g.binding(b)
            assert a['sha256']==bind['sha256']==digest(ROOT/bind['path'])
            bindings[b]=dict(implementation=Path(inspect.getfile(original_b)).relative_to(ROOT).as_posix(),
                 model_path=bind['path'],sha256=a['sha256'],candidate_id=a['candidate_id'],support=a['support'],
                 version=a['policy_version'],columns=g.B_SPEC[b]['columns'])
            print('GPU history',b,len(B[b]),len(groups),flush=True)
        table(out/'B_actual.csv',[r for v in B.values() for r in v.values()])
        save(out/'bindings.json',bindings)
        combos=[]
        for l,lt in L.items():
            for b,bt in B.items():
                for key,z in bt.items():
                    rid=z['ref_id']
                    if rid not in lt:
                        continue
                    a=lt[rid]
                    row=g.meter(a['total_w'],z['k'],z['rho_request'],limits[rid])
                    row['capped']=int(row['capped'])
                    combos.append(dict(L=l,B=b,pair_id=key,ref_id=rid,fit_id=a['fit_id'],
                        candidate_id=z['candidate_id'],support=z['support'],**row))
        table(out/'gpu_actual.csv',combos)
        stage='gap_control'
        dev=pd.read_parquet(record(g.S8/'01_data/04_model_inputs/development/L1/X_L1.parquet'))
        gap=dev.loc[dev.paper_row_id=='P0037',g.COLS['L1']]
        assert len(gap)==1
        gapout=g.reference('L1').predict(gap).to_dict('records')[0]
        save(out/'gap_reference.json',dict(**gapout,paper_row_id='P0037',split='development',
            input_hash=calls[-1]['inputs'][0],limit_W=gap['x_hardware_aggregate_rated_power_w'].item()))
        stage='published_probes'
        probes=[]
        cases={}
        for b in g.BS:
            cases[b]=read(record(BROOT/f'evidence/{b}/cases.json'))
            for name,d in cases[b].items():
                a=raw.predict(b,d['rho_request'],g._project(d['reference_pre_features'],b))
                probes.append(dict(case=name,input_hash=calls[-1]['inputs'][0],**a))
        table(out/'probes.csv',probes)
        stage='continuous_scan'
        axis={f'grid_{i}':i/100 for i in range(101)}
        axis.update({name:a['rho_request'] for name,a in cases['B3'].items()
                     if name.startswith(('gap','local','global','after_','before_','very_','non_','near_','example_'))})
        axis['fractional']=.501
        scans=[]
        lr={}
        for l in g.LS:
            xl=g._project(common,l)
            lr[l]=g.reference(l).predict(pd.DataFrame([xl])).to_dict('records')[0]
        for b in g.BS:
            br=raw.predict_many(b,list(axis.values()),g._project(common,b))
            for l,a in lr.items():
                for (name,x),z in zip(axis.items(),br,strict=True):
                    row=g.meter(a['total_w'],z['k'],x,4000.)
                    row['capped']=int(row['capped'])
                    scans.append(dict(case=name,L=l,B=b,ref_id='P0010',fit_id=a['fit_id'],
                                      candidate_id=z['candidate_id'],**row))
        table(out/'scan.csv',scans)
        subset=('example_0','example_473','example_99','example_1','after_zero','before_one','very_low','non_grid')
        table(out/'endpoint_actual.csv',[r for r in scans if r['L']=='L3' and r['B']=='B3' and r['case'] in subset])
        stage='cache_and_order'
        test_cache(g,dep,out)
        stage='projection_tests'
        tests(g,dep,out)
    save(out/'sources.json',sources)
    save(out/'inputs.json',store)
    save(out/'calls.json',calls)
    stats={}
    for k in g.LS+g.BS:
        c=[a for a in calls if a['level']==k]
        inputs=[x for a in c for x in a['inputs']]
        stats[k]=dict(calls=len(c),evaluated_rows=len(inputs),unique_inputs=len(set(inputs)),
                      repeated_evaluations=len(inputs)-len(set(inputs)))
    history=[a for a in calls if a['stage']=='history']
    metrics=dict(levels=stats,actual_calls=len(calls),input_rows=sum(len(a['inputs']) for a in calls),
                 unique_inputs=len(store),history_calls=len(history),history_rows=sum(len(a['inputs']) for a in history),
                 history_unique_inputs=len({k for a in history for k in a['inputs']}),
                 history_products=len(combos),history_L_reuse=len(combos)-596,history_B_reuse=len(combos)-2454,
                 scan_combinations=len(scans),legacy_low_or_high_on_new_path=0)
    assert 'step8.revision.predict' not in sys.modules and 'step8_exp_1_2.revision.planning' not in sys.modules
    save(out/'statistics.json',metrics)
    print('GPU calls',metrics['actual_calls'],'unique inputs',len(store),'products',len(combos),flush=True)

def test_cache(g,dep,out):
    records=[]
    for l,b in zip(g.LS,g.BS,strict=True):
        d=dict(dep,L=l,B=b,deployment_id='group1')
        x=d['features']
        cache={}
        sequence=[(d,.473,4000),(d,1.,4000),(d,0.,4000),(d,.473,1),(d,.473,4000),
                  (dict(d,features={**x,g.GPU:'unknown_family'}),.473,4000),
                  (dict(d,version='other'),.473,4000),(d,.473,None)]
        points=[a[1] for a in sequence]
        expected_L=g.reference(l).predict(g.pd.DataFrame([g._project(a['features'],l) for a,r,c in sequence]))
        expected_B=g.raw.predict_many(b,points,g._project(x,b))
        for i,(d,r,c) in enumerate(sequence):
            uncached=g.predict(d,r,c)
            z=g.predict(d,r,c,cache)
            assert z['cache_hit']==(i==4) and {**z,'cache_hit':False}==uncached
            assert (z['used_W'] is None)==(c is None)
            assert math.isclose(z['ref_W'],expected_L.iloc[i]['total_w'],rel_tol=1e-12,abs_tol=1e-8)
            if i!=5:
                assert math.isclose(z['k_raw'],expected_B[i]['k'],rel_tol=1e-12,abs_tol=1e-12)
            records.append(dict(L=l,B=b,position=i,rho=r,limit_W=c,hit=z['cache_hit'],key=z['cache_key'],
                                batch_ref=expected_L.iloc[i]['total_w'],single_ref=z['ref_W'],
                                batch_k=expected_B[i]['k'] if i!=5 else None,single_k=z['k_raw'],final=z['used_W']))
    table(out/'cache.csv',records)


def tests(g,dep,out):
    x=dep['features']
    tests=[]
    def reject(name,action,scope='A13'):
        try:
            action()
        except ValueError as exc:
            tests.append(dict(name=name,scope=scope,rejected=True,reason=str(exc)))
        else:
            raise AssertionError('accepted '+name)
    def good(name,valid,scope='A02'):
        assert valid,name
        tests.append(dict(name=name,scope=scope,rejected=False,reason=''))
    profile=g.HARDWARE['B200']['gpu_profile_id']
    low=dict(L='L0',B='B1',gpu_profile_id=profile,
             features={k:x[k] for k in (g.GPU,g.NG,g.T,g.PREC,'diag_architecture_class')})
    unknown=dict(dep,features={**x,'x_hardware_precision_matched_peak_compute_tflops':None})
    missing=dict(low,L='L4',B='B5')
    options=dict(low=low,high=dep,missing=missing,unknown=unknown,
                 partial={'features':low['features'],'gpu_profile_id':profile},
                 unmatched=dict(low,gpu_profile_id=None,features={**low['features'],g.GPU:'unknown'}))
    records={k:dict(input=v,resolution=g.resolve(v)) for k,v in options.items()}
    for k in ('low','high','unknown'):
        assert records[k]['resolution']['available']
        records[k]['prediction']=g.predict(options[k],.501,4000)
    save(out/'resolutions.json',records)
    good('low information and profile',records['low']['resolution']['features'][g.TDP]==1000)
    good('profile derivation',records['low']['resolution']['features']['x_p5_weight_bytes_total']==470000000000.)
    good('high information',sum(v['available'] for v in records['high']['resolution']['combinations'])==36)
    good('explicit unknown',records['unknown']['resolution']['ledger']['x_hardware_precision_matched_peak_compute_tflops']['source']=='explicit_unknown')
    good('no silent fallback',not records['missing']['resolution']['available'])
    good('unselected',not records['partial']['resolution']['available'])
    good('unmatched',not records['unmatched']['resolution']['available'])
    reject('profile mismatch',lambda:g.resolve(dict(low,gpu_profile_id='xxx')),'A02')
    reject('profile TDP conflict',lambda:g.resolve(dict(low,features={**low['features'],g.TDP:999})),'A02')
    reject('insufficient L4',lambda:g.predict(missing,.1,4000),'A02')
    for k,v in [(g.NG,0),(g.DP,3),(g.TP,8),(g.EP,8),(g.C,0),(g.HBM,1),(g.A,300),(g.BITS,7),
                (g.TOK+'p95',1),(g.TOK+'std',-1),('sample_id','P0010'),('rho_request',.5)]:
        reject(k,lambda:g.predict({**dep,'features':{**x,k:v}},.5,4000),'A03')
    for r in (-.1,1.1,math.nan,math.inf,True,Decimal('0.99999999999999999999999999')):
        reject('rho '+str(r),lambda:g.predict(dict(dep,B='B0'),r,4000))
    for name,invalid in [('missing weight',FileNotFoundError('isolated')),('wrong digest',ValueError('sha256 mismatch'))]:
        with patch.object(g.ref,'verified',side_effect=invalid):
            reject(name,lambda:g.predict(dep,.501,4000))
    for value in (-1.,float('nan'),float('inf')):
        with patch.object(g.raw,'predict',return_value=dict(level='B3',candidate_id=g.binding('B3')['candidate_id'],
            sha256=g.binding('B3')['sha256'],policy_version='raw_ratio_v2',prediction_available=True,
            rho_request=1.,k=value)):
            reject('model response '+str(value),lambda:g.predict(dep,1.,4000))
    good('uncapped reference',g.meter(1200.,.8,.5,1000.)['used_W']==960.,'A04')
    good('before aggregation',sum(g.meter(w,1.,.5,1000.)['used_W'] for w in (1200.,700.))==1700.,'A04')
    save(out/'tests.json',tests)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--legacy-only',action='store_true')
    args=parser.parse_args()
    out=args.out.resolve()/'evidence/gpu'
    out.mkdir(exist_ok=True,parents=True)
    sys.addaudithook(isolate)
    if args.legacy_only:
        legacy(out)
    else:
        run(out)
        subprocess.run([sys.executable,'-B','-X','utf8','-m',__spec__.name,'--out',str(args.out),'--legacy-only'],check=True)
