"""Supplementary full-package CLI challenge. No --stage, no manifest, original aggregate material present."""
from pathlib import Path
import sys,shutil,time,json,hashlib,subprocess
N=Path(__file__).resolve().parents[2];sys.path.insert(0,str(N/'tests'));sys.path.insert(0,str(N/'review'))
import archive,evd_fault11
def main():
    working=N/'local'/('literal_'+str(time.time_ns()))
    working.mkdir(parents=True)
    pins={};out=Path(__file__).with_name('literal.json')
    for p in archive.files():
        if p==out:continue
        k=p.relative_to(N).as_posix();q=working/k;q.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(p,q);pins[k]=archive.sha(q)
        if pins[k]!=archive.sha(p):raise RuntimeError(k)
    assert not (working/'manifest.json').exists()
    def launch(target,record,why=None):
        f='tests/'+target+'.py';cmd=[sys.executable,'-I','-S','-B','-X','utf8',f]+(['--record'] if record else [])
        start=time.time_ns();pr=subprocess.Popen(cmd,cwd=working,stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf8')
        a,b=pr.communicate();end=time.time_ns()
        for name,path in [(str(working),'COPY'),(str(Path.home()),'HOME'),(str(N.parents[2]),'ROOT')]:
            for levels in (4,2,1):b=b.replace(name.replace(chr(92),chr(92)*levels),path)
        if why is None:assert pr.returncode==0 and a.strip(),(a,b)
        else:assert pr.returncode==1 and why in b,(why,b)
        return dict(command=['python',*cmd[1:]],script=pins[f],exit=pr.returncode,pid=pr.pid,start_ns=start,end_ns=end,cwd='COPY',stdout=a,stderr=b)
    keyfiles=['audit/gate11.json','audit/core/check.json','acceptance.json','audit/tests.json','acceptance_matrix.csv','audit/case_mapping.csv','audit/observations.csv']
    before=[launch(s,False) for s in ('corecheck','judge')]
    print('raw complete baseline passed',len(pins),flush=True)
    observed={}
    for i in evd_fault11.PLAN:
        if not i.startswith(('EVD-05/','EVD-07/')):continue
        kind,mode,*target=i.split('/')[1].split('.');record=mode=='generate'
        why,patches=evd_fault11.recipe(kind)
        for k,data in patches.items():
            q=working/k
            assert archive.sha(q)==pins[k]
            if data is None:q.unlink()
            else:q.write_bytes(data)
        res=launch(target[0] if target else 'judge',record,why)
        assert (working/'acceptance.json').exists()!=record
        for k in patches:
            q=working/k
            if not record or k!='audit/gate11.json':
                assert (q.read_bytes() if q.is_file() else None)==patches[k]
        for k in set(patches)|set(keyfiles):
            q=working/k;shutil.copyfile(N/k,q);assert archive.sha(q)==pins[k]
        observed[i]=dict(res,fields=list(patches),reason=why)
    after=[launch(name,w) for w in (True,False) for name in ('corecheck','judge')]
    for k,h in pins.items():assert archive.sha(working/k)==h,k
    receipt=dict(status='PASS',originals=len(pins),script=archive.sha(Path(__file__)),baseline={k:pins[k] for k in keyfiles},before=before,after=after,cases=observed)
    out.write_text(json.dumps(receipt,indent=1,ensure_ascii=False),'utf8')
    print('full raw CLI',len(observed),'detected, re-recorded, reverified and unchanged',flush=True)
if __name__=='__main__':main()
