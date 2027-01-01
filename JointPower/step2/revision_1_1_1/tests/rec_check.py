"""Recompute all REC checks from raw records with isolated, standard-library Python."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from rec_replay import *
from log111_identity import exercise,process_fields
from collections import Counter
import traceback

PLAN=locked()
CASES=PLAN['cases']
OBS=A;LOG=L
entries={};records={};logs={};jobs={}
if len(sys.argv)==3:
    assert sys.argv[1]=='--stage' and sys.argv[2].isdigit()
    STAGE=N/'local/rec'/sys.argv[2];OBS=STAGE/'obs';LOG=STAGE/'logs'

def load():
    impl=implementation()
    origin=parse((LOG/'setup.json').read_bytes())
    root=origin['command'][-1]
    assert root.startswith('local/rec/') and root.removeprefix('local/rec/').isdigit()
    if len(sys.argv)==3:assert root=='local/rec/'+sys.argv[2]
    assert PLAN['kit']==sha(K/'templates/acceptance_delta.csv')
    for job in sorted(set(r['entry'] for r in CASES.values())):
        f=OBS/(job+'.json.gz');log=logs[job]=parse((LOG/(job+'.json')).read_bytes())
        assert log['observation']==fp(f)
        v=entries[job]=readobs(f)
        assert log['implementation']==v['implementation']==impl and log['plan']==sha(A/'plan.json')
        assert type(log['pid']) is type(log['worker_pid']) is type(log['returncode']) is int and log['pid']>0
        assert type(log['start_ns']) is type(log['end_ns']) is type(v['pid']) is int
        exercise(v,log['pid'],log['launcher_pid'])
        assert v['job']==job==log['job'] and log['worker_pid']==v['pid'] and v['pid']>0
        assert PLAN['created_ns']<log['start_ns']<=v['time']<=log['end_ns'] and log['elapsed_s']==(log['end_ns']-log['start_ns'])/1e9
        expected={i for i,r in CASES.items() if r['entry']==job}
        assert set(v['actions'])==expected
        command=log['command']
        assert command[:4]==['python','-B','-X','utf8'] and log['cwd']=='.'
        if job.startswith('cli_'):
            assert command[4:7]==['run.py','resume','--checkpoint']
            key=job.split('_')[-1]
            tip=3600 if job.startswith('cli_negative_') else TRIPS[key][2]
            assert command[-1]==root+'/cli_'+key and command[7]==command[-1]+'/checkpoints/'+str(tip)+'.json'
            assert command[8:-1]==['--config','C','--hours','1','--cuts','450','--run',RUN,'--out']
        else:
            assert command[4:]==['tests/rec_worker.py',job,root]
            assert 'OBS '+job+' '+str(len(expected)) in log['stdout']
        for i,r in v['actions'].items():
            assert i==r['case'] and r['run_id'] and log['returncode']==CASES[i]['process_exit']
            for k in ('q','attempt'):
                if k in r:assert log['start_ns']<=r[k]['start']<=r[k]['end']<=log['end_ns']
            for k in ('before','pre','post','snap'):
                if k in r:
                    valid_file_table(r[k])
                    assert r['run_id']==r[k]['run_id']
            records[i]=r
    assert set(records)==set(CASES)
    jobs.update({x['job_id']:x for x in table(decoded(records['chain.proof']['workload']))})
    assert set(jobs)=={'C1','C2','C3'}
    assert len(set(records[k+'.fault']['run_id'] for k in TRIPS))==len(TRIPS)
    assert logs['setup']['end_ns']<=min(l['start_ns'] for k,l in logs.items() if k!='setup')
    assert logs['recover']['start_ns']>=max(l['end_ns'] for k,l in logs.items() if k!='recover')

def check_uncommitted(before,after):
    # Only a provisional record may acquire the new process's accounting.
    f='checkpoints/3600.json'
    trip=records['checkpoint.fault']['snap']
    assert before==compact(trip) and cursor(trip)==450 and cursor(after)==3600
    assert obj(trip,'next.json')['sha256']==hash_for(trip,f)
    assert after['pointer']['sha256']==hash_for(after,f)
    a,b=obj(trip,f),obj(after,f)
    ck(a);ck(b)
    assert set(a)==set(b) and {k for k in a if a[k]!=b[k]}=={'checksum','execution'}
    assert sig(without(a,'checksum','execution'))==sig(without(b,'checksum','execution'))
    assert trip['files']['checkpoints/450.json']==after['files']['checkpoints/450.json']
    tail=trip['files'][SEG]['bytes']-obj(trip,'checkpoints/450.json')['offset']
    assert tail>0 and trip['files'][SEG]==after['files'][SEG]
    for record,job,start,count,truncated in [(a,'trip_checkpoint',0,5,0),(b,'recover',450,4,tail)]:
        counts=dict(L=3,B_batch=3,B_rows=3,raw_reuse=1,instance_hours=4,meter_vectors=3,training=1,
                    bound_points=count,config_reads=1,catalog_reads=1,config_hits=count,catalog_hits=count,
                    unavailable_state_fallbacks=0)
        expected=dict(start=start,**process_fields(entries[job]),truncated_bytes=truncated,lock=sig(record['lock']),
                      events=count,fallbacks=0,calls=counts,prior={})
        assert sig(record['execution'])==sig(expected)
    assert obj(after,'timing_450.json')['pid']==b['execution']['pid']
    assert obj(after,'recovery_450.json')['truncated_bytes']==tail

def same_run(before,after,case):
    assert before['run_id']==after['run_id']
    for name,fp0 in before['files'].items():
        if name.endswith('.tmp') or name in ('next.json',SEG,'committed.json','quarter.csv'):continue
        if name=='checkpoints/3600.json' and case=='checkpoint.ok':
            check_uncommitted(before,after)
        else:assert after['files'][name]==fp0,name

def failure(i,r,p):
    a=r['attempt'];why=a['reason']
    assert a['action']==p['stage'] and a['ok'] is False and a['type']=='ValueError' and why
    if i=='terminal.config':
        assert why=='checkpoint mismatch inputs'
    else:
        assert any(x in why for x in p['reason'].split('|') if x),(i,why,p['reason'])
    if 'pre' in r:assert r['pre']==r['post'],i+' changed damaged state'
    if i.startswith('live.inflight.'):
        assert r['point']==['before_dispatch',450] and cursor(r['before'])==cursor(r['post'])==450
        assert 'complete.json' not in r['post']['files'] and 'seal.json' not in r['post']['files']
        if i.endswith(('.cp','.segments')):assert 'checkpoints/3600.json' not in r['post']['files']
    if i.startswith('live.') and '.read' in i:
        assert r['run_id']==records['live.inflight.'+i.split('.')[1]]['run_id']
    if '.query' in i and i.split('.')[0] in TRIPS:
        assert r['run_id']==records[i.split('.')[0]+'.fault']['run_id']
    if i.endswith('.duplicate'):
        assert r['pre']==compact(records[i.split('.')[0]+'.ok']['snap'])
    if i.endswith('.cli_bad'):
        name=i.split('.')[0]
        assert r['pre']==compact(records[name+'.cli']['snap'])
        l=logs[p['entry']]
        z=parse(l['stderr'])
        assert l['returncode']==1 and z['status']=='FAIL' and z['reason']==why and z['command']=='resume' and z['error']=='ValueError'
    if i.startswith(('pending.','closed.')):
        assert r['before']==records['pause' if i.startswith('pending.') else 'control']['snap']
        if '.warm.' in i:
            assert r['warming']['cache_hit'] is True
            if i.startswith('closed.'):assert r['warming']['successful_read']==r['run_id']
        else:assert r['warming'] is None
    if i.startswith('terminal.'):
        assert r['before']==records['generate.fault']['snap'] and 'complete.json' not in r['post']['files'] and not a['calls']
    if i in ('seal.repair','seal.corrupt'):assert r['before']==records['seal.fault']['snap']
    if i=='thermal.invalid_stop':
        assert 'complete.json' not in r['post']['files'] and cursor(r['post'])==0
    if i=='tail_bad':
        d=decoded(r['extra']['payload'])
        assert d==raw(records['pause']['snap'],SEG)+TAIL
        assert r['change']['before']==r['extra']['after']
    if 'change' in r:
        c=r['change']
        assert c['before']!=c['after'] and c['target']
        if i.endswith('.bad'):
            before=records[i.split('.')[0]+'.fault']['snap']
            assert c['before']==before['files'][c['target']]
            assert before['run_id']==r['run_id']
        elif i!='tail_bad':before=r['before']
        loc=c['target']
        if loc not in ('hosts_C.json',FILES['dependency'],FILES['history']):
            assert r['post']['files'].get(loc)==c['after']
            if i!='tail_bad':assert before['files'].get(loc)==c['before']
        if 'payload' in c:
            new=decoded(c['payload'])
            assert fp_bytes(new)==c['after']
            if i.endswith('.cp') or i.endswith('.bad') and loc=='checkpoints/450.json':
                z=obj(before,loc);z['thermal']['T_C']+=1
                assert parse(new)==z
            if i.endswith('.segments') or i=='tail_bad':
                original=raw(before,SEG) if i!='tail_bad' else d
                old=bytearray(original);old[6]^=1
                assert bytes(old)==new
                if i!='tail_bad':assert gzip.decompress(original)==gzip.decompress(new)
            if i.endswith('.foreign_cp'):assert parse(new)['lock']['id']!=r['run_id']
            if i.endswith('.short'):assert new==raw(before,SEG)[:-1]
            if i.endswith('.tail'):assert new==raw(before,SEG)+TAIL
            if i.endswith('.lost_window'):assert parse(gzip.decompress(new))==parse(gzip.decompress(raw(before,loc)))[:-1]
            if i.endswith(('.repeat','.shuffled','.second')):
                expected=table(gzip.decompress(raw(before,SEG)))
                if i.endswith('.second'):expected[0]['duration_s']='449'
                if i.endswith('.repeat'):expected.insert(1,expected[0])
                if i.endswith('.shuffled'):expected[1],expected[2]=expected[2],expected[1]
                assert table(gzip.decompress(new))==expected
    return dict(result='rejected',reason=why,stage=a['action'],unchanged=(r['pre']==r['post'] if 'pre' in r else None),
                marker=r.get('point'),cache_hit=(r.get('warming') or {}).get('cache_hit'),target=r.get('change',{}).get('target'))

def fault(i,r,p):
    name=i.split('.')[0]
    hook,t,tip,how,diag=TRIPS[name]
    s=r['snap'];f=s['files'];j=p['entry'];l=logs[j]
    assert r['mechanism']==how and r['marker']==[hook,t] and cursor(s)==tip
    seq=['after_segment','after_block','checkpoint_tmp','after_checkpoint','after_pointer']
    order=[['before_dispatch',0],*[[k,450] for k in seq],*
           [['before_dispatch',n] for n in (450,900,1800,2700)],
           *[[k,3600] for k in seq+['before_generate','after_quarter','after_seal','after_complete']]]
    assert entries[j]['events']==order[:order.index(r['marker'])+1]
    assert r['calls']==records['control']['attempt']['calls'][:3 if t==450 else None]
    if how=='kill':
        assert l['killed_pid']==l['worker_pid'] and 'KILL_NOW:'+name in l['stdout']
    else:assert l['killed_pid'] is None and 'INJECTED_IO:'+name in l['stderr']
    assert ('next.json' in f)==(t>tip)
    if t>tip:
        nxt=obj(s,'next.json');ck(nxt)
        assert nxt['cursor']==t and nxt['base']==tip and nxt['run_id']==r['run_id']
    if tip:
        ck(s['pointer']);assert s['pointer']['sha256']==hash_for(s,'checkpoints/'+str(tip)+'.json')
    assert ('checkpoints/3600.json.tmp' in f)==(name=='tmp')
    assert ('checkpoints/3600.json' in f)==(tip==3600 or name=='checkpoint')
    assert ('blocks/3600.json.gz' in f)==(t==3600 and name!='segment')
    assert ('quarter.csv' in f)==(name in ('quarter','seal','complete'))
    assert ('hour.csv' in f)==(name in ('seal','complete'))
    assert ('seal.json' in f)==(name in ('seal','complete')) and ('complete.json' in f)==(name=='complete')
    if not diag:assert raw(s,SEG)==raw(records['pause' if t==450 else 'control']['snap'],SEG)
    return dict(result='interrupted',last_cursor=tip,marker=r['marker'],method=how,returncode=l['returncode'],
                bytes_on_disk=f[SEG]['bytes'],pid=l['worker_pid'],completed='complete.json' in f)

def positive(i,r,p):
    if i in ('control','pause','chain.proof','thermal.diagnostic'):
        s=r['snap'];a=r['attempt']
        assert a['ok'] and a['action']=='simulate'
        diag=i=='thermal.diagnostic'
        out=audit_trace(s,jobs,diag=diag,thermal=not diag,paused=i=='pause')
        assert a['calls'][:2]==[['training'],['inference']]
        assert a['calls'][2:]==[['dispatch',sec(x['start']),sec(x['end'])] for x in table(gzip.decompress(raw(s,SEG)))]
        if i=='pause':assert a['value']=={'paused':450,'checkpoint':'450.json'}
        else:assert a['value']==obj(s,'summary.json')
        if i in ('control','thermal.diagnostic'):audit_query(r['q'],s,0,3600,diag)
        return out
    if i.startswith('edge.'):
        s=records['chain.proof']['snap']
        assert s['run_id']==r['run_id']
        if i=='edge.query':
            q=audit_query(r['attempt'],s,104476,104479)
            found=[(a['host']['job_id'],a['training']['age_s'],a['overlap_s']) for a in q['segments']]
            assert found==[('C1',108076,1),('C2',0,1),('C2',1,1)]
            return dict(owners=[list(u) for u in found])
        t=int(i.split('.')[1]);cp=obj(s,f'checkpoints/{t}.json')
        assert r['checkpoint']==cp
        audit_query(r['q'],s,t-1,min(259200,t+1))
        return dict(t=t,active={k:v[:2] for k,v in cp['running'].items()},mode=cp['thermal']['mode'],
                    T_C=cp['thermal']['T_C'],phase_us=cp['thermal']['phase_us'],
                    quarter_s=cp['quarter'].get('duration_s',0),hour_s=cp['hour'].get('duration_s',0))
    if i=='thermal.prefix':
        x,y=r['steps']
        assert x['before'] and not y['before']
        assert x['action']==y['action']=={'control_mode':'B','cap_kW':.1}
        assert r['site']==sha(N/'configs/site_C.json')
        for u in (x,y):assert u['reply']['next_state'] is None
        first=x['reply'];second=y['reply']
        assert first['valid_s']==423.7087326169067 and second['valid_s']==0 and second['known_center_kWh'] is None
        diff=equal(first['known_center_kWh'],1.6944112460885845,'prefix')
        return dict(valid_s=first['valid_s'],known_center_kWh=first['known_center_kWh'],later_s=second['valid_s'],max_error=diff)
    s=r['snap'];a=r['attempt'];pre=r['pre'];name=i.split('.')[0]
    tip=cursor(pre);cli=i.endswith('.cli');diag=name=='diagnostic'
    assert tip in (450,3600)
    if i=='power_tail':
        expected=raw(records['pause']['snap'],SEG)+TAIL
        assert decoded(r['extra']['payload'])==expected and pre['files'][SEG]==fp_bytes(expected)
        assert pre['run_id']==records['pause']['run_id']
        assert pre['pointer']==records['pause']['snap']['pointer']
    elif i=='export.repair':
        assert r['before']==records['quarter.fault']['snap'] and r['change']['target']=='quarter.csv'
        assert pre['files']['quarter.csv']==r['change']['after']!=s['files']['quarter.csv']
    else:
        base=records[name+'.fault']['snap']
        assert pre==compact(base)
        prev=logs['trip_'+name];cur=logs[p['entry']]
        assert prev['worker_pid']!=cur['worker_pid'] and prev['end_ns']<=cur['start_ns']
    same_run(pre,s,i)
    assert a['ok'] and a['value']==obj(s,'summary.json')
    assert a['action']==('completed' if name=='complete' else 'resume')
    total=audit_trace(s,jobs,diag=diag)
    if name not in ('seal','complete'):
        worker=process_fields(entries[p['entry']])
        assert sig(process_fields(obj(s,f'recovery_{tip}.json')))==sig(worker)
        assert sig(process_fields(obj(s,f'registered_{tip}.json')))==sig(worker)
        if tip==450:assert sig(process_fields(obj(s,'timing_450.json')))==sig(worker)
    if cli:assert parse(logs[p['entry']]['stdout'].splitlines()[-1])==a['value']
    else:
        expected=[['training'],['inference'],['dispatch',450,900],['dispatch',900,1800],['dispatch',1800,2700],['dispatch',2700,3600]]
        assert a['calls']==(expected if tip==450 else [])
        q=audit_query(r['q'],s,0,3600,diag)
        if not diag:assert q==without(records['control']['q']['value'],'run_id','ledger_sha256')
    if not diag:
        ctrl=records['control']['snap']
        for file in (SEG,'blocks/450.json.gz','blocks/3600.json.gz','quarter.csv','hour.csv','day.csv','month.csv'):
            assert s['files'][file]==ctrl['files'][file],file
        assert without(a['value'],'run_id')==without(obj(ctrl,'summary.json'),'run_id')
        for t in (450,3600):
            path=f'checkpoints/{t}.json'
            for field in ('thermal','running','counts','parts','sums','quarter','hour'):
                assert obj(s,path)[field]==obj(ctrl,path)[field],(path,field)
    tail=pre['files'][SEG]['bytes']-obj(s,f'checkpoints/{tip}.json')['offset']
    assert tail>=0
    if tip==450:assert tail==(10 if i=='power_tail' else 0 if name=='paused' else records['control']['snap']['files'][SEG]['bytes']-records['pause']['snap']['files'][SEG]['bytes'])
    if name in ('seal','complete'):
        assert {k:v for k,v in s['files'].items() if k in pre['files']}==pre['files']
        assert set(s['files'])-set(pre['files'])==({'complete.json'} if name=='seal' else set())
    else:
        receipt=obj(s,f'recovery_{tip}.json')
        assert receipt['truncated_bytes']==tail and receipt['run_id']==s['run_id']
        assert receipt['resume_from']==tip and receipt['resume_to']==3600 and receipt['new_integration_s']==3600-tip
        assert receipt['dispatches']==(4 if tip==450 else 0)
        if tip==3600:assert receipt['training_calls']==receipt['estimated_calls']==0
    total.update(last_cursor=tip,truncated_bytes=tail,resume_from=tip,resume_to=3600,new_integration_s=3600-tip,
        mode='complete' if name=='complete' else 'complete_seal' if name=='seal' else 'finalize' if tip==3600 else 'resume',
        control_max_error=None if diag else 0,first_difference=None,elapsed_s=(a['end']-a['start'])/1e9)
    return total


def clarify():
    path=A/'clarification.json';z=parse(path.read_bytes())
    assert sha(path)==(A/'clarification.sha256').read_text().strip()
    assert z['plan']==sha(A/'plan.json') and z['case']=='terminal.config'
    assert fp(A/'precheck/terminal.json.gz')==z['observation'] and fp(A/'precheck/terminal.json')==z['log']
    init=readobs(A/'precheck/terminal.json.gz')['actions']['terminal.config']
    assert init['attempt']==z['first'] and init['change']==z['change'] and init['pre']==init['post']
    assert read(A/'precheck/terminal.json')['end_ns']<z['created_ns']
    assert not any(k in z['observed'] for k in CASES['terminal.config']['reason'].split('|'))
    assert z['observed']==z['additional_exact_reason']==z['first']['reason']=='checkpoint mismatch inputs'
    path2=OBS/'confirm.json.gz';x=readobs(path2)
    log=parse((LOG/'confirm.json').read_bytes())
    assert log['script']==sha(N/'tests/rec_confirm.py') and log['plan']==z['plan'] and log['clarification']==sha(path)
    assert log['observation']==fp(path2) and log['implementation']==implementation()
    site=records['terminal.config']['before']
    for label in ('negative','positive'):
        wrong=label=='negative'
        v=x[label];j=log['items'][label]
        exercise(v['worker'],j['pid'],j['launcher_pid'])
        assert j['returncode']==int(wrong) and j['start_ns']>z['created_ns'] and j['end_ns']>j['start_ns']
        folder=logs['setup']['command'][-1]
        out=folder+'/repeat_'+label
        assert j['cwd']=='.' and type(j['pid']) is int and j['pid']>0 and type(j['returncode']) is int
        assert j['command']==['python','-B','-X','utf8','run.py','resume','--config',folder+'/confirm_'+label+'/C.json',
              '--hours','1','--cuts','450','--run',RUN,'--out',out,'--checkpoint',out+'/checkpoints/3600.json']
        assert j['start_ns']>=logs['terminal']['end_ns'] and j['elapsed_s']==(j['end_ns']-j['start_ns'])/1e9
        assert v['pre']==compact(site)
        valid_file_table(v['post'])
        settings=obj(site,'binding.json')['lock']['inputs']
        for field,file in [('binding','C.json'),('hardware','hosts_C.json'),('site','site_C.json')]:
            data=decoded(v['config'][file])
            clean=(N/'configs'/file).read_bytes()
            assert sha_bytes(clean)==settings[field]
            if wrong and field=='hardware':
                assert parse(data)==dict(parse(clean),limit_W=650) and fp_bytes(data)==records['terminal.config']['change']['after']
                assert sha_bytes(clean)!=sha_bytes(data)
            else:assert data==clean
        if wrong:
            assert parse(j['stderr'])['reason']==z['observed'] and parse(j['stderr'])['error']=='ValueError'
            assert compact(v['post'])==v['pre']
        else:
            assert v['post']['run_id']==v['pre']['run_id']
            audit_trace(v['post'],jobs)
            assert sig(process_fields(obj(v['post'],'recovery_3600.json')))==sig(v['worker'])
            assert obj(v['post'],'recovery_3600.json')['new_integration_s']==0
            assert parse(j['stdout'].splitlines()[-1])==obj(v['post'],'summary.json')
    return dict(clarification=sha(path),initial=z['first_result'],message=z['observed'],
                additional='inputs.hardware',negative_exit=1,positive_exit=0,new_integration_s=0,
                log=sha(LOG/'confirm.json'),observation=sha(path2))

def run():
    load()
    accepted=clarify()
    out=[];errors=[]
    for i,p in CASES.items():
        r=records[i];l=logs[p['entry']]
        try:
            if p['negative']:actual=failure(i,r,p)
            elif p['stage']=='fault':actual=fault(i,r,p)
            else:actual=positive(i,r,p)
        except Exception as ex:
            trace=traceback.format_exc()
            print('FAIL',i,trace[-700:])
            errors.append(i)
            continue
        a=r.get('attempt')
        seconds=(a['end']-a['start'])/1e9 if a is not None else l['elapsed_s']
        out.append(dict(id=i,criterion=p['criterion'],expected=p['expected'],actual=actual,negative=p['negative'],
                        entry=p['entry'],command=l['command'],exit=l['returncode'],status='PASS',
                        error=actual.get('reason',''),evidence=p['evidence'],log=p['log'],
                        sha256=l['observation']['sha256'],log_sha256=sha(LOG/(p['entry']+'.json')),
                        max_error=actual.get('max_error',0),where='actions.'+i,run_id=r['run_id'],
                        elapsed_s=seconds,pid=l['worker_pid'],stage=p['stage']))
    if errors:raise ValueError(str(len(errors))+' failures: '+str(errors))
    assert len(out)==242 and sum(p['negative'] for p in out)==198 and len(logs)==27
    return dict(status='PASS',plan=sha(A/'plan.json'),script=sha(Path(__file__)),replay=sha(N/'tests/rec_replay.py'),
                criteria=dict(Counter(r['criterion'] for r in out)),cases=out,clarification=accepted,
                interrupted=sum(p['stage']=='fault' for p in out),
                killed=sum(v['killed_pid'] is not None for v in logs.values()),commands=len(logs)+2,
                rejected=sum(p['negative'] for p in out),elapsed_s=(logs['recover']['end_ns']-logs['setup']['start_ns'])/1e9)
if __name__=='__main__':
    if not __debug__:raise RuntimeError('do not disable assertions')
    result=run()
    if sys.argv[1:]==['--record']:save(A/'check.json',result)
    elif not sys.argv[1:]:assert sig(result)==sig(parse((A/'check.json').read_bytes())),'frozen observations differ'
    else:assert sys.argv[1]=='--stage'
    print('REC',result['status'],len(result['cases']),result['criteria'],result['elapsed_s'])


