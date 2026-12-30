"""Run the fixed external checks from a checkout. The output must be a new directory.
A baseline pass confirms diagnosis, not target success. No script edits the repository.
"""
import argparse, hashlib, json, os, subprocess, sys
from pathlib import Path
PACK=Path(__file__).resolve().parent

def read(f):
    return json.loads(f.read_bytes())
def require(ok,msg):
    if not ok:raise ValueError(msg)
def verify():
    names=set()
    for row in (PACK/'SHA256SUMS.txt').read_text('utf-8-sig').splitlines():
        h,f=row.split('  ',1);p=(PACK/f).resolve()
        require(p.is_relative_to(PACK) and f not in names,'manifest path')
        names.add(f)
        require(hashlib.sha256(p.read_bytes()).hexdigest()==h,'modified pack file '+f)
    require({'run_checks.py','fixtures/card_vectors.json','checks/check_cluster.py','checks/compare_98.py',
             'checks/check_precision.py','checks/check_checkpoint.py','checks/scan_baseline.py'}<=names,'pack incomplete')
    print('Verified pack files:',len(names),flush=True)
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--phase',choices=['verify','baseline','target'],required=True)
    ap.add_argument('--repo',type=Path)
    ap.add_argument('--out',type=Path)
    ap.add_argument('--actual',type=Path,help='Target host-detail results, default NEW/results')
    a=ap.parse_args()
    verify()
    if a.phase=='verify':return 0
    require(a.repo and a.out,'--repo and --out required')
    root=a.repo.resolve(strict=True)
    old=root/'JointPower/step1/revision_1_3_1'
    new=root/'JointPower/step1/revision_1_3_2'
    out=a.out.resolve()
    require(old.is_dir() and not out.is_relative_to(old) and not out.is_relative_to(PACK),'keep baseline and pack read-only')
    out.mkdir(parents=True,exist_ok=False)
    target=a.phase=='target'
    ver='1.3.2' if target else '1.3.1'
    jobs=[('check_precision',['--revision',ver]),('check_checkpoint',['--revision',ver]),
          ('check_cluster',['--mode','live' if target else 'reference']),
          ('compare_98',['--actual',str(a.actual.resolve() if a.actual else new/'results')] if target else ['--self-test'])]
    if not target:jobs.insert(0,('scan_baseline',[]))
    receipts=[]
    for name,opts in jobs:
        flags=['-I','-S'] if name in ('compare_98','scan_baseline') or (name=='check_cluster' and not target) else []
        dest=out/(name+'.json')
        cmd=[sys.executable,*flags,'-B','-X','utf8',str(PACK/'checks'/(name+'.py')),'--repo',str(root),'--out',str(dest),*opts]
        pr=subprocess.run(cmd,cwd=root,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'),
                          stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8',errors='replace')
        log=pr.stdout
        for p,k in [(str(PACK),'<PACK>'),(str(out),'<OUT>'),(str(root),'<REPO>'),(str(Path.home()),'<HOME>')]:
            log=log.replace(p,k)
        (out/(name+'.log')).write_text(log,encoding='utf8')
        row=dict(name=name,exit=pr.returncode,ok=False)
        try:
            require(pr.returncode==0,'see log')
            doc=read(dest)
            if name in ('check_precision','check_checkpoint'):
                count=22 if name=='check_precision' else 19
                fails=[] if target else read(PACK/'reference'/(name[6:]+'_131.json'))['failed_ids']
                require(doc['revision']==ver and doc['tested']==count and doc['passed']==count-len(fails)
                    and sorted(doc['failed_ids'])==sorted(fails),'probe diagnosis differs')
                row.update(tested=count,met=doc['passed'])
            elif name=='check_cluster':
                require(doc['live_executed'] is target and len(doc['vectors'])==10 and len(doc['expected'])==10,'cluster mode or fixture count')
                if target:require(len(doc['invalid'])==7 and len(doc['live_center_kW'])==10,'live coverage')
            elif name=='compare_98':
                require(doc['pass_check'] and doc['mode']==('regression' if target else 'self-test'),'comparison mode')
            else:
                require(doc['counts']==read(PACK/'reference/baseline_98.json')['counts'],'baseline counts')
            row.update(ok=True,output_sha256=hashlib.sha256(dest.read_bytes()).hexdigest())
        except Exception as exc:row['reason']=str(exc)[:200]
        print(name,row['ok'],flush=True);receipts.append(row)
    success=all(r['ok'] for r in receipts)
    summary=dict(phase=a.phase,revision=ver,external_checks_ok=success,checks=receipts,
        note='Independent subset only. Complete the taskbook and full project regression separately.')
    (out/'external.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    return int(not success)
if __name__=='__main__':sys.exit(main())

