"""The acceptance plan is evaluated from checked, versioned observations.
If the evidence is invalid, this command exits nonzero. No earlier verdict authorizes a release.
"""
from pathlib import Path
import sys,collections,os
sys.path.insert(0,str(Path(__file__).resolve().parent))
from evidence import *
A=N/'audit';L=N/'logs'
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=1,allow_nan=False),'utf8')
def log(key,decode=False):
    p=L/(key+'.json');r=read(p)
    need(type(r['exit'])==int and r['exit']==0 and r['version'].startswith('3.12.') and r['stdout'].strip(),key+' exit or empty stdout')
    filename=r['command'][r['command'].index('utf8')+1]
    if '/step2/revision/' in filename:need(r['script_sha256']==sha(N/filename.split('/step2/revision/',1)[1]),key+' wrong program version')
    if not decode:return r
    x=json.loads(r['stdout']);need(x['status']=='PASS',key+' exported check');return x
def summarize():
    template=rows(K/'templates/acceptance_template.csv')
    need(template==rows(A/'plan.csv') and len(template)==len({x['id'] for x in template})==64,'acceptance plan')
    ids=[u['id'] for u in template]
    cases={};refs={}
    fixed=read(A/'test_plan.json')
    need(fixed and set(x['requirement'] for x in fixed.values())==set(ids),'incomplete test definition')
    def add(tag,uid,file,expected,actual,passed,negative=False,mode='离线复核',command=None,exit=0,maximum=None,where=None,error=None):
        key=tag+'/'+uid
        need(key not in cases and tag in ids and actual is not ... and expected is not ...,'invalid case '+key)
        need(passed,key+' failed: '+str(actual)[:180])
        need(key in fixed and fixed[key]==dict(expected=expected,negative=bool(negative),source=file,requirement=tag),'unexpected or modified plan '+key)
        p=N/file
        if file not in refs:refs[file]=sha(p)
        cases[key]=dict(id=key,requirement=tag,status='PASS' if passed else 'FAIL',negative=bool(negative),expected=expected,actual=actual,
            scenario=uid,scope=mode,entry=command or 'python -I -S -B -X utf8 tests/judge.py',exit=exit,code=error,source=file,sha256=refs[file],
            tolerance='功率、电量 max(1e-6,1e-9×绝对值)；比例 1e-10；整数与身份精确' if maximum is not None else '见逐例判据及专项回执',max_error=maximum,where=where)
    for label,kind in [('inventory','源码与台账'),('host','主机和推理'),('site','设施专业函数和分项'),('biz','业务原件、静态解析与展开'),('core','修订版公开入口'),('effects','分项独立复算与敏感性'),('migration','旧模板迁移'),('faults','验收器反例')]:
        f='audit/'+label+('.json' if label in ('faults','migration') else '/check.json')
        z=read(N/f)
        samples=z.get('cases',z.get('tests'));need(z['status']=='PASS' and type(samples)==list and samples,label+' malformed')
        for r in samples:
            tag=r['criterion'];reject=r.get('negative',False)
            need('actual' in r and 'expected' in r and type(reject)==bool,'untyped test '+str(r['id']))
            add(tag,label+'.'+r['id'],f,r['expected'],r['actual'],r['status']=='PASS',reject,r.get('entry',r.get('layer',kind)),r.get('command'),r.get('exit',r.get('process_exit',0)),r.get('max_error'),r.get('where'),r.get('error'))
            slot=cases[tag+'/'+label+'.'+r['id']]
            slot['scenario']=next((r[t] for t in ('scenario','template','input_case','case','track') if r.get(t) is not None),r['id'])
            slot['lookup']={k:r[k] for k in ('evidence_path','evidence_sha256','receipt','evidence','log','detail') if k in r}
            if reject and slot['code'] is None:
                slot['code']=r['actual'].get('reason','') if isinstance(r['actual'],dict) else str(r['actual'])[:200]
                if not slot['code']:slot['code']=str(r['expected'])[:200]
    for tag,path in FILES.items():
        n=critical(tag,N/path)
        add(tag,'guard',path,'valid content, live receipts',n,n>0)
    before=read(A/'protect/baseline.json');after=read(A/'protect/after.json')
    add('J01','protect','audit/protect/after.json','initial files, HEAD, packages and external changes preserved',after,
        after['files']==before['files'] and not (after['changed'] or after['changed_meta'] or before['differences'] or before['missing'] or before['prior_changes']))
    inv=read(A/'inventory/sources_summary.json')
    add('R1.01','source','audit/inventory/sources_summary.json','original 49 + 40 and local revision',inv['reviewed'],inv['old']==49 and inv['related']==40 and inv['reviewed']>89 and inv['actual_expansion_imports']>0)
    coverage=log('coverage',True);index=read(A/'parameter_index.json')
    add('R1.02','fields','audit/parameter_index.json','unique historical paths and complete revision coverage',coverage,
        len(index)==coverage['semantic_groups'] and coverage['before']==sum(len(r['before']) for r in index)==763 and coverage['after']==sum(len(r['after']) for r in index))
    for entry in index:
        need(entry['consumer'] and entry['test_ref'] and sha(N/entry['source'])==entry['evidence_sha256'],'unlinked '+entry['id'])
    q=log('inventory_verify')
    add('R1.05','injection','logs/inventory_verify.json','semantic registry and regression fixtures verified',q['stdout'],q['exit']==0,command=q['command'])
    z=log('site_control',True)
    add('R4.03','external','audit/partial_windows.json','35 windows from seven live variants',z,z['mode']=='check_export' and z['input_sha256']==sha(A/'partial_windows.json') and z['windows']==35)
    tr=track_table()
    probes=[log('smoke_cli_'+k) for k in ('inspect','resolve','simulate','resume','query')]
    need([v['overlap_s'] for v in json.loads(probes[-1]['stdout'].splitlines()[-1])['segments']]==[450,450],'documented query')
    need(log('trace_all')['exit']==0,'query run receipt')
    x=log('kit_full',True)
    need([k['track'] for k in x['checked']]==plan(),'16 trajectory membership and order')
    cp=read(A/'restart.json')
    need(set(cp['checks'])==set(plan()) and len(cp['matched'])==4 and cp['status']=='PASS','restart coverage')
    add('R5.06','pair','audit/restart.json','four independent matched pairs',cp['matched'],all(not a['first_difference'] and a['max_error']==0 for a in cp['matched']),mode='跨进程重启',maximum=0)
    order=read(A/'core/order.json')
    add('R5.06','ordering','audit/core/order.json','all physical events matched',order,order['status']=='PASS' and order['events']==290 and order['detail'] and not order['cache_hit'])
    for c in 'ABCD':
        name=log('inputs_'+c,True)
        add('J02','external.'+c,'logs/inputs_'+c+'.json',c,name,name['case']==c and name['files']>0)
    for x in tr:
        k=x['id'];c,t=k.split('/');d=N/'results'/k
        def path(f):return 'results/'+k+'/'+f
        r=read(d/'summary.json');b=read(d/'binding.json');v=read(d/'seal.json');static=read(d/'static.json')
        ev='audit/independent_'+c+'_'+t+'.json'
        ind=read(N/ev)
        log('independent_'+c+'_'+t)
        if c!='D':
            legacy=log('old_check_'+c+'_'+t,True)
            need(legacy['quarters']==r['quarters'] and legacy['case']==c,'old export')
        z=ledger(d)
        add('R1.04',k,path('effective.json'),'covered user paths and consumers, same id',z,z[1]>=z[0]>0)
        add('R5.01',k,path('static.json'),'start version is still current',static['run_id'],static['run_id']==r['run_id'] and all(v.get(key)==value for key,value in static['entries'].items()) and sha(d/'static.json')==v['static.json'])
        add('R5.02',k,path('seal.json'),'sealed dependencies',len(v),{'weather.csv.gz','training.csv.gz','inference.csv.gz','deployments.json.gz','effective.json','segments.csv.gz','binding.json','summary.json'}<=v.keys() and ind['files']==len(v))
        pro=cp['checks'][k]
        mode='跨进程恢复' if t.endswith('_resume') else '修订版专业实调'
        add('R7.01',k,'audit/processes/results_'+c+'_'+t+'.json','unique actual calls and complete period',x,pro['identity']==x['run_id'] and read(d/'timing_0.json')['calls']['L']>0 and r['energy_complete'] and r['limit_W']==(1000 if t.startswith('rated') else 750),mode=mode,command=log('results_'+c+'_'+t+'_0')['command'])
        expect={'A':35040,'B':35136,'C':288,'D':288}[c];got=ind['checked']['quarter']
        add(dict(A='J12',B='J11',C='J07',D='J13')[c],k,ev,expect,got,got==expect==r['quarters'] and (c!='B' or r['unused_gpu_s']==4*r['duration_s']))
        add('J14',k,ev,'full event reconstruction',ind['events'],ind['status']=='PASS' and ind['events']>0 and len(ind['negative'])==4,maximum=ind['max_abs'],where='逐物理量见 max_abs')
        if c=='B':
            f='audit/site/shortage/'+t+'/summary.json';w=read(N/f)
            add('J09',k,f,'every deficit replayed with the original cooling solver',w['unmet_s'],w['status']=='PASS' and w['unmet_s']==r['unmet_s'] and w['source']==v['segments.csv.gz'],mode='专业原函数复演')
        if c in 'AB' and t.startswith('stress'):
            lib=read(d/'training.json')
            add('J15',k,path('training.json'),'only above the upper tier',lib['factor'],lib['factor']==(.9 if 'low' in t else 1.1) and all(e['factor']==(lib['factor'] if int(n)>64 and e['method']=='above' else 1.) for n,e in lib['table'].items()))
    fields=read(A/'state/proof.json')
    add('R7.03','intervals','audit/state/proof.json','partial 76 s, phase 1 s',fields['interior'],fields['step1_direct_kW_max']<=1e-6,maximum=fields['step1_direct_kW_max'])
    add('R7.03','seconds','audit/core/seconds.json','12 seconds around boundaries',len(read(A/'core/seconds.json')),len(read(A/'core/seconds.json'))==12)
    add('R6.01','measured','audit/restart.json',len(plan()),len(tr),len(tr)==len(plan()))
    add('R6.05','separation','logs/baseline_arithmetic.json','legacy independent gate separated from simulations',log('baseline_arithmetic',True)['scope'],len(log('baseline_arithmetic',True)['checked'])==8,mode='旧版归档算术')
    test=read(A/'delivery/preflight.json')
    add('J16','unpack','audit/delivery/preflight.json','independent extraction, real queries and restart',test,test['status']=='PASS' and test['recovered'] and set(test['queried'])==set('ABCD') and test['records']>0)
    need(set(cases)==set(fixed),'missing planned subtest')
    for row in template:
        key=row['id'];matched=[z for z in cases.values() if z['requirement']==key]
        need(matched,'no receipt for '+key)
        counts=collections.Counter(z['status'] for z in matched)
        row.update(status='PASS' if counts['PASS']==len(matched) else 'FAIL',tested=counts['PASS']+counts['FAIL'],passed=counts['PASS'],failed=counts['FAIL'],blocked=counts['BLOCKED'],not_run=counts['NOT_RUN'],expected_rejections=sum(z['negative'] and z['status']=='PASS' for z in matched),evidence_type=' / '.join(sorted({str(z['scope']) for z in matched})),evidence_path='audit/tests.json#'+key,notes='按唯一用例计数，含指定拒绝。每条回执均附证据定位',max_diff='见逐例 max_error 和专项证据',unit='按字段')
    need(all(r['status']=='PASS' for r in template),'incomplete')
    return template,cases,refs,tr
def main():
    matrix,tests,refs,tracks=summarize()
    scores={k:sum(r[k] for r in matrix) for k in ('tested','passed','failed','blocked','not_run','expected_rejections')}
    z=dict(status='PASS',requirements=len(matrix),J=sum(u['id'].startswith('J') for u in matrix),R=sum(u['id'].startswith('R') for u in matrix),
           scores=scores,frozen=False,formal=False,scope='synthetic planning',delivery='review/receipt.json',tracks=tracks,
           plan_sha256=sha(A/'plan.csv'),evidence=refs)
    buf=io.StringIO(newline='');w=csv.DictWriter(buf,list(matrix[0]));w.writeheader();w.writerows(matrix)
    if '--record' in sys.argv:
        save(A/'tests.json',tests)
        (N/'acceptance_matrix.csv').write_bytes(buf.getvalue().encode('utf-8-sig'))
        z.update(tests=sha(A/'tests.json'),test_plan=sha(A/'test_plan.json'),matrix=sha(N/'acceptance_matrix.csv'))
        save(N/'acceptance.json',z)
    else:
        need(read(A/'tests.json')==tests and set(read(A/'test_plan.json'))==set(tests),'different cases')
        need((N/'acceptance_matrix.csv').read_bytes()==buf.getvalue().encode('utf-8-sig'),'stale matrix')
        z.update(tests=sha(A/'tests.json'),test_plan=sha(A/'test_plan.json'),matrix=sha(N/'acceptance_matrix.csv'))
        need(read(N/'acceptance.json')==z,'receipt mismatch')
    print(json.dumps(dict(status=z['status'],J=z['J'],R=z['R'],**scores)))
if __name__=='__main__':
    try:main()
    except Exception as e:
        print(json.dumps(dict(status='FAIL',reason=str(e)),ensure_ascii=False),file=sys.stderr)
        raise
