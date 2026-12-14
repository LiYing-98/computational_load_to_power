"""Isolated same-environment reprocessing. No network. No reads of original result labels by recomputation."""
from common import *
import tempfile,shutil,sys,subprocess
def replay():
    check_archive()
    start=now()
    with tempfile.TemporaryDirectory(prefix='recheck_',dir=R/'.runtime') as d:
        root=Path(d)/'CPU'/'step2'
        for folder in ['scripts','00_protocol','01_data/timeseries','02_state_power','05_simplification']:
            (root/folder).mkdir(parents=True,exist_ok=True)
        for f in ['common','design','sensors','windows','gate','state']:
            shutil.copy2(R/'scripts'/f'{f}.py',root/'scripts')
        for src in [*P.glob('*.json'),A/'archive_inventory.csv',A/'archive_receipt.json',E/'candidate_lock.json']:
            shutil.copy2(src,root/src.relative_to(R))
        for f in ['01_data/paired_run_master.parquet','05_evaluation/scientific_verdict.json','02_cpu_contribution/scan_group_variation.csv']:
            dst=root.parent/'step1'/f
            dst.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(R.parent/'step1'/f,dst)
        commands=[]
        for step in ['design','sensors','windows','gate','state']:
            args=[sys.executable,'-B','-X','utf8','scripts/'+step+'.py']
            print('replay',step,flush=True)
            completed=subprocess.run(args,cwd=root,env={**os.environ,'NLR_ARCHIVE':str(ZIP)},stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            log=completed.stdout.decode('utf8',errors='replace')
            if completed.returncode:print(log);completed.check_returncode()
            commands.append(dict(module=step,stdout=log,exit=0,script_sha=sha(root/args[-1])))
        checks={}
        for base in [A,B]:
            for f in sorted((root/base.name).rglob('*')):
                key=f.relative_to(root).as_posix()
                if not f.is_file() or f.name in ['archive_inventory.csv','archive_receipt.json']:continue
                x,y=sha(f),sha(R/key)
                if x!=y:
                    if f.suffix=='.parquet':pd.testing.assert_frame_equal(pd.read_parquet(f),pd.read_parquet(R/key))
                    elif f.suffix=='.csv':pd.testing.assert_frame_equal(pd.read_csv(f),pd.read_csv(R/key))
                    elif f.name=='measurement_gate.json':
                        assert {k:v for k,v in read(f).items() if k!='sha256'}=={k:v for k,v in read(R/key).items() if k!='sha256'}
                    else:assert read(f)==read(R/key)
                checks[key]=dict(rebuilt=x,original=y,match='byte' if x==y else 'semantic')
        save(REP/'replay_receipt.json',dict(start=start,end=now(),scope='isolated design, raw sensors, windows, gate, B except side studies. Same software and upstream archive. Fixed contracts, archive receipts and candidate lock supplied. No external requests, C/D/E covered separately by independent formula checks, no claim of end-to-end byte equality.',commands=commands,checks=checks))
        print(len(checks),'compared',sum(x['match']=='byte' for x in checks.values()),'byte-identical')
if __name__=='__main__':replay()
