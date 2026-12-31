"""Define contracts before running the candidate. No access to new observations."""
from pathlib import Path
import sys,json,csv,gzip,hashlib,time,collections,ast,os,io
N=Path(__file__).resolve().parents[1];K=N/'JointPower_step2_revision_1_1_执行包';B=N.parent/'revision';A=N/'audit';D=A/'plan11'
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rows(p):return list(csv.DictReader(p.open(encoding='utf-8-sig')))
def put(p,data):
    b=json.dumps(data,ensure_ascii=False,allow_nan=False,indent=1).encode()
    with p.open('xb') as f:f.write(gzip.compress(b,mtime=0) if p.suffix=='.gz' else b)
def main():
    D.mkdir(exist_ok=False)
    q=read(B/'audit/test_plan.json');e=read(B/'audit/tests.json')
    assert set(q)==set(e) and len(e)==2163
    assert rows(K/'reference/original_requirements.csv')==rows(A/'plan.csv')
    expectations={};mapping=[]
    for key,r in e.items():
        assert q[key]['expected']==r['expected']
        t=dict(entry=r['entry'],source=r['source'],mode=r['scope'],type=type(r['actual']).__name__,allow_null=key=='R3.01/biz.biz.notes.omitted',expected=q[key]['expected'],negative=r['negative'],stage=r['scope'],expected_exit=r['exit'],target_exit=r['exit'] or ('caught' if r['negative'] else 0),field=key,reason=r['code'] if r['negative'] else None,unit='as named; kW kWh s W per source; identifiers and counts exact',abs_tol=1e-6,rel_tol=1e-9)
        if r['source'] in ['audit/'+k+'/check.json' for k in ['core','site','biz','host','effects','inventory']]+['audit/migration.json','audit/faults.json']:
            t.update(reference=r['actual'],rule='original stable values, independent branch checks, new ID and ledger bound separately')
        else:t.update(rule='derived by independent named judge check from raw run or process')
        expectations[key]=t;mapping.append([key,key,'复测','保留原目的，按新运行和独立关系核验'])
    for r in read(A/'par/extra_plan.json'):
        key=r['criterion']+'/host.'+r['id']
        q[key]=dict(expected=r['expected'],requirement=r['criterion'],negative=False,source=r['source'])
        expectations[key]=dict(entry=r['runner'],source=r['source'],mode='paired change',type='str',allow_null=False,expected=r['expected'],reference=r['expected'],rule='paired 8B identity',negative=False,expected_exit=0,target_exit=0,stage=r['stage'],field=r['id'],unit='id',abs_tol=0,rel_tol=0)
        mapping.append(['',key,'新增','合法联动改值，与原错误版本拒绝分离'])
    put(D/'previous.json.gz',expectations)
    (A/'test_plan.json').write_bytes(json.dumps(q,ensure_ascii=False,indent=1).encode())
    dest={}
    newrows=rows(K/'templates/acceptance_delta.csv')
    ns={r['id']:r for r in newrows}
    def add(tag,k,expect,path,stage='independent',neg=False,code=0):
        key=tag+'/'+k
        assert key not in dest
        dest[key]=dict(requirement=tag,prior=ns[tag]['original_refs'],expected=expect,source=path,negative=neg,stage=stage,exit=code,runner_exit=0,allow_null=False,unit='fields in referenced data',abs_tol=1e-6,rel_tol=1e-9)
        mapping.append(['',key,'新增',ns[tag]['scope']])
    for name in ['reference','concurrency','temp','masked','cap','R']:
        for step in ['resolve','cold','warm','resume','query','export']:
            add('PAR-08',name+'.'+step,dict(reference='13 hits at 750 W, server=11.600229788408623',concurrency='raw 128, use 64, per card 32, B3(0.5)=0.959927975',temp='25 C and center=15.045965 kW',masked='changed training pre-limit >750 W, same cap',cap='13 cards times -100W',R='4 nodes times +100W')[name],'audit/path11/check.json',step)
    checks={
    'EVD-01':{'map':'legacy ID bijection + separate new IDs','scope':'all 64 purposes and 30 delta'},
    'EVD-02':{'typed':'required observations typed, finite and nonempty according to plan','nullable':'notes.omitted is present and null','empty':'only allowed empty objects and arrays'},
    'EVD-03':{'inputs':'only C_W changes 200 to 240','reference':'0.4/11.6002297884/13.3605597884/15.0052643786','CPU':'0.48/11.6802297884/13.4405597884/15.0938968297','delta':'0.08 kW for CPU server IT; dual efficiency for site','link':'both independent CPU readings match input, events and downstream receipts'},
    'EVD-04':{'binding':'per-case command, source, script, time, exit identities','negative':'separate raised rejection and direct CLI exit 1/2','case_exit':'compare target and parent exit'},
    'EVD-06':{'repair':'restore byte-identical sources then regenerate and verify','manifest':'fail outer integrity on changed payload'},
    'EVD-08':{'counts':'derive successes failures blocked not_run and negative subsets by ID','plan':'exact case and requirement sets','stale':'invalid evidence cannot inherit earlier success'}}
    for t,v in checks.items():
        for key,val in v.items():add(t,key,val,'audit/evd11/check.json')
    for v,reason in [('F1','source'),('F2','increment'),('F3','exit'),('F4','actual'),('F5','increment'),('F6','increment')]:
        for mode in ['generate','verify']:
            for script in ['corecheck','judge']:add('EVD-05',v+'.'+mode+'.'+script,'R3.16/core.user.CPU '+reason,'audit/evd11/faults.json',script+' '+mode,True,1)
    for label in 'business layers selection cap training partial checkpoint query annual cooling missing duplicate version expectation exit rejection cache window peak flag bool nan empty nosample aggregate'.split():
        for mode in ('generate','verify'):add('EVD-07',label+'.'+mode,'semantic rejection '+label,'audit/evd11/faults.json',mode,True,1)
    for r in rows(K/'reference/tracks.csv'):
        label=r['case']+'/'+r['track']
        for mode in ['fresh','physical','arithmetic']:add('REG-01',label+'.'+mode,'real calls, same measurements and calendar '+str(r['hours']),'audit/reg11/check.json',mode)
        if r['execution']=='resume':add('REG-02',label,'continuous and resumed: exact events, physical windows, states and ages','audit/reg11/check.json')
    for label in ['order','detail','cache','step1']:add('REG-02',label,'physical rows match','audit/reg11/check.json')
    for label,goal in [('C','C1 108076s 1s, C2 0s 2s'),('boundaries','12 queries'),('windows','1800/5323 and 1072/3216'),('A','38930, initial 14+1, final 22/147'),('B','4863, leap day and 4 spare'),('D','8 of 727, 189 rejected')]:add('REG-03',label,goal,'audit/reg11/check.json')
    for label in 'control unknown_count zero_count mixed aux_zero aux_unknown thermal_prefix'.split():
        for part in ['server','shared','it','cooling','aux','loss','center']:
            add('REG-04',label+'.'+part,'4 quarters and hour: complete known valid_s per KIT partial contract','audit/reg11/check.json')
    for name in ['cpu','partial','physical','extracted']:add('REG-05',name,'independent check exit 0, matching inputs and complete coverage','audit/reg11/check.json')
    put(D/'delta.json',dest)
    with (D/'mapping.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['原ID','本次ID','对应','目的']);w.writerows(mapping)
    files=[*sorted(D.glob('*')),A/'plan.csv',A/'test_plan.json',K/'templates/acceptance_delta.csv',A/'par/plan.json',A/'par/extra_plan.json',A/'rec/plan.json',A/'prior_plan.json']
    put(D/'lock.json',dict(time_ns=time.time_ns(),base=sha(B/'audit/tests.json'),files={p.relative_to(N).as_posix():sha(p) for p in files}))
    print(len(q),len(dest),sha(D/'lock.json'))
if __name__=='__main__':main()

