"""Exercise the public backend from real execution schedules. No expectations loaded."""
from ..src.examples import *
from ..src.backend import simulate_period,resolve_models,predict_snapshot,resume_simulation,facility,gpu
from ..cli import load_case
from pathlib import Path
import argparse,subprocess,sys,random

def weather(x,**kw): x['weather'][0].update(kw)
def timed(x,start,end,**kw):
    t=stamp(x['schedule']['start'])
    return dict(start=iso(t+start),end=iso(t+end),**kw)
def simple():
    x=inference()
    d=x['config']['deployments']['G']
    d.update(L='L0',B='B1',gpu_profile_id='nvidia_b200_sxm6_180gb_reference_proxy')
    d['features']={k:d['features'][k] for k in ('x_hardware_gpu_model','x_hardware_num_gpus',
        'x_model_benchmark_weight_precision','diag_architecture_class','x_model_benchmark_total_params_billions')}
    return x
def examples():
    yield 'simple',simple()
    x=inference()
    yield 'shared',x
    x=deepcopy(x)
    x['schedule']['loads'][0].update(rho_online_exec='0.23',rho_batch_exec='0')
    yield 'online23',x
    x=deepcopy(x)
    x['schedule']['loads'][0].update(unit='percent',rho_exec='50.1',rho_online_exec='50.1')
    yield 'pct501',x
    for name in ('split','direct','cross','varied','uncached'):
        x=inference(True,name=='cross')
        if name=='direct':
            for h in x['config']['hosts'].values(): h['power']=dict(direct(B_W=350),path='direct')
        if name=='varied':
            x['config']['hosts']['H1']['limit_W']=[450]*4+[800]*4
        if name=='uncached': x['config']['cache']=False
        yield name,x
    x=inference(True)
    s=x['schedule']
    s['loads'].clear()
    x['config'].update(deployments={},bindings={})
    deploy(x,'online',{'s1':slots('H1')},on='0.03',rho='0.03',batch='0')
    deploy(x,'batch',{'s2':slots('H1',4,8)},on='0',batch='0.2',rho='0.2')
    deploy(x,'second',{'s3':slots('H2')},l='L0A',b='B5')
    yield 'independent',x
    for mode in ('idle','standby','off'):
        x=base({'one':host(),'two':host()})
        for h in x['config']['hosts']: state(x['schedule'],h,mode)
        yield mode,x
    for n in (5,6,3,24):
        for g in (4,8): yield f'train{n}x{g}',trains(g,n)
    x=trains(8,6)
    s=x['schedule']
    j=s['jobs'].pop()
    x['config']['bindings'].clear()
    for i,kind in enumerate(('SD','LoRA')):
        job(x,kind,j['slots'][3*i:3*i+3],s['start'],s['end'],template=kind)
    yield 'multi_cpu_unknown',x
    x=deepcopy(x)
    x['config']['hosts']['0']['power']['Cp_W']=240
    yield 'multi_cpu_explicit',x
    x=trains(8,3)
    x['config']['hosts']['0']['power']=dict(direct(B_W=350),path='direct')
    x['schedule']['jobs'][0].update(cpu_policy='ratio')
    yield 'train_direct',x
    x=base({'unit':host(True,4)},dt=2700)
    s=x['schedule']
    a,b=iso(stamp(s['start'])+420),iso(stamp(s['start'])+2280)
    job(x,'one_kw',slots('unit'),a,b,template='B0',business='unknown',gpu_policy='direct',card_W=250,basis='1 kW interval arithmetic only')
    state(s,'unit','idle',b=a)
    state(s,'unit','training',a,b)
    state(s,'unit','idle',a=b)
    yield 'interval',x
    x=base({'T':host(True,8)},dt=900)
    s=x['schedule']
    state(s,'T','training')
    for a,b,i in [(0,317,0),(317,900,4)]:
        ts=timed(x,a,b)
        job(x,'moving',slots('T',i,i+3),ts['start'],ts['end'],template='SD',actual_start=s['start'],actual_end=s['end'])
        s['bare'].extend(dict(host_id='T',slot=j,**ts) for j in range(8) if not i<=j<i+3)
    yield 'moving',x
    x=midnight()
    yield 'midnight',x
    y=deepcopy(x)
    y['schedule'].pop('cuts')
    yield 'no_cut',y
    for strategy in ('fixed','capacity'):
        x=inference()
        x['config']['site']['strategy']=strategy
        weather(x,T_out_C=-3,solar_W_m2=0)
        yield 'winter_'+strategy,x
    x=inference()
    x['actions']=[timed(x,0,40,control_mode='B',cap_kW=.2),timed(x,40,200,control_mode='C',set_C=23)]
    yield 'controls',x
    x=inference()
    weather(x,T_out_C=36,solar_W_m2=0)
    x['actions']=[timed(x,0,900,available_kW=1)]
    yield 'shortfall',x
    x=inference()
    x['weather']=[timed(x,l,r,T_out_C=27,solar_W_m2=100,source='synthetic') for l,r in ((0,380),(383,900))]
    yield 'gap',x
    y=deepcopy(x)
    y['weather'].insert(1,timed(x,380,383,T_out_C=27,solar_W_m2=100,source='synthetic'))
    yield 'filled',y
    for name in ('no_initial','no_B','no_limit','no_match','missing_feature'):
        x=inference()
        h=x['config']['hosts']['H1']
        if name=='no_initial': x['config']['site']['initial']=None
        if name=='no_limit': h.pop('gpu_tdp_W')
        if name=='no_match': h.pop('power'); h['profile']='not_found'
        if name=='no_B': h['power']=dict(direct(),path='direct')
        if name=='missing_feature': x['config']['deployments']['G']['features'].pop('x_workload_benchmark_input_tokens_p90')
        yield name,x
    x=inference(True)
    del x['config']['hosts']['H2']['power']
    yield 'one_unresolved_host',x
    x=inference()
    x['config']['site']['aux_kW']=None
    yield 'no_aux',x
    x=legacy('within_day')
    h=x['config']['hosts']['I1']
    h.update(override=True,power=direct(C_W=200,R_W=0))
    yield 'override',x
    x=legacy('borrowed')
    x['config']['donors']['R_H100']['boundary']='host_AC_minus_G_C'
    q=next(p for p in x['config']['catalog'] if p['state']=='training')
    q.update(allow_engineering=True,difference='inference C vs training RAPL_top0+2_proxy')
    yield 'engineering',x
    x=legacy('mixed')
    # Ordered bridge: same schedule and topology. Every row below reruns the entire site.
    x['config']['hosts']['I1']['limit_W']=700
    yield 'bridge_cap',x
    x=deepcopy(x)
    c=x['config']
    for h,v in c['hosts'].items():
        if h.startswith('T'):
            v.update(platform='target',cpu_model='CPU-300',cpu_tdps_W=[300],gpu_model='target-840',
                     gpu_tdp_W=840,hardware_id='target4',limit_W=620)
    next(p for p in c['catalog'] if p['key']=='P_T').update(hardware=signature(c['hosts']['T1']),
        source='JP12 target synthetic sensitivity, 250 W copied explicitly')
    x['schedule']['jobs'][0].update(cpu_policy='ratio',gpu_policy='ratio',source_gpu_tdp_W=700,source_cpu_tdps_W=[360,360])
    yield 'bridge_train',x
    x=deepcopy(x)
    for q in x['config']['catalog']:
        if q['state']=='inference':
            q.update(path='direct',B_W=q.pop('C_W')+q.pop('R_W'))
            q['source']+=' sum at AC boundary'
    yield 'bridge_direct',x
    x=deepcopy(x)
    x['schedule']['meta']['original_site']='Demo'
    yield 'matched_mixed',site_change(x,make_site(6,32,'capacity'))
    x=deepcopy(x)
    x['schedule']['jobs']=[]
    x['config']['bindings'].pop('job/J001')
    for r in x['schedule']['states']:
        if r['state']=='training': r['state']='off'
    yield 'matched_off_control',x
    x=legacy('mixed')
    x['schedule']['jobs']=[]
    x['schedule']['states']=[r for r in x['schedule']['states'] if r['host_id'].startswith('I')]
    for i in range(1,5): state(x['schedule'],'T'+str(i),'idle')
    x['config']['bindings'].pop('job/J001')
    yield 'matched_no_job',site_change(x,make_site(6,32,'capacity'))

def batch(out):
    e=out/'evidence/joint'
    idx={}
    def run(name,x,keep=True):
        path=out/'cases'/(name+'.json')
        save(path,x)
        y=load_case(path)
        z=simulate_period(**y)
        d=out/'results'/name
        for key in ('segments','summary','quarter','hour','checkpoint','training_stats'):
            if key in z: save(d/(key+'.json'),z[key])
        save(d/'receipt.json',{k:z[k] for k in ('meta','rules','validation')})
        if keep: save(d/'resolution.json',resolve_models(x['config'],x['schedule']))
        idx[name]=dict(rows=len(z['segments']),duration=z['summary']['duration_s'],center=z['summary']['center_kWh'])
        print(name,idx[name],flush=True)
        return z
    # First live smoke through the public interface.
    smoke=inference()
    r=predict_snapshot(smoke,smoke['config'],facility.initial(smoke['config']['site'],smoke['schedule']['start']))
    need(r['scope']=='center','single smoke')
    save(e/'snapshot.json',r)
    save(e/'snapshot_no_state.json',predict_snapshot(smoke,smoke['config']))
    combos=[(l,b) for l in gpu.LS for b in gpu.BS]
    random.Random(312).shuffle(combos)
    for l,b in combos:
        x=inference()
        x['config']['deployments']['G'].update(L=l,B=b)
        run(l+'_'+b,x,False)
    for name,x in examples(): run(name,x)
    migrated={}
    for d in sorted((OLD/'cases').glob('*/business')):
        name=d.parent.name
        try: x=legacy(name)
        except ValueError as exc:
            if name not in ('missing_key','empty_features'): raise
            migrated[name]=dict(status='rejected',reason=str(exc))
            continue
        z=run('old_'+name,x)
        migrated[name]=dict(status='converted',center=z['summary']['center_kWh'],
            reason='same execution and site, S8R2.1 L1, raw_ratio_v2 B3, cooling21 C_winter; JP1.1 replay only')
    save(e/'migration.json',migrated)
    save(e/'index.json',idx)
    for name,offset in [('midnight',1256),('filled',380)]:
        x=read(out/'cases'/(name+'.json'))
        t=iso(stamp(x['schedule']['start'])+offset)
        part=deepcopy(x)
        part['schedule']['end']=t
        first=simulate_period(**part)
        folder=e/name
        save(folder/'first.json',first)
        save(folder/'checkpoint.json',first['checkpoint'])
        x['schedule']['start']=t
        save(folder/'tail.json',x)
        subprocess.run([sys.executable,'-B','-X','utf8','-m','JointPower.step1.revision_1_2.cli',
            'resume',str(folder/'tail.json'),'--checkpoint',str(folder/'checkpoint.json'),'--out',str(folder/'resume.json')],check=True)
    calls=[r for name in idx for s in read(out/'results'/name/'segments.json') for r in s['inference']]
    save(e/'calls.json',dict(scope='indexed center cases, excludes snapshot, split-run and exception probes',
        requests=len(calls),unique=len({r['request'] for r in calls}),cache_hits=sum(r['cache_hit'] for r in calls),
        invalid=sum('error' in r for r in calls),live_pairs=sum(not r['cache_hit'] and 'error' not in r for r in calls)))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    batch(p.parse_args().out)
