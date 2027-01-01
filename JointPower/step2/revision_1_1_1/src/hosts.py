"""Read-only JP-1.3.2 bindings and exact compression for homogeneous B0/C0 studies."""
from copy import deepcopy
from pathlib import Path
from collections.abc import Mapping
from JointPower.step1.revision_1_3_2.src import schema, train

BASE = Path(__file__).resolve().parents[1]
need = schema.need
KEYS = ('hardware_id', 'cards', 'platform', 'gpu_model', 'gpu_tdp_W', 'limit_W',
        'cpu_model', 'cpu_tdps_W', 'states_W', 'states_source')
PLACEHOLDER = {'hardware_id': 'scenario_host', 'cpu_model': 'scenario_cpu',
               'gpu_model': 'scenario_gpu', 'power_profile_id': 'pending_profile'}


from JointPower.step1.revision_1_3_2.src import gpu, features, catalog
import hashlib, io
from functools import lru_cache

UPPER = max(train.BANDS['B0'])
REF = 'step8_exp_1_2/01_data/reference_features.parquet'
REF_SHA = 'c58ef613f1a82d33b84511c9be1f5a34e849ba955d5f225f687fd85ac8d89281'
HOST_KEYS = {*KEYS,'version','source','formal','scenario','business_version','cooling',
             'hardware_source','power_profile_id','limit_basis','sockets_placeholder',
             'inference','residual','training'}


def _fields(obj, path, names, optional=()):
    need(type(obj) is dict, f'{path}={obj!r} expected object')
    extra=set(obj)-set(names)-set(optional)
    if extra:
        k=sorted(extra)[0]
        raise ValueError(f'{path}.{k}={obj[k]!r} unknown or misplaced; use {sorted(set(names)|set(optional))}')
    for k in sorted(set(names)-obj.keys()):
        raise ValueError(f'{path}.{k}=<absent> required in {path}')


def _text(obj,k,prefix):
    v=obj.get(k)
    need(type(v) is str and v.strip() and v not in ('unspecified',PLACEHOLDER.get(k)),
         f'{prefix}.{k}={v!r} expected resolved nonempty text')


def _num(v,path,positive=True):
    return schema.num(v,f'{path}={v!r} expected finite {"positive" if positive else "nonnegative"} W',positive)


def stress(path,tier):
    need(tier in ('low','high'),f'stress tier={tier!r} expected low or high')
    q=schema.read(Path(path))
    _fields(q,'stress',('version','method','only_above','low','high'))
    need(q['version']=='JP2-stress-1',f"stress.version={q['version']!r} expected JP2-stress-1")
    need(q['method']=='upper only',f"stress.method={q['method']!r} expected upper only")
    need(type(q['only_above']) is int and q['only_above']==UPPER,
         f"stress.only_above={q['only_above']!r} expected S01 B0 upper tier {UPPER}")
    for k in ('low','high'):
        v=q[k]
        need(type(v) in (float,int) and (0<v<1 if k=='low' else 1<v<2),
             f'stress.{k}={v!r} expected 0<low<1<high<2, dimensionless')
    return q


def normalize(raw):
    p=deepcopy(raw)
    _fields(p,'hardware',HOST_KEYS-{'limit_W','limit_basis','gpu_tdp_W'},('limit_W','limit_basis','gpu_tdp_W'))
    if 'limit_basis' in p:_text(p,'limit_basis','hardware')
    p['limit_origin']='omitted' if 'limit_W' not in p else 'null' if p['limit_W'] is None else 'explicit'
    p['limit_note']=p.get('limit_basis')
    p.setdefault('limit_W',None)
    p.setdefault('gpu_tdp_W',None)
    _validate(p)
    w,source=schema.limit(p,0)
    p['limit_basis']=f"{p['limit_origin']} → {source} {w} W/card; no performance feedback"
    return p


def read(code_or_path):
    f=Path(code_or_path)
    if len(str(code_or_path))==1:
        f=BASE/'configs'/('hosts_'+str(code_or_path)+'.json')
    try:
        return normalize(schema.read(f))
    except ValueError as e:
        raise ValueError(f'{f.name} hardware: {e}') from e


def _validate(p):
    _fields(p,'hardware',HOST_KEYS-{'limit_W','limit_basis','gpu_tdp_W'},
            ('limit_W','limit_basis','gpu_tdp_W','limit_origin','limit_note'))
    for k,want in [('version','JP2-host-1'),('source','synthetic'),('formal',False)]:
        need(type(p[k]) is type(want) and p[k]==want,f'hardware.{k}={p[k]!r} expected {want!r}')
    for k in (*PLACEHOLDER,'scenario','platform','cooling','business_version','states_source','hardware_source'):
        _text(p,k,'hardware')
    need(type(p['cards']) is int and p['cards']>0, f"hardware.cards={p['cards']!r} expected positive integer")
    need(type(p['sockets_placeholder']) is bool, 'hardware.sockets_placeholder expected boolean')
    need(type(p['cpu_tdps_W']) is list and p['cpu_tdps_W'],'hardware.cpu_tdps_W expected nonempty socket array')
    for i,v in enumerate(p['cpu_tdps_W']):_num(v,f'hardware.cpu_tdps_W.{i}')
    if p.get('limit_W') is not None:_num(p['limit_W'],'hardware.limit_W')
    if p.get('gpu_tdp_W') is not None:_num(p['gpu_tdp_W'],'hardware.gpu_tdp_W')
    else:need(p.get('limit_W') is not None, 'hardware.gpu_tdp_W required for missing limit_W')
    _fields(p['states_W'],'hardware.states_W',('idle','standby','off','bare','inactive'))
    for k,v in p['states_W'].items():_num(v,'hardware.states_W.'+k,False)
    _fields(p['inference'],'hardware.inference',('C_W','R_W','source'))
    _text(p['inference'],'source','hardware.inference')
    for k in ('C_W','R_W'):_num(p['inference'][k],'hardware.inference.'+k,False)
    r=p['residual']
    _fields(r,'hardware.residual',('donor','difference'))
    _text(r,'difference','hardware.residual')
    need(r['donor']=='inference',f"hardware.residual.donor={r['donor']!r} requires inference split AC donor")
    t=p['training']
    _fields(t,'hardware.training',('template','gpu_policy','cpu_policy','basis'),('source_gpu_tdp_W','source_cpu_tdps_W'))
    _text(t,'basis','hardware.training')
    need(t['template']=='B0',f"hardware.training.template={t['template']!r} annual path requires B0+C0")
    for k in ('gpu_policy','cpu_policy'):
        need(t[k] in ('keep','ratio'),f'hardware.training.{k}={t[k]!r} expected keep or ratio')
    if t['gpu_policy']=='ratio':
        need(p.get('gpu_tdp_W') is not None,'hardware.gpu_tdp_W required for training GPU ratio independently of limit_W')
        need(t.get('source_gpu_tdp_W') is not None,'hardware.training.source_gpu_tdp_W required for GPU ratio')
    if t['cpu_policy']=='ratio':
        need(t.get('source_cpu_tdps_W') is not None,'hardware.training.source_cpu_tdps_W required for CPU ratio')
    if t.get('source_gpu_tdp_W') is not None:_num(t['source_gpu_tdp_W'],'hardware.training.source_gpu_tdp_W')
    if t.get('source_cpu_tdps_W') is not None:
        a=t['source_cpu_tdps_W']
        need(type(a) is list and len(a)==2,f'hardware.training.source_cpu_tdps_W={a!r} expected two source sockets')
        for i,v in enumerate(a):_num(v,f'hardware.training.source_cpu_tdps_W.{i}')


@lru_cache(maxsize=1)
def _rows(raw):
    # Only pre-run inputs are projected. The cache key is the entire immutable source.
    cols=list(gpu.pd.read_parquet(io.BytesIO(raw),columns=['paper_row_id']).columns)
    import pyarrow.parquet as pq
    names=pq.ParquetFile(io.BytesIO(raw)).schema.names
    allowed=[k for k in names if k in catalog.I]
    return gpu.pd.read_parquet(io.BytesIO(raw),columns=cols+allowed).set_index('paper_row_id',verify_integrity=True)


def source_row(cfg,profile):
    need(cfg['source']==REF and cfg['sha256']==REF_SHA,'profile source digest or path differs from signed Step2 input')
    raw=(train.ROOT/REF).read_bytes()
    need(hashlib.sha256(raw).hexdigest()==REF_SHA,'profile source digest')
    df=_rows(raw)
    row=cfg['profiles'][profile].get('source_row',profile)
    need(type(row) is str and row in df.index,f'profiles.{profile}.source_row={row!r} expected paper_row_id for source row')
    return row,{k:(None if gpu.pd.isna(x) else x.item() if hasattr(x,'item') else x) for k,x in df.loc[row].items()}


def _check_context(d,path):
    """Validate even inactive or shadowed user inputs before professional resolution."""
    ctx=d.get('context',{})
    path+='.context'
    _fields(ctx,path,(),features.CONTEXT)
    if 'model_profile' in ctx:
        pr=ctx['model_profile']
        root=path+'.model_profile'
        _fields(pr,root,(),('model_id','config_revision','adopt_benchmark','basis'))
        if 'basis' in pr:
            v=pr['basis']
            need(type(v) is str and v.strip(),
                 f'{root}.basis={v!r}: adopt_benchmark basis must be nonempty text even if consent is false')
        if 'adopt_benchmark' in pr:
            v=pr['adopt_benchmark']
            need(type(v) is bool,f'{root}.adopt_benchmark={v!r}: expected boolean consent')
        if pr.get('adopt_benchmark'):
            need('basis' in pr,f'{root}.basis=<absent>: adopt_benchmark requires explicit basis')
    if 'deployment_dtype' in ctx:
        settings=ctx['deployment_dtype']
        root=path+'.deployment_dtype'
        _fields(settings,root,(),('dtype','kv-cache-dtype'))
        need(settings,f'{root}={{}}: omit object for no declaration or supply dtype/kv-cache-dtype')
        for k,v in settings.items():
            # Inspect each explicit scalar independently, including the source masked by KV precedence.
            need(type(v) is str and (v=='auto' or catalog.resolve_kv_bytes({k:v},{}) is not None),
                 f'{root}.{k}={v!r}: unsupported deployment dtype. Use a Step8 deployment value '
                 '(e.g. bfloat16 or fp8), auto for a registered model default, or omit the field.')


def deployment(cfg,choice,g,P,cards):
    name=choice['profile'];path='profiles.'+name
    d=deepcopy(cfg['profiles'][name])
    _fields(d,path,('cards','gpu_profile_id','features'),('context','source_row','hardware_mode'))
    need(type(d['cards']) is int and d['cards']==cards,f"instance width {g} {path}.cards={d['cards']!r} expected {cards}")
    _text(d,'gpu_profile_id',path)
    need(type(d['features']) is dict,path+'.features expected object')
    _check_context(d,path)
    source_row(cfg,name)
    d.pop('source_row',None)
    hw=d.pop('hardware_mode','reference_proxy')
    need(hw in ('reference_proxy','same_rated'),f'{path}.hardware_mode={hw!r} expected reference_proxy or same_rated')
    book=schema.read(BASE/'configs/precision.json')
    need(book==dict(version='JP2-precision-1',source=REF,vocabulary=['bfloat16','fp8','mxfp4'],
                    aliases={'bf16':'bfloat16','bfloat16':'bfloat16'}),'precision.json must match pinned input vocabulary')
    f=d['features']
    if gpu.PREC in f and type(f[gpu.PREC]) is str:
        f[gpu.PREC]=book['aliases'].get(f[gpu.PREC].strip().lower(),f[gpu.PREC])
    try:
        v=features.resolve_source(dict(d,L=choice['L'],B=choice['B'],reuse={gpu.GPU:P['gpu_model'],gpu.NG:cards}))
    except (ValueError,TypeError,KeyError) as e:
        raise ValueError(f'{path} check features/context for {g}: {e}') from e
    ctx=v['auxiliary']['model_profile']
    need(ctx['status'] in ('not_selected','available'),f"{path}.context.model_profile version/status={ctx['status']} expected registered version")
    val=v['values'].get(gpu.PREC)
    if val is not None:
        need(val in book['vocabulary'],f'{path}.features.{gpu.PREC}={val!r} expected registered precision')
    if hw=='same_rated':
        need(P['gpu_tdp_W'] is not None and P['gpu_tdp_W']==v['values'].get(gpu.TDP),path+'.hardware_mode same_rated requires matching physical and reference TDP')
    return d


def job(p, N, template_id=None):
    """Only pending or explicitly matched templates. Preserve their actual identities."""
    need(type(N) is int and N > 0, 'training N')
    key = 'pending_training_' + str(N)
    tid = key if template_id is None else template_id
    need(tid == key or tid in ('SD', 'LoRA'), f'template_id={tid!r} conflicts with N={N}')
    t = deepcopy(p['training'])
    if tid != key:
        t.update(template=tid, basis='Known class supplied: S01 F + C1. ' + p['hardware_source'])
    return dict(t, business=tid)


def _hw(p):
    return {k: deepcopy(p.get(k)) for k in KEYS}


def _donors(p):
    return {'inference': dict(hardware=schema.signature(_hw(p)), state='active',
                              source=p['inference']['source'], boundary='host_AC_minus_G_C',
                              donor_host=p['power_profile_id'], R_W=p['inference']['R_W'])}


def _power(p, pool):
    q = dict(path='split', boundary='host_AC')
    if pool == 'inference':
        return dict(q, **p['inference'])
    need(pool == 'training', 'unknown pool ' + str(pool))
    return dict(q, source=p['training']['basis'], borrow=p['residual']['donor'],
                allow_engineering=True, difference=p['residual']['difference'])


def bind(p, inventory):
    """Materialize manual split profiles only after checking each non-placeholder field."""
    _validate(p)
    out = dict(hosts={}, catalog=[], donors=_donors(p))
    if isinstance(inventory, Mapping):
        need(all(r.get('host_id') == h for h, r in inventory.items()), 'host_id mapping')
        inventory = inventory.values()
    for row in inventory:
        h = row['host_id']
        need(type(h) is str and h.strip() and h not in out['hosts'], 'duplicate host ' + str(h))
        effective = {k:p[k] for k in (*PLACEHOLDER, 'cooling')}
        effective.update(installed_gpus=str(p['cards']), sockets=str(len(p['cpu_tdps_W'])))
        for k, v in effective.items():
            orig = str(row.get(k))
            if k == 'sockets' and p['sockets_placeholder'] and orig == '1':
                continue
            if k in (*PLACEHOLDER, 'cooling') and orig in ('unspecified', PLACEHOLDER.get(k)):
                continue
            need(orig == v, f'host {h} conflict {k}={orig!r}, requires {v!r}')
        pool = row['pool']
        out['hosts'][h] = dict(_hw(p), power=_power(p,pool))
        schema.profile(out,h,pool,'')  # profile never time-dependent in this fast path
    need(out['hosts'], 'empty inventory')
    return out


def rates(p):
    """Use the same profile resolution as the public chain. All values in W."""
    _validate(p)
    c = dict(hosts={k:dict(_hw(p), power=_power(p,k)) for k in ('training','inference')},
             catalog=[], donors=_donors(p))
    i = schema.profile(c,'inference','inference','')
    t = schema.profile(c,'training','training','')
    w, source = schema.limit(c['hosts']['inference'],0)
    return dict(**p['states_W'], C_W=i['C_W'], R_W=i['R_W'], Rp_W=t['Rp_W'],
                limit_W=w, limit_source=source, gpu_tdp_W=p.get('gpu_tdp_W'),
                limit_origin=p.get('limit_origin','explicit' if p.get('limit_W') is not None else 'null'))


def table(p, Ns, b=None):
    """Call the frozen expert per N. All B0 per-slot replies must be identical before reuse."""
    _validate(p)
    Ns = tuple(Ns)
    need(all(type(v) is int and v > 0 for v in Ns), 'training sizes')
    selected = set(Ns)
    samples = {}
    if b is not None:
        need(p['business_version'] == b.binding['business_version'], 'training business_version')
        need(p['sockets_placeholder'] is b.binding['sockets_placeholder'],
             'training sockets_placeholder conflict with binding')
        bound = bind(p, b.hosts)['hosts']
        for jid, row in b.jobs.items():
            if row['N'] not in selected:
                continue
            need(row['template_id'] == 'pending_training_' + str(row['N']),
                 'mixed known-class jobs require explicit per-class path: ' + jid)
            samples.setdefault(row['N'], jid)
        need(set(samples) == selected, 'missing training N in source')
    result = {}
    for N in sorted(selected):
        if b is not None:
            jid = samples[N]
            row = b.jobs[jid]
            slots = b.slots(jid)
            t = max(row['start'], b.start)
            duration = min(schema.stamp(row['end']),schema.stamp(b.end)) - schema.stamp(t)
            need(duration > 0, 'training representative outside period ' + jid)
            age = schema.stamp(t)-schema.stamp(row['start'])
            hardware = {h:bound[h] for h, _ in slots}
            need(all(b.hosts[h]['pool'] == 'training' for h in hardware), 'training pool ' + jid)
        else:
            jid = 'parameter-query-' + str(N)
            slots = [['query-' + str(i//p['cards']), i%p['cards']] for i in range(N)]
            hardware = {h:_hw(p) for h in {z[0] for z in slots}}
            age, duration = 0, 1
        request = dict(job(p,N), job_id=jid,N=N,slots=slots,age_s=age,duration_s=duration)
        reply = train.predict(request,hardware)
        need(reply['route'] == 'extension' and reply['template'] == 'B0', 'B0 extension only')
        fields = ('precap_W','limit_W','limit_source','used_W','capped')
        cards = {tuple(z[k] for k in fields) for m in reply['hosts'].values() for z in m['cards']}
        cpu = {(m['Cp_W'],m['cpu_ratio'],m['gpu_ratio']) for m in reply['hosts'].values()}
        need(len(cards)==len(cpu)==1, 'heterogeneous prediction cannot be compressed')
        unit = dict(zip(fields,next(iter(cards))))
        cp,cr,gr = next(iter(cpu))
        need(cp is not None and unit['used_W'] is not None, 'incomplete training ' + jid)
        meta = {k:v for k,v in reply.items() if k != 'hosts'}
        result[N] = dict(meta, **unit, Cp_W=cp,cpu_ratio=cr,gpu_ratio=gr,
                         calls=1, age_s=age, duration_s=duration, hosts_n=len(hardware),
                         slots_sha256=schema.digest(slots), request_sha256=schema.digest(request),
                         reply_sha256=schema.digest(reply), host_profile_sha256=schema.digest(p),
                         template_query=b is None)
    return result


def leaves(obj,prefix=''):
    if isinstance(obj,(dict,list)) and obj:
        for k,v in (obj.items() if isinstance(obj,dict) else enumerate(obj)):
            yield from leaves(v,(prefix+'.' if prefix else '')+str(k))
    else:yield prefix,obj


def confirm_projection(C,sel,groups):
    """Check actual inference inputs before any binding can be committed."""
    need(set(groups)==set(C['deployments'])==set(sel),'projection group mismatch')
    for g,d in C['deployments'].items():
        row=groups[g]
        need(row['g']==g and row['version']==d['version'],'projection version '+g)
        for side in ('L','B'):
            level=d[side]
            need(sel[g][side]==level==row[side],'projection variant '+g+' '+side)
            sent=row['inputs_'+side]
            contract=gpu.COLS[level]
            need(list(sent)==list(contract) and len(sent)==len(set(contract)),'projection columns '+g+' '+side)
            for k in contract:
                v=sel[g]['values'][k]
                need(type(sent[k]) is type(v) and sent[k]==v,'projection value '+g+' '+side+' '+k)


def ledger(P,cfg,C,sel,b=None,end=None):
    """Attach the raw cell, scenario override and consumer to each selected group."""
    from collections import Counter
    out=[]
    def add(path,raw,effective,status,consumer,reason,unit,source,**details):
        out.append(dict(path=path,raw=raw,effective=effective,status=status,consumer=consumer,
                        reason=reason,unit=unit,source=source,**details))
    exp=Counter()
    if b is not None:
        end=b.seconds if end is None else end
        start=0;prev={}
        for t,_,_,current in b.events():
            if t>=end:break
            for k,v in prev.items():exp[k]+=v*(t-start)
            prev=current;start=t
        for k,v in prev.items():exp[k]+=v*(end-start)
    W=rates(P)
    t=P['training']
    for name,value in leaves(P):
        if name in ('limit_origin','limit_note'):continue
        unit='W' if '_W' in name else '1'
        info=dict(scope=f"{len(C['hosts'])} hosts",version=P['version'])
        status='used';why='scenario';consumer='hosts.bind / schema.profile'
        actual=value
        if name=='limit_W':
            actual=W['limit_W'];why=P['limit_origin']+' → '+W['limit_source']
            consumer='schema.limit / gpu._physical / train._limits'
            info.update(supplied=P['limit_origin']!='omitted',evidence='deployments.json.gz + inference.csv.gz + training.json')
        elif name=='limit_basis':
            value=P['limit_note'];status='metadata';why='raw note for provenance only; label regenerated from actual policy'
            consumer='hosts.normalize'
        elif name.startswith('states_W.'):
            state=name.split('.')[-1]
            consumer='engine.dispatch';why='state occupancy only'
            if b is not None:
                info.update(exposure_s=exp[state],exposure_unit='card s' if state in ('bare','inactive') else 'host s')
                status='used' if exp[state] else 'not_triggered'
        elif name=='residual.difference':
            status='recorded';why='mandatory engineering explanation, no wattage or model selection'
            consumer='hosts._validate / schema.profile (donor rationale)'
        elif name in ('inference.R_W','residual.donor'):
            why=P['residual']['difference'];consumer='schema.profile / hosts._donors / engine.dispatch'
            info.update(donor=P['power_profile_id'],borrowed_Rp_W=W['Rp_W'],boundary='host_AC_minus_G_C → host_AC_minus_G_Cp',engineering=True)
        elif name=='inference.C_W':
            consumer='schema.profile / engine.dispatch';why='inference host AC split'
        elif name.startswith(('cpu_tdps_W.','training.')) or name=='gpu_tdp_W':
            consumer='train.predict / train.transfer';why='B0+C0, S01 F'
            info['evidence']='training.json'
            if name=='gpu_tdp_W' and P['limit_W'] is None:
                consumer+=' / schema.limit'
            if ('source_gpu_tdp_W' in name and t['gpu_policy']=='keep' or 'cpu_tdps_W.' in name and t['cpu_policy']=='keep'
                  or name=='gpu_tdp_W' and t['gpu_policy']=='keep' and P['limit_W'] is not None):
                status='validated_only';why='keep excludes transfer scaling'
            if name=='training.basis':status='metadata';why='required migration provenance, not a coefficient';consumer='train.predict (basis check)'
        elif name in ('scenario','hardware_source','states_source','inference.source'):
            consumer='binding.json';status='metadata';why='provenance only; no model selection'
        elif name in ('version','formal','source','business_version','sockets_placeholder','cooling','cpu_model','hardware_id','platform','power_profile_id'):
            consumer='hosts._validate / hosts.bind / schema.signature';status='validated_only';why='identity and compatibility'
        add('hardware.'+name,value,actual,status,consumer,why,unit,cfg['hardware']+'#'+name,**info)
    for g,d in C['deployments'].items():
        code=cfg['groups'][g]['profile'];raw=cfg['profiles'][code];q=sel[g]
        provenance,base=source_row(cfg,code)
        key='profiles.'+code+'.'
        from .paramledger import trace,context_role
        graph=trace(g,d,q)
        relevant=graph['used']
        ref=q['values'].get(gpu.TDP)
        scope=dict(group=g,scope=str(len(d['instances']))+' instances',version=d['version'],
                   evidence='selection.json.gz#'+g,reference_row=provenance,reference_sha256=REF_SHA)
        for k,v in leaves(raw):
            if k.startswith('features.'):continue
            supplier='features.resolve_source'
            reason='pre-run profile'
            info=scope.copy()
            if k in ('gpu_profile_id','hardware_mode'):
                supplier='catalog.hardware'
                info.update(target_W=P.get('gpu_tdp_W'),reference_W=ref,
                            mismatch=P.get('gpu_tdp_W')!=ref,policy=raw.get('hardware_mode','reference_proxy'))
                reason='same model SKU reference only; inference L/B input, never a card limit'
            elif k.startswith('context.model_profile.'):supplier='catalog.resolve_profile'
            elif k=='source_row':supplier='hosts.source_row'
            status='used'
            if k.startswith('context.'):
                status,supplier,reason=context_role(k,q,graph,info)
            elif k in ('hardware_mode','source_row'):
                status='validated' if k=='hardware_mode' else 'recorded'
                reason='physical compatibility policy' if k=='hardware_mode' else 'provenance row lookup only; no implicit projection'
            add(key+k,v,v if status=='used' else None,status,supplier,reason,'1',key+k,normalized=v,**info)
        for k in sorted(set(q['values'])|set(raw['features'])):
            z=q['ledger'].get(k,{})
            user=raw['features'].get(k)
            applied=q['values'].get(k)
            provided=k in raw['features']
            override=provided and (k not in base or base[k]!=user)
            status=('missing' if k not in q['values'] or applied is None and z.get('state')!='structural_na'
                    else 'used' if k in relevant else 'not_triggered')
            used_by=[l for l in (d['L'],d['B']) if k in graph['cols'][l]]
            origin=z.get('source','withheld')
            if provided:origin='scenario_override' if override else 'source_projection'
            add(key+'features.'+k,user,applied,status,' / '.join(used_by) or 'features.resolve_source',
                origin,z.get('unit',gpu.DICT.get(k,{}).get('canonical_unit','1')) or '1',
                REF+'#'+provenance+'/'+k if k in base else key+'features.'+k,
                original=base.get(k),supplied=provided,override=override,projection=used_by,selected_dependencies=sorted(graph['children'][k]),
                normalized=d['features'].get(k),derived=z.get('source')!='supplied',
                dependencies=z.get('dependencies',[]),**scope)
    return out
