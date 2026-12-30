"""Boundary verifier. Pure stdlib. Does not import any joint or professional module."""
import argparse
from collections import defaultdict
from datetime import datetime
from hashlib import sha256
import json
from math import isclose,isfinite
from pathlib import Path

def require(ok,key):
    if not ok: raise ValueError(key)

def read(p):
    def unique(kv):
        require(len(kv)==len(dict(kv)),'duplicate key '+p.name)
        return dict(kv)
    def bad(x): raise ValueError('invalid number '+x)
    return json.loads(p.read_text(encoding='utf-8-sig'),object_pairs_hook=unique,parse_constant=bad)

def sha(p):
    return sha256(p.read_bytes()).hexdigest()

def signature(obj):
    return sha256(json.dumps(obj,sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()

def dt(a,b):
    return (datetime.fromisoformat(b)-datetime.fromisoformat(a)).total_seconds()

def physical(x,y):
    """Three independent placements from bindings, schedule, and metering. No sets until uniqueness."""
    c,s=x['config'],x['schedule']
    start,end=y['start'],y['end']
    require(start<end and dt(start,end)==y['duration_s'],'business duration')
    def active(rows):
        for row in rows:
            require(not any(start<row[k]<end for k in ('start','end')),'change inside segment')
            if row['start']<=start<row['end']: yield row
    def add(out,key,slots):
        require(key not in out and slots,'missing or duplicate allocation '+key)
        out[key]=sorted(slots)
    registered,executed,metered={},{},{}
    for name,rows in c['bindings'].items():
        for row in active(rows): add(registered,name,row['slots'])
    for task in active(s['jobs']):
        require(len(task['slots'])==task['N'],'job card count')
        add(executed,'job/'+task['job_id'],task['slots'])
    for row in active(s['loads']):
        for name,slots in row['instances'].items():
            add(executed,'instance/'+name,slots)
    for task in y['training']:
        slots=[[h,r['slot']] for h,part in task['hosts'].items() for r in part['cards']]
        require(task['N']==len(slots),'metered job count')
        require(task['age_s']==dt(task['actual_start'],start),'job age')
        add(metered,'job/'+task['job_id'],slots)
    for item in y['inference']: add(metered,'instance/'+item['instance_id'],item['slots'])
    under_host=defaultdict(list)
    states={r['host_id']:r['state'] for r in active(s['states'])}
    require(set(c['hosts'])==set(states)=={h['host_id'] for h in y['hosts']},'missing hosts')
    bare=sorted((r['host_id'],r['slot'],r.get('state','bare')) for r in active(s['bare']))
    actual=[]
    for host in y['hosts']:
        h=host['host_id']
        require(host['state']==states[h],'host mode')
        actual.extend((h,i,mode) for i,mode in host['bare_slots'])
        for rec in host['allocation']:
            key='job/'+rec['job_id'] if 'job_id' in rec else 'instance/'+rec['instance_id']
            under_host[key].extend([h,i] for i in rec['slots'])
    require(bare==sorted(actual),'non-run card coverage')
    placed={key:sorted(slots) for key,slots in under_host.items()}
    require(registered==executed==metered==placed,'registration/execution/model/host mismatch')
    for mapping in (registered,executed,metered,placed):
        slots=[(h,i) for entries in mapping.values() for h,i in entries]+[(h,i) for h,i,v in bare]
        require(len(slots)==len(set(slots)),'duplicate physical slot')
        require(all(type(i) is int and 0<=i<c['hosts'][h]['cards'] for h,i in slots),'slot range/type')
        require(set(slots)=={(h,i) for h,mode in states.items() if mode in ('training','inference')
                            for i in range(c['hosts'][h]['cards'])},'missing device')
    reg=y['layout']
    require(reg['registered_sha256']==reg['executed_sha256']==signature(registered),'layout fingerprint')
    require(reg['conflicts']==0 and reg['objects']==len(registered)
            and reg['active_slots']==sum(map(len,executed.values())),'layout counts')

def case_keys(rows,expected):
    idx={r['case']:r for r in rows}
    require(len(rows)==len(idx)==len(expected)==98 and set(idx)==set(expected),'duplicate or different case IDs')
    return idx

def audit_original(out):
    rows=[]
    ids=read(out/'evidence/joint/index.json')
    cases=case_keys([dict(case=p.stem,path=p) for p in (out/'cases').glob('*.json')],ids)
    require({p.name for p in (out/'results').iterdir() if p.is_dir()}==set(ids),'unexpected results ID')
    for code in sorted(cases):
        p=cases[code]['path']
        x=read(p)
        parts=read(out/'results'/p.stem/'segments.json')
        cursor=x['schedule']['start']
        for y in parts:
            require(y['start']==cursor,'report gap '+p.stem)
            physical(x,y)
            cursor=y['end']
        require(cursor==x['schedule']['end'],'missing final interval')
        rows.append(dict(case=p.stem,segments=len(parts),conflicts=0,
                         objects=sum(y['layout']['objects'] for y in parts),
                         slot_segments=sum(y['layout']['active_slots'] for y in parts)))
    require(sum(y['segments'] for y in rows)==1445,'original segment count')
    return rows

def check(out,smoke):
    dst=out/'evidence/boundary'
    base=out/'boundary'
    specs=read(base/'expectations.json')
    criteria={a['id']:a for a in specs}
    require(len(criteria)==len(specs)==30,'expected cases')
    for k in ['C08','C16','J24','J30','D07_full','D07_head']:
        criteria[k]=dict(expected='complete')
    criteria['C15']=dict(expected='partial',center_kWh=None,train_cpu_kWh=None)
    for k in ('C09','C10','C11','C12','C13','C14','C17'):
        criteria[k]=dict(expected='reject_cp')
    for k in ('J17','J18','J19','J20','J21','J22','J23','J25','J26','J27','J28','J29','J31'):
        criteria[k]=dict(expected='reject_layout')
    for k in ('D04','D05','D06','D08','D09','D10','D11','D12','D14','D15','D16'):
        criteria[k]=dict(expected='reject_resume')
    for k in ('D07_tail','D13'):
        criteria[k]=dict(expected='resume')
    expected_old={'legacy_'+k for k in ('train24x8','shared','J01','J03','C01','D01_head')}
    sealed=read(dst/'sealed.json')
    require({f.name:sha(f) for f in (dst/'observed').glob('*.json')}==sealed,'unsealed observations')
    observations={p.stem:read(p) for p in (dst/'observed').glob('*.json')}
    require(set(observations)==set(criteria)|expected_old,'missing or extra observation')
    def result(key): return observations[key]['result']
    for k in expected_old:
        src=base/'inputs'/k.removeprefix('legacy_')
        if not src.with_suffix('.json').is_file(): src=dst/'inputs'/k
        require(observations[k]['input_sha256']==sha(src.with_suffix('.json')) and
                observations[k]['model']=='JP-1.2' and observations[k]['status']=='accepted',k)
    checks=[]
    legacy={}
    for k,expected in [('train24x8',5.042299),('J01',.610623),('shared',1.598891),('J03',.787994)]:
        y=result('legacy_'+k)
        z=legacy[k]=dict(center_kWh=y['summary']['center_kWh'],coverage=y['summary']['coverage'],
                         layout=y['validation']['physical_layout_valid'])
        require(abs(z['center_kWh']-expected)<.00000051 and z['layout'] and z['coverage']==1,'legacy '+k)
    legacy['C01_adopted_Cp_W']=result('legacy_C01')['segments'][0]['hosts'][0]['C_W']
    require(legacy['C01_adopted_Cp_W']==200,'old host conflict')
    reasons={
        'J01':'job/task registered_only','J03':'instance/i1 registered_only','J06':'job/task registered_only',
        'J07':'overlapping identity','J08':'job/task registered_only=[]','J09':'host/slot',
        'J11':'slot collision','J12':'missing_host','J13':'host/slot','J15':'instance/i2 registered_only',
        'J16':'instance/i1 registered_only','J17':'overlapping identity','J18':'slot collision',
        'J19':'host/slot','J20':'invalid object','J21':'host/slot','J22':'instance/i1 registered_only=[]',
        'J23':'slot collision','J25':'instance/i1 registered_only=[]','J26':'state collision','J27':'host/slot',
        'J28':'load overlap','J29':'inventory mismatch','J31':'slot collision',
        'C01':'job direct Cp_W conflict','C03':'B conflicts with split','C09':'override_job_cpu',
        'C10':'job direct Cp_W conflict','C11':'override_job_cpu','C12':'override_job_cpu',
        'C13':'invalid override_job_cpu','C14':'Rp and borrow','C17':'B conflicts with split',
        'D03':'job/task registered_only','D04':'retain original allocation intervals',
        'D05':'retain original allocation intervals','D06':'checkpoint time/site/version',
        'D08':'checkpoint time/site/version','D09':'checkpoint time/site/version',
        'D10':'checkpoint time/site/version','D11':'checkpoint thermal continuity',
        'D12':'checkpoint job/instance identity','D14':'checkpoint time/site/version',
        'D15':'checkpoint job/instance identity','D16':'checkpoint time/site/version'}
    for k,rule in sorted(criteria.items()):
        src=base/'inputs'/(k+'.json')
        if not src.is_file(): src=dst/'inputs'/(k+'.json')
        x=read(src)
        obs=observations[k]
        kind=rule['expected']
        row=dict(test=k,scope={'J':'R09','C':'R10','D':'R11'}[k[0]],expected=kind,
                 actual=obs['status'],max_abs_diff=0.,status='FAIL')
        checks.append(row)
        def near(actual,expected,field):
            if expected is None:
                require(actual is None,field+' expected null')
            else:
                require(type(actual) in (float,int) and isfinite(actual) and
                        isclose(actual,expected,abs_tol=1e-6,rel_tol=1e-9),str((field,actual,expected)))
                row['max_abs_diff']=max(row['max_abs_diff'],abs(actual-expected))
        try:
            require(obs['model']=='JP-1.3.2','wrong model')
            require(obs['input_sha256']==sha(src)==rule.get('input_sha256',sha(src)),'input changed')
            if obs['checkpoint_from'] is not None and obs['phase']=='resume':
                src_cp=dst/'checkpoints'/(obs['checkpoint_from']+'.json')
                require(obs['checkpoint_sha256']==sha(src_cp),'checkpoint changed')
                if obs['checkpoint_from']!='D11_modified':
                    orig=observations[obs['checkpoint_from']]
                    require(orig['process']=='issuer' and obs['process']=='resume_child' and read(src_cp)==orig['result']['checkpoint'],'no disk handoff')
            if kind.startswith('reject'):
                require(obs['status']=='rejected' and reasons[k] in obs.get('error',''),str(obs.get('error')))
                phase='resume' if k in ('D06','D08','D09','D10','D11','D12','D14','D15','D16') else 'validate'
                require(obs['phase']==phase and 'result' not in obs,'rejected too late')
                row['diagnostic']=obs['error']
                if 'error_interval' in rule or k=='J25':
                    a,b=rule.get('error_interval',('2026-02-01T10:05:17+08:00','2026-02-01T10:05:18+08:00'))
                    require('['+a+','+b+')' in obs['error'],'wrong error interval')
                if k in ('J09','J19','J27'):require('False' in obs['error'],'lost boolean type')
            else:
                require(obs['status']=='accepted',str(obs.get('error')))
                y=obs['result']
                s=y['summary']
                if kind=='partial':
                    require(s['center_kWh'] is None and s['coverage']==0,'not partial')
                else:
                    require(s['center_kWh'] is not None and s['coverage']==1,'incomplete')
                for f,v in rule.items():
                    if f.endswith('_kWh') or f=='coverage':near(s[f],v,f)
                for z in y['segments']:physical(x,z)
                first=y['segments'][0]
                if k=='J05':
                    r,=first['inference']
                    require(r['rho']==rule['rho'] and r['k_raw']>0 and r['used_W']>0 and
                            len(first['inference'])==rule['instances'] and not r['cache_hit'],'missing zero demand call')
                if k=='J24':
                    r,=[r for r in first['inference'] if r['instance_id']=='i2']
                    require('weights' not in r and len(r['card_meter'])==4,'retired weight')
                    for slot,v in zip(r['slots'],r['card_meter'],strict=True):
                        hw=x['config']['hosts'][slot[0]]
                        lim=hw.get('limit_W')
                        if isinstance(lim,list):lim=lim[slot[1]]
                        require((slot[0],slot[1],lim or hw['gpu_tdp_W'])==(v['host_id'],v['slot'],v['limit_W']),'real slot')
                        near(v['used_W'],r['precap_W']/4,'card W')
                    near(r['used_W'],2843.4266859319714,'real cross host')
                    for a in first['hosts']:
                        pair,=[j for j in a['allocation'] if j['instance_id']=='i2']
                        near(pair['W'],r['used_W']/2,'two physical cards')
                if k=='J30':near(s['server_kWh'],result('J05')['summary']['server_kWh'],'split registration')
                if k.startswith('C'):
                    h,=first['hosts']
                    trace=h['cpu_resolution']
                    require(len(trace['jobs'])==len(first['training']) and all(j['disposition'] for j in trace['jobs']),
                            'missing candidates')
                    require(trace['adopted_Cp_W']==h['C_W'],'host Cp audit')
                    if k in ('C04','C07'):
                        require(h['C_W'] is None and h['R_W'] is None and h['B_W']==350,'component double counting')
                    if k in ('C06','C15'):
                        require(trace['rule']=='unresolved' and s['train_gpu_kWh']>0,'missing GPU or hidden merge')
                    if k=='C05':
                        require(trace['rule']=='explicit_host_merge' and trace['basis'] and h['C_W']==240,'host merge')
                    if k=='C08':
                        require(trace['rule']=='authorized_host_override' and trace['jobs'][0]['Cp_W']==500 and
                                trace['basis']==x['config']['hosts']['0']['power']['override_job_cpu_basis'] and
                                h['C_W']==200 and not trace['jobs'][0]['adopted'],'job override provenance')
                    if k in ('C08','C16'):
                        near(s['server_kWh'],result('C02')['summary']['server_kWh'],'adopt once')
                if kind=='resume':
                    key='D01' if k=='D13' else k[:3]
                    ref=result(key+'_full')
                    head=result(key+'_head')
                    require(obs['phase']=='resume' and y['previous_segments']==len(head['segments']),'missing resume')
                    for field in ('summary','quarter','hour','training_stats','checkpoint'):
                        require(ref[field]==y[field],'resume drift '+field)
                    def trajectory(rows):
                        # Predictions must match including accepted vectors, model IDs and original raw k.
                        # A restarted process cannot inherit a process-local lookup hit.
                        return [dict(r,inference=[{k:v for k,v in rec.items() if k!='cache_hit'}
                                     for rec in r['inference']]) for r in rows]
                    require(trajectory(head['segments']+y['segments'])==trajectory(ref['segments']),'trajectory drift')
                    for first_row,last_row in zip(ref['segments'],head['segments']+y['segments'],strict=True):
                        for field in ('start','end','duration_s','power_kW','training','hosts','facility','layout'):
                            require(first_row[field]==last_row[field],'resume drift '+field)
                    if key!='D07':
                        active,=head['checkpoint']['running']['jobs']
                        require(active['age_s']==(317 if key=='D02' else 450),'age')
                        if key=='D02':require(active['slots']==[['T',4],['T',5],['T',6]],'checkpoint lost handover')
                    row['coverage_s']=s['duration_s']
                    row['distinct_process']=True
            row['status']='PASS'
        except (ValueError,KeyError,TypeError,IndexError) as e:
            row['error']=str(e)
    original=[] if smoke else audit_original(out)
    result_doc=dict(legacy=legacy,tests=checks,original=original,smoke=smoke)
    for name in ('R09','R10','R11'):
        tests=[r for r in checks if r['scope']==name]
        failed=sum(r['status']=='FAIL' for r in tests)
        n=len(tests)+(sum(x['segments'] for x in original) if name=='R09' else 0)
        result_doc[name]=dict(status='FAIL' if failed else 'PASS',tested=n,passed=n-failed,
                              expected_rejections=sum(r['expected'].startswith('reject') for r in tests),
                              failed=failed,not_run=0,max_abs_diff=max(r['max_abs_diff'] for r in tests))
        print(name,result_doc[name])
    for err in checks:
        if err['status']=='FAIL': print(err)
    return result_doc

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--smoke',action='store_true',help='Development only. Skip comparison against 98 original cases.')
    parser.add_argument('--offline',action='store_true',help='Require an exact match to sealed diagnostic output.')
    args=parser.parse_args()
    out=args.out.resolve()
    result_doc=check(out,args.smoke)
    path=out/'evidence/boundary'/('smoke.json' if args.smoke else 'check.json')
    if args.offline:
        saved=read(path)
        ids=read(out/'evidence/joint/index.json')
        for doc in (saved,result_doc):
            if not args.smoke: doc['original']=case_keys(doc['original'],ids)
        require(saved==result_doc,'unexpected summary drift')
    else:
        require(out.is_relative_to(Path(__file__).resolve().parents[1]),'outputs outside JP13')
        path.write_text(json.dumps(result_doc,ensure_ascii=False,allow_nan=False,indent=1)+'\n',encoding='utf-8')
    require(all(r['status']=='PASS' for r in result_doc['tests']),'boundary mismatch')

