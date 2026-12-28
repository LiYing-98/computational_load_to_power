"""Package only anonymized receipts, preserving raw responses. Does not compute modeled values."""
from rvlib import *
import gzip
p=argparse.ArgumentParser()
for k in ('source','out'):p.add_argument('--'+k,type=Path,required=True)
a=p.parse_args();w=a.source.resolve();out=a.out.resolve();reg=w/'regression'
out.mkdir(parents=True,exist_ok=False)
def take(src,name):shutil.copyfile(src,out/name)
def compress(name,files):
    raw={p.relative_to(root).as_posix():p.read_bytes().decode('utf-8')for root,p in files if p.is_file()}
    with gzip.GzipFile(filename='',mode='wb',fileobj=(out/(name+'.json.gz')).open('xb'),mtime=0)as g:
        g.write(json.dumps(raw,ensure_ascii=False,separators=(',',':')).encode('utf8'))
    assert all(content.encode('utf8')==(files[0][0]/k).read_bytes() for k,content in raw.items())
    return len(raw)
for x,y in [('old_alert','result.json'),('alerts','result.json'),('gpu','results.csv'),('history','comparison.json')]:
    take(w/x/y,x+'_'+y)
    if x!='history':compress(x,[(w/x,z)for z in sorted((w/x).rglob('*'))])
old=load(w/'old_alert/result.json');new=load(w/'alerts/result.json')
assert old['passed']==7 and new['passed']==17 and not new['failed']
changes=[];recheck=[]
def tr(v):return 'true'if v is True else 'false'if v is False else 'null'
for t,z in zip(old['tests'],new['tests']):
    j=t['id'];assert j==z['id']
    x=w/'old_alert'/j;y=w/'alerts'/j
    assert sha(x/'input.json')==sha(y/'input.json')
    b,n=[json.loads((d/'stdout.json').read_bytes(),parse_float=D)for d in (x,y)]
    fields=['within_budget','within_per_host','within_event','within_q15','within_per_host_q15','within_hour','within_per_host_hour','within_rolling','within_per_host_rolling']
    for key in ['scenario_plan_kWh','scenario_inventory_kWh','scenario_peak_W','scenario_avg_W','margin_W','known_node_s','known_covered_kWh','scenario_covered_kWh']:
        assert b['summary'][key]==n['summary'][key]
    s=n['summary'];h=rows(y/'tables/hosts.csv')
    for scale in ['total','event','q15','hour','rolling']:
        a=s['budget_audit'][scale];tally=0
        for row in ([dict(start_s=load(x/'input.json')['start_s'],end_s=load(x/'input.json')['end_s'],**{k:s[k]for k in ('within_budget','within_per_host_total','batch_lower_W','host_lower_W')})] if scale=='total'else rows(y/'tables'/(scale+'.csv'))):
            la,lb=D(row['start_s']),D(row['end_s']);machine=collections.defaultdict(D);unknown=False
            for segment in h:
                span=max(D(0),min(lb,D(segment['end_s']))-max(la,D(segment['start_s'])))
                if not span:continue
                if not segment['N_W']:unknown=True
                if segment['K_W']:machine[segment['host']]+=span*(D(segment['N_W']or '0')+D(s['reserve_W']))
            lower=sum(machine.values(),D(0))/(lb-la);single=max(machine.values(),default=D(0))/(lb-la)
            def decide(bound,budget):return None if budget is None else False if bound>budget else None if unknown else True
            def code(key):
                v=row[key];return tr(v)if scale=='total'else v or 'null'
            assert abs(D(row['batch_lower_W'])-lower)<D('1e-8')
            if s['per_host_limit_W']is not None:assert abs(D(row['host_lower_W'])-single)<D('1e-8')
            expected=tr(decide(lower,s['budget_W'])),tr(decide(single,s['per_host_limit_W']))
            assert expected==(code('within_budget'),code('within_per_host_total'if scale=='total'else 'within_per_host')),(j,scale,expected)
            tally+=1
            recheck.append(dict(case_id=j,scale=scale,start_s=la,end_s=lb,batch_lower_W=lower,host_lower_W=single,unknown_N=unknown,within_batch=expected[0],within_host=expected[1]))
        assert tally==a['windows']
    changes.append(dict(case_id=j,old=t['status'],new=z['status'],old_discrepancies=len(t['differences']),new_discrepancies=len(z['differences']),
         **{m:tr(b['summary'][m])+' -> '+tr(n['summary'][m])for m in fields}))
save(out/'alert_diff.csv',changes);save(out/'alert_recheck.csv',recheck)
assert len(rows(w/'gpu/results.csv'))==25 and all(r['result']=='PASS'for r in rows(w/'gpu/results.csv'))
assert load(w/'history/comparison.json')['matched']==30
for q in sorted((reg/'annual').glob('*')):take(q,q.name)
take(reg/'plans/cal_run.json','cal_run.json')
compress('calendar_replies',[(reg/'plans',z)for z in sorted((reg/'plans').glob('*.reply.json'))])
take(reg/'external/results.json','prior39.json')
compress('prior39_replies',[(reg/'external',z)for z in sorted((reg/'external').glob('*.out'))])
for q in (reg/'legacy').glob('legacy*'):take(q,q.name)
take(reg/'extra/tests/extra.json','extra23.json')
legacy=rows(out/'legacy_checks.csv');extra=load(out/'extra23.json')
assert len(legacy)==62 and all(x['passed']=='True'for x in legacy)
assert len(extra)==23 and all(x['passed']for x in extra)
assert load(out/'prior39.json')['passed']==39
assert len(rows(out/'cal_year_check.csv'))==18 and load(out/'cal_independent.json')['status']=='PASS'
commands=load(reg/'commands.json')
assert all(i['exit_code']==0 for i in commands['commands'])and commands['annual_requested']
for c in commands['commands']:
    c['command']=[t if t.startswith('-') else Path(t).name for t in c['command']]
dump(out/'commands.json',commands)
rlog=[]
for k,v in load(out/'cal_run.json')['cases'].items():
    p=reg/'plans'/(k+'.reply.json');assert sha(p)==v['reply_sha256']
    answer=load(p);s=answer.get('summary',{})
    for f,hh in v['exports_sha256'].items():assert sha(reg/'plans'/k/f)==hh
    rlog.append(dict(case_id=k,status=answer['status'],files=len(v['exports_sha256']),reason=answer.get('reason',''),
       **{n:s.get(n) for n in ['n_q15','n_hour','known_node_s','scenario_node_s','unknown_inventory_node_s','known_covered_kWh','scenario_plan_kWh','scenario_inventory_kWh','within_event','within_q15']}))
assert len(rlog)==21
save(out/'cal_status.csv',rlog)
print('all receipts checked, independently checked alert windows',len(recheck))
