"""Five independent and fully metered routes. No model outputs as inputs."""
from pathlib import Path
from copy import deepcopy
import argparse,sys,subprocess
from ..src.schema import N,ROOT,save,read,iso,stamp
from ..src import gpu,backend as jp
from .guard import protect
from ..cli import load_case

def run(out):
    protect()
    inp={r['case_id']:r['source'] for r in read(N/'task13/inputs/resolution.json')}
    p=out/'evidence/paths'
    source=N.parent/'revision_1_2/cases'
    def case(name,l,b,online=False):
        x=read(source/('online23.json' if online else 'shared.json'))
        dep=x['config']['deployments']['G']
        dep.update(deepcopy(inp[name]),L=l,B=b)
        return x
    routes=['legacy_ready','strip_six','base_L4','profile_route','online_only']
    rows=[]
    for name in routes:
        for l in gpu.LS:
            for b in gpu.BS:
                k=l+'+'+b
                x=case(name if name!='online_only' else 'profile_route',l,b,name=='online_only')
                c,s=x['config'],x['schedule']
                y=jp.resolve_models(c,s)['G']
                z=jp.simulate_period(**x)
                seg=z['segments'][0]
                r=seg['inference'][0]
                record=dict(route=name,pair=k,input=gpu.signature(x),projection_L=gpu._project(y['values'],l),
                    projection_B=gpu._project(y['values'],b),source_sha256=y['source_sha256'],
                    values_sha256=y['values_sha256'],readiness=y['readiness'],receipt=r,
                    power=seg['power_kW'],center_kWh=z['summary']['center_kWh'])
                rows.append(record)
        print(name,len(rows),flush=True)
    save(p/'routes.json',rows)
    examples={}
    for k,(name,l,b) in enumerate([('base_L0','L0','B1'),('extra_B3','L0','B3'),('base_L1','L1','B3'),
             ('base_L3','L0','B5'),('base_L3','L3','B1'),('profile_route','L4','B5')]):
        x=case(name,l,b)
        for col in (gpu.GPU,gpu.NG): x['config']['deployments']['G']['features'].pop(col)
        save(out/'configs'/(l+'_'+b+'.json'),x)
        y=jp.resolve_models(x['config'],x['schedule'])['G']
        z=jp.simulate_period(**x)
        examples[l+'+'+b]=dict(resolution=y,summary=z['summary'],receipt=z['segments'][0]['inference'][0])
    save(p/'examples.json',examples)
    # Single-instance count is verified on two hosts by the physical layer.
    x=read(source/'cross.json')
    d=x['config']['deployments']['G']
    for col in (gpu.GPU,gpu.NG):d['features'].pop(col)
    d.pop('cards')
    save(out/'configs/from_slots.json',x)
    c,s=x['config'],x['schedule']
    save(p/'from_slots.json',dict(resolution=jp.resolve_models(c,s),run=jp.simulate_period(**x)))
    # New deployments without a history key, both with actual model receipts.
    a=deepcopy(inp['base_L4'])
    a['features'].update({gpu.C:192,gpu.TP:2})
    b=deepcopy(inp['two_lengths'])
    b['context'].update(inp['base_L4']['context'])
    b['context'].update(planned_lengths=[50,150,250,350],repeat_count=2,deployment_dtype={'dtype':'fp8'})
    b.pop('gpu_profile_id')
    b['features'].update(inp['direct_hardware']['features'])
    cases={}
    for label,new in [('parallel',a),('lengths',b)]:
        h=case('base_L4','L4','B5')
        dep=h['config']['deployments']['G']
        for k in ('features','context','gpu_profile_id'):dep.pop(k,None)
        dep.update(new)
        save(out/'configs'/(label+'.json'),h)
        cases[label]=dict(resolution=jp.resolve_models(h['config'],h['schedule'])['G'],run=jp.simulate_period(**h))
    save(p/'new.json',cases)
    # Same name, same projected values with different origins, and a changed KV dtype only.
    c=deepcopy(a)
    c['context']['deployment_dtype']={'kv-cache-dtype':'fp8','dtype':'bfloat16'}
    pool={'a':a,'b':b,'c':c,'d':inp['legacy_ready'],'e':inp['profile_route'],'f':inp['unsupported_peak']}
    calls=[]
    for order in ('abacdeffedcba','fedcbaabcdef'):
        cache={}
        for j in order:
            dep=dict(pool[j],deployment_id='same',L='L3' if j=='f' else 'L4',B='B5')
            for enabled in (True,False):
                rec=gpu.predict(dep,.23,4000,cache if enabled else None)
                calls.append(dict(sequence=order,key=j,enabled=enabled,receipt=rec))
    save(p/'cache.json',dict(sources=pool,calls=calls))
    # Replay a resolved deployment through each Python interface and the matching CLI.
    x=load_case(out/'configs/L4_B5.json')
    c,s=x['config'],x['schedule']
    py=dict(validate=jp.validate_config(c,s),resolve=jp.resolve_models(c,s),simulate=jp.simulate_period(**x),
            snapshot=jp.predict_snapshot(x,c,jp.facility.initial(c['site'],s['start'])))
    cut=iso(stamp(s['start'])+317)
    head=deepcopy(x)
    head['schedule']['end']=cut
    tail=deepcopy(x)
    tail['schedule']['start']=cut
    cp=jp.simulate_period(**head)['checkpoint']
    save(p/'head.json',head)
    save(p/'tail.json',tail)
    save(p/'checkpoint.json',cp)
    py['resume']=jp.resume_simulation(cp,**tail)
    save(p/'python.json',py)
    for cmd in py:
        extra=['--checkpoint',str(p/'checkpoint.json')] if cmd=='resume' else ['--initial'] if cmd=='snapshot' else []
        path=p/'tail.json' if cmd=='resume' else out/'configs/L4_B5.json'
        subprocess.run([sys.executable,'-B','-X','utf8','-m','JointPower.step1.revision_1_3_1.cli',
                      cmd,str(path),*extra,'--out',str(p/(cmd+'.json'))],check=True,cwd=ROOT)
    print('pairs',len(rows),'cache probes',len(calls),'Python CLI commands',len(py))

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--out',required=True,type=Path)
    run(a.parse_args().out.resolve())
