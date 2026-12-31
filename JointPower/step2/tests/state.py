"""Cross-process recovery, history/commitment mutations and public replay."""
import sys,subprocess,tempfile,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
from JointPower.step2.src.engine import *
def tests(out):
    out.mkdir(exist_ok=False,parents=True)
    rejects={}
    def reject(name,reason,f):
        try:f()
        except ValueError as e:
            need(reason in str(e),str(e));rejects[name]=str(e)[:350]
        else:raise AssertionError(name)
    # Independent future weather under JP132. The historical row remains byte-for-byte.
    x=read(N/'audit/cross/input.json'); origin=jp.stamp(x['schedule']['start'])
    iso=lambda i:jp.iso(origin+i)
    early=dict(x,schedule=dict(x['schedule'],end=iso(3600)))
    prev=jp.simulate_period(**early)['checkpoint']
    tail=dict(x,schedule=dict(x['schedule'],start=iso(3600),end=iso(4500)))
    tail=deepcopy(tail);tail['weather'][1]['T_out_C']+=1
    good=jp.resume_simulation(prev,**tail)
    same=jp.simulate_period(**dict(tail,schedule=dict(tail['schedule'],start=iso(0))))
    need(good['checkpoint']==same['checkpoint'],'future forcing')
    save(out/'future.json.gz',dict(previous=prev,suffix=tail,reply=good,continuous=same))
    for name,why in [('second','history'),('assignment','history'),('dependency','signature'),('thermal','checksum')]:
        a=deepcopy(tail);p=deepcopy(prev)
        if name=='second':a['weather'][0]['end']=iso(3599)
        if name=='assignment':a['schedule']['jobs'][0]['basis']+=' changed'
        if name=='dependency':
            p['signature']='0'*64;p['checksum']=jp.digest({k:v for k,v in p.items() if k!='checksum'})
        if name=='thermal':p['thermal']['T_C']+=0.1
        reject('JP132 '+name,why,lambda:jp.resume_simulation(p,**a))
    suffix=104476
    for version in ['full','resume']:
        root=out/version
        flags=[sys.executable,'-B','-X','utf8',str(N/'run.py')]
        args=['--out',str(root),'--config','C','--cuts',str(suffix)]
        for cmd in ([['simulate']] if version=='full' else [['simulate','--stop',str(suffix)],['resume','--checkpoint',str(root/'checkpoints'/f'{suffix}.json')]]):
            proc=subprocess.run([*flags,*cmd,*args],check=True,capture_output=True,encoding='utf8')
            (out/(version+cmd[0]+'.log')).write_text(proc.stdout,'utf8')
    early=root/'checkpoints'/f'{suffix}.json'
    cp=read(early);lock=cp['lock'];file=root/'segments.csv.gz'
    need(cp['quarter']['duration_s']==76 and cp['hour']['duration_s']==76,'unfinished windows')
    for k in ('history','config','scenario','dependencies','prediction','weather'):
        reject('JP2 '+k,k,lambda:check_cp(cp,dict(lock,**{k:'invalid'}),file))
    reject('JP2 version','version',lambda:check_cp(dict(cp,version='JP132-state-1'),lock,file))
    reject('JP2 phase','checksum',lambda:check_cp(dict(cp,thermal={}),lock,file))
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        f=Path(tmp)/'corrupt';f.write_bytes(b'0'+file.read_bytes()[1:])
        reject('JP2 segment','history digest',lambda:check_cp(cp,lock,f))
    reject('JP2 duplicate','sealed output',lambda:resume_annual(early,None,'C',root,cuts=[suffix]))
    matched=['segments.csv.gz','quarter.csv','hour.csv','day.csv','month.csv','summary.json','checkpoints/259200.json']
    for name in matched:
        if name.startswith('checkpoints/'):
            def norm(where):
                x=read(where/name)
                need(x.pop('checksum')==sig(x),'checksum')
                for part in x['parts']:
                    f=where/'blocks'/part['quarters']
                    need(sha(f)==part.pop('quarter_sha256'),'block digest')
                    part['json']=read(f)
                return x
            need(norm(out/'full')==norm(root),name)
        elif name.endswith('.json'):need(read(out/'full'/name)==read(root/name),name)
        else:need(sha(out/'full'/name)==sha(root/name),name)
    save(out/'proof.json',dict(status='PASS',rejections=rejects,matched=matched,partial_s=76,future_updated=True))
if __name__=='__main__':tests(Path(sys.argv[1]) if len(sys.argv)>1 else N/'audit/state')
