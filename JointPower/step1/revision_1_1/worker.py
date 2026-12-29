"""Private interpreter for exactly one model family. Called by run_case.py."""
from pathlib import Path
import os,sys,tempfile,shutil,time,traceback,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from inventory import N,J,G,ROOT,js,write,sha,rows,table,local
from make_cases import hashes,ALL
from preflight import check,validate_receipt,require

def load(legacy,work):
    if legacy:
        sys.path.insert(0,str(J))
        import jp_train,jp_rho,planning
        require(Path(planning.__file__).resolve()==J/'planning.py','unexpected legacy import')
        jp_train.REV=jp_rho.REV=work
        return planning.run
    sys.path.insert(0,str(ROOT))
    from step8_exp_1_2.revision.joint_planning import Predictor,run_case
    return run_case

def evaluate(run,folder,out,branch,legacy,work):
    local(out)
    require(not out.exists(),'output already exists')
    require(all(not out.is_relative_to(folder/d) for d in ['business','site','expected']),'output overlaps input')
    stage='preflight'
    try:
        with tempfile.TemporaryDirectory(dir=work) as td:
            effective,states,info=check(folder,Path(td),legacy)
            stage='upstream'
            stats=run(effective,out,branch=branch)
            stage='receipt'
            result=validate_receipt(out,info,legacy)
            require(hashes(folder)==info['original_sha256'],'original input changed')
            if info['conversions']:shutil.copyfile(effective/'business/inference_load.csv',out/'effective_load.csv')
            table(out/'states.csv',states,'scenario_id host_id start end profile state kW source match unverified'.split())
            write(out/'integration.json',dict(process_id=os.getpid(),**info,**result))
            return stats
    except Exception as exc:
        out.mkdir(exist_ok=True,parents=True)
        if not (out/'rejection.json').exists():
            write(out/'rejection.json',dict(status='rejected',stage=stage,error=type(exc).__name__,reason=str(exc),formal=False))
        raise

def main():
    mode,source,out,version,scope=sys.argv[1:]
    dest=local(out)
    folder=Path(source).resolve()
    legacy=version=='legacy'
    require(version in ('legacy','current') and mode in ('batch','single'),'invalid mode')
    require(not dest.exists(),'output exists')
    with tempfile.TemporaryDirectory(prefix='jp_',dir=N) as td:
        wd=Path(td)
        run=load(legacy,wd)
        if mode=='single':
            stats=evaluate(run,folder,dest,scope=='branch',legacy,wd)
            print(json.dumps(stats,ensure_ascii=False))
            return
        dest.mkdir(parents=True)
        result=[]
        for name in ALL:
            path=dest/name
            start=time.perf_counter()
            try:
                stats=evaluate(run,folder/name,path,name=='mini_2h',legacy,wd)
                item=dict(name=name,status=stats.get('status','branch'),error='',**{k:stats.get(k) for k in ('valid_s','missing_s','known_center_kWh','it_kWh','center_kWh','pue','max_15min_kW','max_hour_kW','load_factor')})
            except Exception as exc:
                traceback.print_exc()
                item=dict(name=name,status='error',error=str(exc))
            item.update(process_id=os.getpid(),elapsed_s=round(time.perf_counter()-start,4))
            print(name,item['status'],item.get('center_kWh'),item['error'],flush=True)
            result.append(item)
        table(dest/'runs.csv',result,list(dict.fromkeys(k for r in result for k in r)))
        require(not any(r['status']=='error' for r in result),'batch failures, see runs.csv')
if __name__=='__main__':main()
