"""Isolated physical faults, each evaluated via the semantic validation CLI and a digest guard."""
from pathlib import Path
import sys,tempfile,os,shutil
sys.path.insert(0,str(Path(__file__).resolve().parent))
from evidence import *
from runner import call,save
A=N/'audit'
def run():
    workspace=N/'local'/('faults_'+str(os.getpid()))
    workspace.mkdir(exist_ok=False,parents=True)
    table=workspace/'tracks.json';save(table,track_table())
    fixture=workspace/'receipt.json'
    save(fixture,dict(generation='rev',package=sha(N/'run.py'),tests=[dict(id='R6',expected='ok',actual='ok',exit=0,status='PASS')]))
    c=N/'results/C/compat750'
    src={**{k:N/f for k,f in FILES.items()},'quarter':c/'quarter.csv','hour':c/'hour.csv','summary':c/'summary.json','tracks':table,'receipt':fixture}
    base={k:sha(v) for k,v in src.items()}
    cases=[]
    def check(k,suffix,why,fn,code='R6.04'):
        p=src[k];d=workspace/(suffix+p.suffix);shutil.copyfile(p,d);need(probe(k,d)>0,'precheck')
        try:
            x=read(d)
        except (OSError,ValueError):x=None
        if k in ('quarter','hour'):x=rows(d)
        modified=fn(x)
        if isinstance(modified,bytes):d.write_bytes(modified)
        elif k in ('quarter','hour'):
            with d.open('w',newline='',encoding='utf8') as f:
                w=csv.DictWriter(f,list(x[0]));w.writeheader();w.writerows(x)
        else:save(d,x)
        need(sha(d)!=base[k],suffix+' did not alter input')
        key='fault_'+suffix
        m=call(key,N/'tests/evidence.py',k,d,offline=True,ok=False)
        y=json.loads(m['stdout'])
        need(m['exit']==1 and y['total']==y['status']=='FAIL' and y['item']==k and why in y['reason'],(k,suffix,why,y))
        digest=sha(d);shutil.copy2(p,d)
        count=probe(k,d);need(sha(d)==base[k]==sha(p) and count>0,'repair '+k)
        cases.append(dict(id=key,criterion=code,status='PASS',expected=why,actual=y,negative=True,entry='independent acceptance guard',exit=m['exit'],command=m['command'],input=base[k],mutated=digest,restored=sha(d),tested_after_repair=count,log=sha(N/'logs'/(key+'.json'))))
    for code in ('J03','J04'):
        check(code,code+'_zero','zero rejections',lambda x:x.update(negatives={k:0 for k in x['negatives']}),'R6.03')
    check('J08','status','state status',lambda x:x.update(status='FAIL'),'R6.03')
    check('J08','empty','state matches',lambda x:x.update(matched=[]),'R6.03')
    check('J10','onebyte','BadGzipFile',lambda x:b'x','R6.03')
    check('J01','failed_log','JSONDecodeError',lambda x:b'FAIL '*151,'R6.03')
    check('quarter','quarter','quarter count',lambda x:x.pop())
    check('hour','hour','hour count',lambda x:x.pop())
    check('quarter','balance','component sum',lambda x:x[0].update(it_kWh=1))
    check('summary','peak','peak value',lambda x:x.update(peak_15m_kW=x['peak_15m_kW']+1))
    check('summary','ties','peak ties',lambda x:x.update(peak_15m_ties=x['peak_15m_ties']+1))
    check('summary','supply','cooling flag',lambda x:x.update(cooling_satisfied=not x['cooling_satisfied']))
    check('summary','old','old summary',lambda x:x.update(read(K/'reference/anchors.json')['legacy']['C']['base']['summary']))
    check('tracks','missing_track','track set',lambda x:x.pop())
    check('tracks','reuse','duplicate directory',lambda x:x[1].update(directory=x[0]['directory']))
    check('tracks','reused_id','duplicate run_id',lambda x:x[1].update(run_id=x[0]['run_id']))
    check('tracks','stale','wrong state version',lambda x:x[1].update(version='JP2-state-1'))
    check('tracks','swap','old result',lambda x:x[1].update(complete=x[0]['complete']))
    for k,why,fn in [('stale_api','stale revision',lambda x:x.update(package='older')),('repeat','receipt IDs',lambda x:x['tests'].append(x['tests'][0])),
          ('empty_table','receipt IDs',lambda x:x.update(tests=[])),('data_error','failed subtest',lambda x:x['tests'][0].update(actual='wrong')),
          ('status_error','failed subtest',lambda x:x['tests'][0].update(status='FAIL')),('exit','failed subtest',lambda x:x['tests'][0].update(exit=1)),
          ('syntax','JSONDecodeError',lambda x:b'{')]:
        check('receipt',k,why,fn,'R6.02')
    save(A/'faults.json',dict(status='PASS',cases=cases))
def verify():
    z=read(A/'faults.json')
    for x in z['cases']:
        log=N/'logs'/(x['id']+'.json');q=read(log)
        need(x['input']==x['restored']!=x['mutated'] and x['tested_after_repair']>0,'hash evidence')
        need(sha(log)==x['log'] and sha(N/'tests/evidence.py')==q['script_sha256'] and q['exit']==1,'process evidence')
        need(json.loads(q['stdout'])==x['actual'] and x['expected'] in x['actual']['reason'] and x['actual']['total']=='FAIL','wrong failure')
    need(len(z['cases'])==len({x['id'] for x in z['cases']})==25,'negative plan')
    for k,p in FILES.items():critical(k,N/p)
    for k in ('hour','quarter','summary'):probe(k,N/'results/C/compat750'/(k+('.json' if k=='summary' else '.csv')))
    print('negative controls and repairs',len(z['cases']))
if __name__=='__main__':
    if '--record' in sys.argv:run()
    verify()
