"""Node/step3 SERT/APA audit. All grouping rules use descriptions, not power."""
from pathlib import Path
from collections import Counter, defaultdict
import hashlib, re, itertools, json, csv, math, statistics as st, unicodedata
ROOT=Path(__file__).resolve().parents[1]
def read(n):
    with (ROOT/n).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(n,rows):
    rows=list(rows); assert rows,n
    f=ROOT/n; f.parent.mkdir(exist_ok=True,parents=True)
    with f.open('w',encoding='utf-8-sig',newline='') as g:
        writer=csv.DictWriter(g,fieldnames=list(dict.fromkeys(k for r in rows for k in r)),lineterminator='\n')
        writer.writeheader();writer.writerows(rows)
def by(rows,key):
    d=defaultdict(list)
    for r in rows:d[key(r) if callable(key) else r[key]].append(r)
    return d
def sha(obj):return hashlib.sha256(obj).hexdigest()
def code(seq):return sha(json.dumps(seq,ensure_ascii=False).encode())[:14]
def compact(s):return re.sub('[^A-Z0-9+]','',s.upper())
def dist(rows):
    v=[float(x['sert_idle_W']) for x in rows]
    return dict(rows=len(v),certs=len(set(x['pd_id']for x in rows)),**({}if not v else dict(min_W=min(v),mean_W=st.mean(v),median_W=st.median(v),p90_W=sorted(v)[math.ceil(.9*len(v))-1],max_W=max(v))))
cfg={'low':'low_end_performance_configuration','typical_or_single':'typical_or_single_configuration','high':'high_end_performance_configuration'}
mapping=dict(config_id='model_number_or_config_id_for_@',processor='processor_model_name_@',n_cpu='installed_processors_for_@',n_dimm='installed_num_dimms_for_@',memory_GB='installed_memory_for_@_gb',n_ssd='num_solid_state_drives_ssds_@',n_hdd='number_rotational_drives_@',n_psu='num_power_supplies_for_@',psu_rating_W='power_supply_rated_output_@_w',sert_idle_W='sert_idle_measurement_watts_@')
extras=dict(cpu_brand='processor_brand_@',cores='cores_per_processor_@',dimm_size='@_size_per_dimm_gb',memory_model='memory_model_number_@',psu_model='power_supply_model_number_@',psu_redundant='@_redundant_power_supply',n_redundant='number_of_psu_for_redundancy_@')
DIM_KEYS=['n_cpu','n_dimm','memory_GB','n_ssd','n_hdd','n_psu','psu_rating_W']
def cpuinfo(name,brand):
    t=re.sub(r'\(R\)|\(TM\)|®|™|�',' ',name.upper()).strip()
    t=re.sub(r'\s+',' ',t)
    arch=brand.split('(')[0].split(' ')[0].upper() or ('INTEL' if 'XEON' in t else 'NA')
    match=re.search(r'(?<!\d)(?:(?:E|D)-)?(?:[79][A-Z]\d{2}|7\dF3|\d{4})(?:[A-Z]+|\+)?(?:-B)?',t)
    if 'MI300A' in t:return 'AMD:MI300A','AMD_APU','MI300A'
    if 'POWER11' in t:return t,'IBM','POWER11'
    if 'ALTRA' in t:return t,'AMPERE','ALTRA'
    if not match or '0000' in t:return t,arch,'UNK'
    m=match.group();gen='UNK'
    if arch=='AMD' and len(m)>=4 and m[3].isdigit():gen='EPYC_xxx'+m[3]
    elif arch=='INTEL':
        if '-' in m[:2]:gen='Xeon_'+m[:4]
        elif 'MAX' in t:gen='Xeon_Max'
        elif re.match(r'6\d{3}[PE]',m) and not re.search('GOLD|PLATINUM|BRONZE|SILVER',t):gen='Xeon_6PE'
        elif m[1] in '12345':gen='Xeon_x'+m[1]+'xx'
    return arch+':'+m,arch,gen
def names(r):
    make={'DELL EMC':'DELL','Super Micro Computer, Inc.':'Supermicro','Hewlett Packard Enterprise':'HPE'}.get(r['brand_name'],r['brand_name'])
    name=r['model_number'] if make=='DELL' else r['model_name']
    name=re.sub(r'\*+','',name.upper().strip().split(',')[0])
    name=re.sub(r'(?:E-STAR FAM\s*\d+|[ \-][1248][PS](?: FAMILY)?|[ \-]FAMILY)$','',name).strip()
    if make=='DELL':name=re.sub(r'^(?:DELL (?:EMC )?)?POWEREDGE ','',name);name=re.sub(r'(R\d+)(?:XD2?|XS|XA|AP)$',r'\1',name)
    if make=='Lenovo':name=name.replace('LENOVO ','')
    if make=='XFUSION':name=re.sub(r'^(\d{4})H ',r'\1 ',name)
    if make=='KAYTUS':name=name.split('-A0')[0]
    return make,compact(name)
def classify(row,meta,opts):
    c=cfg[row['configuration']]
    ext={k:meta.get(v.replace('@',c),'')for k,v in extras.items()}
    x=dict(row,**ext)
    x['reference_id']='EPA_'+x['pd_id']+'_'+x['configuration']
    x['source_id']='H_EPA';x['locator']=x['pd_id']+' / '+mapping['sert_idle_W'].replace('@',c)
    x['source_url']='https://data.energystar.gov/resource/qifb-fcj2.json?pd_id='+x['pd_id']
    x['cert_rule']='EPA4 dataset; as-built not inspected'
    x['partner']=meta['energy_star_partner']
    x['sert_version']=meta.get('sert_version_other_',meta.get('sert_version_1',''))
    x['declaration_single']=meta.get('single_server','')
    x['multi_node_count']=meta.get('number_of_nodes_for_multi_node','')
    x['liquid_delivery']=meta.get('liquid_cooling_capability_enabled_on_shipment','')
    x['sockets_supported']=meta.get('product_processor_socket_count','')
    x['n_options']=len(opts)
    x['vendor'],x['series']=names(x)
    x['sku'],x['cpu_maker'],x['cpu_series']=cpuinfo(x['processor'],x['cpu_brand'])
    x['cpu_replacement_char']='�'in x['processor']
    x['form']=x['product_form_factor']
    x['rack']=x['form']=='Rack-mount'
    x['positive']=float(x['sert_idle_W'])>0
    x['integrated']='MI300A'in x['processor'].upper()
    x['topology_conflict']=x['rack'] and int(x['multi_node_count'] or 0)>1
    x['source_state']='SERT idle';x['boundary']='SERT system input (protocol AC; channels unverified)'
    if x['integrated']:klass='MI300A'
    elif x['topology_conflict']:klass='rack_multi_conflict'
    elif not x['rack']:klass=x['form']
    elif opts:klass='rack_declared_APA_removed_by_rule'
    else:klass='rack_no_option_details'
    x['class']=klass
    x['eligible']=x['positive'] and x['rack'] and not(x['integrated'] or x['topology_conflict'])
    x['H_by_rule']=bool(x['eligible'] and opts)
    x['test_inventory_confirmed']='unknown'
    x['exclusion']='零值隔离' if not x['positive'] else ('集成加速平台' if x['integrated'] else ('机架与多节点字段冲突' if x['topology_conflict'] else ('' if x['rack'] else '非机架单机层')))
    x['use']='认证基准，扩展选件按规范拆除' if x['H_by_rule'] else ('选件未列明，限主机配置条件对照' if x['eligible'] else x['exclusion'])
    x['psu_bad']=x['psu_rating_W']!='' and float(x['psu_rating_W'])<100
    x['ram_bad']=False
    x['dimm_product_GB']=None
    if x['dimm_size'] and x['n_dimm'] and int(x['n_dimm']):
        try:
            x['dimm_product_GB']=float(x['dimm_size'])*int(x['n_dimm'])
            x['ram_bad']=not(x['dimm_product_GB'] and abs(float(x['memory_GB'])/x['dimm_product_GB']-1)<=.10)
            x['ram_bad']=bool(x['ram_bad'])
        except ValueError:pass
    x['memory_used_GB']=None if x['ram_bad'] else x['memory_GB']
    x['psu_used_W']=None if x['psu_bad'] else x['psu_rating_W']
    x['missing']=' '.join(k for k in [*DIM_KEYS,'processor','config_id','cores'] if not x[k])
    x['flags']=' '.join(k for k in ('cpu_replacement_char','ram_bad','psu_bad','topology_conflict','integrated') if x[k])
    x['point_W']=float(x['sert_idle_W']) if x['positive'] else None
    x['rounded_W']=math.floor(x['point_W']+.5) if x['point_W'] else None
    x['fingerprint']=code([x[k]for k in ['sku',*DIM_KEYS]])
    x['detail_key']=code([x[k]for k in ['fingerprint','cores','memory_model','psu_model','psu_redundant']])
    return x
def makegroups(R):
    # Connect related aliases before partitioning; no labels in features/signatures.
    g=by(R,'pd_id')
    parent={k:k for k in g}
    def root(k):
        while parent[k]!=k:k=parent[k]
        return k
    links=[]
    for a,b in itertools.combinations(sorted(g),2):
        aa,bb=g[a],g[b];x,y=aa[0],bb[0]
        if x['class']=='MI300A' or y['class']=='MI300A':
            if x['class']!=y['class']:continue
        if x['form']!=y['form'] and {x['form'],y['form']}!={'Rack-mount','Tower/Pedestal'}:continue
        rule=[]
        if x['vendor']==y['vendor'] and x['series']==y['series']:rule.append('normalized series')
        if x['vendor']==y['vendor'] and compact(x['model_name'])==compact(y['model_name']):rule.append('same model_name')
        if x['vendor']==y['vendor'] and compact(x['model_number'])==compact(y['model_number']):rule.append('same model_number')
        shared=lambda k:{t[k] for t in aa}&{t[k]for t in bb}
        if shared('fingerprint'):rule.append('at least one matching hardware vector')
        if shared('detail_key') and any(z['memory_model'] and z['psu_model'] and z['detail_key'] in shared('detail_key') for z in aa):rule.append('matched CPU DIMM disks PSU and component models')
        if rule:
            links.append(dict(left=a,right=b,left_vendor=x['vendor'],right_vendor=y['vendor'],left_series=x['series'],right_series=y['series'],reason='; '.join(rule)))
            lo,hi=sorted([root(a),root(b)]);parent[hi]=lo
    for x in R:
        x['platform']='PF'+root(x['pd_id'])
        x['same_hardware']=x['platform']+'_'+x['detail_key']
    write('audit/host_alias_links.csv',links)
    return links
