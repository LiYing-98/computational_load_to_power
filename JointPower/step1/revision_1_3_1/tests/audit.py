"""Offline review of inputs, dependencies, model contracts, projections and eligibility.
No imports from JointPower or a predictor. Checks are rerun on extracted evidence.
"""
import sys,math,csv,json,hashlib,subprocess,argparse,copy,tempfile
from pathlib import Path
from collections import Counter,defaultdict
N=Path(__file__).resolve().parents[1]
def unique(kv):
    assert len(kv)==len(dict(kv))
    return dict(kv)
def invalid(v):raise ValueError(v)
def read(p):return json.loads(p.read_bytes(),object_pairs_hook=unique,parse_constant=invalid)
def hashfile(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def digest(x):
    return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8')).hexdigest()
def table(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def by(rows,*keys):
    index={tuple(r[k] for k in keys):r for r in rows}
    assert len(rows)==len(index)
    return index
def close(x,y):return math.isclose(x,y,rel_tol=1e-10,abs_tol=1e-12) if type(x) in (float,int) and type(y) in (float,int) else x==y
def confirm(v,k):
    if not v:raise AssertionError(k)
def compare(name,*args,positive=True):
    z=subprocess.run([sys.executable,'-I','-S','-B','-X','utf8',str(N/'task13/check'/name),*map(str,args)],capture_output=True,encoding='utf8')
    result=json.loads(z.stdout)
    assert result['pass']==positive and z.returncode==int(not positive),(name,result)
    return result
def inspect(out,record):
    e=out/'evidence'
    c=out/'contracts'
    s=e/'sources'
    ref=N/'task13/reference'
    gates=defaultdict(lambda:dict(tested=0,passed=0,expected_rejections=0,failed=0,not_run=0,max_abs_diff=0,status='PASS'))
    def count(k,n=1,neg=0,delta=0):
        g=gates[k]
        g['tested']+=n
        g['passed']+=n
        g['expected_rejections']+=neg
        g['max_abs_diff']=max(g['max_abs_diff'],delta)
    hashes=read(e/'seal.json')
    for k,h in hashes.items():confirm(hashfile(out/k)==h,k)
    for k,h in read(e/'joint/original_inputs.json').items():assert hashfile(out/'cases'/k)==h
    assert len(read(e/'joint/original_inputs.json'))==98
    for fn,keys,num in [('fields64.csv',['id'],64),('pairs36.csv',['L','B'],36)]:
        src,tgt=[by(table(folder/fn),*keys) for folder in (ref,c)]
        assert src.keys()==tgt.keys() and len(tgt)==num
        for k,row in src.items():
            both=set(row)&set(tgt[k])
            if num==64:
                if k!=('64',):assert row['原契约定义']==tgt[k]['formula'].replace(';','，')
                else:assert row['原契约定义']=='rho_exec = '+tgt[k]['formula']+'（同一共享实例，统一单位）'
            assert len(both)>=(5 if num==64 else 13)
            for key in both:confirm(row[key]==tgt[k][key],(k,key,row[key],tgt[k][key]))
        count('R02',num)
    matrices=read(c/'matrices.json')
    bound=read(e/'gpu/bindings.json')
    assert len(bound)==12 and bound.keys()==matrices.keys()
    for k,cols in matrices.items():assert cols==bound[k]['columns'] and len(set(cols))==len(cols)
    assert [len(matrices[k]) for k in ('L0','L0A','L1','L2','L3','L4','B0','B1','B2','B3','B4','B5')]==[13,16,26,45,56,63,0,1,2,8,27,57]
    count('R02',219+6)
    rules=table(c/'rules.csv')
    assert len(rules)==64 and [r['key'] for r in rules]==matrices['L4']+['rho_request']
    F=dict(enumerate(matrices['L4'],1))
    def vector(x):return {i:x[k] for i,k in F.items() if k in x}
    fixed=compare('compare_resolution.py',out/'resolution_actual.json')
    fixed_l4=compare('compare_L4_physics.py',out/'L4_actual.csv')
    assert fixed['value_checks']==1031 and fixed['pair_positions']==828 and fixed_l4['compared_cells']==238
    count('R03',23)
    count('R07',238)
    # Workbook and delivered candidate receipts must agree with actual fields, including missing vs null.
    actual=read(out/'resolution_actual.json')
    sources={x['case_id']:x['source'] for x in read(N/'task13/inputs/resolution.json')}
    resolved={k:read(s/(k+'.json')) for k in sources}
    def ledger(x,y):
        assert set(y['ledger'])==set(y['values'])
        exact={F[i] for i in (6,8,19,20,21,22,23,*range(29,38),40,41,46,51,52)}
        for k,row in y['ledger'].items():
            assert type(row['value'])!=bool and type(y['values'][k])!=bool
            if k in exact and row['value'] is not None:assert int(row['value'])==row['value']
            assert row['value']==y['values'][k] and row['unit'] and row['name_zh']
            for candidate in row['candidates']:
                assert type(candidate['value'])!=bool
                assert candidate['value']==row['value'] if k in exact else close(candidate['value'],row['value'])
                if candidate['source'] in ('supplied','explicit_unknown'):assert x['features'][k]==candidate['value']
                if candidate['source']=='Step8.reference_profile':assert x['gpu_profile_id']==y['auxiliary']['hardware']['gpu_profile_id']
                for dep in candidate['dependencies']:
                    if dep in F.values():assert dep in y['values'],(k,dep)
        for k in x['features']:assert y['values'][k]==x['features'][k]
        for missing in y['missing_inputs']:
            assert all(missing[a] for a in ['key','name_zh','unit','condition','alternative','reason','levels'])
        assert len(y['missing_inputs'])==len({r['key'] for r in y['missing_inputs']})
    for row in actual:
        k=row['case_id']
        x,y=sources[k],resolved[k]
        assert y['values']==row['values'] and y['available_pairs']==row['available_pairs']
        assert y['source_sha256']==digest(x) and digest(y['values'])==y['values_sha256']
        assert len(y['combinations'])==36 and all(z['weights_ready'] for z in y['combinations'])
        ledger(x,y)
    for k,size in dict(base_L0=2,base_L0A=4,extra_B2=3,extra_B3=8,base_L1=15,base_L2=20,base_L3=30,base_L4=36,
                       no_KV=30,no_expert_basis=30,missing_p90=20,explicit_null_p90=24,strip_six=36,no_profile=0).items():
        assert len(resolved[k]['available_pairs'])==size
    assert 'L1+B5' in resolved['explicit_null_p90']['available_pairs'] and F[49] not in resolved['missing_p90']['values']
    assert resolved['unsupported_peak']['values'][F[14]] is None
    hy=resolved['hybrid']
    assert hy['auxiliary']['model_profile']['raw_fields']['dense_layer_count']['status']=='missing'
    assert all(hy['ledger'][F[i]]['state']=='structural_na' and hy['values'][F[i]]==0 for i in [36,37,39,40,41,42,43])
    assert all(resolved['mla']['values'][F[i]]==0 for i in (39,40))
    assert resolved['legacy_ready']['auxiliary']['physics_derived']==False
    truth=resolved['legacy_ready']['values']
    for name in ('base_L4','strip_six','profile_route'):
        assert resolved[name]['values']==truth
    two=resolved['two_lengths']['auxiliary']['length_stats']
    assert [two[k] for k in ('planned_request_count','planned_total_input_tokens','planned_sum_input_tokens_squared')]==[6,1200,300000]
    assert [resolved['two_lengths']['values'][F[i]] for i in (47,48,49,50,53,54,56)]==[200,200,280,290,100,50000,.5]
    for k in ('single_length','constant_lengths'):
        assert all(resolved[k]['values'][F[i]]==0 for i in (53,56))
    step3=read(s/'step3_equivalence.json')['tests']
    assert len({(tuple(v['lengths']),v['repeat_count']) for v in step3})==len(step3)==15
    for test in step3:
        assert test['matched'] and all(test['actual'][k]==v for k,v in test['reference'].items())
        count('R06')
    probes=read(s/'probes.json')
    archive=Counter()
    rejections=[]
    reject=set('''dense_qwen_conflict unrepresentable_N overflow_sigma zeroDP fracDP no_division EP TP A_exceeds_T nonpositive_N negative_C bool_N unknown_conflict HBM
      key_mismatch unknown_version host_conflict wrong_units future_fact wrong_scope cross_family head_non_integer
      layer_mismatch config_disagrees length_empty length_boolean length_zero length_negative length_fraction length_string
      repeat_count0 repeat_count1.2 repeat_countTrue length_unitcharacters std_ddof1 list_disagrees quantiles
      upper_variance constant_conflict median KV_only_conflict MoE_only_conflict isolate_paper_row_id isolate_pair_id
      isolate_throughput isolate_measured_W isolate_power_label isolate_rho_request'''.split())
    derived={8,9,11,17,18,*range(23,29),*range(38,46),*range(54,64)}
    reject.update('contradiction_'+str(i) for i in derived|{10,12,13,14,15})
    positive=set('''null_kv_external missing_label missing_activation missing_capacity missing_structure missing_p90 key_absent missing_moe_intermediate_size
      missing_active_expert_count missing_shared_absence_basis missing_deployment_dtype reversed independent_parallel
      unseen version_missing bad_version hybrid_unverified attention_unknown explicit_benchmark benchmark_not_assumed
      same_population retain_duplicate kv_fp8 kv_fp8_e4m3 kv_fp8_e5m2 kv_float32 kv_half kv_float16 kv_bfloat16 kv_auto
      kv_unsupported runtime_fp8 runtime_auto runtime_unsupported expert_unverified mla_no_gqa raw_evidence_without_kv
      external_without_experts strip_hardware strip_six strip_physics strip_all'''.split())
    positive.update('archive_'+str(i) for i in range(27))
    positive.update('strip_'+str(i) for i in derived)
    assert set(probes)==positive|reject and len(probes)==180
    for k,t in probes.items():
        assert t['id']==k and t['rejected']==(k in reject),k
        confirm(t['rejected']==(t['expected']=='reject'),(k,t.get('why')))
        count(t['gate'],neg=int(t['rejected']))
        if t['rejected']:
            assert t['why']
            rejections.append(k)
            continue
        ledger(t['source'],t)
        x=t['values']
        aux=t['auxiliary']
        if k.startswith('strip_') or k in ('reversed','explicit_benchmark','external_without_experts'):
            confirm(len(t['available_pairs'])==36 and x==truth,k)
            for f in set(truth)-t['source']['features'].keys():assert t['ledger'][f]['source'] not in ('supplied','explicit_unknown')
        elif k.startswith('archive_'):
            state=aux['model_profile']['status']
            archive[state]+=1
            if state=='restricted':assert not x
            else:assert all(F[i] in x for i in (4,5,*range(29,38)))
        elif k.startswith(('kv_','runtime_')):
            kind=k.split('_',1)[-1]
            v=1 if kind.startswith('fp8') else 4 if kind=='float32' else None if kind=='unsupported' else 2
            assert aux['kv_bytes']==v and len(t['available_pairs'])==(36 if v else 30)
            if v:
                for i,f in F.items():assert close(x[f],truth[f]*v/2 if 60<=i<=62 else truth[f]),(i,k)
        elif k in ('unseen','version_missing','bad_version'):
            assert len(t['available_pairs'])==15 and F[29] not in x
        elif k in ('expert_unverified','raw_evidence_without_kv','mla_no_gqa') or k.startswith(('missing_moe_','missing_active_','missing_shared_','missing_deployment_')):
            assert len(t['available_pairs'])==30 and F[57] not in x
        elif k in ('attention_unknown','hybrid_unverified'):
            assert x.get(F[41]) is None if k=='hybrid_unverified' else x.get(F[39]) is None
        elif k=='independent_parallel':assert len(t['available_pairs'])==36
        elif k=='benchmark_not_assumed':assert F[16] not in x
        elif k=='same_population':assert all(close(x[f],v) for f,v in resolved['two_lengths']['values'].items())
        elif k=='retain_duplicate':assert close(x[F[47]],500/3) and x[F[48]]==100
    assert len(probes)==180 and archive=={'available':20,'restricted':7} and len([k for k in probes if k.startswith('strip_')])==33
    assert [m['key'] for m in probes['missing_label']['missing_inputs']]==[F[1]]
    assert 'context.deployment_dtype' in {m['key'] for m in probes['null_kv_external']['missing_inputs']}
    assert not probes['null_kv_external']['selected'] and probes['null_kv_external']['values'][F[60]] is None
    assert 'abs(mean-p50) <= std' in probes['median']['why']
    for label,(root,expected) in dict(missing_activation=(F[16],3),missing_capacity=(F[19],4),
            missing_structure=(F[30],15),missing_p90=(F[49],20),key_absent=('gpu_profile_id',0)).items():
        t=probes[label]
        confirm([v['key'] for v in t['missing_inputs']]==[root] and len(t['available_pairs'])==expected,(label,t['missing_inputs']))
    # Independently reconstruct the seven proxies using the ex-ante facts.
    def verify_physics(values,kv):
        a=vector(values)
        n,h,d,q,k,D,M,mu,m2=(a[j] for j in (29,30,32,34,35,36,37,47,54))
        P=4*n*h*d*(q+k)
        FF=6*h*(D*a[31]+M*1536*8)
        K=2*n*k*d*kv
        for i,z in enumerate([P*mu,4*n*q*d*m2,FF*mu,K*mu,K*a[50],K*a[52],P+FF+4*n*q*d*(mu+1)],57):
            assert close(a[i],z)
    verify_physics(truth,2)
    p=e/'paths'
    routes=read(p/'routes.json')
    pairs=by(routes,'route','pair')
    assert len(pairs)==180
    maxima=Counter()
    for rec in routes:
        l,b=rec['pair'].split('+')
        name=rec['route']
        y=rec['receipt']
        assert y['rho']==.23 and not y['cache_hit'] and y['limit_W']==4000
        assert rec['source_sha256']==y['source_sha256'] and rec['values_sha256']==y['values_sha256']==digest(truth)
        assert rec['readiness']['instance_metering_ready']
        assert y['fit_id']==bound[l]['fit_id'] and y['candidate_id']==bound[b]['candidate_id']
        assert list(rec['projection_L'])==matrices[l] and list(rec['projection_B'])==[k for k in matrices[b] if k!='rho_request']
        assert all(truth[k]==v for projection in ('projection_L','projection_B') for k,v in rec[projection].items())
        assert digest(rec['projection_L'])==y['reference_input_sha256'] and digest([.23,rec['projection_B']])==y['ratio_input_sha256']
        on,batch=('0.23','0') if name=='online_only' else ('0.03','0.20')
        assert y['inputs']['rho_online_exec']==on and y['inputs']['rho_batch_exec']==batch
        control=pairs['legacy_ready',rec['pair']]
        assert rec['power']==control['power'] and rec['center_kWh']==control['center_kWh']
        for k in ('ref_W','k_raw','k_used','precap_W','used_W'):
            maxima[k]=max(maxima[k],abs(y[k]-control['receipt'][k]))
            assert y[k]==control['receipt'][k]
        assert close(y['used_W'],min(y['ref_W']*y['k_raw'],4000)) and close(rec['power']['center']/4,rec['center_kWh'])
        count('R08')
    for k in resolved['base_L4']['available_pairs']:
        assert len({pairs[r,k]['source_sha256'] for r in ('legacy_ready','strip_six','base_L4','profile_route')})==4
    examples=read(p/'examples.json')
    assert len(examples)==6
    for pair,x in examples.items():
        y=x['resolution']
        assert y['available'] and not y['missing_inputs'] and y['source_sha256']==x['receipt']['source_sha256']
        assert x['summary']['center_kWh']==pairs['legacy_ready',pair]['center_kWh']
        for k in (F[1],F[6]):
            assert y['ledger'][k]['source']=='configuration_reuse'
        count('R04')
    independent=read(p/'new.json')
    assert set(independent)=={'parallel','lengths'}
    for name,case in independent.items():
        row=case['resolution']
        a=vector(row['values'])
        assert case['run']['segments'][0]['inference'][0]['values_sha256']==row['values_sha256']
        if name=='parallel':assert a[19]==192 and a[20]==2 and a[24]==48
        else:
            assert a[47]==200 and a[54]==52500 and a[60]==19251200 and 'hardware' not in row['auxiliary']
        verify_physics(row['values'],2 if name=='parallel' else 1)
        count('R08')
    slot=read(p/'from_slots.json')
    assert slot['resolution']['G']['values'][F[6]]==4 and len(slot['run']['segments'][0]['inference'])==3
    assert slot['resolution']['G']['ledger'][F[1]]['source']=='configuration_reuse'
    count('R04')
    py=read(p/'python.json')
    assert set(py)=={'validate','resolve','snapshot','simulate','resume'}
    for cmd,y in py.items():
        assert y==read(p/(cmd+'.json')),cmd
        count('R13')
    assert py['snapshot']['segment']==py['simulate']['segments'][0]
    y=py['simulate']['segments'][0]['inference'][0]
    assert py['resolve']['G']['source_sha256']==y['source_sha256'] and py['validate']['models']['G']['available']
    cache=read(p/'cache.json')
    seen=set()
    uncached={}
    hits=0
    assert len(cache['calls'])==50
    for z in cache['calls']:
        tag=(z['sequence'],z['key'])
        a=z['receipt']
        assert a['cache_hit']==bool(z['enabled'] and tag in seen)
        hits+=int(a['cache_hit'])
        seen.add(tag)
        refrow=uncached.setdefault(z['key'],dict(a,cache_hit=False))
        assert refrow==dict(a,cache_hit=False)
        count('R13')
    assert len({z['cache_key'] for z in uncached.values()})==6
    assert uncached['d']['source_sha256']!=uncached['e']['source_sha256'] and uncached['d']['values_sha256']==uncached['e']['values_sha256']
    assert uncached['a']['reference_input_sha256']!=uncached['c']['reference_input_sha256']
    assert uncached['a']['ratio_input_sha256']==uncached['c']['ratio_input_sha256']
    for k,v in read(e/'negative.json')['summary'].items():assert v['tested']==v['passed'] and v['status']=='PASS'
    if record:
        # Deliberate changes to isolated copies. Neither expected files nor production outputs are overwritten.
        errors={}
        for op in ('wrong','delete','duplicate','rename'):
            x=copy.deepcopy(actual)
            if op=='wrong':x[0]['values'][F[6]]=44
            elif op=='delete':x.pop()
            elif op=='duplicate':x.append(x[0])
            else:x[0]['values']['wrong_key']=x[0]['values'].pop(F[6])
            tmp=e/('corrupt_'+op+'.json')
            tmp.write_text(json.dumps(x),'utf8')
            errors[op]=compare('compare_resolution.py',tmp,positive=False)
            tmp.unlink()
        (e/'injections.json').write_text(json.dumps(errors,ensure_ascii=False,indent=1)+'\n','utf8')
    errors=read(e/'injections.json')
    assert len(errors)==4 and all(v['pass']==False for v in errors.values())
    count('R14',4,4)
    return dict(status='PASS',gates=dict(gates),sealed=len(hashes),fixed=fixed,l4=fixed_l4,
                eligibility={k:len(x['available_pairs']) for k,x in resolved.items()},archive=dict(archive),
                supplement=len(probes),rejected=len(rejections),paths=len(routes),max_delta=dict(maxima),
                cache=dict(requests=len(cache['calls']),distinct=len(uncached),hits=hits),CLI=len(py))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--record',action='store_true')
    p.add_argument('--offline',action='store_true')
    a=p.parse_args()
    out=a.out.resolve()
    assert __debug__ and (a.record!=a.offline) and (a.offline or out.is_relative_to(N/'local'))
    report=inspect(out,a.record)
    path=out/'evidence/audit.json'
    if a.record:path.write_text(json.dumps(report,ensure_ascii=False,indent=1)+'\n','utf8')
    else:assert report==read(path)
    print(json.dumps(report,ensure_ascii=False))
