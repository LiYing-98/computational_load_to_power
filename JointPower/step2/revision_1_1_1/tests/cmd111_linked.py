"""Expected argv for inherited material beyond the 23 targeted CLI cases.
The original controls still check numerical values, run identities and per-case purpose.
"""
from cmd111 import *
def relative(p):return p.relative_to(N).as_posix()
def logpath(k):return L/(k+'.json')
def broad(prepublication=False):
    spec=plan();traces={}
    for f,h in spec['documents'].items():need(sha(N/f)==h,'CMD source version '+f)
    interp=read(logpath('damage'))['interpreter_sha256']
    def remember(name,path,m,argv,exit,kind):
        ordered(name,m['command'],argv)
        need(name not in traces and type(exit) is int,name+' duplicate or exit type')
        traces[name]=dict(scope=kind,log=relative(path),sha256=sha(path),argv=argv,exit=exit)
    def fixed_log(key,argv,rc=0,cwd=PRE,parent=None):
        f=logpath(key)
        m=read(f);script=argv[argv.index('utf8')+1]
        if script.startswith(PRE+'/'):
            scriptpath=N/script.removeprefix(cwd+'/') if key.startswith('evd11/') else N/script[len(PRE)+1:]
            process(key,m,scriptpath,argv,rc,0,cwd=cwd,interpreter=interp)
        else:
            # upstream scripts remain external. Their exact digests were saved in the protected snapshot.
            upstream=read(N/'audit/protect/before.json')['files']
            need(m['script_sha256']==upstream[script.removeprefix('ROOT/')] and m['cwd']==cwd and m['exit']==rc,key+' external version')
            need(integer(m['pid']) and integer(m['start_ns']) and m['end_ns']>m['start_ns'] and m['interpreter_sha256']==interp,key+' external launcher')
        if parent is not None:
            need(parent['start_ns']<=m['start_ns']<m['end_ns']<=parent['end_ns'] and m['pid']!=parent['pid'],key+' child lifetime')
        remember(key,f,m,argv,m['exit'],'versioned child' if parent else 'stage')
        return m
    for key,argv in fixed().items():
        if prepublication and key=='evd_check11':continue
        fixed_log(key,argv)
    # Twenty-five fault injections have their own producer PID in the temporary path.
    siblings={}
    fault_cases=read(N/'audit/faults.json')['cases']
    required={'fault_'+k for names in spec['extra']['faults'].values() for k in names}
    need(len(required)==len(fault_cases) and required=={r['id'] for r in fault_cases},'fault process membership')
    for row in fault_cases:
        key=row['id'];parent=read(logpath('faults'))
        m=fixed_log(key,declare(key),1,parent=parent)
        need(m['command']==row['command'] and parse(m['stdout'])==row['actual'] and not m['stderr'] and row['log']==sha(logpath(key)),key+' fault receipt')
        siblings.setdefault('faults',set()).add(m['launcher_pid'])
    # 74 real EVD injections plus four clean controls before and after.
    val=read(N/'audit/evd11/faults.json');par=read(logpath('evd_fault11'))
    expected={i:t for i,t in read(N/'audit/plan11/delta.json').items() if i.startswith(('EVD-05/','EVD-07/'))}
    need(set(expected)==set(val['cases']),'legacy mutation plan')
    loc=None
    for name,script,generate,rc in [
        *[(stage+'_'+entry+'_'+str(flag),entry,bool(flag),0) for stage in ['before','after'] for entry in ['corecheck','judge'] for flag in [1,0]],
        *[(i.split('/')[1],'corecheck' if i.endswith('.corecheck') else 'judge','.generate' in i,1) for i in expected]]:
        key='evd11/'+name;cwd=read(logpath(key))['cwd']
        stamp=re.fullmatch(re.escape(PRE)+r'/local/judge_([1-9]\d*)',cwd)
        if loc is None:loc=cwd
        need(stamp and loc==cwd and par['start_ns']<=int(stamp[1])<=read(logpath(key))['start_ns'],key+' temporary judge')
        argv=ISO+[cwd+'/tests/'+script+'.py']+(['--stage'] if script=='judge' else [])+(['--record'] if generate else [])
        m=fixed_log(key,argv,rc,cwd,par);siblings.setdefault('EVD',set()).add(m['launcher_pid'])
    need(all(len(v)==1 for v in siblings.values()),'legacy producer PID inconsistency')
    smoke={k:read(logpath('smoke_cli_'+k)) for k in ['inspect','resolve','simulate','resume','query']}
    demo=smoke['simulate']['command'][-1]
    match=re.fullmatch(r'local/demo_([1-9]\d*)',demo)
    need(match and int(match[1])<=smoke['simulate']['start_ns'],'smoke demo')
    demo_commands={'inspect':['inspect','--source','../../../Workload/step2/results/C_crossday'],
             'resolve':['resolve','--config','C'],
             'simulate':['simulate','--config','C','--hours','1','--cuts','450','--stop','450','--out',demo],
             'resume':['resume','--config','C','--hours','1','--cuts','450','--checkpoint',demo+'/checkpoints/450.json','--out',demo],
             'query':['query','--config','C','--out',demo,'--host','H01','--start','2027-01-01T00:00:00+08:00','--seconds','900']}
    for name,args in demo_commands.items():fixed_log('smoke_cli_'+name,PY+[PRE+'/run.py']+args)
    need(smoke['simulate']['end_ns']<=smoke['resume']['start_ns']<smoke['resume']['end_ns']<=smoke['query']['start_ns'],'smoke binding')
    # Command children of biz_run. The script paths are deliberately relative to REV.
    biz=[('inputs','old',PY+['JointPower_step2_revision_执行包/prior/pa_business/audit_binding.py','../../..']),
         *(('inputs',key,(PY if key in ['index','negative'] else ISO)+['tests/biz_'+key+'.py']) for key in ['index','recheck','queue','negative']),
         ('binding','binding',PY+['tests/biz_binding.py']),('optional','optional',PY+['tests/biz_features.py']),
         *(('expand','expand_'+c,PY+['tests/biz_expand.py','--case',c]) for c in 'CDBA'),
         *(('cross',key,ISO+['tests/biz_'+name+'.py']) for key,name in [('scopes','metered'),('offline','offline'),('assemble','check')])]
    for phase,key,want in biz:
        path=N/('audit/biz/process/'+key+'.json');m=read(path)
        parent=read(logpath('biz_'+phase))
        need(m['exit']==0 and m['cwd']=='REV' and m['script_sha256']==sha(N/want[want.index('utf8')+1]) and m['version']==parent['version'],key+' business process')
        need(integer(m['pid']) and integer(m['launcher_pid']) and integer(m['launcher_ppid']) and m['pid']!=m['launcher_pid'] and
             m['interpreter_sha256']==interp and parent['pid'] in (m['launcher_pid'],m['launcher_ppid']),key+' business PID')
        need(parent['start_ns']<=m['start_ns']<m['end_ns']<=parent['end_ns'] and m['utc_start']==m['start_ns']*1e-9 and
             m['elapsed_s']==(m['end_ns']-m['start_ns'])*1e-9,key+' business timing')
        remember('biz/'+key,path,m,want,m['exit'],'business subprocess')
    # Cross-process REC tests retain a common stage directory and independent version stamps.
    setup=read(L/'rec/setup.json')
    stage=setup['command'][-1];stamp=re.fullmatch(r'local/rec/([1-9]\d*)',stage)
    need(stamp and int(stamp[1])<=setup['start_ns'],'REC directory stamp')
    rec=read(N/'audit/rec/plan.json');jobs={}
    for item in rec['cases'].values():jobs.setdefault(item['entry'],set()).add(item['process_exit'])
    for label,exits in sorted(jobs.items()):
        path=L/('rec/'+label+'.json');m=read(path)
        if label.startswith('cli_'):
            which=label.split('_')[-1]
            tip=450 if label=='cli_block' else 3600
            sub=stage+'/cli_'+which
            want=PY+['run.py','resume','--checkpoint',sub+'/checkpoints/'+str(tip)+'.json','--config','C','--hours','1','--cuts','450','--run','compat750','--out',sub]
        else:want=PY+['tests/rec_worker.py',label,stage]
        need(integer(m['pid']) and m['cwd']=='.' and exits=={m['returncode']} and m['end_ns']>m['start_ns'] and
             m['implementation'][want[4]]==sha(N/want[4]),'REC '+label)
        remember('rec/'+label,path,m,want,m['returncode'],'REC subprocess')
    path=L/'rec/confirm.json'
    for sign,code in [('negative',1),('positive',0)]:
        record=read(path)['items'][sign];out=stage+'/repeat_'+sign
        want=PY+['run.py','resume','--config',stage+'/confirm_'+sign+'/C.json','--hours','1','--cuts','450','--run','compat750','--out',out,'--checkpoint',out+'/checkpoints/3600.json']
        need(record['returncode']==code and record['cwd']=='.' and integer(record['pid']),'REC confirmation')
        remember('rec/confirm/'+sign,path,record,want,record['returncode'],'REC diagnostic')
    # Ancillary driver logs have no weight as a substitute for absent live calls.
    oldkit='JointPower_step2_revision_执行包'
    kit11='JointPower_step2_revision_1_1_执行包'
    base='ROOT/JointPower/step2'
    prior='ROOT/JointPower/step1/revision_1_3_2'
    target=PRE+'/audit/choices'
    parents={
        'jp132_check_files':(ISO+[prior+'/check_files.py'],'ROOT'),
        'jp132_independent':(ISO+[prior+'/independent.py'],'ROOT'),
        'jp132_live':(PY+[prior+'/task/run_checks.py','--phase','target','--repo','.','--actual',prior+'/results','--out',PRE+'/audit/baseline/external'],'ROOT'),
        'kit':(ISO+[PRE+'/'+oldkit+'/verify_kit.py'],PRE),
        'host_layers':(PY+[PRE+'/tests/host_choices.py','--out',target,'--phase','layers'],PRE),
        'host_bindings':(PY+[PRE+'/tests/host_choices.py','--out',target,'--phase','rest'],PRE),
        'host_panels':(PY+[PRE+'/tests/host_panels.py','--out',PRE+'/audit/host/panels','--phase','all'],PRE),
        'cpu11':(ISO+[PRE+'/'+kit11+'/controls/check_cpu.py',PRE],PRE),
        'partial11':(ISO+[PRE+'/'+kit11+'/controls/check_partial.py',PRE+'/audit/partial_windows.json'],PRE),
        'physical11':(ISO+[PRE+'/'+kit11+'/controls/compare_physical.py','--base',base+'/revision','--candidate',PRE],PRE),
    }
    parents.update({
        'kit11':(ISO+[PRE+'/'+kit11+'/verify_kit.py'],PRE),
        'self_cpu':(ISO+[PRE+'/'+kit11+'/controls/check_cpu.py',base+'/revision','--self-test'],PRE),
        'self_partial':(ISO+[PRE+'/'+kit11+'/controls/check_partial.py','--self-test'],PRE),
        'partial_self':(ISO+[PRE+'/'+oldkit+'/controls/check_partial.py','--self-test'],PRE),
        'prior_trace':(ISO+[PRE+'/'+oldkit+'/prior/energy/trace_guard.py','ROOT'],PRE),
        'prior_matrix':(ISO+[PRE+'/'+oldkit+'/prior/energy/matrix_guard.py',base],PRE+'/local'),
        'host_old_host_controls':(PY+[PRE+'/'+oldkit+'/prior/pa_host/host_controls.py','ROOT'],PRE),
        'host_old_profile_entry':(PY+[PRE+'/'+oldkit+'/prior/pa_core/profile_entry.py','ROOT'],PRE),
        'host_old_stress_replay':(PY+[PRE+'/'+oldkit+'/prior/pa_core/stress_replay.py',base],PRE),
        'host_offline':(ISO+[PRE+'/tests/host_offline.py'],PRE),
        'cross':(PY+[PRE+'/tests/cross.py',PRE+'/audit/cross'],PRE),
        'site_build':(ISO+[PRE+'/tests/site_verify.py','--record'],PRE),
        'site_verify':(ISO+[PRE+'/tests/site_verify.py'],PRE),
        'old_evidence':(ISO+[PRE+'/tests/evidence.py','--old'],PRE),
        'path_build':(ISO+[PRE+'/tests/path_check11.py','--record'],PRE),
        'reg_base':(ISO+[PRE+'/tests/reg_baseline11.py','--record'],PRE),
        'single_C':(ISO+[PRE+'/'+kit11+'/controls/compare_physical.py','--base',base+'/revision','--candidate',PRE,'--one','C/compat750'],PRE)
    })
    for name in ['C','D']:
        for profile in ['compat750','rated']:
            parents['kit_'+name+'_'+profile]=(ISO+[PRE+'/'+oldkit+'/controls/check_runs.py','--original',base,'--runs',PRE+'/results','--one',name+'/'+profile],PRE)
    for key,(argv,cwd) in parents.items():fixed_log(key,argv,cwd=cwd)
    for path in ['prior/pa_site/probe_site.py','prior/energy/probe_missing.py']:
        key='old_'+Path(path).stem
        f=N/('audit/site/'+key+'.json');m=read(f)
        argv=['-B','-X','utf8','KIT/'+path,'../../..']
        need(m['exit']==0 and m['script']==path and m['sha256']==sha(N/oldkit/path) and m['stdout'],key+' version or output')
        remember('site/'+key,f,dict(command=m['args']),argv,m['exit'],'site historical probe')
    return traces

