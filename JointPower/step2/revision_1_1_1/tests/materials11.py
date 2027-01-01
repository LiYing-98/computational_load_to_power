"""Read every input member. Verify the original source and three counterexample reproductions."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
from pathlib import Path
import sys,zipfile,ast,re
sys.path.insert(0,str(Path(__file__).resolve().parent))
from semantic import *
Q=N/'JointPower_step2_revision_1_1_执行包'
def compare():
    results={}
    with zipfile.ZipFile(N/(Q.name+'.zip')) as z:
        need(sha(N/(Q.name+'.zip')).lower()=='fb11996c162ded24cee6e22c3d011817b422da3a23ecc59a0c5b0b8d03d0126c','ZIP')
        for member in z.namelist():
            if member.endswith('/'):continue
            p=N/member if member.startswith(Q.name+'/') else Q/member
            b=z.read(member);s=b.decode('utf-8-sig')
            need(p.read_bytes()==b and s.strip() and member not in results,member)
            if p.suffix=='.py':ast.parse(s)
            if p.suffix=='.json':read(p)
            if p.suffix=='.csv':rows(p)
            results[member]=dict(sha256=sha(p),chars=len(s),lines=len(s.splitlines()))
    need(len(results)==21,'kit members')
    seen={}
    for key,filename in [('reference','parameter_checks'),('state','state_probe'),('evidence','evidence_probe')]:
        p=L/('prior11_'+key+'.json');pr=read(p)
        data=json.loads(pr['stdout'].splitlines()[-1] if key=='state' else pr['stdout'])
        need(pr['exit']==0 and '--archived-L1' not in pr['command'] and pr['end_ns']<read(P/'lock.json')['time_ns'],key+' sequence')
        expected=read(Q/'prior'/(filename+'.json'));delta=[]
        if key=='state':delta.append([expected.pop('mode'),data.pop('mode')])
        if key=='evidence':
            for name,sub in data['summary'].items():
                for w in ('existing_verification',):
                    if w in sub and sub[w].get('stderr'):
                        x=sub[w].pop('stderr');y=expected['summary'][name][w].pop('stderr')
                        need('Traceback' in x and 'Traceback' in y and x.strip().splitlines()[-1]==y.strip().splitlines()[-1],key+' traceback')
                        delta.append(dict(id=name,difference='platform traceback and path spelling',last_line=x.strip().splitlines()[-1]))
        need(data==expected,key+' different observations')
        seen[key]=dict(status='REPRODUCED',log=sha(p),script=pr['script_sha256'],process=pr['pid'],nonphysical_differences=delta)
    return dict(kit=results,reproductions=seen,base=read(A/'protect/anchor.json'),plan_sha256=sha(P/'lock.json'))
if __name__=='__main__':
    z=compare();f=A/'prior_comparison.json'
    if '--record' in sys.argv:stable111.save_text(f,json.dumps(z,ensure_ascii=False,indent=1),'utf8')
    else:need(read(f)==z,'prior comparison')
    print('input members',len(z['kit']),'reproduced',len(z['reproductions']))

