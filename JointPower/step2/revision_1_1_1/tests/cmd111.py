"""CMD-111. Input-side process evidence gate. Does not use generated acceptance tables."""
from evidence import N,sha,need,read,rows
import csv,sys,re,hashlib,json,math,datetime,functools,gzip
from pathlib import Path
P=N/'audit/plan_cmd111.json'
LOCK='39de2c211041a6e3c71a35ce54de7ad6c4346eec27f338a0a0163f823dae0230'
PRE='ROOT/JointPower/step2/revision_1_1_1'
L=N/'logs'
GOOD=N/'results/C/compat750'
PY=['python','-B','-X','utf8']
ISO=['python','-I','-S','-B','-X','utf8']
K=N/'JointPower_step2_revision_1_1_1_执行包'
def plan():
    need(sha(P)==LOCK,'CMD-01 changed preregistration')
    return read(P)
def unique(pairs):
    need(len(pairs)==len(dict(pairs)),'duplicate JSON error member')
    return dict(pairs)
def parse(txt):
    return json.loads(txt,object_pairs_hook=unique)
def integer(x):return type(x) is int and x>0
def ordered(who,actual,expected):
    need(type(actual) is list,who+' argv type')
    for j in range(max(len(actual),len(expected))):
        a=actual[j] if j<len(actual) else None
        b=expected[j] if j<len(expected) else None
        hint=' '+expected[j-1] if 0<j<len(expected) and expected[j-1].startswith('--') else ''
        need(type(a) is str and a==b,f'{who} argv[{j}]{hint} expected {b!r}, observed {a!r}')
def process(who,m,script,want,rc,earliest,cwd=PRE,interpreter=None):
    need(type(m['exit']) is int and m['exit']==rc,who+' command exit expected '+str(rc)+' observed '+repr(m['exit']))
    need(m['cwd']==cwd,who+' cwd')
    need(m['version']=='3.12.14',who+' version')
    need(integer(m['pid']) and integer(m['launcher_pid']) and m['launcher_pid']!=m['pid'],who+' pid')
    if interpreter is not None:need(m['interpreter_sha256']==interpreter,who+' interpreter')
    need(re.fullmatch(r'[a-f0-9]{64}',m['interpreter_sha256']) is not None,who+' interpreter digest')
    need(m['script_sha256']==sha(script),who+' script version')
    st=m['start_ns'];en=m['end_ns']
    need(integer(st) and integer(en) and earliest<st<en and type(m['elapsed']) in (int,float) and m['elapsed']>0 and
         abs((en-st)*1e-9-m['elapsed'])<1,who+' process time')
    need(abs(datetime.datetime.fromisoformat(m['time']).timestamp()-en*1e-9)<1,who+' time label')
    need(type(m['stdout']) is str and type(m['stderr']) is str,who+' streams')
    ordered(who,m['command'],want)
    return m
def launch():
    parent=read(L/'damage.json')
    marker=[line[len('CMD111 '):] for line in parent['stdout'].splitlines() if line.startswith('CMD111 ')]
    need(len(marker)==1,'damage launcher metadata')
    return parent,parse(marker[0])
def check_output(key,r,m,spec,recorded):
    msg=m['stderr']
    need(not m['stdout'] and msg.strip(),key+' streams')
    if spec['expected_error_stage']=='argparse':
        lines=msg.splitlines()
        tail=spec['expected_reason']+(': --hours 1' if key=='option_cli_2' else '')
        need(lines and lines[0].startswith('usage: run.py ') and lines[-1]=='run.py: error: '+tail and
             'Traceback' not in msg and all('error:' not in line for line in lines[:-1]),key+' parser stage or reason')
    else:
        err=parse(msg)
        reason=err.pop('reason')
        need(err==dict(status='FAIL',command=spec['argv_ordered'][5],config=spec['config'],error=spec['expected_error']),key+' application error type or command')
        why=spec['expected_reason']
        if why.startswith('integrity '):
            f=spec['subject']; good=sha(GOOD/f)
            need(recorded['file']==f and recorded['pristine']==good and type(recorded['altered']) is str and
                 re.fullmatch('[0-9a-f]{64}',recorded['altered']) and recorded['altered']!=good and
                 reason==why+' expected '+good+' found '+recorded['altered'],key+' file or digest diagnostic')
        else:
            if key.startswith('query_'):
                f=spec['subject']
                need(recorded['file']==f and recorded['pristine']==sha(GOOD/f) and recorded['altered'] is None,key+' missing file diagnostic')
            need(reason in ([why,why+' or omitted'] if key=='option_cli_3' else [why]),key+' reason expected '+why+' observed '+repr(reason))
    need(r['criterion']==spec['criterion'] and r['negative'] is True and r['status']=='PASS' and r['expected']==spec['expected_reason'] and
         type(r['exit']) is int and r['exit']==m['exit'] and r['actual']==msg,key+' linked trace case')
def check_cmd():
    locked=plan(); specs=locked['commands']; parent,info=launch()
    process('damage',parent,N/'tests/damage.py',specs['query_cli_0']['parent_command_template'],0,locked['planned_ns'])
    worker=info['worker'];stamp=info['created_ns'];core=PRE+'/local/core_'+str(stamp)
    need(integer(worker) and integer(info['ppid']) and (parent['pid']==worker and info['ppid']==parent['launcher_pid'] or
        parent['pid']==info['ppid'] and parent['pid']!=worker),'damage worker or launcher')
    need(integer(stamp) and parent['start_ns']<stamp<parent['end_ns'] and info['root']==core and info['plan']==LOCK and
        info['interpreter']==parent['interpreter_sha256'] and info['script']==parent['script_sha256'],'damage temp directory producer')
    ids=[line for line in parent['stdout'].splitlines() if re.fullmatch(r'(?:query|option)_cli_[0-9]+',line)]
    need(ids==list(specs) and not parent['stderr'],'damage invocation order or error output')
    trace={}
    for r in read(N/'audit/core/trace_cases.json'):
        name=r['id']
        need(name not in trace,'duplicate '+name)
        trace[name]=r
    need({key for key in trace if '_cli_' in key}==set(specs),'missing or unexpected CLI IDs '+str(sorted(set(specs)-set(trace))))
    need(set(info['receipts'])==set(specs),'damage receipt membership')
    end=stamp
    commands={}
    for key,spec in specs.items():
        uid=spec['criterion']+'/core.'+key
        path=L/(key+'.json')
        m=read(path)
        want=[s.replace('{core}',core) for s in spec['argv_ordered']]
        process(uid,m,N/'run.py',want,spec['expected_target_exit'],locked['planned_ns'],interpreter=parent['interpreter_sha256'])
        need(m['launcher_pid']==worker and m['pid']!=parent['pid'],uid+' launcher mismatch')
        need(end<=m['start_ns']<m['end_ns']<=parent['end_ns'],uid+' process time or order')
        end=m['end_ns']
        receipt=info['receipts'][key]
        check_output(key,trace[key],m,spec,receipt)
        # Last by design. Report an argument or diagnostic contradiction before a byte discrepancy.
        need(receipt['sha256']==sha(path) and receipt['target_pid']==m['pid'] and type(receipt['target_pid']) is int,uid+' generated log mismatch')
        commands[key]=want
    return commands
def campaign():
    t=plan();src=t['extra']['sources']
    # All 16 schedules and all real resume invocations. Neither end points nor flags come from logs.
    result={}
    def add(c,k,hours,cuts,sub='results',cache=True,detail=False):
        name=sub.split('/')[-1]+'_'+c+'_'+k
        cfg=c+('_rated' if k.startswith('rated') else '')
        out=PRE+'/'+sub+'/'+c+'/'+k
        opts=['--config',cfg,'--out',out,'--source','ROOT/Workload/step2/results/'+src[c],'--run',k,'--hours',hours]
        if k.startswith('stress_'):opts+=['--stress',k.split('_')[1][:-3]]
        if cuts:opts+=['--cuts',*cuts]
        if cache:opts+=['--cache',PRE+'/local/index']
        if detail:opts+=['--emit-host-power']
        for j,tip in enumerate((cuts if k.endswith('_resume') else [])+[None]):
            mode=['resume','--checkpoint',out+'/checkpoints/'+cuts[j-1]+'.json'] if j else ['simulate']
            result[name+'_'+str(j)]=PY+[PRE+'/run.py',*mode,*opts]+(['--stop',tip] if tip else [])
    for row in rows(K/'reference/tracks.csv'):
        add(row['case'],row['track'],row['hours'],row['cut_seconds'].split('|') if row['cut_seconds'] else [])
    cuts='86400 104476 104477 104478 172800 212571 212572 212573'.split()
    for k in ['irregular','irregular_resume']:add('C',k,'72',cuts,'audit/state',k.endswith('resume'),True)
    add('C','step1align','72','86391 86413 104476 104477 104478 172799 212571 212572 212573'.split(),'audit/state')
    return result

@functools.lru_cache(maxsize=1)
def fixed():
    # Source contracts: series.go, annual.execute, runner.baseline, host_run.main and the published CLI.
    scripts={}
    def register(key,target,*args,offline=False):
        need(key not in scripts,'duplicate command declaration '+key)
        scripts[key]=(ISO if offline else PY)+[PRE+'/'+target,*args]
    for name in 'site_api site_fields site_partial site_shortage site_old migration host_parameters path11 par_live'.split():
        register(name,'tests/'+name+'.py')
    for name in 'api:options core_one:core damage:damage small_trace:check_queries trace_all:check_queries protect11:lockbase'.split():
        key,target=name.split(':')
        args=dict(core_one=['user','isolation'],damage=['resume','trace'],small_trace=['small'],trace_all=['all']).get(key,[])
        register(key,'tests/'+target+'.py',*args)
    for name in 'biz_inputs biz_binding biz_optional biz_cross biz_expand'.split():
        register(name,'tests/biz_run.py',name.split('_')[1])
    register('preflight11','review/archive.py')
    for item in ['inventory_build:inventory_guard --record','inventory_verify:inventory_guard','inventory_sources:inventory_sources',
                 'par_verify:par_check','rec_check:rec_check','path_check:path_check11','reg11:reg11 --record',
                 'evd_fault11:evd_fault11','evd_check11:evd_check11 --record','effects:effects --record','faults:faults --record',
                 'compare_full:compare --record','state_verify:compare --state --record','corecheck:corecheck --record']:
        pair,*args=item.split();label,name=pair.split(':');register(label,'tests/'+name+'.py',*args,offline=True)
    tools='JointPower_step2_revision_执行包/'
    for name in ['choices','panels']:
        path='audit/choices' if name=='choices' else 'audit/host/panels'
        register('host_'+name+'_check','tests/host_'+name+'_check.py','--out',PRE+'/'+path,'--write',offline=True)
    register('coverage',tools+'controls/check_coverage.py',PRE,offline=True)
    register('site_control',tools+'controls/check_partial.py',PRE+'/audit/partial_windows.json',offline=True)
    register('baseline_arithmetic',tools+'controls/check_runs.py','--original','ROOT/JointPower/step2','--baseline-test',offline=True)
    register('kit_full',tools+'controls/check_runs.py','--original','ROOT/JointPower/step2','--runs',PRE+'/results',offline=True)
    for code,source in plan()['extra']['sources'].items():
        register('inputs_'+code,tools+'prior/step2_task/controls/check_inputs.py','--case',code,'--source','ROOT/Workload/step2/results/'+source,offline=True)
    for row in rows(K/'reference/tracks.csv'):
        c=row['case'];t=row['track'];k=c+'_'+t
        register('independent_'+k,'verify.py',c+'/'+t,'--record',offline=True)
        if c!='D':register('old_check_'+k,tools+'prior/step2_task/controls/check_results.py','--case',c,'--export',
            PRE+'/results/'+c+'/'+t,'--audit','ROOT/Workload/step2/audit/'+plan()['extra']['sources'][c],offline=True)
    scripts.update(campaign())
    return scripts
def declare(key):
    if key in fixed():return fixed()[key]
    spec=plan()
    if key in spec['commands']:
        _,marker=launch()
        return [s.replace('{core}',marker['root']) for s in spec['commands'][key]['argv_ordered']]
    for group,names in spec['extra']['faults'].items():
        for name in names:
            if key!='fault_'+name:continue
            script='tests/evidence.py'
            ext=dict(J10='gz',J01='log',quarter='csv',hour='csv').get(group,'json')
            child=read(L/(key+'.json'));parent=read(L/'faults.json')
            pid=child['launcher_pid']
            need(integer(pid) and parent['start_ns']<=child['start_ns']<child['end_ns']<=parent['end_ns'],key+' child time or pid')
            return ISO+[PRE+'/'+script,group,PRE+'/local/faults_'+str(pid)+'/'+name+'.'+ext]
    raise ValueError(key+' no approved command')
def declared(key):
    argv=declare(key)
    idx=argv.index('utf8')+1
    return argv[idx].removeprefix(PRE+'/'),argv[idx+1:]

