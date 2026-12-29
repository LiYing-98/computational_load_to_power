"""Single site inventory. All capacity arithmetic is derived from the scenario."""
from .base import *
from fractions import Fraction as F
from decimal import localcontext
from copy import deepcopy
from collections import defaultdict

def budget(x):
    keys='it_capacity_mw nodes_per_SU node_capacity_kw public_it_peak_kva public_it_power_factor training_share'
    fields(x,keys,'inventory')
    allowed(x,'mode '+keys,'inventory')
    u=integer(x['nodes_per_SU'],'inventory.nodes_per_SU',1)
    def val(k,**kwargs):return num(x[k],'inventory.'+k,**kwargs)
    mw=val('it_capacity_mw',strict=True)
    p=val('node_capacity_kw',strict=True)
    peak=val('public_it_peak_kva')
    pf=val('public_it_power_factor',hi=1,strict=True)
    ratio=val('training_share',hi=1)
    with localcontext() as ctx:
        ctx.prec=sum(len(str(v)) for v in x.values())+64
        unit=u*p+peak*pf
        units=F(mw)*1000//F(unit)
        n=units*u
        train=n*F(ratio)//1
        return dict(mode='it_budget',unit_kw=unit,units=units,allocated_kw=units*unit,
            remaining_kw=mw*1000-units*unit,total_hosts=n,training_hosts=train,inference_hosts=n-train)

def training_config(t,n):
    fields(t,'target_mode training_seed period_keys offsets_in_target_year_lengths initial_state_at_first_period month_factors scheduler gpu_count_policy whole_host_exclusive','training')
    allowed(t,'target_mode target_fraction target_node_hours training_seed period_keys offsets_in_target_year_lengths initial_state_at_first_period month_factors scheduler gpu_count_policy whole_host_exclusive','training')
    mode=t['target_mode']
    require(mode in ('submitted_node_hours','submitted_node_time_fraction'),'training.target_mode')
    key='target_node_hours' if mode=='submitted_node_hours' else 'target_fraction'
    require(set(t)&{'target_node_hours','target_fraction'}=={key},'training.target_fraction/target_node_hours: specify exactly one matching target_mode')
    target=num(t[key],'training.'+key,hi=1 if key=='target_fraction' else None)
    require(n or not target,'training.'+key+': positive target with empty training pool')
    integer(t['training_seed'],'training.training_seed')
    months(t,'training')
    require(not target or any(t['month_factors']),'training.month_factors: positive target with zero weights')
    keys=t['period_keys']
    require(isinstance(keys,list) and len(keys)>0,'training.period_keys')
    for k in keys: integer(k,'training.period_keys')
    require(len(set(keys))==len(keys),'training.period_keys: duplicated seed key')
    offsets=t['offsets_in_target_year_lengths']
    require(isinstance(offsets,list) and all(type(i) is int for i in offsets) and offsets==list(range(1-len(keys),1)),'training.offsets_in_target_year_lengths: contiguous through 0')
    for k,v in [('scheduler','strict_fifo'),('gpu_count_policy','preserve_total_cards'),('whole_host_exclusive',True)]:
        require(t[k]==v and type(t[k]) is type(v),'training.'+k)
    init=t['initial_state_at_first_period']
    if init!='empty':
        fields(init,'running queued','training.initial_state_at_first_period')
        require(n or not(init['running'] or init['queued']),'training.initial_state_at_first_period: empty pool')

def normalize(raw):
    c=deepcopy(raw)
    fields(c,'year scenario_id timezone sources inventory synthetic_layout training inference','scenario')
    allowed(c,'year scenario_id timezone purpose sources inventory synthetic_layout training inference output site_id layout_version facility_id','scenario')
    label(c['scenario_id'],'scenario_id')
    require(c['timezone']=='Asia/Shanghai','timezone: Asia/Shanghai required')
    integer(c['year'],'year',2)
    require(c['year']<9999,'year: next Jan 1 required')
    for k in ('site_id','layout_version','facility_id'):
        if k in c:label(c[k],k)
    if 'output' in c: output_path(c['output'])
    fields(c['sources'],'seren burst','sources')
    allowed(c['sources'],'seren burst','sources')
    for k,v in c['sources'].items():require(isinstance(v,str) and v.strip(),'sources.'+k)
    x=c['inventory'];lay=c['synthetic_layout']
    fields(x,'mode','inventory')
    fields(lay,'installed_gpus_per_host idle_host_state unused_slot_state allocation_order power_binding','synthetic_layout')
    allowed(lay,'installed_gpus_per_host idle_host_state unused_slot_state allocation_order power_binding hardware_id gpu_model cpu_model sockets cooling power_profile_id unused_power_key','synthetic_layout')
    g=integer(lay['installed_gpus_per_host'],'synthetic_layout.installed_gpus_per_host',1)
    require(lay['idle_host_state'] in ('idle','standby','off'),'synthetic_layout.idle_host_state')
    require(lay['unused_slot_state'] in ('bare','resident','inactive'),'synthetic_layout.unused_slot_state')
    require(lay['allocation_order']=='ascending_host_then_slot','synthetic_layout.allocation_order')
    require(lay['power_binding']=='scenario_unvalidated','synthetic_layout.power_binding: no validated mapping')
    keys='hardware_id gpu_model cpu_model sockets cooling power_profile_id'
    def make(name,pool,over):
        label(name,'inventory.hosts.host_id')
        require(pool in ('training','inference'),'inventory.hosts.pool')
        hp={k:over.get(k,lay.get(k,'unspecified')) for k in keys.split()}
        # A/B omit socket count. One is a protocol placeholder, never an equipment claim.
        if hp['sockets']=='unspecified':
            require(c.get('purpose')=='verification_only' and 'sockets' not in lay and 'sockets' not in over,'synthetic_layout.sockets required for a user scenario')
            hp['sockets']=1
        integer(hp['sockets'],'inventory.sockets',1)
        for k,v in hp.items():
            if k!='sockets': label(v,'inventory.'+k)
        hp['installed_gpus']=integer(over.get('installed_gpus',g),'inventory.installed_gpus',1)
        return dict(host_id=name,pool=pool,**hp)
    if x['mode']=='direct' and 'hosts' in x:
        allowed(x,'mode hosts','inventory')
        require(isinstance(x['hosts'],list),'inventory.hosts')
        hosts=[]
        for j,r in enumerate(x['hosts']):
            fields(r,'host_id pool',f'inventory.hosts[{j}]')
            allowed(r,'host_id pool installed_gpus '+keys,f'inventory.hosts[{j}]')
            hosts.append(make(r['host_id'],r['pool'],r))
        counts={p:sum(r['pool']==p for r in hosts) for p in ('training','inference')}
        inv=dict(mode='direct',total_hosts=len(hosts),training_hosts=counts['training'],inference_hosts=counts['inference'])
    else:
        if x['mode']=='direct':
            allowed(x,'mode training_hosts inference_hosts','inventory')
            fields(x,'training_hosts inference_hosts','inventory')
            inv={k:integer(x[k],'inventory.'+k) for k in ['training_hosts','inference_hosts']}
            inv.update(total_hosts=sum(inv.values()),mode='direct')
        else:
            require(x['mode']=='it_budget','inventory.mode')
            inv=budget(x)
        hosts=[make(f'{p[0].upper()}{j+1:07d}',p,{}) for p in ('training','inference') for j in range(inv[p+'_hosts'])]
    require(hosts,'inventory: no installed hosts')
    hosts.sort(key=lambda r:r['host_id'])
    require(len({r['host_id'].casefold() for r in hosts})==len(hosts),'inventory.hosts: duplicate host_id')
    tr=[r for r in hosts if r['pool']=='training']
    require(len({(r['gpu_model'],r['installed_gpus'],r['hardware_id'],r['cpu_model'],r['sockets'],r['cooling']) for r in tr})<=1,'inventory.hosts: training pool must be homogeneous')
    training_config(c['training'],len(tr))
    inf=c['inference']
    fields(inf,'groups inference_seed normalization month_factors','inference')
    allowed(inf,'groups inference_seed normalization month_factors','inference')
    require(inf['normalization']=='each_complete_source_week_before_crop','inference.normalization')
    integer(inf['inference_seed'],'inference.inference_seed')
    months(inf,'inference')
    require(isinstance(inf['groups'],list),'inference.groups')
    pool={r['host_id']:r for r in hosts if r['pool']=='inference'}
    deps={};refs={};used=defaultdict(int);seen=set();slots=[]
    for i,r in enumerate(inf['groups']):
        tag=f'inference.groups[{i}]'
        necessary='group_id pool_mode instances cards_per_instance alpha beta batch_enabled batch_deadline_hours reserve_fraction initial_batch_cohorts'
        fields(r,necessary,tag)
        allowed(r,necessary+' instance_hosts deployment_id service_id ref_id features_key model_path gpu_model',tag)
        name=label(r['group_id'],tag+'.group_id')
        require(name!='__all__' and name.casefold() not in seen,tag+'.group_id: duplicate')
        seen.add(name.casefold())
        for k in ['deployment_id','service_id','ref_id','gpu_model']:
            if k in r:label(r[k],tag+'.'+k)
        r.setdefault('deployment_id','deploy_'+name);r.setdefault('service_id','service_'+name)
        r.setdefault('model_path','artifact')
        if r['model_path']=='artifact':
            if 'ref_id' in r: fields(r,'features_key',tag)
            r.setdefault('ref_id','scenario_ref_'+name)
            label(r.setdefault('features_key','pending_features_'+name),tag+'.features_key')
        else:
            require(r['model_path']=='frozen' and r.get('ref_id') and r.get('features_key','')=='',tag+'.model_path/ref_id/features_key')
            r['features_key']=''
        n=integer(r['instances'],tag+'.instances',1)
        cards=integer(r['cards_per_instance'],tag+'.cards_per_instance',1)
        require(r['pool_mode'] in ['online_only','batch_only','shared'],tag+'.pool_mode')
        require(type(r['batch_enabled']) is bool,tag+'.batch_enabled')
        num(r['alpha'],tag+'.alpha');num(r['beta'],tag+'.beta')
        num(r['reserve_fraction'],tag+'.reserve_fraction',hi=1)
        integer(r['batch_deadline_hours'],tag+'.batch_deadline_hours',1)
        require(isinstance(r['initial_batch_cohorts'],list),tag+'.initial_batch_cohorts')
        require(r['batch_enabled'] or not r['beta'],tag+'.beta: disabled batch')
        if r['pool_mode']=='online_only':
            require(not r['batch_enabled'] and not r['initial_batch_cohorts'],tag+'.pool_mode: online_only')
        if r['pool_mode']=='batch_only': require(not r['alpha'],tag+'.alpha: batch_only')
        pinned=r.get('instance_hosts')
        if 'instance_hosts' in r:require(isinstance(pinned,list) and len(pinned)==n,tag+'.instance_hosts')
        signature=None
        for idx in range(n):
            options=[pinned[idx]] if pinned else pool
            for h in options:
                require(h in pool,tag+'.instance_hosts: not an inference host')
                spec=pool[h]
                sig=tuple(spec[k] for k in ('gpu_model','hardware_id','installed_gpus','cpu_model','sockets','cooling'))
                if sig[0]!=r.get('gpu_model',sig[0]) or (signature and sig!=signature):continue
                if spec['installed_gpus']-used[h]>=cards:
                    signature=sig
                    slots.extend((name,f'{name}_{idx+1:06d}',h,k) for k in range(used[h],used[h]+cards))
                    used[h]+=cards
                    break
            else:raise ValueError(tag+'.instances/cards_per_instance/instance_hosts: cannot place homogeneous instance '+str(idx+1))
        identity=(r['service_id'],r['pool_mode'],r['model_path'],r['ref_id'],r['features_key'],cards,signature[0])
        require(deps.setdefault(r['deployment_id'],identity)==identity,tag+'.deployment_id: incompatible deployment')
        require(refs.setdefault(r['ref_id'],identity[2:])==identity[2:],tag+'.ref_id: incompatible reference')
    if 'unused_power_key' in lay:label(lay['unused_power_key'],'synthetic_layout.unused_power_key')
    return c,inv,hosts,slots
