"""Cross-link each old assertion, its process, the expected refusal mode and the mutation evidence."""
from pathlib import Path
import sys,functools
sys.path.insert(0,str(Path(__file__).resolve().parent))
from semantic import *
from stable111 import atomic,load_json,encode
from evd_fault11 import recipe
from stage11 import gate
import legacy11
Q=N/'JointPower_step2_revision_1_1_执行包'
S=A/'evd11'
PRE='ROOT/JointPower/step2/revision_1_1_1'
@functools.lru_cache(None)
def proc(label,code=0):
    script,args=cmd111.declared(label)
    m=process(label,script,args,code=code)
    cmd111.ordered(label,m['command'],cmd111.declare(label))
    return m
@functools.lru_cache(None)
def digest(f):return sha(N/f)
def fault_records():
    src=S/'faults.json';val=read(src)
    z=process('evd_fault11','tests/evd_fault11.py',[])
    need(val['runner']==sha(N/'tests/evd_fault11.py') and val['stage']==sha(N/'tests/stage11.py'),'mutation suite version')
    for k,h in val['restored_sha256'].items():need(sha(N/k)==h,'restored bytes '+k)
    cases=val['cases']
    need(set(cases)=={i for i in read(P/'delta.json') if i.startswith(('EVD-05/','EVD-07/'))},'mutation ids')
    end=z['start_ns'];where=None
    for gr,items in [('before',val['before']),('trial',cases.items()),('after',val['after'])]:
        if gr!='trial':need(len(items)==4,'pristine calls');items=enumerate(items)
        for i,t in items:
            file=N/t['log'];m=read(file);cmd=m['command']
            need(sha(file)==t['sha256'] and m['pid']==t['pid'] and end<=m['start_ns']<m['end_ns']<=z['end_ns'],'mutation process '+str(i))
            end=m['end_ns']
            if gr=='trial':
                key=i.split('/')[1];script='corecheck' if key.endswith('corecheck') else 'judge';gen='.generate' in i
                reason,changes=recipe(key.split('.')[0])
                need(t['changes']=={f:[sha(N/f),hashlib.sha256(raw).hexdigest() if raw is not None else None] for f,raw in changes.items()},i+' supplied mutation')
                need(t['removed'] is gen and t['restored'] is True and t['expected_reason']==reason and reason in m['stderr'] and t['exit']==m['exit']==1,i+' false positive or stale status')
                need(file.name==key+'.json',i+' process mismatch')
            else:
                script=('corecheck','judge')[i//2];gen=i%2==0
                need(t['exit']==m['exit']==0 and m['stdout'].strip(),gr+' clean pass')
                need(file.name==gr+'_'+script+'_'+str(int(gen))+'.json',gr+' clean process')
            path='tests/'+script+'.py'
            need(m['cwd'].startswith(PRE+'/local/judge_') and m['script_sha256']==sha(N/path),str(i)+' mutation version')
            if where is None:where=m['cwd']
            need(where==m['cwd'] and cmd==['python','-I','-S','-B','-X','utf8',where+'/'+path]+(['--stage'] if script=='judge' else [])+(['--record'] if gen else []),str(i)+' mutation command')
    return val
def link(i,r,t):
    tag,uid=i.split('/',1);kind=uid.split('.')[0];rc=t['expected_exit']
    refs=[]
    if kind=='biz':
        name=t['entry'].split('/')[-1].split('.')[0]
        label=dict(biz_binding='binding',biz_features='optional',biz_check='assemble',biz_negative='negative')[name]
        file='audit/biz/process/'+label+'.json';m=read(N/file)
        parent=proc(dict(binding='biz_binding',optional='biz_optional',assemble='biz_cross',negative='biz_inputs')[label])
        need(' '.join(m['command'])==t['entry'] and m['script_sha256']==sha(N/('tests/'+name+'.py')) and m['cwd']=='REV' and m['exit']==rc==0 and m['version']==parent['version'],i+' inner command')
        need(parent['start_ns']-1e7<=m['utc_start']*1e9<(m['utc_start']+m['elapsed_s'])*1e9<=parent['end_ns']+1e7,i+' child timing')
        refs.append(file);lab=dict(binding='biz_binding',optional='biz_optional',assemble='biz_cross',negative='biz_inputs')[label]
    elif kind=='core':
        lab=r['lookup']['receipt'].split('/')[-1][:-5]
        if '_cli_' in uid:refs.append('logs/'+lab+'.json');lab=uid[5:]
    elif kind=='site':
        lab=Path(t['entry'][t['entry'].index('utf8')+1]).stem
        if lab=='check_partial':lab='site_control'
    elif kind=='faults':lab=uid.split('.',1)[1]
    elif kind in ['inventory','migration','effects','host']:lab=dict(inventory='inventory_build',migration='migration',effects='effects',host='host_parameters')[kind]
    elif uid=='guard':lab={'J01':'jp132_live','J03':'host_choices_check','J04':'host_choices_check','J08':'state_verify','J10':'trace_all'}[tag]
    elif uid.startswith('external.'):lab='inputs_'+uid[-1]
    elif '/' in uid:
        lab='independent_'+uid.replace('/','_')
        if tag in ('R1.04','R5.01','R5.02','R7.01','J15'):lab='results_'+uid.replace('/','_')+'_0'
        if tag=='J09':lab='site_shortage'
    else:lab=dict(protect='protect11',source='inventory_sources',fields='coverage',injection='inventory_verify',external='site_control',pair='compare_full',ordering='small_trace',intervals='state_verify',seconds='small_trace',measured='compare_full',separation='baseline_arithmetic',unpack='preflight11')[uid]
    if lab=='jp132_live':
        m=read(L/'jp132_live.json')
        need(m['cwd']=='ROOT' and m['exit']==0 and m['command'][-1]==PRE+'/audit/baseline/external' and m['script_sha256']==read(A/'protect/before.json')['files']['JointPower/step1/revision_1_3_2/task/run_checks.py'],i+' external script')
    else:m=proc(lab,rc)
    if isinstance(r['entry'],list) and kind in ('core','site','effects','faults'):
        actual=m['command']
        if kind=='core' and rc:actual=read(N/refs[0])['command']
        need([w.replace(PRE+'/','') for w in actual]==[w.replace(PRE+'/','') for w in r['entry']],i+' actual command')
    if kind in ('host','migration','inventory','biz'):
        need(r['entry']==t['entry'],i+' planned runner')
        if kind!='biz':need(t['entry'].split()[-1]==m['command'][m['command'].index('utf8')+1].split(PRE+'/')[-1],i+' script entry')
    refs.append('logs/'+lab+'.json')
    return dict(command_logs={f:digest(f) for f in refs},runner_exit=0 if rc else m['exit'],observed_exit=rc,
                target='direct CLI' if rc else 'caught by successful runner' if r['negative'] else 'successful observation',
                pid=m['pid'],start_ns=m['start_ns'],end_ns=m['end_ns'],script=m['script_sha256'],source=r['source'],source_sha256=r['sha256'],pointer=i)
def evaluate(old):
    from cmd111_linked import broad
    broad(prepublication=True)
    pk=read(P/'previous.json.gz');delta=read(P/'delta.json')
    need(pk.keys()==old.keys(),'prior ID set')
    binding={};neg=collections.Counter()
    for i,r in old.items():
        t=pk[i];checked(i,r,t)
        need(r['source']==t['source'] and r['sha256']==digest(r['source']),i+' source identity')
        if r['negative']:
            neg[r['exit']]+=1
            need(bool(r['code']),i+' missing rejection')
            if t['reason']!=r['code']:
                need('/core.' in i or '/host.H4.profiles.context.model_profile.' in i or '/biz.feature.context.deployment_dtype.' in i,i+' changed refusal reason '+str(r['code'])[:120])
                if '/biz.' in i:need(i.split('.invalid')[0].split('.context.')[-1]+'=True: unsupported deployment dtype' in r['code'],i+' cause')
        binding[i]=link(i,r,t)
    need(neg=={0:862,1:46,2:2},'exit partitions')
    g=gate(False,True);cpu=validate_user()
    for v in ['reference','CPU']:need(exact(old['R3.16/core.user.'+v]['actual'],cpu[v]['obs']),'downstream CPU '+v)
    f=fault_records()
    control=read(A/'delivery/preflight.json');need(control['manifest_negative'] is True and control['negative']['exit']==1 and control['repaired']['exit']==0,'transport level')
    empty=sorted(k for k,x in old.items() if x['actual'] in [[],{}])
    nulls=[k for k,x in old.items() if x['actual'] is None]
    need(nulls==['R3.01/biz.biz.notes.omitted'] and len(empty)==5,'legitimate omissions')
    mx=rows(Q/'templates/acceptance_delta.csv');legacy=rows(A/'plan.csv')
    need({i.split('/')[0] for i in old}=={r['id'] for r in legacy} and len(mx)==30,'requirements')
    planned={i.split('/')[0] for i in delta}|{x['criterion'] for p in [read(A/'par/plan.json'),read(A/'rec/plan.json')['cases']] for x in p.values()}
    need(planned=={r['id'] for r in mx},'delta coverage')
    counts=collections.Counter(r['status'] for r in old.values());need(counts=={'PASS':len(pk)},'status partition')
    measured={'EVD-01/map':dict(inherited=len(pk)-2,paired=2,plan=H,identities=len(binding)),
    'EVD-01/scope':dict(original=len(legacy),delta=len(mx)),
    'EVD-02/typed':dict(observations=dict(collections.Counter(type(v['actual']).__name__ for v in old.values()))),
    'EVD-02/nullable':nulls,'EVD-02/empty':empty,'EVD-03/inputs':{k:v['obs']['input'] for k,v in cpu.items()},
    'EVD-03/reference':cpu['reference'],'EVD-03/CPU':cpu['CPU'],
    'EVD-03/delta':{k:cpu['CPU']['obs'][k]-cpu['reference']['obs'][k] for k in ('infer_cpu','server','it','center')},
    'EVD-03/link':dict(core=sha(D/'check.json'),staged=g['cases'],external=sha(L/'cpu11.json')),
    'EVD-04/binding':dict(links=len(binding),logs=len(set(k for x in binding.values() for k in x['command_logs']))),
    'EVD-04/negative':{str(k):v for k,v in neg.items()},'EVD-04/case_exit':dict(caught=neg[0],cli_1=neg[1],cli_2=neg[2]),
    'EVD-06/repair':dict(restored=f['restored_sha256'],retested=len(f['after'])),'EVD-06/manifest':control['negative'],
    'EVD-08/counts':dict(observed=dict(counts),negative=sum(neg.values()),absent=len(pk.keys()-old.keys())),
    'EVD-08/plan':dict(matched=len(pk),stage=g),'EVD-08/stale':dict(invalidations=sum(x['removed'] for x in f['cases'].values()),mutations=len(f['cases']))}
    need(measured.keys()=={i for i in delta if i.startswith('EVD-') and not delta[i]['negative']},'evd positives')
    return dict(status='PASS',cases=measured,bindings=binding)
if __name__=='__main__':
    p=S/'check.json'
    try:
        cmd111.check_cmd()
        x=evaluate(legacy11.summarize()[1])
        if '--record' in sys.argv:atomic(p,encode(x))
        else:need(exact(load_json(p),x) and p.read_bytes()==encode(x),'stale EVD evidence')
    except Exception:
        invalidate()
        raise
    print('EVD',len(x['cases']),len(x['bindings']),'plus',len(read(S/'faults.json')['cases']),'mutations')

