"""Live run audit, with checkpointed independent integrations. No models are imported.
Run after tracks_run.py has started or finished. Per-track inference and comparison
results are not inferred from the parent process exit code.
"""
import argparse,csv,gzip,hashlib,json,os,sys,time,platform
from pathlib import Path
from collections import Counter
from tracks_history import sha,read,REV
from tracks_run import put
from tracks_integration import integrate,csvrows,Errors,demand
SIX='quarter.csv hour.csv day.csv month.csv segments.csv.gz training.json'.split()
HISTORY=('independent','reference','locked111')
STATE='JP2R-state-4'
PASS,FAIL,BLOCKED,NR='PASS','FAIL','BLOCKED','NOT_RUN'

def table(file,rows):
    file.parent.mkdir(exist_ok=True,parents=True)
    tmp=file.with_suffix('.part')
    with tmp.open('w',encoding='utf-8-sig',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        wr.writeheader();wr.writerows(rows)
    tmp.replace(file)

def gzjson(file):
    with gzip.open(file,'rt',encoding='utf8') as f:
        return json.load(f)

def passed(cond):
    return PASS if cond else FAIL

def status(values):
    for v in (FAIL,BLOCKED,NR):
        if v in values:
            return v
    return PASS

def compact_log(path):
    log=read(path)
    return {**{k:v for k,v in log.items() if k not in ('stdout','stderr')},'log_sha256':sha(path),
            'stdout_sha256':hashlib.sha256(log['stdout'].encode('utf8')).hexdigest(),
            'stderr_sha256':hashlib.sha256(log['stderr'].encode('utf8')).hexdigest()}

def historical(d,tags,finished):
    report={};results={k:{} for k in tags}
    for label in HISTORY:
        f=d/(label+'.json')
        default=BLOCKED if finished else NR
        data={'status':default}
        if f.is_file():
            p=read(f);data.update(compact_log(f))
            data['status']=FAIL
            names=set()
            if p['exit']==0:
                parsed=json.loads(p['stdout'])
                report_rows=parsed.get('comparisons',parsed.get('checked',[]))
                names={r['track'] for r in report_rows}
                if parsed['status']==PASS and len(report_rows)==16 and names==set(tags):
                    data.update(status=PASS,tracks=sorted(names))
            elif 'FileNotFoundError' in p['stderr'] or 'No such file' in p['stderr']:
                data['status']=BLOCKED
        report[label]=data
        for tag in tags:
            results[tag][label]=data['status']
    return report,results

def clean_lock(record):
    return {k:v for k,v in record.items() if k!='id'}

def ids(folder,old,plan,models):
    s=read(folder/'summary.json')
    b=read(folder/'binding.json')
    src=read(folder/'input.json')
    baseline=read(old/'input.json')
    original=read(old/'binding.json')
    key=b['lock']
    demand(key['id']==s['run_id']!=original['lock']['id'],'run_id')
    demand(key['history']==src['fingerprint']==baseline['fingerprint'],'business fingerprint')
    demand(src['manifest']==baseline['manifest'] and src['files']==baseline['files'],'business files')
    demand(clean_lock(key)==clean_lock(original['lock']),'input or prediction identity')
    demand(b['dependencies']==original['dependencies'] and b['versions']==original['versions'],'versions or dependencies')
    demand(key['state_version']==STATE and key['cuts']==json.loads(plan['cuts_s']) and s['formal'] is False,'lock')
    demand(key['run']==plan['轨迹'].split('/')[1]==s['run'],'run label')
    L,B=plan['L+B'].split('+')
    dep=gzjson(folder/'deployments.json.gz');sel=gzjson(folder/'selection.json.gz')
    demand(set(dep)==set(sel)==set(b['explicit']['groups']) and dep,'missing group')
    checks={}
    for lev in (L,B):
        model=models[lev];path=model['原工程相对路径']
        demand(b['dependencies'][path]==model['SHA256'],'weight '+lev)
    for name,z in dep.items():
        requested=b['explicit']['groups'][name]
        demand(all((r['L'],r['B'])==(L,B) for r in (requested,z,sel[name])),name+' model selection')
        demand(sel[name]['available'] and z['reference']['fit_id']==models[L]['模型标识'] and
               z['ratio_model']['candidate_id']==models[B]['模型标识'],name+' model identity')
        demand(z['ratio_model']['sha256']==models[B]['SHA256'],name+' B weight')
        checks[name]={'model':L+'+'+B,'fit_id':z['reference']['fit_id'],'candidate_id':z['ratio_model']['candidate_id'],
                      'deployment_version':z['version'],'L_sha256':models[L]['SHA256'],'B_sha256':models[B]['SHA256']}
    return {'status':PASS,'run_id':s['run_id'],'archive_id':original['lock']['id'],'fingerprint':src['fingerprint'],
            'scenario_id':s['scenario_id'],'business_version':s['business_version'],'cache_hit':src['cache_hit'],
            'lock':clean_lock(key),'versions':b['versions'],'groups':checks}

def process_checks(folder,logs,plan,s,cp,seal):
    stops=json.loads(plan['依次暂停_s'])
    start=[0]+stops;end=stops+[s['duration_s']]
    rows=[]
    for i,(t,u) in enumerate(zip(start,end)):
        p=logs/f'{i}.json'
        log=compact_log(p)
        reg=read(folder/f'registered_{t}.json');tm=read(folder/f'timing_{t}.json')
        proc=read(folder/'checkpoints'/f'{u}.json')
        demand(log['exit']==0 and reg['start']==tm['start']==t and reg['end']==u and
               reg['run_id']==s['run_id']==proc['lock']['id'],'process identity')
        demand(reg['pid']==tm['pid']==proc['execution']['pid'],'timing PID')
        demand(all(seal[k]==v for k,v in reg['entries'].items()),'timing seal')
        demand(tm['calls']['L']>0 and tm['calls']['B_batch']>0 and tm['calls']['training']>0,'missing calls')
        if t:
            rr=read(folder/f'recovery_{t}.json')
            demand(rr['run_id']==s['run_id'] and rr['resume_from']==t and rr['resume_to']==u and
                   rr['new_integration_s']==u-t and rr['mode']=='resume' and rr['truncated_bytes']==0,'resume range')
        rows.append(dict(**log,start_s=t,end_s=u,peak_RSS=tm.get('peak_RSS',max(z['peak_RSS'] for z in tm['progress'])),disk_bytes=tm.get('disk_bytes'),
                         calls=tm['calls'],run_id=reg['run_id'],progress_points=len(tm['progress'])))
    demand(len(set(r['pid'] for r in rows))==len(rows),'process identifiers not unique')
    return rows

def sealed(folder,s):
    comp=read(folder/'complete.json'); ptr=read(folder/'committed.json')
    seal=read(folder/'seal.json')
    demand(comp['seal']==sha(folder/'seal.json') and comp['status']=='complete' and comp['energy_complete'],'seal pointer')
    demand(ptr['run_id']==comp['run_id']==s['run_id'] and ptr['version']==comp['version']==STATE,'state version')
    for filename,expected in seal.items():
        demand('..' not in Path(filename).parts and not Path(filename).is_absolute(),'unsafe path')
        demand(sha(folder/filename)==expected,'seal '+filename)
    cp=read(folder/'checkpoints'/ptr['path'])
    demand(cp['version']==STATE and cp['cursor']==ptr['cursor']==s['duration_s'],'final cursor')
    demand(seal['checkpoints/'+ptr['path']]==ptr['sha256'] and cp['lock']['id']==s['run_id'],'commit hash or ID')
    demand(cp['lock']==read(folder/'binding.json')['lock'],'commit lock')
    demand(all(seal[k]==v for k,v in cp['previous'].items()),'previous checkpoint')
    with (folder/'segments.csv.gz').open('rb') as fp:
        t=0
        for part in cp['parts']:
            demand(t==part['start_s'] and fp.tell()==part['offset'],'part gap')
            demand(hashlib.sha256(fp.read(part['bytes'])).hexdigest()==part['sha256'],'gzip member digest')
            demand(seal['blocks/'+part['quarters']]==part['quarter_sha256'],'quarter block digest')
            t=part['end_s']
        demand(t==s['duration_s'] and not fp.read(1),'part coverage')
    return seal,cp,comp

def baseline_compare(s,old,plan):
    expected=read(old/'summary.json'); errors=Errors()
    demand(set(s)==set(expected),'summary schema')
    for k,y in expected.items():
        if k!='run_id':errors.compare(k,s[k],y,'archive')
    for k,v in plan.items():
        if k in ('轨迹','config','L+B','cuts_s','依次暂停_s'):continue
        key='shortfall_kWh' if k=='shortfall_kWh_th' else k
        x=s[key]
        if key=='stress' and v=='':v=None
        if isinstance(x,(int,float)):v=float(v)
        errors.compare(key,x,v,'16-track baseline')
    return errors.result()

def assess(d,rev,plan,models,evidence):
    tag=plan['轨迹'];folder=d/'results'/tag;old=rev/'results'/tag
    summary=read(folder/'summary.json')
    logs=d/'logs'/tag
    data={'track':tag,'mode':'live','start_ns':time.time_ns(),'audit_sha256':sha(Path(__file__)),
          'integration_sha256':sha(Path(__file__).with_name('tracks_integration.py')),
          'inputs':'LAB/'+old.relative_to(rev.parents[2]).as_posix(),'source':'LAB/'+folder.relative_to(rev.parents[2]).as_posix(),
          'run_id':summary['run_id'],'summary_sha256':sha(folder/'summary.json')}
    seal,cp,comp=sealed(folder,summary)
    data.update(complete=comp,sealed_files=len(seal),gzip_members=len(cp['parts']),
                checkpoints=[a['end_s'] for a in cp['parts']],thermal_at_commit={})
    for t in data['checkpoints']:
        state=read(folder/'checkpoints'/f'{t}.json')
        demand(state['lock']==cp['lock'] and state['version']==STATE and state['cursor']==t,'checkpoint continuity')
        data['thermal_at_commit'][str(t)]=state['thermal']['checksum']
    data['identity']=ids(folder,old,plan,models)
    data['processes']=process_checks(folder,logs,plan,summary,cp,seal)
    data['measurements']=read(folder/'measurement_status.json')
    demand(data['measurements']['run_id']==summary['run_id'],'timing identity')
    data['six']={k:{'observed':seal[k],'expected':sha(old/k),'status':passed(sha(old/k)==seal[k])} for k in SIX}
    data['strict_bytes']=status([v['status'] for v in data['six'].values()])
    data['baseline']=baseline_compare(summary,old,plan)
    # Integrate all events even in the event of a byte or baseline mismatch.
    data['integration']=integrate(folder,summary,read(folder/'binding.json')['site'],cp)
    data['physical']=status([data['integration']['status'],data['baseline']['status']])
    data['end_ns']=time.time_ns()
    put(evidence,data)
    return data

def table_row(row,d,rev,evidence,models,hist,matched,finished,force=False):
    tag=row['轨迹']
    folder=d/'results'/tag;dest=evidence/(tag.replace('/','_')+'.json')
    p={'track':tag,'轨迹':tag,'type':'live','config':row['config'],'L+B':row['L+B'],'expected_hours':row['hours'],
       'expected_quarters':row['quarters'],'cuts_s':row['cuts_s'],'stops_s':row['依次暂停_s'],
       'expected_center_kWh':row['center_kWh'],'expected_peak_15m_kW':row['peak_15m_kW'],'expected_pue':row['pue'],
       'run':NR,'identity':NR,'seal':NR,'strict_bytes':NR,'script_strict':NR,'physical':NR,'history':status(list(hist.values())),
       **{'history_'+k:v for k,v in hist.items()},'status':NR,'evidence':'','issue':''}
    if not (folder/'complete.json').exists() or not (d/'logs'/tag/(str(len(json.loads(row['依次暂停_s'])))+'.json')).is_file():
        p['issue']='等待原脚本完成本轨' if not finished else '原程序提前结束，参见 launcher.json 和进程日志'
        if finished:
            p.update(status=BLOCKED,run=BLOCKED)
        return p
    p.update(run=PASS,evidence='evidence/tracks/'+dest.name)
    try:
        s=read(folder/'summary.json')
        p.update({k:s[k] for k in ('run_id scenario_id business_version start end formal stress limit_W limit_origin '
                'duration_s hours quarters center_kWh server_kWh shared_kWh it_kWh cooling_kWh aux_kWh loss_kWh '
                'mean_kW peak_15m_kW peak_15m_at peak_15m_ties pue load_factor energy_complete thermal_complete '
                'cooling_satisfied within_band unmet_s shortfall_kWh out_band_s FC_s DX_s switches').split()})
        p['script_strict']=PASS if tag in matched else (FAIL if finished else NR)
        saved=read(dest) if dest.exists() else {}
        if not force and saved.get('run_id')==s['run_id'] and saved.get('audit_sha256')==sha(Path(__file__)) and \
                saved.get('integration_sha256')==sha(Path(__file__).with_name('tracks_integration.py')) and \
                saved.get('complete',{}).get('seal')==sha(folder/'seal.json') and saved.get('summary_sha256')==sha(folder/'summary.json'):
            # Cached *audit* only. Read new seals before reuse, never supply predicted values to a run.
            sealed(folder,s); data=saved
        else:
            data=assess(d,rev,row,models,dest)
        live=data['identity']; physics=data['integration']; steps=data['processes']; observation=physics['independent']
        p.update(identity=live['status'],fingerprint=live['fingerprint'],state_version=data['complete']['version'],
                 cache_hit=live['cache_hit'],seal=PASS,seal_sha256=data['complete']['seal'],files_sealed=data['sealed_files'],
                 strict_bytes=data['strict_bytes'],physical=data['physical'],events=physics['events'],gzip_members=data['gzip_members'],
                 baseline=data['baseline']['status'],integrated_center_kWh=observation['center_kWh'],
                 center_abs_error_kWh=abs(s['center_kWh']-observation['center_kWh']),
                 peak_abs_error_kW=abs(s['peak_15m_kW']-observation['peak_15m_kW']),
                 pue_abs_error=abs(s['pue']-observation['pue']),load_factor_abs_error=abs(s['load_factor']-observation['load_factor']),
                 max_balance_error_kW=max(physics['max_balance_kW'].values()),max_component_error_kWh=max(
                    v for k,v in physics['summary_errors']['max_abs'].items() if k.endswith('_kWh')),
                 measurements_complete=data['measurements']['measurements_complete'],processes=len(steps),
                 start_ns=steps[0]['start_ns'],end_ns=steps[-1]['end_ns'],elapsed_s=sum(v['elapsed_s'] for v in steps),
                 peak_RSS_bytes=max(v['peak_RSS'] for v in steps),disk_bytes=steps[-1]['disk_bytes'],exit=steps[-1]['exit'])
        p['status']=status([p[k] for k in ('run','identity','seal','strict_bytes','script_strict','physical','history')]+[passed(p['measurements_complete'])])
        if p['status']==NR:p['issue']='等待完整三版对照'
    except Exception as exc:
        p['status']=BLOCKED if isinstance(exc,FileNotFoundError) else FAIL
        p['issue']=(type(exc).__name__+' '+str(exc).replace(str(rev.parents[2]),'LAB'))[:300]
        put(dest,{'track':tag,'status':p['status'],'reason':p['issue']})
    return p

def pairs(rows,d,evidence):
    bykey={v['track']:v for v in rows}
    for c in ['A','B']:
        for v in ['compat750','rated']:
            tag=c+'/'+v; other=tag+'_resume';a=bykey[tag];b=bykey[other]
            p=dict(pair=tag,continuous=tag,resumed=other,type='live',stops_s=b['stops_s'],
                   continuous_id=a.get('run_id'),resumed_id=b.get('run_id'),status=NR,issue='等待两轨封存并核验')
            if a['seal']==b['seal']==PASS:
                l=read(evidence/(tag.replace('/','_')+'.json'))
                z=read(evidence/(other.replace('/','_')+'.json'))
                same=[k for k in SIX if l['six'][k]['observed']==z['six'][k]['observed']]
                summary1=read(d/'results'/tag/'summary.json');summary2=read(d/'results'/other/'summary.json')
                changes=[k for k in summary1 if summary1[k]!=summary2[k]]
                stops=json.loads(p['stops_s'])
                p.update(continuous_processes=len(l['processes']),resume_processes=len(z['processes']),
                         matched_files=len(same),all_physical_fields_equal=set(changes)=={'run','run_id'},
                         thermal_equal=l['thermal_at_commit']==z['thermal_at_commit'],
                         same_business=a['fingerprint']==b['fingerprint'],
                         distinct_ids=a['run_id']!=b['run_id'],
                         checkpoint_ids_match=all(r['run_id']==b['run_id'] for r in z['processes']),
                         offsets_correct=[r['start_s'] for r in z['processes']]==[0]+stops,
                         center_abs_delta_kWh=abs(a['center_kWh']-b['center_kWh']),
                         peak_abs_delta_kW=abs(a['peak_15m_kW']-b['peak_15m_kW']),
                         pue_abs_delta=abs(a['pue']-b['pue']),evidence_a=a['evidence'],evidence_b=b['evidence'])
                p.update(status=passed(len(same)==6 and a['physical']==b['physical']==PASS and
                                       all(p[k] for k in ('all_physical_fields_equal','thermal_equal','same_business',
                                                          'distinct_ids','checkpoint_ids_match','offsets_correct'))),issue='')
            elif a['status'] in (FAIL,BLOCKED) or b['status'] in (FAIL,BLOCKED):
                p.update(status=BLOCKED,issue='检查对应两轨执行状态')
            yield p

def audit(lab,kit,job,out,force=False):
    launcher=read(job/'launcher.json')
    rev=lab/REV
    d=rev/'local'/launcher['rebuild']
    demand(d.resolve().parent==rev/'local' and d.name.startswith('rebuild_'),'unexpected output location')
    ev=out/'evidence/tracks';ev.mkdir(exist_ok=True,parents=True)
    logs=(job/'stdout.log').read_text(encoding='utf8',errors='replace')
    matched={'/'.join(t.split()[1:]) for t in logs.splitlines() if t.startswith('matched ')}
    carried=set(launcher.get('reused',{}))
    matched.update(carried)
    supplemental=launcher.get('type')=='supplemental_original_track_calls'
    plans=list(csvrows(kit/'handover/tables/验收基准_16轨.csv'))
    tags={p['轨迹'] for p in plans}
    demand(len(tags)==len(plans)==16,'plan coverage')
    models={x['层级']:x for x in csvrows(kit/'handover/models/LB_artifacts.csv')}
    done=launcher['exit'] is not None
    reports,hist=historical(d,tags,done)
    put(ev/'historical_checks.json',reports)
    rows=[table_row(r,d,rev,ev,models,hist[r['轨迹']],matched,done,force) for r in plans]
    for row in rows:
        row['source_job']=launcher['previous_job'] if row['track'] in carried else job.name
        row['carried_forward']=row['track'] in carried
    demand(len({r['run_id'] for r in rows if r.get('run_id')})==sum(bool(r.get('run_id')) for r in rows),'duplicate run IDs')
    rr=list(pairs(rows,d,ev))
    table(out/'tracks_16.csv',rows);table(out/'resume_pairs.csv',rr)
    completed=[r for r in rows if r['seal']==PASS]
    frames=[json.loads(x) for x in (job/'progress.jsonl').read_text(encoding='utf8').splitlines() if x.strip()]
    byname={r['track']:r for r in completed}
    delta=(byname['C/rated']['center_kWh']-byname['C/compat750']['center_kWh']
            if {'C/rated','C/compat750'}<=set(byname) else None)
    result=dict(launcher=launcher,script_status=(FAIL if launcher.get('previous_exit')!=0 else PASS) if supplemental else
                (passed(launcher['exit']==0 and matched==tags) if done else NR),supplemental_status=(passed(launcher['exit']==0 and matched==tags) if done else NR) if supplemental else None,
                script_matches=sorted(matched),job=job.name,counts={k:dict(Counter(r[k] for r in rows))
                for k in ['run','seal','identity','strict_bytes','script_strict','physical','history','status']},
                restart=dict(Counter(r['status'] for r in rr)),C_delta_kWh=delta,
                totals={k:sum(r[k] for r in completed) for k in ['events','quarters','hours','processes','disk_bytes']},
                max_annual_balance_error_kW=max((r['max_balance_error_kW'] for r in completed),default=None),
                max_center_abs_error_kWh=max((r['center_abs_error_kWh'] for r in completed),default=None),
                peak_RSS_per_process=max((r['peak_RSS_bytes'] for r in completed),default=None),
                min_free_bytes=min((x['free_bytes'] for x in frames),default=None),
                progress_frames=len(frames),audit_ns=time.time_ns(),version=platform.python_version())
    put(ev/'launcher.json',result)
    put(ev/'progress.json',frames)
    print(result['counts'],result['restart'],result['totals'],flush=True)
    for t in rows+rr:
        if t['status'] in (FAIL,BLOCKED):
            print(t.get('track',t.get('pair')),t.get('issue'),flush=True)
    return done,result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('lab','kit','jobs','out'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--job',help='explicit job directory name, otherwise the latest tracks_run.py launch')
    p.add_argument('--watch',action='store_true',help='update until the original launcher exits')
    p.add_argument('--force',action='store_true',help='ignore previously checked independent integrations')
    a=p.parse_args()
    lab,kit,jobs,out=(path.resolve() for path in (a.lab,a.kit,a.jobs,a.out))
    job=jobs/a.job if a.job else max(jobs.glob('job_*'))
    prev=None
    while True:
        try:
            launcher=read(job/'launcher.json')
            snapshot=(launcher.get('exit'),(job/'stdout.log').stat().st_size)
            if 'rebuild' in launcher and snapshot!=prev:
                done,r=audit(lab,kit,job,out,a.force and prev is None)
                prev=snapshot
                if done:
                    passed_all=r['counts']['status'].get(PASS)==16 and r['restart'].get(PASS)==4 and r['script_status']==PASS
                    raise SystemExit(0 if passed_all else 1)
            if not a.watch:break
        except json.JSONDecodeError:
            if not a.watch:raise
        time.sleep(20)

