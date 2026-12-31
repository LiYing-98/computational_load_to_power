"""Binding of immutable synthetic execution facts to explicit design views."""
from pathlib import Path
import json,hashlib,csv,gzip,os,math,sys,time
from copy import deepcopy
from JointPower.step1.revision_1_3_2.src import backend as jp,schema,gpu
from . import business,hosts,plant
N=Path(__file__).resolve().parents[1];R=N.parents[2];O=R/'JointPower/step1/revision_1_3_2';W=R/'Workload/step2/results'
need=jp.need
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def sig(x):return gpu.signature(x)
def dump(x):return json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(',',':'))
def save(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_name(p.name+'.tmp')
    if p.suffix=='.gz':
        with gzip.open(tmp,'wt',encoding='utf8',compresslevel=3) as f:f.write(dump(x))
    else:tmp.write_text(json.dumps(x,ensure_ascii=False,allow_nan=False,indent=1),'utf8')
    os.replace(tmp,p)
def read(p):
    if Path(p).suffix=='.gz':
        with gzip.open(p,'rb') as f:return json.load(f)
    return schema.read(Path(p))
def write(p,rows):
    with (gzip.open(p,'wt',encoding='utf8',newline='',compresslevel=2) if p.suffix=='.gz' else p.open('w',encoding='utf8',newline='')) as f:
        for i,r in enumerate(rows):
            if not i:
                w=csv.DictWriter(f,fieldnames=list(r));w.writeheader()
            w.writerow(r)
def opt(config):
    token=str(config)
    p=N/'configs'/f'{token}.json' if token in [f.stem for f in (N/'configs').glob('*.json') if not f.name.startswith(('hosts_','site_','precision','stress'))] else Path(config)
    cfg=read(p)
    required=set('scenario_id version business_version layout_version site hardware source sha256 groups profiles basis'.split())
    hints=dict(limit_W='hardware.limit_W',weather='site.spec.weather_source (locked)',actions='no annual actions',hours='--hours',stress='--stress',emit_host_power='--emit-host-power')
    need(type(cfg)==dict,'configuration object expected')
    for k in cfg.keys()-required-{'notes'}:raise ValueError(f'{p.stem}.{k}={cfg[k]!r} unknown field, correction: '+hints.get(k,'remove or use notes'))
    need(not required-cfg.keys(),f'{p.stem} missing fields: {sorted(required-cfg.keys())}')
    for k in required-{'groups','profiles'}:need(type(cfg[k])==str and cfg[k].strip(),f'{p.stem}.{k}={cfg[k]!r} expected text')
    need(cfg['version']=='JP2.0-planning-1','binding version')
    need(cfg['source']=='step8_exp_1_2/01_data/reference_features.parquet' and cfg['sha256']=='c58ef613f1a82d33b84511c9be1f5a34e849ba955d5f225f687fd85ac8d89281','unregistered source or digest')
    if 'notes' in cfg:need(type(cfg['notes'])==dict and all(type(x)==str for x in cfg['notes'].values()),'notes: text values only')
    return p,cfg
def inspect_inputs(source,cache=None):return business.load(source,cache).receipt
def native(raw):
    book=read(N/'configs/precision.json')
    fmt=book['aliases'].get(raw.strip().lower(),raw)
    need(fmt in book['vocabulary'],'ambiguous precision '+str(raw))
    return fmt
def view(b,p,cfg):
    for k in ('scenario_id','business_version','layout_version'):need(b.meta[k]==cfg[k],'binding '+k)
    business.validate_groups(b,cfg)
    S=plant.site(p.parent/cfg['site'],b.start); P=hosts.read(p.parent/cfg['hardware'])
    need(P['sockets_placeholder'] is b.binding['sockets_placeholder'],'sockets_placeholder conflict with binding')
    need(P['business_version']==b.meta['business_version'],'hardware business_version')
    need(S['layout_version']==b.meta['layout_version'],'layout_version')
    need(S['n_hosts']==len(b.hosts) and S['n_cards']==sum(int(x['installed_gpus']) for x in b.hosts.values()),'installed inventory')
    for k in ['site_id','facility_id']:
        need(not S[k].startswith('pending') and (b.meta[k].startswith('pending') or S[k]==b.meta[k]),'unresolved or conflicting '+k)
    need(S['site_id']==S['spec']['site_id'],'site/spec identity')
    need(sha(R/cfg['source'])==cfg['sha256'],'profile source digest')
    C=hosts.bind(P,b.hosts);C.update(site=S,emit_host_power=False,deployments={})
    need(set(b.groups)==set(cfg['groups']),'missing deployment mapping')
    for g,gr in b.groups.items():
        choice=cfg['groups'][g]
        for k in ('features_key','ref_id','deployment_id','service_id','pool_mode'):
            need(choice[k]==gr[k],'deployment conflict '+g+'/'+k)
        d=hosts.deployment(cfg,choice,g,P,int(gr['cards_per_instance']))
        d.update(L=choice['L'],B=choice['B'],service_id=gr['service_id'],deployment_id=gr['deployment_id'],
            instances=list(b.instances[g]),version=sig([cfg['version'],b.meta,g,choice,d]))
        C['deployments'][g]=d
    return C,P
def data(config,source=None,cache=None):
    p,cfg=opt(config)
    b=business.load(Path(source) if source is not None else W/cfg['scenario_id'],cache)
    C,P=view(b,p,cfg)
    return b,C,P,cfg
def section(b,C,P,start=None,end=None):
    site=C['site']
    s,a=b.schedule(site,lambda j:hosts.job(P,j['N'],j['template_id']),start,end)
    return dict(config=dict(C,bindings=a),schedule=s,weather=plant.weather(site,s['start'],s['end']),actions=[])
def case(config,source=None,start=None,end=None,cache=None):
    b,C,P,cfg=data(config,source,cache)
    return section(b,C,P,start,end)
def resolve_bindings(source,config,cache=None):
    x=case(config,source,0,1,cache)
    return jp.resolve_models(x['config'],x['schedule'])

