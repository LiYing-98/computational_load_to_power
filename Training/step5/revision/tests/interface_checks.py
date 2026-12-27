"""Independent balances, reference comparisons, and physical-key change ledger."""
from copy import deepcopy
from datetime import datetime
from math import fsum
import json
from common import O, S, K, put, save, stamp, load, read, close, digest
from guard import P
import planner

D = 'tests/interface/'
CHANGED = {'S03','S09','S10','S16','D01','D02'}
NOTES = {'job_size_unverified_lower_bound','independent_pool_multiple_jobs'}

def elements(x):
    rows = {('summary','','','','',''):{k:v for k,v in x.items() if k not in ('windows','balance')}}
    for window in x.get('windows',()):
        k=('window',window['grid_index'],'','',window['start'],window['end'])
        assert k not in rows
        rows[k]=window
    for b in x.get('balance',()):
        k=('node',b['grid_index'],b['node_or_pool'],b['tasks'],b['start'],b['end'])
        assert k not in rows
        rows[k]=b
    return rows

def canonical(x):
    return stamp(sorted(elements(x).items()))

def unchanged(a,b,key):
    """Allow only explicit, testable annotation deltas in the historical comparisons."""
    left,right=elements(a),deepcopy(elements(b))
    assert left.keys()==right.keys(),key
    for k,z in right.items():
        if k[0]=='node' and z['reason'].split('|')[-1] in NOTES:
            assert z['complete'] and z['method']!='C2N' and z['state']=='running'
            z['reason']='|'.join(z['reason'].split('|')[:-1])
        if k[0]=='summary' and key=='boundary/false_restart':
            assert z['error']=='one task has conflicting configuration or start (start_at, task=x)'
            z['error']=z['error'].split(' (')[0]
        assert stamp(z)==stamp(left[k]),(key,k,z,left[k])

def journal(key,a,b):
    left,right=elements(a),elements(b)
    for k in sorted(set(left)|set(right)):
        r,s=left.get(k,{}),right.get(k,{})
        col=sorted(x for x in set(r)|set(s) if x not in r or x not in s or stamp(r[x])!=stamp(s[x]))
        z=dict(case=key,level=k[0],grid_index=k[1],node_or_pool=k[2],tasks=k[3],start=k[4],end=k[5],
               difference='removed' if not s else 'added' if not r else 'same' if not col else
                 'size_note' if col==['reason'] and s['reason'].split('|')[-1] in NOTES else 'changed',
               changed_fields='|'.join(col),old_sha256=stamp(r) if r else '',new_sha256=stamp(s) if s else '')
        for prefix,item in (('old_',r),('new_',s)):
            for f in ('status','error','complete','reason','method','params_id','support_jobs','per_node_W',
                      'power_kW','known_kW','total_kWh','known_kWh','unknown_node_h','unknown_nodes','known_node_h'):
                z[prefix+f]=item.get(f)
        yield z

def duration(row):
    return (datetime.fromisoformat(row['end'])-datetime.fromisoformat(row['start'])).total_seconds()

def equal(x,y):
    close(x,y,1e-9)

def balance(q,x,library):
    if x['status']=='reject':
        assert set(x)=={'status','error'} and x['error']
        return
    if 'packing' in q:
        assert x['status']=='allocation_required' and x['total_kWh'] is None
        return
    p=q['plan']
    timed='start' in p
    assert x['mode']==('external_schedule' if timed else 'power_only')
    nodes={h['id']:h.get('pool_size',1) for h in p['servers']}
    records=x['balance']
    unique={(r['node_or_pool'],r['start'],r['end']) for r in records}
    assert len(unique)==len(records) and {r['node_or_pool'] for r in records}==nodes.keys()
    for ident in nodes:
        parts=sorted([r for r in records if r['node_or_pool']==ident],key=lambda r:r['start'] or '')
        if timed:
            assert parts[0]['start']==p['start'] and parts[-1]['end']==p['end']
            assert all(i['end']==j['start'] for i,j in zip(parts,parts[1:]))
        else:
            assert len(parts)==1
    for r in records:
        assert r['nodes']==nodes[r['node_or_pool']]
        if r['complete']:
            assert r['params_id'] and r['per_node_W']>=0
            equal(r['power_kW'],r['per_node_W']*r['nodes']/1000)
            if 'fixture_parameters' not in q:
                ref=library[r['params_id']]
                assert ref['unit']=='W/node' and ref['model']==r['method']
                assert r['per_node_W']==float(ref['value']) and r['support_jobs']==int(ref['jobs'])
        else:
            assert r['method']=='unknown' and r['reason'] and not r['params_id']
            assert all(r[f] is None for f in ('power_kW','per_node_W','total_kWh','support_jobs'))
        if timed:
            seconds=duration(r)
            assert seconds>0
            nh=seconds*r['nodes']/3600
            equal(r['known_node_h'],nh if r['complete'] else 0)
            equal(r['unknown_node_h'],0 if r['complete'] else nh)
            equal(r['known_kWh'],r['power_kW']*seconds/3600 if r['complete'] else 0)
            assert r['total_kWh']==(r['known_kWh'] if r['complete'] else None)
        else:
            assert all(r[f] is None for f in ('start','end','total_kWh','known_kWh','unknown_node_h','known_node_h'))
    assert [w['grid_index'] for w in x['windows']]==sorted({r['grid_index'] for r in records})
    for view in [x]+x['windows']:
        group=[r for r in records if view is x or r['grid_index']==view['grid_index']]
        known=[r for r in group if r['complete']]
        complete=len(known)==len(group)
        assert view['complete'] is complete
        assert view['status']==('ok' if complete else 'partial' if known else 'unknown')
        if timed:
            assert min(r['start'] for r in group)==view['start'] and max(r['end'] for r in group)==view['end']
            seconds=duration(view)
            equal(view['seconds'],seconds)
            for f in ('known_node_h','unknown_node_h','known_kWh'):
                equal(view[f],fsum(r[f] for r in group))
            equal(view['known_node_h']+view['unknown_node_h'],sum(nodes.values())*seconds/3600)
            assert view['total_kWh']==(view['known_kWh'] if complete else None)
            power=fsum(r['power_kW']*duration(r) for r in known)/seconds
        else:
            assert len(x['windows'])==1
            assert all(view[f] is None for f in ('start','end','total_kWh','known_kWh','unknown_node_h'))
            assert view['unknown_nodes']==sum(r['nodes'] for r in group if not r['complete'])
            power=fsum(r['power_kW'] for r in known)
        if known:equal(view['known_kW'],power)
        else:assert view['known_kW'] is None
        if complete:equal(view['power_kW'],power)
        else:assert view['power_kW'] is None

def csv_exact(file,items,keys):
    table=read(P/file)
    expected={tuple(row[k] for k in keys):row for row in table}
    actual=[{k:'' if z.get(k) is None else str(z[k]) for k in table[0]} for z in items]
    assert len(expected)==len(table)==len(items)
    assert all(set(r)<=set(table[0]) for r in items)
    assert expected=={tuple(row[k] for k in keys):row for row in actual},file

def plans(suites,old,new):
    ids=suites['plan']
    result=[{'plan_id':k,**old['plan/'+k]['response']} for k in ids]
    assert stamp(result)==stamp(load(P/'plans/result.json'))
    csv_exact('plans/summary.csv',[{k:v for k,v in z.items() if k not in ('balance','windows')} for z in result],['plan_id'])
    csv_exact('plans/windows.csv',[r for z in result for r in z.get('windows',())],['plan_id','grid_index'])
    csv_exact('plans/balance.csv',[r for z in result for r in z.get('balance',())],['plan_id','node_or_pool','tasks','start','end'])
    r={key:new['plan/'+key]['response'] for key in ids}
    assert [k for k,z in r.items() if z['status']=='reject']==['overlap_rejected']
    assert r['mixed_known_subtotal']['status']=='partial'
    assert r['power_only']['total_kWh'] is None and r['cards_7_compact']['total_kWh'] is None
    assert r['missing_anchor']['balance'][0]['method']=='C1'
    assert r['midnight_right']['balance'][0]['params_id'].endswith('/start300_W')
    assert duration(r['midnight_right']['balance'][0])==180
    assert r['midnight_right']['balance'][-1]['params_id'].endswith('/body300_W')
    for f in ('total_kWh','known_kWh','known_node_h','unknown_node_h','seconds'):
        for name in ('parallel','changing'):
            equal(r[name+'_900'][f],r[name+'_3600'][f])
        equal(r['midnight_all'][f],r['midnight_left'][f]+r['midnight_right'][f])

def transition(items):
    names=['dynamic','slice_0','slice_300','slice_600']
    whole,*slices=[items['transition/'+n]['response'] for n in names]
    assert whole['status']=='partial' and [x['status'] for x in slices]==['ok','unknown','ok']
    assert len(whole['balance'])==51 and len(whole['windows'])==1
    equal(whole['known_node_h']*3600,17*600)
    equal(whole['unknown_node_h']*3600,17*300)
    equal(whole['known_kWh'],17*600*planner.index_library()[('C1','SD','')]['full_W']/3600000)
    for f in ('known_kWh','known_node_h','unknown_node_h','seconds'):
        equal(whole[f],fsum(x[f] for x in slices))
    def norm(records):
        return sorted([tuple(sorted((k,v) for k,v in row.items() if k!='plan_id')) for row in records])
    assert stamp(norm(whole['balance']))==stamp(norm([r for x in slices for r in x['balance']]))
    save(D+'transition_conservation.json',dict(known_node_seconds=round(3600*whole['known_node_h']),
         unknown_node_seconds=round(3600*whole['unknown_node_h']),segments=[{k:v for k,v in x.items() if k not in ('windows','balance')}
         for x in [whole]+slices],differences={f:whole[f]-fsum(x[f] for x in slices) for f in
            ('known_kWh','known_node_h','unknown_node_h','seconds')},all_51_rows_equal=True))

def extra_expected(key,x):
    ok={'pool17_independent':'C1','c2_lower_bound':'C1','lower_lora':'C1','null_omitted':'C1',
        'business_omitted':'C0','four_cards':'C1','c3p_no_anchor':'C0','c3b_no_business':'C0','auto_with_anchor':'C1'}
    unknown={'pool17_declared','pool1000_one_job','two_pools','duplicated_unknown','duplicated_partial','mixed_distinct_tasks'}
    if key in ok:
        assert all(r['method']==ok[key] for r in x['balance'])
        if key.startswith('c3'):
            assert 'fallback_from_' in x['balance'][0]['reason']
        if key=='c2_lower_bound':
            assert 'job_size_unknown' in x['balance'][0]['reason']
        return 'ok'
    if key in unknown or key.startswith('above_16_'):
        if key in ('duplicated_unknown','duplicated_partial','mixed_distinct_tasks'):
            equal(x['unknown_node_h'],0.25)
        if key.startswith('above_16_'):
            equal(x['unknown_node_h'],4.25)
        return 'unknown'
    return 'reject'

def compare(suites,old,new,variants):
    assert list(old)==list(new)
    order=[]
    for key,original in variants.items():
        a,b=old[key]['response'],new[key]['response']
        old_equal=canonical(a)==canonical(old[original]['response'])
        assert canonical(b)==canonical(new[original]['response']),key
        assert stamp(new[key])==stamp(new[original]),key
        order.append(dict(original=original,permutation=key.split('/')[-1],old_equal=old_equal,
                          old_status=a['status'],target_status=b['status'],new_equal=True,
                          old_physical_sha256=canonical(a),target_physical_sha256=canonical(b)))
    put(D+'order.csv',order)
    assert {r['original'] for r in order if not r['old_equal'] and r['original'].startswith('scope/')}=={'scope/D01','scope/D02'}
    models=read(P/'registry/candidates.csv')
    refs={r['params_id']+'/'+r['parameter']:r for r in models}
    assert len(refs)==len(models)
    param_rows=[]
    for name in suites['parameter']:
        ans=new['parameter/'+name]['response']
        for r in ans['balance']:
            ref=r['params_id']
            assert r['method']==suites['parameter'][name]['plan']['model']
            param_rows.append(dict(case=name,ref=ref,expected_W=float(refs[ref]['value']),actual_W=r['per_node_W'],
                difference_W=r['per_node_W']-float(refs[ref]['value']),jobs=r['support_jobs'],method=r['method']))
    assert {r['ref'] for r in param_rows}=={ref for ref,row in refs.items() if row['model'] in ('C0','C1','C2N','C3B300','C3P300')}
    assert len(param_rows)==18 and all(r['difference_W']==0 for r in param_rows)
    put(D+'parameters.csv',param_rows)
    plans(suites,old,new)
    transition(new)
    # Compare historical boundaries/adapter calls to the actual archived responses.
    orig=load(P/'tests/interface_log.json')
    got=load(O/'tests/interface_log.json')
    assert stamp(orig['requests'])==stamp(got['requests'])
    old_rows=read(P/'tests/boundary_cases.csv')
    new_rows=read(O/'tests/boundary_cases.csv')
    assert len(old_rows)==len(new_rows)==len(orig['requests'])==39
    wants={}
    for i,(u,v) in enumerate(zip(old_rows,new_rows,strict=True)):
        label=u['case']
        assert label==v['case'] and u['wanted']==v['wanted']==v['observed']==u['observed']
        assert {k:y for k,y in u.items() if k!='reason'}=={k:y for k,y in v.items() if k!='reason'}
        assert stamp(old['boundary/'+label]['response'])==stamp(orig['results'][i])
        assert stamp(new['boundary/'+label]['response'])==stamp(got['results'][i])
        wants[label]=u['wanted']
    legacy=load(O/'tests/actual.json')
    prior=load(P/'tests/actual.json')
    assert stamp(legacy)==stamp(prior) and len(legacy)==13
    calls=load(O/'tests/synthetic_calls.json')
    archived=load(P/'tests/synthetic_calls.json')
    for name,z in calls.items():
        assert stamp(z['result'])==stamp(legacy[name])
        assert stamp({k:v for k,v in z.items() if not k.startswith('adapted_')})==stamp(archived[name])
        for i,out in enumerate(z.get('observed',[])):
            assert stamp(new[f'synthetic/{name}_{i}']['response'])==stamp(out)
    assert calls['P06']['observed'][0]['power_kW']==0 and calls['P06']['observed'][0]['complete']
    assert calls['P07']['observed'][0]['power_kW'] is None and not calls['P07']['observed'][0]['complete']
    # Scope answers are accessed only after both observed editions are saved.
    scope={z['plan_id']:z for z in read(K/'fixtures/scope_expectations.csv')}
    for mode,results in [('baseline',old),('target',new)]:
        path=O/'tests'/f'{mode}.jsonl'
        if mode=='baseline' and not path.exists():
            path=S/'tests/baseline.jsonl'
        lines=[json.loads(line) for line in path.read_text(encoding='utf-8-sig').splitlines()]
        assert len(lines)==28 and lines[-1]==dict(mode=mode,tests=27,passed=27,failed_ids=[])
        for row in lines[:-1]:
            label=row['case']
            ans=results['scope/'+label]['response']
            assert ans['status']==row['got']==scope[label][mode+'_status'] and not row['errors']
            assert all(ans.get(f)==row[f] for f in ('known_kW','total_kWh','unknown_node_h'))
    assert {k for k in scope if old['scope/'+k]['response']['status']!=new['scope/'+k]['response']['status']}==CHANGED
    assert {k for k in scope if scope[k]['baseline_status']!=scope[k]['target_status']}==CHANGED
    for label in ('D01','D02'):
        r=new['scope/'+label]['response']
        assert 'offload' in r['error'] and r==new['scope/D01']['response']
    for label in ('S03','S16','S10'):
        assert all(r['reason']=='job_size_lower_bound_above_16' for r in new['scope/'+label]['response']['balance'])
    assert all('job_size_unverified_lower_bound' in r['reason'] for r in new['scope/S17']['response']['balance'])
    assert all('independent_pool_multiple_jobs' in r['reason'] for r in new['scope/S12']['response']['balance'])
    rows=[];changes=[]
    for suite,group in suites.items():
        for label,q in group.items():
            key=suite+'/'+label
            a=old[key]['response'];b=new[key]['response']
            for ans in (a,b):
                balance(q,ans,refs)
            if suite in ('plan','boundary','synthetic','parameter') or (suite=='scope' and label not in CHANGED):
                unchanged(a,b,key)
            if suite=='scope':
                want=scope[label]['target_status']
            elif suite=='boundary':
                want=wants[label]
            elif suite=='transition':
                want={'dynamic':'partial','slice_0':'ok','slice_300':'unknown','slice_600':'ok'}[label]
            elif suite=='extra':
                want=extra_expected(label,b)
            elif suite=='parameter':
                want='ok'
            else:
                want=a['status']
            assert b['status']==want,(key,b,want)
            delta=list(journal(key,a,b))
            changes.extend(delta)
            rows.append(dict(suite=suite,case_id=label,baseline=a['status'],revised=b['status'],expected=want,status='PASS',
                evidence=D+suite+'_target.json',old_evidence=D+suite+'_baseline.json',request=D+suite+'_requests.json',
                old_sha256=canonical(a),new_sha256=canonical(b),status_changed=a['status']!=b['status'],
                size_notes=sum(z['difference']=='size_note' for z in delta),windows=len(b.get('windows',())),
                details=len(b.get('balance',())),known_kWh=b.get('known_kWh'),unknown_node_h=b.get('unknown_node_h'),
                unknown_nodes=b.get('unknown_nodes'),power_kW=b.get('power_kW'),total_kWh=b.get('total_kWh'),error=b.get('error')))
    for name,ans in legacy.items():
        def encode(obj):return json.dumps(obj,sort_keys=True,separators=(',',':'))
        rows.append(dict(suite='legacy',case_id=name,baseline=encode(prior[name]),revised=encode(ans),
                         expected=encode(prior[name]),status='PASS',evidence='tests/synthetic_calls.json',
                         old_evidence='fixed:tests/actual.json',request='tests/synthetic_calls.json',
                         old_sha256=stamp(prior[name]),new_sha256=stamp(ans),status_changed=False))
    assert len(set((z['suite'],z['case_id']) for z in rows))==len(rows)
    put(D+'differences.csv',changes)
    put('tests/regression.csv',rows)
    counts={s:sum(z['suite']==s for z in rows) for s in sorted({z['suite'] for z in rows})}
    summary=dict(suites=counts,scope_status_changes=sorted(CHANGED),all_regression_rows=len(rows),
        candidate_rows_identical=len(refs),explicit_parameter_values=len(param_rows),orders=len(order),
        changed_original_orders=sum(not z['old_equal'] for z in order),changed_revised_orders=0,
        differences_rows=len(changes),size_note_rows=sum(z['difference']=='size_note' for z in changes),
        single_original=len(load(O/D/'baseline_single.json')),single_revised=len(load(O/D/'target_single.json')),
        batch_api_direct_per_version=len(new),candidate_sha256=digest(planner.PARAMETERS))
    save(D+'summary.json',summary)
    print(json.dumps(summary,ensure_ascii=False),flush=True)
