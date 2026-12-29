"""JP-annual-1.0: readers, structural acceptance and physical/profile joins for R1b."""
import csv, json, math, re, hashlib
from datetime import timedelta
from pathlib import Path
from decimal import Decimal, localcontext
from sources.kit.checks.check_business import check, table, span, date, require, index, COLUMNS
R=Path(__file__).resolve().parent
K=R/'sources/kit'
ROOT=R.parents[2]
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def obj(p):
    def pairs(items):
        d=dict(items)
        require(len(d)==len(items),'duplicate JSON keys',p.name)
        return d
    def bad(x):raise ValueError('invalid JSON number '+x)
    return json.loads(p.read_text('utf-8-sig'),object_pairs_hook=pairs,parse_constant=bad)
def dump(p,v):
    def fmt(x):
        if hasattr(x,'isoformat'):return x.isoformat()
        if isinstance(x,Path):return x.as_posix()
        if isinstance(x,Decimal):return str(x)
        if hasattr(x,'item'):return x.item()
        raise TypeError(type(x))
    p.write_text(json.dumps(v,ensure_ascii=False,allow_nan=False,default=fmt,indent=2)+'\n','utf8')
def write(p,rows,columns=()):
    rows=list(rows)
    cols=list(dict.fromkeys([*columns,*(k for row in rows for k in row)]))
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,cols);w.writeheader()
        for r in rows:w.writerow({k:json.dumps(v,ensure_ascii=False,sort_keys=True) if isinstance(v,(list,dict)) else v for k,v in r.items()})
def valid(v):
    return type(v) in (int,float) and math.isfinite(v) and v>=0
def read(folder,*,branch=False):
    """An unchanged upstream structural check plus the constraints required by power accounting."""
    b=folder/'business';s=folder/'site'
    summary=check(b)
    m=obj(b/'manifest.json')
    biz={k:table(b/(k+'.csv'),business=True) if (b/(k+'.csv')).exists() else [] for k in COLUMNS}
    biz['manifest']=m
    a,z=span(m)
    if not branch:
        require(z<=a.replace(hour=0,minute=0)+timedelta(days=1),'R1b_single_calendar_day',a,z)
        for row in biz['training_jobs']:
            l,u=span(row)
            require(a<=l<u<=z,'R1b_job_outside_report',row['job_id'])
    require('duration_s' not in m,'ambiguous duration and end')
    c=obj(s/'power_catalog.json');site=obj(s/'site.json')
    weather=table(s/'weather.csv')
    require(c.get('model_commit')=='9945bdfded764e3910944d83623a4272ef364c8f','catalog baseline mismatch')
    for field in ('site_id','scenario_id','source','business_version','facility_id','resolution_note','layout_version'):
        require(isinstance(m[field],str) and m[field].strip() and m[field]==m[field].strip(),'invalid manifest field',field)
    for k in ('site_id','layout_version','facility_id'):require(m[k]==site[k],'site mismatch',k)
    hosts=index(biz['hosts'],'host_id')
    for key in COLUMNS:
        for r in biz[key]:
            for k in ('site_id','scenario_id','layout_version','timezone','business_version','facility_id','policy_version'):
                if k in r:require(m[k]==r[k],'manifest mismatch',key,k)
            for k in ('source','template_source'):
                if k in r:require(r[k].strip(),'empty source',key,k)
            require(not ('duration_s' in r and 'end' in r),'ambiguous duration and end',key)
            for k in ('slot','installed_gpus','sockets','duration_s','instances','cards_per_instance','allocated_gpus','source_nodes','source_gpus_per_node','sampled_duration_s'):
                if r.get(k):require(re.fullmatch(r'[0-9]+',r[k]) and (k=='slot' or int(r[k])>0),'integer',key,k)
            for k,v in r.items():
                if k.endswith('_id') and k in COLUMNS[key]:require(v and v.strip()==v,'identifier',key,k)
    for h,x in hosts.items():
        require(x['cooling']=='air',f"site={m['site_id']} host={h} incompatible cooling={x['cooling']} with DX_DAY_V1")
        require(x['cpu_model'].strip() and x['power_profile_id'] in c['profiles'],'CPU/profile',h)
    for r in biz['host_states']:
        h=hosts[r['host_id']];p=c['profiles'][h['power_profile_id']];state=r['state']
        if state in ('idle','standby'):
            require(valid(p.get(state+'_kW')) and str(p.get(state+'_source') or '').strip(),'whole host power or source',r['host_id'],state)
        elif state=='inference':
            require(isinstance(p.get('basis'),str) and p['basis'].strip() and all(valid(p.get(k)) for k in ('C_W','R_W')) and 'B_W' not in p,'C,R split or source',r['host_id'])
            for k in ['hardware_id','installed_gpus','gpu_model','cpu_model','sockets','cooling']:
                if k in p: require(str(p[k])==h[k],'inference profile mismatch',k,h['host_id'])
    for r in biz['card_states']:
        p=c['card_profiles'].get(r['power_key'],{})
        require(valid(p.get('W')) and p.get('basis') and p.get('state')==r['state'] and p.get('gpu_model')==hosts[r['host_id']]['gpu_model'],'card profile mismatch',r)
    groups=index(biz['inference_groups'],'group_id')
    by_dep={};by_ref={}
    for g,row in groups.items():
        require(g!='__all__','reserved group name')
        model={hosts[r['host_id']]['gpu_model'] for r in biz['inference_slots'] if r['group_id']==g}
        row['gpu_model']=next(iter(model))
        ident=tuple(row[k] for k in ['service_id','pool_mode','model_path','ref_id','features_key','cards_per_instance','gpu_model'])
        require(by_dep.setdefault(row['deployment_id'],ident)==ident,'deployment conflict',g)
        require(by_ref.setdefault(row['ref_id'],ident[2:])==ident[2:],'reference conflict',g)
        if row['pool_mode']=='batch_only':
            require(str(c.get('batch_transfer',{}).get(row['deployment_id']) or '').strip(),'batch_only transfer basis',g)
    for r in biz['inference_load']:
        x,y,t=(r[k] for k in ('rho_online_exec','rho_batch_exec','rho_exec'))
        for v in (x,y,t):require(re.fullmatch(r'(?:0|1)(?:\.[0-9]+)?|\.[0-9]+',v),'rho literal',v)
        with localcontext() as ctx:
            ctx.prec=max(64,len(x)+len(y)+len(t)+2)
            tot=Decimal(x)+Decimal(y);v=Decimal(t)
            require(tot<=1 and abs(v-tot)<=Decimal('1e-12') and (tot==0)==(v==0) and (tot==1)==(v==1),'rho sum',r)
            require((float(v)==0)==(v==0) and (float(v)==1)==(v==1),'rho precision changes endpoint',r)
        l,u=span(r);ga,gb=span(groups[r['group_id']])
        require(ga<=l<u<=gb,'load outside deployment',r)
    return biz,c,site,weather,summary
