"""Issue an actual H01 query on a freshly rebuilt C/compat750 track. No archived results."""
import argparse, sys, os, json, time, platform
from pathlib import Path
from tracks_history import read, sha, REV
from tracks_run import put

def check(lab,d,out):
    assert __debug__ and d.name.startswith('rebuild_') and d.parent==lab/REV/'local'
    for key in ('OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','OPENBLAS_NUM_THREADS'):
        os.environ[key]='1'
    folder=d/'results/C/compat750'
    assert read(d/'logs/C/compat750/0.json')['exit']==0
    summary=read(folder/'summary.json')
    assert summary['run_id']!=read(lab/REV/'results/C/compat750/summary.json')['run_id']
    sys.path.insert(0,str(lab))
    from JointPower.step2 import revision_1_1_1 as jp
    assert Path(jp.__file__).resolve().parent==lab/REV
    result={'scenario':'C/compat750','type':'live','call':"query_window(None,'C',out,104476,seconds=3,host='H01',run='compat750')",
            'cwd':'LAB/JointPower/step2/revision_1_1_1','start_ns':time.time_ns(),
            'version':platform.python_version(),'interpreter_sha256':sha(Path(sys.executable)),
            'script_sha256':sha(Path(__file__)),'trace_sha256':sha(lab/REV/'src/trace.py'),
            'run_id':summary['run_id'],'expected':[['C1',1,108076],['C2',2,0]],
            'output':(folder.relative_to(lab)).as_posix()}
    try:
        filtered=jp.query_window(None,'C',folder,104476,seconds=3,host='H01',run='compat750')
        whole=jp.query_window(None,'C',folder,104476,seconds=3,run='compat750')
        rows=filtered['segments']
        actual=[[s['host']['job_id'],s['overlap_s'],s['training']['age_s']] for s in rows]
        result.update(actual=actual,scope=filtered['scope'],ledger_sha256=filtered['ledger_sha256'],
                      start=filtered['start'],end=filtered['end'],center_kW=[float(s['record']['center_kW']) for s in rows],
                      record_unchanged=[s['record'] for s in rows]==[s['record'] for s in whole['segments']])
        assert result['expected']==actual and result['record_unchanged']
        assert filtered['run_id']==whole['run_id']==summary['run_id']
        result.update(status='PASS',exit=0)
    except Exception as err:
        result.update(status='FAIL',exit=1,error=type(err).__name__)
        raise
    finally:
        result.update(end_ns=time.time_ns())
        out.parent.mkdir(parents=True,exist_ok=True)
        put(out,result)
        print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('lab','rebuild','out'):
        p.add_argument('--'+name,type=Path,required=True)
    args=p.parse_args()
    lab,d,out=(k.resolve() for k in (args.lab,args.rebuild,args.out))
    os.chdir(lab/REV)
    check(lab,d,out)
