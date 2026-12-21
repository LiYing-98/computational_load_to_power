"""E2/E3 real execution, with independent file-open observation and item-level outputs."""
from pathlib import Path
import argparse,sys,os,hashlib,json,csv,math
from collections import Counter
V=Path(__file__).resolve().parent;R=V.parent;ROOT=R.parents[1]
sys.path.insert(0,str(R/'src'))
from base6 import rows,write,js,rel,digest,save
def main(out,mode):
    if not __debug__:raise RuntimeError('禁止 -O')
    out.mkdir(exist_ok=False,parents=True)
    import anchor6 as a
    from engine6 import solve
    import pandas as pd
    import joblib
    source={r['path']:r['sha256'] for r in rows(R/'audit/sources.csv')}
    opens=Counter();loads=Counter()
    def event(name,args):
        if name=='open'and isinstance(args[0],(str,bytes)):
            path=os.fsdecode(args[0])
            if path.endswith(('.joblib','.parquet')):
                f=Path(path).resolve()
                if f.is_relative_to(ROOT):opens[rel(f)]+=1
    sys.addaudithook(event)
    loader=joblib.load
    def observed(path,*args,**kwargs):
        if isinstance(path,(str,Path)):
            k=rel(Path(path).resolve());loads[k]+=1
            assert digest(path)==source[k],k
        return loader(path,*args,**kwargs)
    joblib.load=observed
    result={}
    if mode=='E2':
        # Power columns are excluded by projection inside ratios(). Compare to the old outputs after inference.
        frame,cols,_,_=a.design('L1')
        frozen=a.frozen('L1')
        assert set(frame.index)==set(frozen.index)
        for key,rec in frame.iterrows():
            assert rec.run_key==frozen.loc[key].run_key and rec.diag_model_id==frozen.loc[key].diag_model_id
        rr=a.ratios()
        assert not any(c.endswith('_W') for c in rr.columns)
        logs=[]
        for key,r in rr.sort_index().iterrows():
            attrs=a.spec(frame.loc[r.ref_paper_row_id]);assert len(attrs)==7
            assert attrs['x_hardware_num_gpus']==r.gpu_count and attrs['x_hardware_gpu_model']==r.gpu_model
            resp=a.variable(float(r.rho_request),attrs)
            v=resp['predicted_power_ratio']
            assert resp['support_status']==r.api_support_status
            if r.api_support_status=='observed_neighbourhood':assert math.isclose(v,r.k_hat,rel_tol=1e-10,abs_tol=1e-10)
            else:assert v is None
            logs.append(dict(pair_id=key,ref_id=r.ref_paper_row_id,rho=r.rho_request,status=resp['support_status'],api_k=v,
               historical_k=r.k_hat,diff=None if v is None else v-r.k_hat,measured_W_input=False,formal=False,info_mode='X',
               input_sha256=hashlib.sha256(json.dumps(attrs,sort_keys=True).encode()).hexdigest()))
        write(out/'b3_calls.csv',logs)
        count=Counter(r['status']for r in logs)
        assert sorted(count.values())==[11,24,50,330]
        result['B3']=count
        grid=[]
        for q in rows(R/'results/profile_grid.csv'):
            for rho in [float(q['rho'])]:
                v=a.predict(dict(method='frozen',ref_id=q['ref_id'],rho=rho))
                assert q['support_status']==v['support_status']
                for k in ('reference_W','G_group_W','k'):
                    if q[k]:assert math.isclose(float(q[k]),v[k],rel_tol=1e-10,abs_tol=1e-6)
                    else:assert v[k] is None
                grid.append(dict(ref_id=q['ref_id'],rho=rho,reference_W=v['reference_W'],k=v['k'],G_group_W=v['G_group_W'],support=v['support_status'],measured_W_input=False,fresh_ratio=True,formal=False))
        assert len(grid)==12
        write(out/'frozen_grid.csv',grid)
        cases=[]
        for ref in ('P0010','P0123'):
            origin=js(R/'examples'/('profile_'+ref+'.json'))
            for rho in (.473,.501):
                for method in ('frozen','artifact','profile'):
                    anchor=dict(ref_id=ref,rho=rho,method=method)if method!='profile'else dict(origin['anchor'],rho=rho)
                    z=solve(dict(origin,anchor=anchor))
                    sparse=ref=='P0010' and rho==.473
                    want='scenario' if method=='frozen' and not sparse else 'partial'
                    assert z['status']==want and z['formal']is False,(ref,method,z)
                    if method!='frozen':assert 'model_pipeline.joblib' in z['reason'] and z.get('N_W')is None,z
                    elif sparse:assert z['support_status']=='sparse_rho_neighbourhood' and z['N_W'] is None
                    else:assert z['support_status']=='observed_neighbourhood'and z['N_W']>0
                    cases.append(dict(ref=ref,mode=method,rho=rho,result=z))
        save(out/'missing_abs.json',cases)
        result.update(grid=12,non_grid=4,non_grid_supported=3,missing_absolute=8)
        assert all('model_pipeline' not in k for k in set(opens)|set(loads))
        assert any('B3_extra_trees.joblib' in k for k in loads)
    else:
        details=[];grid=[]
        for lev in a.LEVELS:
            frame,cols,model,h=a.design(lev);pred=a.infer(lev,frame[cols]);old=a.frozen(lev)
            assert len(pred)==len(old)and set(frame.index)==set(old.index)
            for key,value in zip(frame.index,pred):
                x=frame.loc[key];z=old.loc[key]
                assert x.run_key==z.run_key and x.diag_model_id==z.diag_model_id
                assert math.isclose(value,z.y_pred_total,abs_tol=1e-6,rel_tol=1e-10)
                details.append(dict(level=lev,paper_row_id=key,group_W=value,original_W=z.y_pred_total,diff_W=value-z.y_pred_total,sha256=h,measured_W_input=False))
            result[lev]=len(pred)
        assert len(details)==596
        write(out/'absolute_calls.csv',details)
        for ref in ('P0010','P0123'):
            q=js(R/'examples'/('profile_'+ref+'.json'))
            assert len(q['anchor']['features'])==26
            for rho in (.1,.25,.473,.5,.75,.9,1):
                z=a.predict(dict(q['anchor'],rho=rho))
                known=a.predict(dict(method='artifact',ref_id=ref,rho=rho))
                assert z['k']==known['k']and math.isclose(z['reference_W'],known['reference_W'],abs_tol=1e-6)
                grid.append(dict(ref_id=ref,rho=rho,reference_profile_W=z['reference_W'],reference_by_key_W=known['reference_W'],profile_k=z['k'],key_k=known['k'],support=z['support_status'],formal=False))
        write(out/'feature_calls.csv',grid)
        result.update(actual_profiles=len(grid),actual_deployment_keys=len(grid),max_abs_W=max(abs(v['diff_W'])for v in details))
        assert len([k for k in loads if 'model_pipeline' in k])==6
    joblib.load=loader
    actual=[]
    for k in sorted(set(opens)|set(loads)):
        assert digest(ROOT/k)==source[k],k
        actual.append(dict(path=k,actual_opens=opens[k],joblib_loads=loads[k],sha256=source[k]))
    write(out/'opened_files.csv',actual)
    print(json.dumps(dict(mode=mode,status='PASS',actual=result,joblib=loads),ensure_ascii=False))
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('mode',choices=['E2','E3'])
    cli.add_argument('--out',type=Path,required=True)
    args=cli.parse_args();main(args.out,args.mode)
