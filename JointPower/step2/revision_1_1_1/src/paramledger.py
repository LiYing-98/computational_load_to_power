"""Resolve the adopted value graph independently for each deployment.

The frozen resolver retains the first supplied/derived candidate and cross-checks
all later ones. Its top-level dependencies can refer to a subsequent check.
Here we read the winning candidate only and keep checks in separate fields.
"""
from collections import defaultdict
from . import hosts

F=hosts.catalog.F
I=hosts.catalog.I
KV_PARENT='context.deployment_dtype'
PROFILE='context.model_profile'
REFERENCE='Step8.reference_profile'
COMPACT='Step8.compact_physics'
BENCH='Step8.benchmark_opt_in'
ARCH='Step8.architecture'

def _parents(k,candidate,q):
    """Arithmetic operands of Step8.compact_physics, excluding eligibility gates."""
    parents=candidate['dependencies']
    source=candidate['source']
    # Step8 computes each fraction with its own numerator. The layer-sum
    # consistency check is shared but does not enter both quotients.
    if source=='Step8.derive_static' and k in (F[42],F[43]):
        own=F[37] if k==F[42] else F[36]
        hosts.need({own,F[29]}<=set(parents),'broken layer fraction '+k)
        return [own,F[29]]
    # The dense peak key comes from F3. F8 is checked against F3 before
    # lookup; it cannot itself select a precision family.
    if source==REFERENCE and k==F[14]:
        hosts.need({F[1],F[3],F[8],'gpu_profile_id'}<=set(parents),'broken peak lookup')
        return [F[1],F[3],'gpu_profile_id']
    if source!=COMPACT:return parents
    proj=(29,30,32,34,35)
    mlp=(5,30,36,31,37)
    fields={57:(*proj,47),58:(29,34,32,54),59:(*mlp,47),
            60:(29,35,32,47),61:(29,35,32,50),62:(29,35,32,52),
            63:(*proj,*mlp,47)}
    i=I[k]
    hosts.need(i in fields,'unexpected compact source '+k)
    args=[F[j] for j in dict.fromkeys(fields[i])]
    if i in (60,61,62):args.append(KV_PARENT)
    if i in (59,63) and q['values'][F[37]]:
        args.extend(('context.moe_intermediate_size','context.active_expert_count'))
    hosts.need(set(args)<=set(parents),'broken compact dependencies '+k)
    return args

def trace(g,d,q):
    """Return graph edges and their terminal L and B consumers for this group."""
    need=hosts.need
    led=q['ledger'];aux=q['auxiliary'];vals=q['values']
    ctx=aux['source_context'];prof=aux['model_profile']
    def verify(ok,why,key):need(ok,g+' '+why+' '+key)
    for side in ('L','B'):verify(d[side]==q[side],'selection mismatch',side)
    cols={d[s]:list(hosts.gpu.COLS[d[s]]) for s in ('L','B')}
    verify(set(q['required'])==set().union(*cols.values()),'projection mismatch','required')
    # Unavailable selections may be inspected but have no actual input projection.
    active=bool(q['available'] and q.get('weights_ready',True))
    if not active:cols={s:[] for s in cols}
    used=set();todo=set()
    consumers=defaultdict(set);endpoints=defaultdict(set)
    parents={};roots=defaultdict(set)
    def mark(source,key):roots[source].add(key)
    def visit(k):
        if k in used:return
        verify(k not in todo,'cycle at',k)
        todo.add(k)
        verify(k in led and k in vals,'broken dependency',k)
        z=led[k];source=z['source'];opts=z['candidates']
        verify(bool(opts) and opts[0]['source']==source and opts[0]['record_key']==z['record_key'],'source mismatch',k)
        verify(sum(c['source']==source for c in opts)==1,'ambiguous source',k)
        c=opts[0]
        verify(z['value']==vals[k] and c['value']==vals[k],'value mismatch',k)
        verify(len(set(c['dependencies']))==len(c['dependencies']),'ambiguous parents',k)
        if len(opts)==1:verify(z['dependencies']==c['dependencies'],'broken dependency record',k)
        direct=_parents(k,c,q)
        parents[k]=direct
        if source in ('supplied','explicit_unknown'):
            verify(k in d['features'],'broken explicit input',k)
            mark('features.'+k,k)
        elif source=='configuration_reuse':
            verify(k in (F[1],F[6]),'broken physical reuse',k)
            # gpu.enrich validates the slot indices against host capacity.
            # Its NG value is the width of ONE deployed instance.
            if k==F[6]:verify(d['cards']==vals[k],'instance width mismatch',k)
            mark('hardware.gpu_model' if k==F[1] else 'cards',k)
        elif source=='deployment.cards':mark('cards',k)
        elif source==REFERENCE:verify('gpu_profile_id' in direct,'broken lookup',k)
        elif source in (ARCH,BENCH):verify(PROFILE in direct,'broken profile',k)
        elif source in (COMPACT,'derived','Step8.derive_static','Step8.structural_na','Step3.planned_lengths'):
            verify(bool(direct),'broken formula',k)
        else:raise ValueError(g+' unknown adopted source '+source+' '+k)
        for parent in direct:
            if parent in I:
                visit(parent);consumers[parent].add(k)
            elif parent=='gpu_profile_id':
                verify(source==REFERENCE and aux.get('hardware',{}).get('gpu_profile_id')==d.get('gpu_profile_id'),'broken GPU profile',k)
                mark(parent,k)
            elif parent==PROFILE:
                verify(prof['status']=='available','broken model lookup',k)
                if source==BENCH:
                    verify(prof.get('adopt_benchmark') is True,'broken authorization',k)
                    mark(PROFILE+'.adopt_benchmark',k)
                mark(PROFILE,k)
            elif parent==KV_PARENT:
                name=aux['kv_source']
                verify(bool(aux.get('kv_bytes')),'broken KV bytes',k)
                if name in ('dtype','kv-cache-dtype'):
                    if 'static_deployment' in aux:mark('context.static_deployment',k)
                    else:
                        verify(ctx['deployment_dtype'][name]!='auto','broken KV source',k)
                        mark(KV_PARENT+'.'+name,k)
                else:
                    verify(name in ('torch_dtype','text_config.torch_dtype') and prof['status']=='available','broken default',k)
                    mark(PROFILE,k)
                mark('resolved.kv_bytes',k)
            elif parent.startswith('context.'):
                fld=parent.split('.',1)[1]
                if fld in ctx:mark(parent,k)
                elif fld=='repeat_count':mark('default.repeat_count',k)
                else:
                    verify(fld in hosts.catalog.AUX_KEYS and prof['status']=='available' and aux.get(fld) is not None,'broken auxiliary',k)
                    mark(PROFILE,k)
            else:raise ValueError(g+' broken dependency '+k+' <- '+parent)
        used.add(k);todo.remove(k)
    for side,keys in cols.items():
        for k in keys:
            visit(k);endpoints[k].add((side,k))
    def terminal(k):
        for child in consumers[k]:endpoints[k].update(terminal(child))
        return endpoints[k]
    for k in sorted(used):terminal(k)
    for name in ('model_id','config_revision'):
        roots[PROFILE+'.'+name].update(roots[PROFILE])
    return dict(active=active,used=used,parents=parents,children=consumers,roots=roots,ends=endpoints,cols=cols)

def context_role(k,q,graph,info):
    aux=q['auxiliary']
    tail=k.removeprefix('context.')
    selector='features.resolve_source'
    targets=sorted(graph['roots']['context.planned_lengths' if tail.startswith('planned_lengths.') else k])
    info.update(selected_dependencies=targets,model_used=bool(targets))
    if tail.startswith('deployment_dtype.') or tail=='static_deployment':
        val=aux.get('kv_bytes')
        source=aux.get('kv_source')
        key=tail.rsplit('.',1)[-1]
        if key=='dtype' and source=='kv-cache-dtype':
            status,why='overridden','kv-cache-dtype wins only for KV byte derivation'
        elif val is None:
            status,why='missing','auto with no supported registered model default'
        elif tail!='static_deployment' and 'static_deployment' in aux:
            status,why='validated','cross-checked against the pinned static deployment'
        elif key!=source and tail!='static_deployment':
            status,why='validated','auto delegates KV byte derivation to '+source
        else:
            status,why='used','frozen KV inference via '+source
        info.update(kv_bytes=val,kv_source=source,kv_status=aux.get('kv_status'),
                    priority='kv-cache-dtype > dtype > model config; auto falls through',
                    consumers=[dict(name='catalog.resolve_dtype',status=status,effective=val if status=='used' else None,unit='B',source=source),
                               dict(name='selected L/B via KV features',status='used' if targets else 'not_triggered',features=targets),
                               dict(name='benchmark weight precision',status='not_triggered',source=hosts.gpu.PREC)])
        return status,'catalog.resolve_dtype',why
    if tail.startswith('model_profile.'):
        key=tail.split('.')[-1]
        selected=aux['model_profile']
        adopt=selected['adopt_benchmark']
        info.update(projection=targets,profile_sha256=selected.get('config',{}).get('sha256'))
        if key=='basis':
            return ('validated','catalog.resolve_profile','documentation required for consent') if adopt else ('recorded','binding.json','no consent; documentation only')
        if key=='adopt_benchmark':
            return 'used','catalog.resolve_profile','explicit authorization gate, not a precision value'
        return 'used','catalog.resolve_profile','joint model and config identity; professional catalog lookup'
    if tail in ('as_of','prediction_time','length_unit','std_ddof','scope') or tail.startswith('units.'):
        return 'validated',selector,'pre-execution information contract'
    if targets or tail=='length_summary_basis':
        return 'used',selector,'selected predictor dependency or summary selection'
    if tail in hosts.catalog.AUX_KEYS and aux.get('physics_derived'):
        return 'validated',selector,'eligibility or consistency check only'
    return 'not_triggered',selector,'not required for selected predictor columns'

def _annotate(row,key,q,graph):
    """Separate the adopted source, redundant validators and projected columns."""
    used=graph['used'];aux=q['auxiliary']
    roots=graph['roots']
    if key.startswith('features.'):
        field=key.split('.',1)[1]
        z=q['ledger'].get(field)
        if z is None:return
        source=z['source']
        row.update(adopted_source=source,record_key=z['record_key'],
                   checked_by=z['verified_by'],candidate_count=len(z['candidates']),
                   selected_parents=graph['parents'].get(field,[]),
                   original_source=row['source'],model_used=field in used)
        row['validation_dependencies']=sorted(set(z['candidates'][0]['dependencies'])-set(row['selected_parents'])) if field in used else []
        if source=='configuration_reuse':
            row['supplier_path']='hardware.gpu_model' if field==F[1] else row['path'].split('.features.')[0]+'.cards'
        # A reference paper row may contain a different value. Retain that
        # original independently of the selected profile and its record key.
        if source in (ARCH,BENCH):
            prof=aux['model_profile']
            row.update(profile_sha256=prof['config']['sha256'],
                       model_id=prof['model_id'],config_revision=prof['config_revision'],
                       adopt_benchmark=prof['adopt_benchmark'],basis=prof.get('basis'),
                       origin_document=prof['architecture'])
            row['source']=source+'#'+prof['model_id']+'@'+prof['config_revision']+'/'+z['record_key']
        elif source==REFERENCE:
            row['origin_document']=aux['hardware']
            row['source']=source+'#'+aux['hardware']['gpu_profile_id']+'/'+z['record_key']
        elif source not in ('supplied','explicit_unknown') or row['override']:
            row['source']=source+'#'+z['record_key']
        if source==COMPACT and KV_PARENT in row['selected_parents']:
            row.update(kv_bytes=aux['kv_bytes'],kv_source=aux['kv_source'])
        related=[field] if field in used else []
    else:
        stem='context.planned_lengths' if key.startswith('context.planned_lengths.') else key
        related=sorted(roots[stem])
        row.update(selected_dependencies=related,model_used=bool(related))
        if key=='gpu_profile_id':
            fields=sorted(k for k,z in q['ledger'].items() if any(c['source']==REFERENCE for c in z['candidates']))
            adopted=sorted(k for k in fields if q['ledger'][k]['source']==REFERENCE)
            row.update(lookup_fields=fields,adopted_lookup=adopted,checked_only=sorted(set(fields)-set(adopted)))
            if not adopted:
                row.update(status='validated',reason='lookup checked against explicit values only')
    destinations=set()
    for k in related:destinations.update(graph['ends'][k])
    row['selected_outputs']={level:sorted(t for l,t in destinations if l==level) for level in graph['cols']}
    if row['model_used'] and not destinations:raise ValueError('broken terminal '+row['path'])

def _width(row,b,C,g):
    """Require agreement among the configured, registered and executed widths."""
    d=C['deployments'][g];width=d['cards']
    if g in b.groups:
        reg=b.groups[g]['cards_per_instance']
        slots=b.instances[g]
        hosts.need(set(slots)==set(d['instances']),'deployment instance mapping '+g)
        src='business.groups.'+g+'.cards_per_instance'
        sizes={len(x) for x in slots.values()}
    else:
        # Standalone Step1 layout fixtures have no Workload group. Their
        # deployment binds explicitly to dated slots, checked independently.
        bindings=C.get('bindings',{})
        src='bindings.instance/*/slots'
        hosts.need(all(bindings.get('instance/'+i) for i in d['instances']),'missing physical binding '+g)
        sizes={len(r['slots']) for i in d['instances'] for r in bindings['instance/'+i]}
        reg=next(iter(sizes)) if sizes else None
    hosts.need(type(width) is int and row['raw']==width and str(reg)==str(width) and sizes=={width},
               'instance width: profile, registration and slots differ '+g)
    row.update(consumer='hosts.deployment / gpu.enrich',reason='GPU cards in one instance, verified against all assigned slots',
               registration_source=src,registered_cards=reg,instance_width=width,
               slot_widths=sorted(sizes),instances_verified=len(d['instances']))


def refine(raw,b,C,P,cfg,sel,end,lock,T,experiment,config):
    """Annotate already-resolved rows without changing calculation values or selecting defaults."""
    graphs={g:trace(g,d,sel[g]) for g,d in C['deployments'].items()}
    for row in raw:
        p=row['path']
        if p.startswith('profiles.') and 'group' in row:
            g=row['group']
            stem='profiles.'+cfg['groups'][g]['profile']+'.'
            field=p.removeprefix(stem)
            _annotate(row,field,sel[g],graphs[g])
            if field=='cards':_width(row,b,C,g)
        if p in ('hardware.gpu_model','hardware.cards'):
            links={g:sorted(graph['roots'][p]) for g,graph in graphs.items() if graph['roots'][p]}
            row.update(model_used=bool(links),group_inputs=links,
                       selected_dependencies=sorted({k for fields in links.values() for k in fields}))
        status=row['status']
        if status=='metadata':status='recorded'
        if status=='validated_only':status='validated'
        if p.startswith('runtime.'):
            status='recorded' if p in ('runtime.run','runtime.scenario') else 'validated' if p in ('runtime.history','runtime.dependencies') else status
        if p.endswith('.pool_mode') and p.startswith('groups.'):
            status='validated';row.update(consumer='business.validate_groups',reason='constrains supplied execution fractions')
        if p.startswith('hardware.training.') and not T and status=='used':
            status='not_triggered';row['reason']='no training job in the simulated interval'
        if p.startswith('stress.') and status=='used' and not any(t['N']>hosts.UPPER and t['method']=='above' for t in T.values()):
            status='not_triggered';row['reason']='no upper tier borrowed'
        row['status']=status
        v=row['effective']
        row.setdefault('original',None)
        row.setdefault('normalized',row['raw'])
        row.setdefault('accepted',v if v is not None else row['normalized'])
        row.setdefault('derived_value',v if row.get('derived') or p.startswith('training.') or row.get('source') in ('geometry/default','converted or unit × count') else None)
        row.setdefault('priority','declared or determined by documented contract')
        row.setdefault('condition',row['reason'])
        row['effective']=v if status in ('used','clipped') else None
        row['adopted']=row['effective']
        row['parsed']=True
        row.setdefault('model_used',bool(row.get('projection') or row.get('selected_dependencies')) and status=='used')
        row.setdefault('consumers',[dict(name=row['consumer'],status=status,effective=row['effective'])])
    return raw



