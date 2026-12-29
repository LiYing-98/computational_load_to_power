"""Fresh process per batch, shared upstream model loading within it. No outputs overwritten."""
from jp_io import R,K,obj,table,write,dump,read,COLUMNS,sha,ROOT
from pathlib import Path
from planning import run
import sys,subprocess,time,shutil,argparse
from importlib import metadata

def negative(dst,cases):
    tests=[]
    def reject(name,file,edit,msg,src='within_day'):
        folder=dst/name;shutil.copytree(cases/src,folder)
        p=folder/'business'/(file+'.csv')
        rows=table(p)
        edit(rows)
        write(p,rows,COLUMNS[file])
        try:read(folder)
        except ValueError as e:
            if msg not in str(e):raise
            tests.append(dict(name=name,status='rejected',reason=str(e),path=p.relative_to(dst).as_posix(),sha256=sha(p)))
        else:raise AssertionError('accepted '+name)
    for tag,change,why in [
        ('rho_over',dict(rho_online_exec='0.9',rho_exec='1.1'),'rho'),
        ('rho_negative',dict(rho_batch_exec='-0.1',rho_exec='0.201'),'rho'),
        ('fake_total',dict(rho_exec='0.50'),'rho'),
        ('nan',dict(rho_exec='NaN'),'rho'),
        ('near_zero',dict(rho_online_exec='0',rho_batch_exec='0',rho_exec='0.0000000000001'),'rho'),
        ('near_one',dict(rho_online_exec='0.80',rho_exec='0.9999999999999'),'rho')]:
        reject(tag,'inference_load',lambda r:r[0].update(**change),why)
    reject('double_slot','inference_slots',lambda r:r[1].update(slot='0'),'instance layout')
    reject('load_gap','inference_load',lambda r:r.pop(),'incomplete')
    reject('missing_host_state','host_states',lambda r:r.pop(),'incomplete')
    reject('site_mix','hosts',lambda r:[v.update(site_id='Wrong') for v in r],'manifest mismatch')
    reject('blank_source','host_states',lambda r:r[0].update(source='   '),'empty source')
    reject('wrong_pool','inference_groups',lambda r:r[0].update(pool_mode='online_only'),'pool conflict')
    reject('training_collision','training_slots',lambda r:r[0].update(host_id='I1'),'gap/overlap')
    reject('missing_gpu','training_slots',lambda r:r.pop(),'job GPU count')
    reject('infer_liquid','hosts',lambda r:r[0].update(cooling='liquid_only'),'cooling=liquid_only')
    reject('train_liquid','hosts',lambda r:r[2].update(cooling='liquid_only'),'cooling=liquid_only')
    reject('missing_nonrun','card_states',lambda r:r.pop(),'incomplete',src='unloaded')
    reject('fake_batch','inference_load',lambda r:r[-1].update(rho_online_exec='0.10',rho_batch_exec='0.10'),'pool conflict',src='unloaded')
    try:read(K/'fixtures/mini_2h')
    except ValueError as e:
        assert 'R1b_single_calendar_day' in str(e)
        tests.append(dict(name='cross_day_chain',status='rejected',reason=str(e)))
    else:raise AssertionError('cross_day_chain')
    write(dst/'rejections.csv',tests)
    return len(tests)

def execute(out,cases):
    assert __debug__
    out.mkdir(exist_ok=False,parents=True)
    rows=[]
    for name,folder,branch in [('mini_2h',K/'fixtures/mini_2h',True)]+[(p.name,p,False) for p in sorted(cases.iterdir()) if p.is_dir()]:
        t=time.perf_counter()
        su=run(folder,out/name,branch)
        runtime=obj(out/name/'raw_inference/runtime.json')
        assert not runtime['startup_error'],runtime
        rec=dict(name=name,scope='inference_only' if branch else 'within_day',status=su.get('status','branch'),
                 rows=runtime['requests'],hits=runtime['hits'],missing=runtime['missing'],native_requests=runtime['native_requests'],
                 model_version=runtime['model_version'],elapsed_s=round(time.perf_counter()-t,3))
        for k in ('valid_s','missing_s','known_center_kWh','it_kWh','center_kWh','pue','max_15min_kW','max_hour_kW','load_factor','active_train_host_h','active_train_gpu_h'):
            rec[k]=su.get(k)
        rows.append(rec)
        print(name,rec['elapsed_s'],rec['status'],rec['missing'],rec['center_kWh'],flush=True)
        write(out/'runs.csv',rows)
    dump(out/'commands.json',dict(python=sys.version,script='batch.py',cases=cases.name,results=out.name,
              packages={k:metadata.version(k) for k in ('numpy','scipy','scikit-learn','joblib','pandas','pyarrow')},
              code={k.name:sha(k) for k in [R/'batch.py',R/'make_cases.py',R/'planning.py',*sorted(R.glob('jp_*.py'))]}))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--cases',type=Path,default=R/'cases');p.add_argument('--negatives',action='store_true')
    a=p.parse_args()
    if a.negatives:print('rejected',negative(a.out,a.cases))
    else:execute(a.out,a.cases)
