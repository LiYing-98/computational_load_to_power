"""Annual workload only. The two business generators share one clock and one host list."""
from .base import *
from .inventory import normalize
from .delivery import export, COLS
from . import training, inference
import tempfile
from collections import Counter

def digests(folder):
    return {p.relative_to(folder).as_posix():sha(p) for p in sorted(folder.rglob('*')) if p.is_file()}

def plan(config,bundle=BUNDLE,output=None,*,test_hours=None):
    raw=load(config) if not isinstance(config,dict) else config
    c,inv,hosts,slots=normalize(raw)
    origin=datetime(c['year'],1,1,tzinfo=TZ)
    hours=(origin.replace(year=origin.year+1)-origin).days*24
    if test_hours is not None:
        require(c.get('purpose')=='verification_only' and type(test_hours)==int and 0<test_hours<=hours,'test_hours: validation only')
        hours=test_hours
    target=output_path(output or c.get('output','results/'+c['scenario_id']))
    data={name:(Path(bundle)/value).resolve() for name,value in c['sources'].items()}
    for k,f in data.items():
        require(f.is_file(),'sources.'+k+' not found '+str(f))
    inputs={key:dict(path=c['sources'][key],sha256=sha(f),bytes=f.stat().st_size) for key,f in data.items()}
    version=hashlib.sha256(encode([c,inputs,hours,'Workload_step2-v1']).encode('utf8')).hexdigest()
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():
        require((target/'run.json').is_file() and load(target/'run.json')['fingerprint']==version,'output: already exists, select another --out')
    with tempfile.TemporaryDirectory(dir=target.parent,prefix='.staging_') as tmp:
        path=Path(tmp)/'scenario'
        path.mkdir()
        save(path/'requested.json',raw);save(path/'effective.json',c)
        table(path/'inventory.csv',hosts)
        table(path/'placement.csv',(dict(zip(COLS['inference_slots'],x)) for x in slots),COLS['inference_slots'])
        layout_hash=hashlib.sha256((sha(path/'inventory.csv')+sha(path/'placement.csv')).encode()).hexdigest()
        meta=dict(start=stamp(origin,0),end=stamp(origin,hours*3600),hours=hours,quarter_hours=hours*4,
            scope='short_fixture' if test_hours is not None else 'annual',fingerprint=version,
            business_version='wl2_'+version[:24],layout_version='layout_'+layout_hash[:20],
            calendar='Asia/Shanghai [start,end)',inventory=inv,sources=inputs,
            training_seed=c['training']['training_seed'],period_keys=c['training']['period_keys'],
            inference_seed=c['inference']['inference_seed'],slot_count=len(slots),
            cpu_sockets_placeholder='sockets' not in c['synthetic_layout'] and not all('sockets' in r for r in c['inventory'].get('hosts',[{}])),
            protocol='JP-annual-1.0',binding='scenario_unvalidated',power_calculation=False)
        save(path/'run.json',meta)
        training_hosts=[r for r in hosts if r['pool']=='training']
        g=training_hosts[0]['installed_gpus'] if training_hosts else c['synthetic_layout']['installed_gpus_per_host']
        print(c['scenario_id'],'inventory',inv,'hours',hours,flush=True)
        _,hist,ts=training.generate(c,data['seren'],path,[r['host_id'] for r in training_hosts],g,origin,hours)
        del _
        print('training',ts.get('retained'),ts.get('executed_node_s'),flush=True)
        groups,ss=inference.generate(c,data['burst'],path,origin,hours)
        print('inference',list(groups),flush=True)
        def combined():
            for i,r in enumerate(hist):
                row=dict(hour_index=i,time=stamp(origin,i*3600))
                for k in ['submitted_jobs','active_jobs','queue_end_jobs','active_node_s','active_gpu_s']:
                    row['train_'+k]=r[k]
                for k,a in groups.items():
                    for name in ('rho_online_demand','rho_online_exec','rho_batch_exec','rho_exec','queue_end','batch_served','batch_expired','online_unserved'):
                        row[k+'_'+name]=a[i][name]
                yield row
        table(path/'hourly.csv',combined())
        del groups
        held=Counter(slot[2] for slot in slots)
        report=dict(business_version=meta['business_version'],inventory=inv,training=ts,inference=ss,
          inference_assigned_hosts=len(held),inference_allocated_cards=len(slots),
          unused_inference_cards=sum(r['installed_gpus']-held[r['host_id']] for r in hosts if r['host_id'] in held),
          binding='pending',source_note='Step1 E159-web-3: training summary.training, inference summary.business. No website result input.')
        save(path/'summary.json',report)
        save(path/'binding.json',dict(status='pending',business_version=meta['business_version'],
           training='pending_training_<actual total GPUs> / scenario. All require platform and workload matching.',
           groups=[{k:v[k] for k in ('group_id','ref_id','features_key','model_path')} for v in c['inference']['groups']],
           profiles=sorted({r['power_profile_id'] for r in hosts}),sockets_placeholder=meta['cpu_sockets_placeholder'],
           station='Require site, weather, catalog, state profile, effective planning rule and model versions from JointPower.'))
        counts=export(path)
        print('business rows',counts,flush=True)
        current=digests(path)
        table(path/'files.csv',(dict(file=k,bytes=(path/k).stat().st_size,sha256=v) for k,v in current.items()))
        if target.exists():
            old=digests(target)
            require(old==digests(path),'same output differs, select new --out: '+str([k for k in old.keys()|current.keys() if k!='files.csv' and old.get(k)!=current.get(k)][:10]))
            print('identical repeat',len(old),flush=True)
        else:
            path.rename(target)
    return target
