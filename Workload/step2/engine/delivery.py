"""Build a JP-annual-1.0 package from the persisted allocation ledger. No resampling."""
from .base import *
from collections import defaultdict, Counter
from contextlib import ExitStack
from functools import lru_cache
from decimal import localcontext
COLS={
 'hosts':'host_id hardware_id gpu_model installed_gpus cpu_model sockets cooling power_profile_id',
 'host_states':'host_id start end state source',
 'training_jobs':'job_id template_id template_source submit start end allocated_gpus source_nodes source_gpus_per_node sampled_duration_s',
 'training_slots':'job_id host_id slot start end',
 'inference_groups':'group_id deployment_id service_id pool_mode model_path ref_id features_key instances cards_per_instance start end',
 'inference_slots':'group_id instance_id host_id slot',
 'inference_load':'group_id start duration_s rho_online_exec rho_batch_exec rho_exec',
 'card_states':'host_id slot start end state power_key'}
COLS={k:v.split() for k,v in COLS.items()}

def ratios(x,y,z):
    with localcontext() as ctx:
        ctx.prec=max(100,len(str(x))+len(str(y))+len(str(z))+10)
        a,b,c=map(lambda v:D(str(v)),(x,y,z))
        require(all(v.is_finite() and 0<=v<=1 for v in (a,b,c)) and a+b<=1 and abs(a+b-c)<=D('1e-12') and ((a+b==1)==(c==1)) and ((a+b==0)==(c==0)), 'inference_load.rho invalid')
        return [format(v,'f') for v in (a,b,c)]

def _write(directory,dest):
    out=Path(directory).resolve()
    require(out.is_relative_to(ROOT/'results') or out.is_relative_to(ROOT/'scratch'),'export: directory outside Step2')
    meta=load(out/'run.json')
    c=load(out/'effective.json')
    business=dest/'business';business.mkdir(exist_ok=True)
    end=meta['hours']*3600
    origin=datetime.fromisoformat(meta['start'])
    @lru_cache(maxsize=None)
    def at(t):return stamp(origin,t)
    manifest=dict(schema_version='JP-annual-1.0',scenario_id=c['scenario_id'],site_id=c.get('site_id','pending_site'),
        timezone=c['timezone'],start=at(0),end=at(end),window_s=900,layout_version=c.get('layout_version',meta['layout_version']),
        policy_version='JP-rho-1',source='synthetic',resolution_note='hourly_hold_with_job_events',
        facility_id=c.get('facility_id','pending_facility'),business_version=meta['business_version'],mode='planning')
    save(business/'manifest.json',manifest)
    inventory=list(read_csv(out/'inventory.csv'))
    hosts={r['host_id']:r for r in inventory}
    layout=c['synthetic_layout']
    idle=layout['idle_host_state']; spare=layout['unused_slot_state'];key=layout.get('unused_power_key','pending_'+spare)
    count=Counter()
    def writer(stack,k):
        f=stack.enter_context((business/(k+'.csv')).open('w',newline='',encoding='utf-8',buffering=1<<20))
        wr=csv.writer(f,lineterminator='\n');wr.writerow(COLS[k]); count[k]=0
        def add(*args):
            wr.writerow(args);count[k]+=1
        return add
    blocks=defaultdict(list); occupied=defaultdict(set)
    with ExitStack() as s:
        w={k:writer(s,k) for k in COLS}
        for h,r in hosts.items():w['hosts'](*(r[k] for k in COLS['hosts']))
        for r in read_csv(out/'placement.csv'):
            h=r['host_id'];q=int(r['slot'])
            require(h in hosts and hosts[h]['pool']=='inference' and 0<=q<int(hosts[h]['installed_gpus']) and q not in occupied[h],'placement.csv: conflict '+h)
            occupied[h].add(q)
            w['inference_slots'](*(r[k] for k in COLS['inference_slots']))
        for r in c['inference']['groups']:
            gid=r['group_id']
            w['inference_groups'](*(r[k] for k in COLS['inference_groups'][:-2]),at(0),at(end))
            loads=read_csv(out/'inference'/gid/'hourly.csv')
            n=0
            for item in loads:
                require(int(item['hour_index'])==n,'missing inference hour')
                w['inference_load'](gid,at(n*3600),3600,*ratios(*(item[k] for k in COLS['inference_load'][-3:])))
                n+=1
            require(n==meta['hours'],'incomplete group '+gid)
        for r in read_csv(out/'training/ledger.csv'):
            if r['status']!='accepted':continue
            a,b=int(r['start']),int(r['end'])
            if a>=end or b<=0:continue
            j=r['job_id'];label(j,'job_id')
            total=int(r['gpu_num'])
            w['training_jobs'](j,'pending_training_'+str(total),'scenario',at(int(r['submit'])),at(a),at(b),total,
                               r['source_nodes'],r['source_gpus_per_node'],r['runtime_s'])
            for h in json.loads(r['hosts']):
                require(h in hosts and hosts[h]['pool']=='training' and total>0,'training.hosts '+j)
                load_cards=min(total,int(hosts[h]['installed_gpus']))
                blocks[h].append((a,b,j,load_cards));total-=load_cards
            require(total==0,'training.gpu_num: insufficient assignment '+j)
        for h,host in hosts.items():
            cap=int(host['installed_gpus'])
            if occupied[h]:
                w['host_states'](h,at(0),at(end),'inference','scenario')
                for k in range(cap):
                    if k not in occupied[h]:w['card_states'](h,k,at(0),at(end),spare,key)
                continue
            prev=0
            for a,b,j,ng in sorted(blocks[h]):
                l,u=max(0,a),min(b,end)
                require(prev<=l<u,'host conflict '+h)
                if prev<l:w['host_states'](h,at(prev),at(l),idle,'scenario')
                w['host_states'](h,at(l),at(u),'training','schedule')
                for k in range(ng):w['training_slots'](j,h,k,at(a),at(b))
                for k in range(ng,cap):w['card_states'](h,k,at(l),at(u),spare,key)
                prev=u
            if prev<end:w['host_states'](h,at(prev),at(end),idle,'scenario')
    files=[dict(file=f.name,rows=count.get(f.stem,1),bytes=f.stat().st_size,sha256=sha(f),business_version=meta['business_version']) for f in sorted(business.iterdir()) if f.is_file()]
    require(len(files)==len(COLS)+1,'unexpected business file')
    table(dest/'business_index.csv',files)
    return dict(count)

def export(directory):
    """First publication inside the generator's staging area, or safe independent re-export."""
    from tempfile import TemporaryDirectory
    out=output_path(directory)
    index=out/'files.csv'
    if not index.is_file():
        require(not (out/'business').exists() and not (out/'business_index.csv').exists(),'export: missing files.csv, occupied destination')
        return _write(out,out)
    fingerprints={r['file']:r['sha256'] for r in read_csv(index)}
    with TemporaryDirectory(dir=out.parent,prefix='.export_') as td:
        dest=Path(td)
        count=_write(out,dest)
        files=[p.relative_to(dest) for p in dest.rglob('*') if p.is_file()]
        for k in files:
            digest=sha(dest/k)
            require(digest==fingerprints.get(k.as_posix()),'export: regenerated data differ from archive '+str(k))
            require(not (out/k).exists() or sha(out/k)==digest,'export: destination differs '+str(k))
        for k in files:
            if not (out/k).exists():
                (out/k).parent.mkdir(parents=True,exist_ok=True)
                (dest/k).rename(out/k)
        return count
