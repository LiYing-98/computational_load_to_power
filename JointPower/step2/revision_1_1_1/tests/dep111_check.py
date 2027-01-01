"""Independent DEP re-evaluation from selectors, signed column order and receipts.
No import of production, other tests' assertions, estimator weights or a sibling stage.
--record is for clean reconstruction only. --probes is an explicitly partial check.
"""
import sys,hashlib,json,math,csv,copy
from pathlib import Path
from collections import Counter,defaultdict
N=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(N/'tests'))
from stable111 import encode,atomic,require_bytes,load_json as read
if not __debug__:raise RuntimeError('assertions required')
A=N/'audit'
W=A/'dep111'
K=N/'JointPower_step2_revision_1_1_1_执行包'
prefix='ROOT/JointPower/step2/revision_1_1_1'
def sha(p):
    with p.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def sign(v):
    return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def need(x,msg):
    if not x:raise ValueError(msg)
def close(x,y):
    need(all(type(v) in (int,float) and math.isfinite(v) for v in (x,y)) and math.isclose(x,y,abs_tol=1e-6,rel_tol=1e-12),f'numeric {x!r} != {y!r}')
PIN='84a6f880f55249e6fc0b8b0e8af3c70b8c4f3b888f58b3b4ff7edf1e116b8c83'
need(sha(A/'plan_dep111.json')==PIN,'DEP plan digest')
plan=read(A/'plan_dep111.json')
WIDTHS={'A':(8,8),'B':(8,4),'C':(4,2),'D':(4,2)}
change=W/'plan_width_addendum.json'
need(sha(change)=='78d1eacf538b3660df2e6f7758fd998fe2cdf383049f51de545df1dce4ec7b37','additional plan')
repair=read(change)
first=N/repair['first_error']
need(sha(first)=='c844d5311cacad8bdd79ed917fd903126a5e312465f8b781842120effedfd0a0','first trial')
obsolete=read(first)
need(repair['base_plan_sha256']==PIN and plan['created_ns']<obsolete['time_ns']<repair['created_ns'] and
     repair['superseded_code']==obsolete['files']['src/paramledger.py']['sha256']!=sha(N/'src/paramledger.py'),'width history')
out={}
def submit(key,v,pointer,rejected=False):
    name,_,member=pointer.partition('#')
    expect=plan['cases'][key]
    need(key not in out and member and rejected is expect['negative'],key+' case or rejection')
    out[key]=dict(id=key,expected=expect['expected'],actual=v,passed=True,negative=rejected,
                  evidence=pointer,sha256=sha(N/name),plan_sha256=PIN)
def check_log(tag,script,*args):
    log=read(N/'logs'/('dep111_'+tag+'.json' if tag in ('study','query') else tag+'.json'))
    need(log['cwd']==prefix and log['command']==['python','-B','-X','utf8',prefix+'/tests/'+script,*args],tag+' command')
    need(log['script_sha256']==sha(N/'tests'/script) and type(log['exit']) is int and log['exit']==0 and
         type(log['pid']) is int and log['pid']>0 and plan['created_ns']<log['start_ns']<log['end_ns'],tag+' identity')
    return log
def live(p,phase):
    log=check_log(phase,'dep111_live.py',phase)
    r=read(p)
    # On Windows venv, Popen launches the redirector, whose child runs the script.
    direct=r['pid']==log['pid'] and r['ppid']==log['launcher_pid']
    forwarded=r['os_name']=='nt' and r['ppid']==log['pid'] and len({r['pid'],r['ppid'],log['launcher_pid']})==3
    need(all(type(i) is int and i>0 for i in (r['pid'],r['ppid'],log['launcher_pid'])) and (direct or forwarded)
         and r['interpreter_sha256']==log['interpreter_sha256'],phase+' process chain')
    need(r['plan']==PIN and r['argv']==[phase] and
         repair['created_ns']<log['start_ns']<=r['start_ns']<r['end_ns']<=log['end_ns'],phase+' timeline')
    expected={'tests/dep111_live.py','tests/runner.py','tests/stable111.py','__init__.py',
              'configs/C.json','configs/hosts_C.json','configs/site_C.json','configs/precision.json'}
    expected.update('src/'+f.name for f in (N/'src').glob('*.py'))
    need(set(r['files'])==expected and all(sha(N/k)==h for k,h in r['files'].items()),phase+' live source')
    need(p.relative_to(N).as_posix()+' '+sha(p) in log['stdout'].splitlines(),phase+' log')
    return r
def unique(seq,label):
    result={}
    for k,v in seq:
        need(k not in result,label+' duplicate '+str(k));result[k]=v
    return result
def index(rows):
    return unique([((r['L'],r['B']),r) for r in rows],'pairs')
layers=A/'choices/layers.json.gz'
raw=read(layers);checks=index(raw['checks']);preds=index(raw['receipts'])
# These 63 ordered field names are from the signed Step8 contract. Verify the
# projection identity and then use its indices for independent formulas.
names=list(preds['L4','B5']['input_L'])
need(sign(names)=='9bf7d1b06968961b54b975a7815ec1cbb265902f9ce1b0ebb4214ebcf5d41268','L4 columns')
f=dict(enumerate(names,1))
base=[1,2,3,*range(6,16)]
order={'L0':base,'L0A':base+[16,17,18],'L1':base+list(range(16,29)),
       'L2':list(range(1,46)),'L3':list(range(1,57)),'L4':list(range(1,64)),
       'B0':[],'B1':[],'B2':[19],'B3':[19,1,6,7,16,3,2]}
order['B4']=order['L1'];order['B5']=order['L3']
HW={f[i] for i in (10,12,13,14,15)}
KV={f[i] for i in (60,61,62)}
COMPACT='Step8.compact_physics'
REF='Step8.reference_profile'
def phys_parents(v):
    # Direct numerical operands for the GQA and routed MoE professional sample.
    mlp={f[i] for i in (5,30,31,36,37)}
    if v[f[37]]:mlp.update(('context.moe_intermediate_size','context.active_expert_count'))
    proj={f[i] for i in (29,30,32,34,35)}
    direct={f[57]:proj|{f[47]},f[58]:{f[i] for i in (29,34,32,54)},f[59]:mlp|{f[47]},
            f[63]:mlp|proj|{f[47]}}
    for i,j in ((60,47),(61,50),(62,52)):
        direct[f[i]]={f[29],f[35],f[32],f[j],'context.deployment_dtype'}
    return direct
def recompute(q):
    aux=q['auxiliary'];v=q['values']
    def x(i):return v[f[i]]
    assert x(4)=='gqa' and x(5)=='gated' and x(29)==x(36)+x(37)
    # The external-only controls use the same synthetic fixture, including
    # its 2-byte element width. That width is NOT inferred by the model.
    width=aux['kv_bytes'] or 2
    ref=checks['L4','B5']['auxiliary']
    weight=2*x(30)*(x(36)*x(31)+x(37)*ref['moe_intermediate_size']*ref['active_expert_count'])*3
    projection=4*x(29)*x(30)*x(32)*(x(34)+x(35))
    att=4*x(29)*x(34)*x(32)
    rate=2*x(29)*x(35)*x(32)*width
    predicted=[projection*x(47),att*(x(47)**2+x(53)**2),weight*x(47),
               rate*x(47),rate*x(50),rate*x(52),projection+weight+att*(x(47)+1)]
    errors={}
    for i,expected in enumerate(predicted,57):
        close(x(i),expected);errors[f[i]]=abs(x(i)-expected)
    return errors
def vet(rows,g,q,columns,token):
    """Expand each terminal independently back through first-value candidates."""
    label=g+' '+q['L']+'+'+q['B']+' '
    def check(flag,why):need(flag,label+why)
    z=q['ledger'];v=q['values'];aux=q['auxiliary']
    check(q['values_sha256']==sign(v),'values digest')
    check(set(z)==set(v),'ledger membership')
    check(all(t.get('group')==g and t['run_id']==token for t in rows),'group or run mismatch')
    lookup=unique([(r['path'].split('.',2)[2],r) for r in rows],label)
    check(len({r['path'].split('.')[1] for r in rows})==1,'mixed profiles')
    profile={k.removeprefix('features.'):r for k,r in lookup.items() if k.startswith('features.')}
    check(set(profile)==set(v),'missing or extra feature')
    required={f[i] for s in ('L','B') for i in order[q[s]]}
    check(set(q['required'])==required and len(q['required'])==len(required),'required columns')
    for side in ('L','B'):
        keys=[f[i] for i in order[q[side]]] if q['available'] else []
        check(list(columns[side])==keys,'selected columns '+side)
        for k,w in columns[side].items():check(sign(v[k])==sign(w),'input '+k)
    used=defaultdict(lambda:defaultdict(set))
    children=defaultdict(set)
    parents={}
    for side in ('L','B'):
        for end in columns[side]:
            paths=[(end,())]
            while paths:
                field,chain=paths.pop()
                check(field not in chain and field in z,'cycle or broken '+field)
                used[field][q[side]].add(end)
                a=z[field];winner=a['candidates'][0]
                check(a['source']==winner['source'] and a['value']==winner['value']==v[field],'origin '+field)
                check(sum(i['source']==winner['source'] for i in a['candidates'])==1,'ambiguous '+field)
                links=set(winner['dependencies'])
                if winner['source']==COMPACT:links=phys_parents(v)[field]
                elif winner['source']==REF and field==f[14]:links={f[1],f[3],'gpu_profile_id'}
                elif winner['source']=='Step8.derive_static' and field in (f[42],f[43]):
                    links={f[29],f[37] if field==f[42] else f[36]}
                check(links<=set(winner['dependencies']),'missing operand '+field)
                parents[field]=links
                for other in links:
                    if other in names:
                        children[other].add(field);paths.append((other,chain+(field,)))
                    else:check(other=='gpu_profile_id' or other.startswith('context.'),'broken '+other)
    for k,r in profile.items():
        check('raw' in r and 'normalized' in r and r['consumers'] and r['unit'],'missing provenance '+k)
        check(r['model_used'] is (k in used),'model_used '+k)
        check(r['adopted_source']==z[k]['source'] and r['checked_by']==[c['source'] for c in z[k]['candidates'][1:]],'candidate '+k)
        check(r['selected_dependencies']==sorted(children[k]),'dependent fields '+k)
        check(set(r['selected_parents'])==parents.get(k,set()) and len(r['selected_parents'])==len(parents.get(k,set())),'parents '+k)
        validation=sorted(set(z[k]['candidates'][0]['dependencies'])-parents[k]) if k in parents else []
        check(r['validation_dependencies']==validation,'validation parents '+k)
        destinations={q[s]:sorted(used[k][q[s]]) for s in ('L','B')}
        check(r['selected_outputs']==destinations,'terminal columns '+k)
        check(r['projection']==[q[s] for s in ('L','B') if k in columns[s]],'projection '+k)
        if r['model_used']:
            check(r['status']=='used' and sign(r['effective'])==sign(v[k]),'effective '+k)
        else:check(r['effective'] is None and r['status'] in ('not_triggered','missing'),'not selected '+k)
    cards=lookup['cards']
    width=cards['instance_width']
    check(type(width) is int and width>0 and cards['raw']==cards['effective']==width==v[f[6]] and
          str(width)==str(cards['registered_cards']) and cards['slot_widths']==[width],'width')
    check(type(cards['instances_verified']) is int and cards['instances_verified']>0,'instance count')
    if g=='G':
        fixture=raw['fixture']['config']
        reg=fixture['deployments'][g]
        check(cards['registration_source']=='bindings.instance/*/slots' and
              cards['instances_verified']==len(reg['instances']) and reg['cards']==width and
              all(len(slot['slots'])==width for i in reg['instances'] for slot in fixture['bindings']['instance/'+i]),
              'fixture slots')
    else:check(cards['registration_source']=='business.groups.'+g+'.cards_per_instance','registration')
    check(profile[f[6]]['supplier_path']==cards['path'] and profile[f[1]]['supplier_path']=='hardware.gpu_model' and
          z[f[6]]['source']==z[f[1]]['source']=='configuration_reuse','configuration suppliers')
    check(cards['model_used'] is q['available'] and cards['selected_dependencies']==([f[6]] if q['available'] else [])
          and cards['selected_outputs']==profile[f[6]]['selected_outputs'],'width usage')
    selector=lookup['gpu_profile_id']
    hw=aux['hardware']
    check(hw['sha256']=='ae81f0e989baf4609f31bddc8bb541871a57b6f0a0600170524dd19d30e230a8' and
          selector['raw']==hw['gpu_profile_id'],'hardware catalog identity')
    listed={k for k,item in z.items() if any(c['source']==REF for c in item['candidates'])}
    adopted={k for k,item in z.items() if item['source']==REF}
    chosen={k for k in adopted if profile[k]['model_used']}
    check(all('gpu_profile_id' in z[k]['candidates'][0]['dependencies'] for k in adopted),'lookup origin')
    check(selector['selected_dependencies']==sorted(chosen) and selector['model_used'] is bool(chosen),'hardware model_used')
    check(selector['lookup_fields']==sorted(listed) and selector['adopted_lookup']==sorted(adopted) and
          selector['checked_only']==sorted(listed-adopted),'hardware candidates')
    check(selector['status']==('used' if adopted else 'validated'),'hardware status')
    check(selector['effective']==(hw['gpu_profile_id'] if adopted else None),'hardware effective')
    for s in ('L','B'):
        level=q[s]
        targets=set().union(*(used[k][level] for k in chosen))
        check(selector['selected_outputs'][level]==sorted(targets),'hardware destinations '+level)
    keys={k for k in KV if k in z and z[k]['source']==COMPACT and profile[k]['model_used']}
    source='static_deployment' if 'static_deployment' in aux else aux['kv_source']
    declared=aux['source_context'].get('deployment_dtype',{})
    for x in declared:
        r=lookup['context.deployment_dtype.'+x]
        expected=sorted(keys) if x==source else []
        check(r['raw']==declared[x] and r['kv_source']==aux['kv_source'] and r['kv_bytes']==aux['kv_bytes'],'dtype parse')
        check(r['model_used'] is bool(expected) and r['selected_dependencies']==expected,'model_used dtype '+x)
        c=r['consumers']
        check([e['name'] for e in c]==['catalog.resolve_dtype','selected L/B via KV features','benchmark weight precision'],'consumer identity '+x)
        check(c[1]['status']==('used' if expected else 'not_triggered') and c[1]['features']==expected,'dtype features '+x)
        check(c[2]['status']=='not_triggered' and c[2]['source']==f[3],'weight precision '+x)
    if 'static_deployment' in aux:
        check(lookup['context.static_deployment']['selected_dependencies']==sorted(keys),'static source')
    for t in ('model_id','config_revision'):
        key='context.model_profile.'+t
        if key in lookup:
            p=lookup[key]
            check((set(p['selected_dependencies'])&KV)==(keys if source in ('torch_dtype','text_config.torch_dtype') else set()),'config source')
    return lookup,dict(L=len(columns['L']),B=len(columns['B']),active=len(parents),cards=width,
                       hardware=sorted(chosen),KV=sorted(keys),source=source)

def studies():
    log=check_log('host_layers','host_choices.py','--out',prefix+'/audit/choices','--phase','layers')
    digest=sha(layers)
    need(json.loads(log['stdout'].splitlines()[-1])['sealed']['layers.json.gz']==digest,'layer digest')
    # Preserve both the archived compressed identity and the parsed data.
    need(digest==plan['source_hashes']['audit/choices/layers.json.gz'] and
         sign(raw)=='de1e0a0a838b088a7d2ae65287ae9b671539163c394a3cbde97666b8308946f5','fixture drift')
    need(set(obsolete['tracks'])==set(WIDTHS),'width diagnostic cases')
    for scenario,(capacity,width) in WIDTHS.items():
        for g,old in obsolete['tracks'][scenario]['groups'].items():
            h,c,t=(i['value'] for i in old['source_rows'])
            need(h['path']=='hardware.cards' and h['raw']==capacity and h['model_used'] is True and
                 c['path']=='profiles.'+old['profile']+'.cards' and c['raw']==width and c['model_used'] is False and
                 t['path'].endswith('.'+f[6]) and t['model_used'] and old['selected']['value']==width and
                 old['projection']=={'L':width,'B':width} and set(old['slots'].values())=={width},'wrong historical label '+scenario+' '+g)
    kv=live(A/'kv_projection.json','study')
    raw_live=live(W/'live.json.gz','study')
    need(kv['sample']==raw_live['sample']==digest and kv['reference_row']=='P0010','link to production')
    export=index(kv['cases'])
    expected={(l,b) for l in order if l.startswith('L') for b in order if b.startswith('B')}
    need(set(checks)==set(preds)==set(export)==expected and len(set(k['run_id'] for k in export.values()))==len(expected),'pair membership')
    errors=recompute(checks['L4','B5'])
    for pair in sorted(expected):
        q,p,r=checks[pair],preds[pair],export[pair]
        label='+'.join(pair)
        need(q['source_sha256']==r['source_sha256'] and q['values_sha256']==r['values_sha256'],'resolved row '+label)
        need(q['available'] and q['weights_ready'] and q['readiness']['instance_metering_ready'],'not ready '+label)
        ix=r['fixture_index']
        need(type(ix) is int and 0<=ix<len(expected) and raw['checks'][ix]==q and raw['receipts'][ix]==p,'receipt order '+label)
        cols={s:p['input_'+s] for s in ('L','B')}
        need(len(p['points'])==5 and len(p['raw_batch'])==5,'ratios '+label)
        for t,bb in zip(p['points'],p['raw_batch'],strict=True):
            m=t['actual']
            need(m['source_sha256']==r['source_sha256'] and m['values_sha256']==q['values_sha256'],'prediction source')
            need(m['reference_input_sha256']==sign(cols['L']) and m['ratio_input_sha256']==sign([m['rho'],cols['B']]),'prediction input')
            need(bb['rho_request']==m['rho'] and bb['k']==m['k_raw'] and not m['cache_hit'],'prediction output')
        rows,summary=vet(r['rows'],'G',q,cols,r['run_id'])
        want=plan['cases']['DEP-02/'+label]['expected']
        role=rows['context.deployment_dtype.dtype']
        need(role['status']=='used' and role['raw']==want['dtype'] and role['kv_bytes']==want['bytes'] and role['kv_source']==want['source'],'dtype')
        need(rows['context.deployment_dtype.kv-cache-dtype']['status']=='validated','auto precedence')
        need(summary['KV']==sorted('x_p5_kv_'+i+'_request_bytes' for i in want['KV']) and
             summary['hardware']==sorted(HW) and not want['reused_candidate'],'selected columns '+label)
        need(recompute(q)==errors,'physics drift')
        submit('DEP-02/'+label,dict(**summary,run_id=r['run_id'],points=len(p['points'])),f'audit/kv_projection.json#cases/{ix}')
    need(read(A/'baseline111/ledger.out')['inconsistent']==['L4+B'+str(i) for i in range(6)],'legacy reproduction')
    need(read(A/'baseline111/gpu.out')['flagged_false_with_selected_dependents']==20,'prior profile control')
    anchor=checks['L4','B5']['values']
    for i,x in zip([60,61,62],[43240334.222222224,83579084.8,534605824],strict=True):close(anchor[f[i]],x)
    submit('DEP-01/formula',dict(absolute_errors=errors,kv_bytes={f[i]:anchor[f[i]] for i in (60,61,62)},
           width_addendum=sha(change),width_prior=sha(first)),
           'audit/kv_projection.json#cases/35')
    for case,msg in [('false_role','model_used'),('missing_row','missing'),('repeated_row','duplicate')]:
        pair=('L4','B5');r=export[pair];p=preds[pair];q=checks[pair]
        rows=copy.deepcopy(r['rows'])
        i=next(i for i,t in enumerate(rows) if t['path'].endswith(f[60]))
        if case=='false_role':rows[i]['model_used']=False
        elif case=='missing_row':rows.pop(i)
        else:rows.append(copy.deepcopy(rows[i]))
        try:vet(rows,'G',q,{s:p['input_'+s] for s in ('L','B')},r['run_id'])
        except ValueError as e:
            need(msg in str(e),'wrong rejection '+str(e))
            submit('DEP-01/'+case,dict(injected=case,target=f[60],reason=str(e)),
                   'audit/kv_projection.json#cases/35/rows/'+str(i),True)
        else:raise ValueError('accepted '+case)
    for case,msg in [('cycle','cycle'),('broken','broken dependency'),('ambiguous','ambiguous'),('ledger_source','source mismatch')]:
        v=raw_live['mutations'][case]
        need(v['error']=='ValueError' and v['key']==f[9] and f[9] in v['reason'] and 'trace' in v['stack'] and msg in v['reason'],'graph fault '+case)
        changed=copy.deepcopy(checks['L4','B5']['ledger'][f[9]])
        if case=='cycle':changed['dependencies']=changed['candidates'][0]['dependencies']=[f[9]]
        if case=='broken':changed['dependencies']=changed['candidates'][0]['dependencies']=['x_missing']
        if case=='ambiguous':changed['candidates'].append(copy.deepcopy(changed['candidates'][0]))
        if case=='ledger_source':changed['source']='unknown supplier'
        need(sign(changed)==sign(v['changed']),'mutation intent '+case)
        submit('DEP-01/'+case,dict(reason=v['reason'],key=v['key']), 'audit/dep111/live.json.gz#mutations/'+case,True)
    expected={k.split('/')[1] for k in plan['cases'] if k.startswith(('DEP-03/','DEP-04/lookup','DEP-05/cache'))}
    need(set(raw_live['probes'])==expected,'probe inventory')
    for name,t in raw_live['probes'].items():
        key=('DEP-05/' if name=='cache' else 'DEP-04/' if name.startswith('lookup_') else 'DEP-03/')+name
        path='audit/dep111/live.json.gz#probes/'+name
        exp=plan['cases'][key]
        spec=exp['expected']
        need(raw_live['start_ns']<=t['start_ns']<=t['end_ns']<=raw_live['end_ns'],'probe timeline '+name)
        inp=t['input'];decl=inp['context'].get('deployment_dtype',{})
        if exp['negative']:
            need('selection' not in t and 'prediction' not in t and t['error']=='ValueError' and 'deployment' in t['stack']
                  and spec.removeprefix('reject ') in t['reason'] and 'profiles.P0010' in t['reason'],key+' rejection')
            if name in ('bad_dtype','masked_bf61','not_str'):
                need('_check_context' in t['stack'] and (decl['dtype'] is True if name=='not_str' else decl['dtype']=='bf61'),'dtype mutation')
                need(('kv-cache-dtype' in decl)==(name=='masked_bf61'),'KV priority')
            if name=='lookup_conflict':need(f[13] in t['reason'] and inp['features'][f[13]]==anchor[f[13]]+1,'hardware mutation')
            if name=='external_conflict':need(f[60] in t['reason'] and inp['features'][f[60]]==anchor[f[60]]+1,'physics mutation')
            submit(key,dict(error=t['error'],stage=t['stack'][-2:],message=t['reason']),path,True)
            continue
        q=t['selection'];aux=q['auxiliary']
        need(q['available'] is (name not in ('no_registration','omitted','lookup_no_projection')),'applicability '+name)
        need(q['available']==('prediction' in t) and 'error' not in t,'observation '+name)
        cols={s:t.get('input_'+s,{}) for s in ('L','B')}
        rows,summary=vet(t['rows'],'G',q,cols,t['run_id'])
        if q['available']:
            m=t['prediction']
            need(m['rho']==.501 and m['reference_input_sha256']==sign(cols['L']) and m['ratio_input_sha256']==sign([m['rho'],cols['B']])
                 and m['source_sha256']==q['source_sha256'] and m['values_sha256']==q['values_sha256'] and len(m['card_meter'])==4,'prediction '+name)
            summary['max_error']=max(recompute(q).values())
        else:need(not summary['active'] and set(q['missing'])>=KV,'unsupported projections '+name)
        if name=='cache':
            need(not m['cache_hit'] and t['repeat']['cache_hit'] is True and sign(dict(m,cache_hit=True))==sign(t['repeat']),'hot vs cold')
            need(sign(t['repeat_rows'])==sign(t['rows']),'cache provenance')
            summary.update(cache_key=m['cache_key'],cold=m['cache_hit'],warm=t['repeat']['cache_hit'])
        elif name.startswith('lookup_'):
            selector=rows['gpu_profile_id']
            need(set(selector['lookup_fields'])==HW and len(summary['hardware'])==spec['adopted'] and len(HW)==spec['candidates'],'lookup result')
            expected=sorted(HW.intersection(inp['features']))
            need(selector['checked_only']==expected and all(q['ledger'][k]['source']=='supplied' for k in expected),'lookup shadow')
            if name=='lookup_no_projection':
                need(q['B']=='B0' and not q['available'] and not selector['model_used'],'unselected hardware')
            summary.update(checked=selector['checked_only'],ready=q['available'])
        else:
            declared=aux['kv_source']
            if name=='no_registration':
                need(declared=='text_config.torch_dtype' and aux['config_dtype'] is None and 'model_profile' not in inp['context'],'no default')
                declared='missing_default'
            if name=='static':
                need(aux['static_deployment']['sha256']=='349c7cc095e1dbe89c02d43b936b3428ae315a5bd849d2978fa5fb1cafb1308f' and
                     rows['context.deployment_dtype.dtype']['status']=='validated' and rows['context.static_deployment']['model_used'],'static deployment')
                declared='static_deployment'
            if name=='registered_auto':
                need(aux['model_profile']['config']['sha256']=='ad59a339665ee1c68cbff06ac72c9e59f5183ebfaf3698c98737e003a870e9e2'
                     and aux['config_dtype']=='bfloat16' and decl=={'dtype':'auto'},'registry default')
            if name=='override':
                need(decl=={'dtype':'fp8','kv-cache-dtype':'bfloat16'} and rows['context.deployment_dtype.dtype']['status']=='overridden','override')
            if name=='auto_fallback':need(decl=={'dtype':'fp8','kv-cache-dtype':'auto'},'fallback')
            if name in ('omitted','external_missing_dtype'):need('deployment_dtype' not in inp['context'],'omission')
            need(declared==spec['source'] and aux['kv_bytes']==spec['kv_bytes'] and
                 len(summary['KV'])==spec['adopted_kv'] and q['values'][f[3]]=='bfloat16','source '+name)
            if name.startswith('external'):
                supplied=KV.intersection(inp['features'])
                need(supplied==({f[60]} if name=='external_mean' else KV),'external fields')
                for k in supplied:
                    need(rows['features.'+k]['selected_parents']==[] and q['ledger'][k]['source']=='supplied','supplied as adopted')
                    close(q['values'][k],anchor[k])
                if name in ('external_mean','external_equal'):
                    need(all(COMPACT in q['ledger'][k]['verified_by'] for k in supplied),'redundant calculation')
                if name=='external_checked':
                    need(not aux['physics_derived'] and set(aux['external_checks'])>=KV,'external cross check')
                    for k in KV:close(aux['external_checks'][k]['independent'],anchor[k])
                summary['external']=sorted(supplied)
            summary.update(kv_bytes=aux['kv_bytes'],provider=declared,ready=q['available'],blockers=aux['physics_blockers'])
        submit(key,summary,path)
    multi=raw_live['multi']
    expected={'Mixed':('L1','B3'),'Batch':('L0A','B4'),'Live':('L0','B0')}
    need(set(multi['groups'])==set(multi['selection'])==set(expected),'multi groups')
    need({v['profile'] for v in multi['explicit']['groups'].values()}=={'P0399'},'profile sharing')
    report={}
    for g,pair in expected.items():
        r=multi['groups'][g];q=multi['selection'][g]
        need((q['L'],q['B'])==pair and pair==(r['L'],r['B']),'multi pair')
        group=[v for v in multi['rows'] if v['group']==g]
        _,report[g]=vet(group,g,q,{s:r['inputs_'+s] for s in ('L','B')},multi['run_id'])
        need(any(x['group']==g and (x['L'],x['B'])==pair for x in multi['receipts']),'multi receipt')
    need(multi['calls']['L']==multi['calls']['B_batch']==len(expected),'multi calls')
    submit('DEP-05/multi',report,'audit/dep111/live.json.gz#multi')


def verify_switching():
    official=read(A/'par/probes.json')
    log=check_log('par_live','par_live.py')
    need(log['start_ns']<=official['start']<=official['end']<=log['end_ns'],'registered probe period')
    for name,rev,digestB in [('14B','40c069824f4251a91eefaf281ebe4c544efd3e18','e73c3664ca09b10a673fef0c22e8a6b456201d49bd4713c9691f775720e8857a'),
             ('8B','b968826d9c46dd6066d109eabc6255188de91218','f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30')]:
        model='Qwen/Qwen3-'+name
        ex=plan['cases']['DEP-05/'+name]['expected']
        code='PAR-06.pair.'+name+'.'
        for label in ('model_id','config_revision','layers','params_B','precision','adoption','profile_proof'):
            raw=official['cases'][code+label]
            need(raw['rejected'] is False,'profile switch rejected')
            v=raw['result']
            row=unique([(r['path'].split('.',2)[2],r) for r in v['rows']],'registered')
            r=row['features.'+f[7]]
            need(r['original']==ex['original'] and r['original_source'].endswith('#P0399/'+f[7]) and r['raw'] is None and not r['supplied'],'original identity')
            need(r['adopt_benchmark'] is True and r['adopted_source']=='Step8.benchmark_opt_in' and r['basis']==v['input']['context']['model_profile']['basis'],'opt-in')
            need(r['source']=='Step8.benchmark_opt_in#'+model+'@'+rev+'/total_params_billions','effective source')
            need(v['values'][f[29]]==ex['layers'] and v['values'][f[3]]=='bfloat16' and v['static'] and
                 r['effective']==v['values'][f[7]]==ex['params_B'] and r['model_used'] and r['projection']==['L1','B3'],'effective values')
            need(r['profile_sha256']==digestB==v['auxiliary']['model_profile']['config']['sha256'] and
                 r['config_revision']==rev and r['model_id']==model,'identity mismatch')
            need(r['selected_dependencies']==sorted((f[9],f[17])),'weight or ratio lineage')
            for k in ('model_id','config_revision','adopt_benchmark'):
                p=row['context.model_profile.'+k]
                need(p['status']=='used' and p['model_used'] and f[7] in p['selected_dependencies'],'profile selection')
        submit('DEP-05/'+name,dict(original=r['original'],effective=r['effective'],source=r['source'],
               profile_sha256=digestB,projection=r['projection'],consumers=r['selected_dependencies']),
               'audit/par/probes.json#cases/'+code+'model_id')
    trace=live(W/'query.json','query')
    d=N/trace['route'];book=d/'effective.json'
    q=trace['query']
    need(q['run_id']==read(book)['run_id']==read(d/'complete.json')['run_id'] and
         trace['before']==trace['after']==q['ledger_sha256']==sha(book) and q['ledger']==book.name,'query identity')
    need(q['start']=='2027-01-02T05:01:16+08:00' and q['end']=='2027-01-02T05:01:19+08:00','query window')
    seen=[(r['host']['host_id'],r['host']['job_id'],r['overlap_s']) for r in q['segments']]
    need(seen==[('H01','C1',1),('H01','C2',2)],'cross-job query')
    submit('DEP-05/query',dict(run=q['run_id'],sha256=q['ledger_sha256'],rows=seen),'audit/dep111/query.json#query')

def tracks():
    with (K/'reference/tracks.csv').open(encoding='utf-8-sig',newline='') as fp:
        spec=list(csv.DictReader(fp))
    projections={};runs={}
    for t in spec:
        route=t['case']+'/'+t['track']
        d=N/'results'/route
        rec=read(d/'complete.json');seal=read(d/'seal.json');token=rec['run_id']
        need(rec['seal']==sha(d/'seal.json') and rec['energy_complete'] is True and rec['status']=='complete','completion '+route)
        for f0 in ('effective.json','selection.json.gz','deployments.json.gz','binding.json','summary.json'):
            need(seal[f0]==sha(d/f0),route+' seal '+f0)
        dply=read(d/'deployments.json.gz');sel=read(d/'selection.json.gz')
        e=read(d/'effective.json');b=read(d/'binding.json')
        need(token==e['run_id']==b['lock']['id']==read(d/'summary.json')['run_id'] and token not in runs.values(),'run_id '+route)
        runs[route]=token
        need(set(dply)==set(sel)==set(b['explicit']['groups'])=={z['group'] for z in e['rows'] if z.get('group')},route+' groups')
        capacity,width=WIDTHS[t['case']]
        hardware=unique([(row['path'],row) for row in e['rows'] if row['path'] in ('hardware.gpu_model','hardware.cards')],route)
        h=hardware['hardware.cards'];sku=hardware['hardware.gpu_model']
        need(h['raw']==h['effective']==b['profile']['cards']==capacity and h['model_used'] is False and
             h['group_inputs']=={} and h['selected_dependencies']==[],'capacity vs instance '+route)
        need(sku['raw']==sku['effective']==b['profile']['gpu_model'] and sku['model_used'] is True and
             sku['group_inputs']=={g:[f[1]] for g in dply} and sku['selected_dependencies']==[f[1]],'hardware identity '+route)
        need(token!=obsolete['tracks'][t['case']]['run_id'],'stale ledger '+route)
        detail={}
        for g,r in dply.items():
            rows=[z for z in e['rows'] if z.get('group')==g]
            need(all(z['version']==r['version'] and z['evidence']=='selection.json.gz#'+g for z in rows),'deployment linkage')
            need((r['L'],r['B'])==(sel[g]['L'],sel[g]['B'])==('L3' if t['case'] in 'AB' else 'L1','B3'),'projection choice')
            idx,u=vet(rows,g,sel[g],{s:r['inputs_'+s] for s in ('L','B')},token)
            cards=idx['cards']
            pname=b['explicit']['groups'][g]['profile']
            need(cards['path']=='profiles.'+pname+'.cards' and cards['instances_verified']==len(r['instances']) and
                 u['cards']==b['explicit']['profiles'][pname]['cards']==width and
                 all(len(slots)==len({tuple(s) for s in slots})==width and
                     all(type(s[1]) is int and 0<=s[1]<capacity for s in slots) for slots in r['instances'].values()),
                 'executed slots '+route+' '+g)
            need(r['inputs_L'][f[6]]==r['inputs_B'][f[6]]==width and r['inputs_L'][f[1]]==r['inputs_B'][f[1]]==sku['raw'],
                 'configured hardware projection '+route+' '+g)
            u.update(server_cards=capacity,instance_count=cards['instances_verified'],width_source=cards['registration_source'])
            need(u['hardware']==sorted(HW) and not u['KV'],'fixed deployment profile '+route)
            for i,expected in ((10,1000),(12,180),(13,8000),(14,2250),(15,1800)):
                x=idx['features.'+f[i]]
                need(x['adopted_source']==REF and x['origin_document']==sel[g]['auxiliary']['hardware'] and x['status']=='used','field source')
                close(x['effective'],expected)
            detail[g]=dict(projection=sign(r),resolver=sign(sel[g]),ledger=sign([{k:v for k,v in row.items() if k!='run_id'} for row in rows]))
            submit('DEP-04/'+route+'/'+g,dict(**u,run_id=token,lookup=idx['gpu_profile_id']['lookup_fields'],
                    selected_dependencies=idx['gpu_profile_id']['selected_dependencies'],**detail[g]),
                   'results/'+route+'/effective.json#rows/'+str(e['rows'].index(idx['gpu_profile_id'])))
        projections[route]=detail
    for t in spec:
        if t['execution']!='resume':continue
        route=t['case']+'/'+t['track']
        pair=route.removesuffix('_resume')
        need(pair!=route and projections[pair]==projections[route],'resumed projection mismatch '+route)
        submit('DEP-05/'+pair,dict(continuous=runs[pair],resumed=runs[route],identical=projections[route]),
               'results/'+route+'/effective.json#rows')
def references():
    plans=read(A/'par/plan.json')
    refs=read(A/'par/references.json')
    need(set(refs)=={k for k,v in plans.items() if v['criterion']=='PAR-07'},'reference IDs')
    fields=defaultdict(set);seen=set();sources={}
    for key,r in refs.items():
        q=plans[key]['request'];role=q['role']
        need(r['role']==role and r['former']==q['legacy'] and r['source']==q['file'] and r['test'] not in seen,'reference '+key)
        if r['source'] not in sources:
            p=N/r['source'];obj=read(p)
            seq=obj if isinstance(obj,list) else obj.get('cases',obj.get('tests'))
            sources[r['source']]=(sha(p),unique([(row['id'],row) for row in seq],str(p)))
        h,indexed=sources[r['source']]
        item=indexed[r['test']]
        need(h==r['sha256'] and r['observation_sha256']==sign(item) and item['status']=='PASS' and
             r['negative'] is item['negative'] is plans[key]['negative'],'source evidence '+key)
        if role=='change':need(not r['negative'] and r['observed']!=refs[key.removesuffix('.change')+'.baseline']['observed'],'no legal change '+key)
        if q['pair']:
            need(r['test']=='joint.'+q['parameter'].split('.')[-1]+'.change' and indexed[q['legacy']]['negative'] is True,'pair mapping '+key)
        fields[q['parameter']].add(role);seen.add(r['test'])
    need(len(fields)==174 and all(x=={'change','baseline','omitted','invalid'} for x in fields.values()),'parameter roles')
    submit('DEP-05/references',dict(parameters=len(fields),cross_references=len(seen),
           role_totals=dict(Counter(v['role'] for v in refs.values()))),'audit/par/references.json#PAR-07.api.cache.baseline')

def main():
    mode=sys.argv[1:]
    need(mode in ([],['--record'],['--probes']),'usage: dep111_check.py [--probes | --record]')
    studies();verify_switching()
    if mode==['--probes']:
        print('PROBES ONLY',len(out),'no full verdict');return
    tracks();references()
    need(set(out)==set(plan['cases']),'case set mismatch '+str(set(out)^set(plan['cases'])))
    rows=[out[k] for k in plan['cases']]
    p=W/'cases.json';data=encode(rows)
    if mode:atomic(p,data)
    require_bytes(p,data)
    print(json.dumps(dict(status='PASS',tested=len(rows),expected_rejections=sum(v['negative'] for v in rows),
                    digest=sha(p),by_criterion=dict(Counter(k[:6] for k in out)))))
if __name__=='__main__':main()

