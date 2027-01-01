"""Publish exactly the cases that have been measured. This module never creates a test expectation."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
import csv,io,collections
from evd_check11 import *
def parts(name):
    p=A/name/'check.json';x=read(p)
    need(x['status']=='PASS',name+' suite')
    return x['cases']
def combined(old,ev):
    out={**old}
    for key,value in old.items():value['process']=ev['bindings'][key]
    plan=read(P/'delta.json')
    for suite,planned in [('par',read(A/'par/plan.json')),('rec',read(A/'rec/plan.json')['cases'])]:
        source='audit/'+suite+'/check.json';cases=parts(suite)
        need(len(cases)==len(planned) and {x['id'] for x in cases}==planned.keys(),suite+' set')
        for r in cases:
            t=planned[r['id']];tag=t['criterion'];i=tag+'/'+r['id']
            need(i not in out and r['status']=='PASS' and tag==r['criterion'] and exact(r['expected'],t['expected']) and r['negative'] is t['negative'],i+' declaration')
            need(r['actual'] is not None and type(r['exit']) is int and r['exit']==t.get('process_exit',t.get('runner_exit')),i+' value or exit')
            lf=r['source'] if suite=='par' else r['log']
            need(digest(lf)==r.get('source_sha256',r.get('log_sha256')) and digest(r['evidence'])==r['sha256'],i+' log or artifact')
            need(read(N/lf)['command']==r['command'],i+' command')
            out[i]=dict(id=i,requirement=tag,status='PASS',negative=r['negative'],expected=r['expected'],actual=r['actual'],
                source=source,sha256=digest(source),exit=r['exit'],scope='参数再核' if suite=='par' else '断点与恢复',
                scenario=r.get('scenario',r['id']),entry=r['command'],code=r.get('error'),stage=r['stage'],evidence=r['evidence'],
                target_exit=t.get('target_exit',t.get('target')),max_error=r.get('max_error',r.get('abs_error')),where=r.get('where',r['id']),
                process=dict(command_logs={lf:digest(lf)},source=r['evidence'],source_sha256=r['sha256'],pointer=r['id'],runner_exit=r['exit']))
    suites={f:read(N/f)['cases'] for f in sorted({r['source'] for r in plan.values()})}
    for f,data in suites.items():need(set(data)=={i for i,t in plan.items() if t['source']==f},f+' plan mismatch')
    for i,t in plan.items():
        tag=t['requirement'];source=t['source'];value=suites[source][i]
        if t['negative']:label='evd_fault11';lf=value['log']
        elif tag.startswith('EVD'):label='evd_check11';lf=None
        elif tag.startswith('REG'):label='reg11';lf=None
        else:label='path11';lf=None
        run=proc(label)
        logs={'logs/'+label+'.json':digest('logs/'+label+'.json')}
        if lf:logs[lf]=digest(lf)
        if tag=='REG-01':
            tr=i.split('/',1)[1].split('.')[0].replace('/','_');f='audit/processes/results_'+tr+'.json';logs[f]=digest(f)
        need(value and i not in out and type(value) in (dict,list),i+' missing observation')
        observed=read(N/lf)['exit'] if lf else run['exit']
        need(observed==t['exit'] and t['runner_exit']==run['exit'],i+' exit')
        out[i]=dict(id=i,requirement=tag,status='PASS',negative=t['negative'],expected=t['expected'],actual=value,source=source,sha256=digest(source),
            scope=t['stage'],scenario=i.split('/',1)[1],exit=observed,entry=read(N/lf)['command'] if lf else run['command'],stage=t['stage'],
            code=value.get('expected_reason') if t['negative'] else None,
            process=dict(command_logs=logs,runner_exit=run['exit'],pid=run['pid'],pointer=i))
    return out
def hist(cases):
    n=collections.Counter(x['status'] for x in cases)
    return dict(tested=n['PASS']+n['FAIL'],passed=n['PASS'],failed=n['FAIL'],blocked=n['BLOCKED'],not_run=n['NOT_RUN'],
        expected_rejections=sum(x['status']=='PASS' and x['negative'] for x in cases))
def csvbytes(values):
    f=io.StringIO(newline='');w=csv.DictWriter(f,list(values[0]));w.writeheader();w.writerows(values);return f.getvalue().encode('utf-8-sig')
def export(matrix,tests,tracks,record):
    old=read(P/'previous.json.gz');planned=read(P/'delta.json')
    delta=rows(Q/'templates/acceptance_delta.csv');criteria=[r['id'] for r in matrix+delta]
    need(len(criteria)==len(set(criteria))==94 and set(criteria)=={x['requirement'] for x in tests.values()},'criteria coverage')
    for r in delta:
        tag=r['id'];values=[x for x in tests.values() if x['requirement']==tag]
        matrix.append(dict(id=tag,scope=r['scope'],criterion=r['criterion'],status='PASS' if values and all(v['status']=='PASS' for v in values) else 'FAIL',
             **hist(values),evidence_type=' / '.join(sorted(set(str(x['scope']) for x in values))),max_diff='见逐例原件及实测',unit='按字段',
             evidence_path='audit/tests.json#'+tag,notes='原要求 '+r['original_refs']))
    for row in matrix:
        parts=[x for x in tests.values() if x['requirement']==row['id']]
        need(parts and row['status']=='PASS' and hist(parts)=={k:row[k] for k in hist(parts)},row['id']+' tally')
    groups={'original':[],'paired':[],'PAR':[],'REC':[],'EVD':[],'REG':[]}
    mapping=[];links=[];sources={}
    for i,t in tests.items():
        group=('paired' if '/host.joint.' in i and i.startswith('R3.06/') and i in old and old[i]['rule']=='paired 8B identity' else 'original') if i in old else i[:3]
        groups[group].append(t)
        prev=i if group=='original' else t['actual'].get('former','') if group=='PAR' and isinstance(t['actual'],dict) else ''
        mapping.append(dict(original_id=prev,id=i,requirement=t['requirement'],relationship='retain' if group=='original' else 'additional assertion',purpose=old[i]['rule'] if i in old else planned[i]['expected'] if i in planned else t['stage']))
        sources[t['source']]=t['sha256']
        links.append(dict(case_id=i,plan_sha256=H,implementation_id=digest('run.py'),command_log=' | '.join(t['process']['command_logs']),
            command_sha256=' | '.join(t['process']['command_logs'].values()),runner_exit=t['process']['runner_exit'],target_exit=t.get('target_exit',t['exit'] if t['exit'] or not t['negative'] else 'captured'),
            observed_stage=t.get('stage',t['scope']),error_code=t.get('code'),actual_source=t['source'],actual_sha256=t['sha256'],actual_pointer=i,
            comparator='see plan11 + tests + source',max_abs=t.get('max_error'),max_at=t.get('where'),expected_rejection=t['negative'],status=t['status']))
    need(len(groups['original'])==2163 and len(groups['paired'])==2,'legacy mapping')
    tally=hist(list(tests.values()))
    need(tally['passed']==len(tests)==sum(row['passed'] for row in matrix) and tally['expected_rejections']==sum(row['expected_rejections'] for row in matrix),'count discrepancy')
    def serial(z):return json.dumps(z,ensure_ascii=False,indent=1,allow_nan=False).encode()
    files={A/'tests.json':serial(tests),N/'acceptance_matrix.csv':csvbytes(matrix),A/'case_mapping.csv':csvbytes(mapping),A/'observations.csv':csvbytes(links)}
    z=dict(status='PASS',requirements=len(matrix),J=sum(u.startswith('J') for u in criteria),R=sum(u.startswith(('R1','R2','R3','R4','R5','R6','R7')) for u in criteria),
           additional=len(delta),scores=tally,sections={k:hist(v) for k,v in groups.items()},frozen=False,formal=False,scope='synthetic planning, counts are assertions including reference audits; not independent experiments',
           archive_condition='verify external review/receipt.json and SHA256SUMS.txt independently after extraction',tracks=tracks,
           plan_sha256=H,legacy_plan=digest('audit/test_plan.json'),evidence=sources,tests=hashlib.sha256(files[A/'tests.json']).hexdigest(),matrix=hashlib.sha256(files[N/'acceptance_matrix.csv']).hexdigest())
    files[N/'acceptance.json']=serial(z)
    for path,blob in files.items():
        if path.exists() or not record:need(path.read_bytes()==blob,'stale or changed aggregation '+path.name)
    if record:
        for path,data in files.items():stable111.atomic(path,data)
    print(json.dumps(dict(status=z['status'],requirements=z['requirements'],**tally)))
def finish(verified,record):
    matrix,old,refs,tracks=legacy11.summarize()
    ev=evaluate(old)
    if record and not (S/'check.json').exists():stable111.atomic(S/'check.json',stable111.encode(ev))
    need(exact(ev,read(S/'check.json')),'stale EVD')
    stable111.require_bytes(S/'check.json',stable111.encode(ev))
    for label,source in [('par_verify','audit/par/check.json'),('rec_check','audit/rec/check.json'),('path_check','audit/path11/check.json'),('reg11','audit/reg11/check.json')]:
        proc(label);need(read(N/source)['status']=='PASS',label+' suite')
    import par_check,rec_check
    par_check.main(False,'full')
    need(exact(rec_check.run(),read(A/'rec/check.json')),'stale recovery suite')
    from reg11 import evaluate as regression
    need(exact(regression(),read(A/'reg11/check.json')),'stale regression suite')
    from path_check11 import verify as pathcheck
    need(exact(pathcheck(),read(A/'path11/check.json')),'stale parameter paths')
    export(matrix,combined(old,ev),tracks,record)

