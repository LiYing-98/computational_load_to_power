"""Independently validate logs, measured parameter cases and API output comparisons."""
from pathlib import Path
import csv,json,hashlib,sys,gzip,math,collections
N=Path(__file__).resolve().parents[1];D=N/'audit/core';L=N/'logs'
def read(p):return json.loads(p.read_bytes())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def require(ok,reason):
    if not ok:raise ValueError(reason)
def command(tag,success=True):
    z=read(L/(tag+'.json'))
    require(bool(z['command']) and z['version'].startswith('3.12') and type(z['exit'])==int and (z['exit']==0)==success,tag+' status')
    p=z['command'][z['command'].index('utf8')+1].partition('/revision_1_1/')[-1]
    require(z['script_sha256']==sha(N/p),tag+' script drift')
    return z
sys.path.insert(0,str(N/"tests"))
from semantic import check_core,invalidate,exact
def fourway():
    check_core()
    cases=[];ids=set()
    files={'api':'api','user':'core_one','isolation':'core_one','resume':'damage','trace':'damage'}
    for k,label in files.items():
        z=command(label)
        sub=read(D/(k+'_cases.json'))
        require(sub,k+' empty')
        for item in sub:
            i=item['id']
            require(i not in ids and item['status']=='PASS' and 'actual' in item and item.get('expected') is not None,i)
            ids.add(i)
            if item['negative']:
                require(item['expected'] in str(item['actual']),i+' wrong rejection')
            if '_cli_' in i:
                m=command(i,False)
                require(item['actual']==m['stderr'] and item['exit']==m['exit'],i+' cli')
            item.update(command=z['command'],process_exit=z['exit'],receipt='logs/'+label+'.json',input_case=k)
            cases.append(item)
    for key in 'hours run cuts stop cache emit_host_power stress design seconds host slot instance job version diagnostic'.split():
        for mode in 'base omitted valid invalid'.split():require('api.'+key+'.'+mode in ids,key+' '+mode)
    for i in range(18):
        for s in ('query.cold.','query.warm.','query_cli_'):require(s+str(i) in ids,'query missing '+s+str(i))
    for k in ['delete','broken','base','restart','high']:
        for m in ('base','reopen'):require('isolated.'+k+'.'+m in ids,'stress missing')
    isolated=[z['actual'] for z in cases if z['id'].startswith('isolated.')]
    require(len(isolated)==10 and all(x==isolated[0] and not x['stress_reads'] and x['lock']['design'] is None for x in isolated),'stress isolation')
    values=read(D/'user.json');ref=values['reference']
    require(all(values[k]['quarter_sha']==values['nil']['quarter_sha'] for k in ['explicit','omit']) and len({values[k]['origin'] for k in ('omit','nil','explicit')})==3,'rated')
    require(abs(values['limit']['server']-ref['server']+1.3)<1e-9 and values['limit']['hits']==13,'actual limit')
    require(abs(values['R']['server']-ref['server']-.4)<1e-9 and abs(values['initial']['center']-15.045965)<1e-6,'power or temperature')
    require(values['combined']['hits']==8 and values['combined']['limit']==650,'combined')
    order=read(D/'order.json')
    require(order['status']=='PASS' and order['quarter']==sha(N/'results/C/compat750/quarter.csv') and order['events']==290 and not order['cache_hit'],'order proof')
    z=read(D/'seconds.json')
    require([x['offset'] for x in z]==[v+k for v in (86400,104477,172800,212572) for k in (-1,0,1)],'query offsets')
    for x in z:
        t=x['offset'];j=1 if t<104477 else 2 if t<212572 else 3
        require(x['seconds']==1 and x['actual_job']=='C'+str(j) and x['age_s']==t-[-3600,104477,212572][j-1],'query owner or age')
    command('small_trace')
    return dict(status='PASS',cases=cases,n=len(cases),rejects=sum(x['negative'] for x in cases))
def main():
    result=fourway();target=D/'check.json'
    if '--record' in sys.argv:target.write_text(json.dumps(result,ensure_ascii=False,indent=1),'utf8')
    else:require(exact(read(target),result),'stale receipt')
    print('core',result['n'],result['rejects'])
if __name__=='__main__':
    try:main()
    except Exception:
        invalidate(True);raise
