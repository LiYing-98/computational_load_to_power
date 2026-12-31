from pathlib import Path
import sys,subprocess
sys.path.insert(0,str(Path(__file__).resolve().parents[4]))
from JointPower.step2.revision.src.bridge import *
def run(X,p,prev=None):
    y=jp.simulate_period(**X) if prev is None else jp.resume_simulation(prev,**X)
    assert y['summary']['coverage']==1,y['summary']
    save(p,y)
    print(p.name,len(y['segments']),y['summary']['center_kWh'],flush=True)
    return y
def clean(x):
    a=json.loads(dump(x))
    for i in a['inference']:i.pop('cache_hit',None)
    return a
def main(out):
    x=case('C')
    s=x['schedule'];c=x['config']
    save(out/'input.json',x)
    save(out/'validate.json',jp.validate_config(c,s))
    save(out/'resolve.json',jp.resolve_models(c,s))
    site=c['site']
    iso=lambda sec:jp.iso(jp.stamp(s['start'])+sec)
    init=plant.initial(site,s['start'])
    z=dict(inputs=dict(schedule=dict(s,end=iso(900)),weather=x['weather'],actions=[]),config=c,state=init)
    save(out/'snapshot_input.json',z)
    shot=jp.predict_snapshot(**z)
    save(out/'snapshot.json',shot)
    y=run(x,out/'whole.json.gz')
    assert clean(shot['segment'])==clean(y['segments'][0])
    assert y['segments'][0]['training'][0]['age_s']==3600
    assert y['segments'][0]['training'][0]['N']==5
    assert y['segments'][-1]['training'][0]['actual_end']==iso(259200+18199)
    for i in (116,236):
        a=[j for j in y['segments'] if iso(i*900)<=j['start']<iso(i*900+900)]
        assert [j['duration_s'] for j in a]==([77,823] if i==116 else [172,728])
        write(out/f'window{i}.csv',(dict(start=j['start'],end=j['end'],seconds=j['duration_s'],age=j['training'][0]['age_s'],job=j['training'][0]['job_id'],slots=dump(j['training'][0]['hosts']),N=j['training'][0]['N'],nodes=len(j['training'][0]['hosts']),bare_count=len(schema.active(s['bare'],j['start'])),valid=j['facility']['center_valid_s'],**j['power_kW']) for j in a))
    res={}
    for kind,cuts in [('daily',[86400,172800]),('irregular',[86391,86413,104476,104477,104478,172799,212571,212572,212573])]:
        d=out/kind
        d.mkdir(exist_ok=True)
        a=dict(x,schedule=dict(s,cuts=list(map(iso,cuts))))
        save(d/'input.json',a)
        ref=run(a,d/'continuous.json.gz')
        cp=None;rows=[];trace=[]
        for i,(l,u) in enumerate(zip([0]+cuts,cuts+[259200])):
            xt=dict(a,schedule=dict(a['schedule'],start=iso(l),end=iso(u)))
            f=d/f'part{i}.json.gz';inp=d/f'input{i}.json.gz'
            save(inp,xt)
            if i==1:
                pr=subprocess.run([sys.executable,'-B','-X','utf8',__file__,str(inp),str(d/'part0.json.gz'),str(f)],check=True)
                v=read(f)
            else:v=run(xt,f,cp)
            assert v['previous_segments']==len(rows)
            rows+=v['segments']
            cp=v['checkpoint']
            assert cp['checksum']==jp.digest({k:v for k,v in cp.items() if k!='checksum'})
            trace.append(dict(start=iso(l),end=iso(u),history=v['previous_segments'],new=len(v['segments']),process_restart=i==1,exit=0,signature=cp['signature'],partial=list(cp['partial'])))
        assert len(rows)==len(ref['segments'])
        for i,(m,n) in enumerate(zip(rows,ref['segments'])):
            assert clean(m)==clean(n),(i,[k for k in m if m[k]!=n[k]])
        for k in ('summary','quarter','hour','training_stats','checkpoint'):assert v[k]==ref[k],k
        res[kind]=dict(trace=trace,matched=len(rows),delta_from_no_cuts_kWh=ref['summary']['center_kWh']-y['summary']['center_kWh'],strict_final=True,cache_hit_ignored=True)
        save(out/'restarts.json',res)
if __name__=='__main__':
    if len(sys.argv)==4:run(read(sys.argv[1]),Path(sys.argv[3]),read(sys.argv[2])['checkpoint'])
    else:main(Path(sys.argv[1]) if len(sys.argv)>1 else N/'audit/cross')

