"""Revalidate the independent command program, expected changes, raw process evidence and repaired state."""
import sys,collections
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import cmd111_linked as related
from cmd111_mutations import *
from stable111 import encode,atomic
S=N/'audit/cmd111'
T=L/'cmd111'
def positive():
    job=read(L/'cmd111_legal.json')
    c=plan()
    argv=PY+[PRE+'/run.py',*c['legal']]
    process('legal',job,N/'run.py',argv,0,c['planned_ns'])
    need(not job['stderr'],'positive query wrote errors')
    reply=parse(job['stdout']);summary=read(GOOD/'summary.json')
    with gzip.open(GOOD/'segments.csv.gz','rt',encoding='utf8',newline='') as stream:event=next(csv.DictReader(stream))
    need(reply['run_id']==summary['run_id'] and reply['ledger_sha256']==sha(GOOD/'effective.json') and
         reply['start']=='2027-01-01T00:00:00+08:00' and reply['end']=='2027-01-01T00:00:01+08:00' and
         reply['diagnostic'] is False and len(reply['segments'])==1 and reply['segments'][0]['record']==event and
         type(reply['segments'][0]['overlap_s']) is int and reply['segments'][0]['overlap_s']==1,'one second actual query response')
    return dict(log=sha(L/'cmd111_legal.json'),command=argv,run=reply['run_id'],start=reply['start'],end=reply['end'],
                seconds=reply['segments'][0]['overlap_s'],pid=job['pid'],exit=job['exit'],center_kW=event['center_kW'])
def notation(issued):
    # Replay all already validated paths using a synthetic declared prefix on each platform.
    # No collapsing dot segments, changing option order or modifying a non-path token.
    evidence={}
    for name,sep,root in [('Windows',chr(92),'simulated-drive'),('POSIX','/','/simulated-project')]:
        result=[]
        for key,argv in issued.items():
            raw=[root+v[4:].replace('/',sep) if v.startswith('ROOT/') else v for v in argv]
            normalized=['ROOT/'+v[len(root)+1:].replace(sep,'/') if v.startswith(root+sep) else v for v in raw]
            ordered(key,normalized,argv)
            result.append(normalized)
        evidence[name]=dict(templates=len(result),canonical_sha256=hexbytes(encode(result)))
    need(evidence['Windows']==evidence['POSIX'],'prefix normalization')
    return evidence
def proof_call(call,label,seq,argv,cwd,launcher,stamp,code,prior_end):
    need(call['label']==label and type(call['seq']) is int and call['seq']==seq and type(call['exit']) is int and
         call['exit']==code and integer(call['pid']) and integer(call['launcher_pid']) and call['launcher_pid']==launcher and
         call['pid']!=launcher and call['version']=='3.12.14',label+' process identity')
    need(call['cwd']==cwd and integer(call['start_ns']) and integer(call['end_ns']) and prior_end<=call['start_ns']<call['end_ns'],label+' workspace and time')
    need(call['script_sha256']==sha(N/argv[6]) and call['interpreter_sha256']==stamp,label+' implementation')
    ordered(label,call['command'],argv)
    return call['end_ns']
def trials():
    t=plan()
    using=implementation()
    originals={f:sha(N/f) for f in t['strip_only']+['audit/gate11.json','audit/core/check.json']}
    diff={k:{f:[sha(N/f),hexbytes(b)] for f,b in change(spec).items()} for k,spec in t['changes'].items()}
    err={k:{} for k in t['changes']};before={};after={};directories=set();hashes={}
    stamp=read(L/'damage.json')['interpreter_sha256']
    serial=None
    for script in t['paths']:
        for mode in t['modes']:
            worker=script+'_'+mode;record=mode=='first'
            f=T/(worker+'.json')
            data=read(f);hashes[worker]=sha(f)
            need(data['key']==worker and data['plan']==LOCK and data['implementation']==using and data['pristine']==originals,worker+' pristine identity')
            pre={k:None if record and k in t['strip_only'] else v for k,v in originals.items()}
            calls=data['calls']
            roster=['clean',*t['changes'],'restored']
            need([r['label'] for r in calls]==roster,worker+' missing/duplicate state')
            cwd=calls[0]['cwd']
            match=re.fullmatch(r'local/cmd_([1-9]\d*)_[^/]+/'+worker,cwd)
            need(match and t['planned_ns']<int(match[1]) and cwd not in directories,worker+' isolated control')
            directories.add(cwd)
            identity=(cwd.rsplit('/',1)[0],calls[0]['launcher_pid'])
            if serial is None:serial=identity
            need(identity==serial,worker+' cross-run injection')
            end=int(match[1])
            for seq,m in enumerate(calls):
                label=m['label'];spec=t['changes'].get(label);loc=worker+'/'+label
                args=ISO+['tests/'+script+'.py']+(['--record'] if record else [])
                end=proof_call(m,label,seq,args,cwd,serial[1],stamp,1 if spec else 0,end)
                need(m['before']==pre and m['restored_summaries']==originals,loc+' initial or restored summaries')
                if spec:
                    rejected=diagnosis(label,spec,m['exit'],m['stderr'])
                    need(rejected==m['rejection'] and m['changes']==diff[label] and m['restored']=={k:h[0] for k,h in diff[label].items()},
                         loc+' mutation bytes or first failure')
                    actual=dict(pre)
                    if record:
                        actual['audit/gate11.json']=None
                        if script=='corecheck':actual['audit/core/check.json']=None
                    need(m['after']==actual,loc+' old verdict not invalidated or illicit read-side write')
                    recheck=m['recheck']
                    end=proof_call(recheck,label,seq,ISO+['tests/cmd111_primary.py'],cwd,serial[1],stamp,0,end)
                    need(recheck['stdout'].strip()=='primary CMD verified' and not recheck['stderr'],loc+' failed restoration')
                    err[label][worker]=dict(index=seq,exit=m['exit'],reason=rejected,pid=m['pid'],restored_exit=recheck['exit'],receipt=hashes[worker])
                else:
                    desired=dict(pre)
                    if script=='evd_check11':desired['audit/evd11/check.json']=originals['audit/evd11/check.json']
                    if script=='judge':desired=originals
                    need(not m['changes'] and not m['restored'] and m['after']==desired and not m['stderr'] and m['stdout'].strip(),loc+' clean generation or re-read')
                    if script=='judge':need(parse(m['stdout'].strip().splitlines()[-1])['status']=='PASS',loc+' missing full verdict')
                    (before if label=='clean' else after)[worker]=dict(exit=m['exit'],pid=m['pid'],index=seq,receipt=hashes[worker])
    need(len({x['reason'] for x in err['option_cli_0'].values()})==1,'disagreement on first command contradiction')
    return before,err,after,hashes
def verify(record=False):
    need(__debug__,'do not disable assertions')
    t=plan()
    history=N/'audit/baseline111'
    earlier=read(history/'oldcli.json')
    trial=read(history/'oldcli.out')
    result=trial['experiment']
    args=[arg.replace(chr(92),'/') for arg in earlier['args']]
    ordered('old probe',args,ISO+[K.name+'/prior/checks/cli_check.py','../revision_1_1','--probe'])
    need(type(earlier['exit']) is int and earlier['exit']==0 and earlier['out']==sha(history/'oldcli.out') and
        earlier['err']==sha(history/'oldcli.err') and set(trial['original_cli'])==set(t['commands']) and
        all(row['exit']==t['commands'][k]['expected_target_exit'] and row['reason']==t['commands'][k]['expected_reason'] for k,row in trial['original_cli'].items()) and
        result['false_acceptance'] is True and result['existing_receipt_check']['returncode']==1 and result['before_aggregation_remove_only']==t['strip_only'] and
        [(r['script'],r['options'],r['returncode']) for r in result['runs']]==[('corecheck',[],0),('evd_check11',['--record'],0),('judge',['--record'],0),('judge',[],0)],
        'missing baseline contradiction')
    commands=check_cmd()
    launch_log,meta=launch()
    one=positive()
    need(read(L/'cmd111_legal.json')['interpreter_sha256']==launch_log['interpreter_sha256'],'C query interpreter changed')
    linked=related.broad()
    before,failures,after,books=trials()
    def save(name,payload):
        path=S/name
        if record:atomic(path,encode(payload))
        need(path.read_bytes()==encode(payload),'stale '+name)
    save('linked.json',linked)
    indexes=[]
    def emit(name,value,locator):
        c=t['cases'][name]
        indexes.append(dict(id=name,expected=c['expected'],actual=value,passed=True,negative=c['negative'],evidence=locator))
    for key,cmd in commands.items():
        m=read(L/(key+'.json'));spec=t['commands'][key]
        detail=dict(argv=cmd,script=m['script_sha256'],version=m['version'],launcher=meta['worker'],child=m['pid'],
                    runner_exit=launch_log['exit'],target_exit=m['exit'],stage='argparse' if m['exit']==2 else 'application',
                    observed_reason=m['stderr'].splitlines()[-1] if m['exit']==2 else parse(m['stderr'])['reason'],
                    input=spec['subject'],sha256=sha(L/(key+'.json')),source=spec['criterion']+'/core.'+key)
        emit('CMD-01/'+key,detail,'logs/'+key+'.json#command')
    emit('CMD-02/parent',dict(pid=launch_log['pid'],worker=meta['worker'],root=meta['root'],started=launch_log['start_ns'],ended=launch_log['end_ns'],
                               receipts=len(meta['receipts']),interpreter=meta['interpreter'],sha256=sha(L/'damage.json')),'logs/damage.json#stdout')
    emit('CMD-02/normalization',notation(commands),'tests/cmd111_check.py#notation')
    emit('CMD-02/linked',dict(linked=len(linked),by_type=dict(collections.Counter(x['scope'] for x in linked.values())),sha256=sha(S/'linked.json')),'audit/cmd111/linked.json')
    emit('CMD-02/plan',dict(locked=LOCK,old_probe=earlier['out'],old_false_acceptance=result['false_acceptance'],subjects=len(commands),script=sha(N/'tests/cmd111.py'),changes=len(t['changes'])),'audit/plan_cmd111.json#commands')
    emit('CMD-03/legal_one_second',one,'logs/cmd111_legal.json')
    for label,m in t['changes'].items():
        emit(m['requirement']+'/'+label,failures[label],'logs/cmd111/judge_first.json#calls/'+str(failures[label]['judge_first']['index']))
    emit('CMD-05/clean',before,'logs/cmd111/judge_first.json#calls/0')
    for kind in t['modes']:
        values={k:sum(x[k]['exit']==1 for x in failures.values()) for k in books if k.endswith('_'+kind)}
        emit('CMD-05/'+kind,dict(rejections=values,books={k:books[k] for k in values}),'logs/cmd111/judge_'+kind+'.json#calls')
    emit('CMD-05/restored',after,'logs/cmd111/judge_stale.json#calls/'+str(after['judge_stale']['index']))
    from evd_check11 import fault_records
    old=fault_records()
    families={name.split('/')[1].split('.')[0] for name in old['cases'] if name.startswith('EVD-05/')}
    need(families=={'F'+str(i) for i in range(1,7)} and len(old['cases'])==74,'missing inherited tests')
    emit('CMD-05/prior',dict(replayed=len(old['cases']),families=sorted(families),after=len(old['after']),sha256=sha(N/'audit/evd11/faults.json')),'audit/evd11/faults.json')
    need(len(indexes)==len({i['id'] for i in indexes}) and set(t['cases'])=={i['id'] for i in indexes},'CMD coverage')
    save('cases.json',indexes)
    print(json.dumps(dict(status='PASS',assertions=len(indexes),commands=len(commands),additional=len(linked),negative_mutations=len(failures),
                  deliberate_rejections=sum(len(v) for v in failures.values()),legacy_rechecked=len(old['cases']),legal_s=one['seconds'])))
if __name__=='__main__':
    if sys.argv[1:] not in ([],['--record']):raise ValueError('unexpected arguments')
    verify(bool(sys.argv[1:]))
