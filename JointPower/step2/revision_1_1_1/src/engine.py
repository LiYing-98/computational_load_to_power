"""Calendar-ordered integration with content-addressed JP2R-state-4 history."""
import io,shutil,psutil,datetime
from .profiles import *
from . import guard,recovery,telemetry
from .partial import annotate
from .windows import COMP,EXTRA,integrate,generate,window
clock=time.perf_counter
def rss():
    v=psutil.Process().memory_info()
    return getattr(v,'peak_wset',v.rss)
from .recovery import active_ref
def dispatch(b,C,P,w,T,energy,jobs,t,u,counts,pt,th):
    dt=u-t; h=t//3600
    iw,pre,hits,raw=energy[h]
    nw=sum(b.job_hosts(j) for j in jobs)
    need(nw==counts['training'],'training host count '+str(t))
    sizes=Counter(b.jobs[j]['N'] for j in jobs)
    need(sum(k*m for k,m in sizes.items())==counts['train_gpu'],'training cards '+str(t))
    ws=[(T[n],n*m) for n,m in sizes.items()]
    train=math.fsum(a['scenario_W']*n for a,n in ws)
    unc=math.fsum(a['scenario_pre_W']*n for a,n in ws)
    tcap=sum(n for a,n in ws if a['scenario_capped'])
    cpu=math.fsum(T[b.jobs[j]['N']]['Cp_W']*b.job_hosts(j) for j in jobs)
    tr=nw*P['Rp_W']; ic=counts['inference']*P['C_W']; ir=counts['inference']*P['R_W']
    watts=[iw,train,sum(P[k]*counts[k] for k in ('bare','inactive')),cpu+ic,tr+ir,0.,sum(P[k]*counts[k] for k in ('idle','standby','off'))]
    p={k+'_kW':v/1000 for k,v in zip(COMP[:7]+EXTRA,watts+[pre,unc,raw,cpu,tr,ic,ir],strict=True)}
    start=b.iso(t);end=b.iso(u)
    p['server_kW']=math.fsum(watts)/1000
    a=clock()
    y=pt(C['site'],start,dt,p['server_kW'],w[h],{},th)
    elapsed=clock()-a
    p.update({k+'_kW':y[k+'_kW'] for k in COMP[8:]})
    r=dict(start=start,end=end,duration_s=dt,active_node_s=nw*dt,active_gpu_s=counts['train_gpu']*dt,
       unused_gpu_s=(counts['inactive']+counts['bare'])*dt,inference_gpu_s=counts['infer_gpu']*dt,whole_gpu_s=counts['whole_gpu']*dt,
       train_capped_s=tcap*dt,infer_capped_s=int(hits)*dt,standby_s=counts['standby']*dt,idle_s=counts['idle']*dt,off_s=counts['off']*dt,
       **p,**{k:y[k] for k in ('valid_s','center_valid_s','unmet_s','out_band_s','DX_s','FC_s','T0_C','T1_C','switches','mode_end','reason','known_center_kWh','known_cooling_kWh','known_loss_kWh')},
       **{k:y['thermal'][k] for k in ('shortfall_kWh','heat_deficit_kWh','T_min_C','T_max_C')},
       weather_hour=h,active_jobs=len(jobs),jobs_sha256=sig(sorted(jobs)),events=dump(y['events']),
       thermal_before=dump(th),thermal_after=dump(y['next_state']))
    r.update(bare_s=counts['bare']*dt,inactive_s=counts['inactive']*dt)
    annotate(r,y)
    return r,y['next_state'],elapsed
def simulate_annual(source,config,out,*,hours=None,run='base',resume=None,stop=None,cuts=(),cache=None,stress=None,design=None,emit_host_power=False):
    started=clock();out=Path(out); cache=Path(cache) if cache is not None else None
    need(hours is None or type(hours)==int and hours>0,'hours: positive integer or omitted')
    need(type(emit_host_power)==bool,'emit_host_power: bool')
    need(type(cuts) in (list,tuple) and all(type(x)==int and x>0 for x in cuts) and len(cuts)==len(set(cuts)),'cuts: distinct positive integers')
    need(stop is None or type(stop)==int and stop>0,'stop: positive integer')
    exp=guard.options(run,stress,design)
    factor=exp['factor'] if exp else 1.
    cp=None
    if resume is not None:
        cp=recovery.read_checkpoint(out,resume)
    else:need(not out.exists(),'output already exists: use a new folder')
    inputs=guard.inputs(config)
    b,C,P,cfg=data(config,source,cache)
    end=hours*3600 if hours is not None else b.seconds
    need(0<end<=b.seconds and end%3600==0,'whole-hour reporting span')
    need(all(t<end for t in cuts),'cut outside span')
    loc=out/'segments.csv.gz'
    t0=clock();site=C['site']
    wx=plant.weather(site,b.start,b.iso(end))
    if cp is not None and cp['cursor']==cp['lock']['end']:
        need(stop is None,'checkpoint already complete or backward')
        lock=cp['lock']
        identity=dict(run=run,end=end,cuts=sorted(cuts),detail=emit_host_power,inputs=inputs,design=exp,
                      scenario=b.meta['scenario_id'],manifest=sig(b.meta),history=b.fingerprint,config=sig([cfg,C,P]),
                      rules=sig(jp.RULES),weather=sig(wx),actions=sig([]))
        _match(lock,identity)
        groups=read(out/'deployments.json.gz')
        deps=guard.dependencies(groups)
        _match(lock,dict(dependencies=sig(deps)))
        def check_end():_sources(b,config,run,stress,design,lock,groups)
        stats=read(out/'training.json')['statistics']
        return _export(out,b,P,cp,stats,check_end,None,started)
    short=section(b,C,P,0,1)
    sel=jp.resolve_models(short['config'],short['schedule'])
    for g,v in sel.items():need(v['readiness']['instance_metering_ready'],'incomplete deployment '+g+' '+str(v['missing_inputs']))
    rates=hosts.rates(P)
    need(all(j['template_id']=='pending_training_'+str(j['N']) for j in b.jobs.values()),'annual fast path requires explicit common B0 policy')
    ns={j['N'] for j in b.jobs.values() if j['start']<b.iso(end)}
    t1=clock()
    T=hosts.table(P,ns,b)
    train_profile(T,factor,hosts.UPPER)
    t2=clock()
    power,inf,groups,calls=estimate(b,C,cfg,sel,end//3600)
    hosts.confirm_projection(C,sel,groups)
    plan=telemetry.planned(b,groups,end,T)
    t3=clock()
    jobs,stats=train_statistics(b,T,end)
    deps=guard.dependencies(groups)
    edges={t:(leave,enter,c) for t,leave,enter,c in b.events() if t<end}
    month={s for s in range(86400,end,86400) if b.iso(s)[8:10]=='01'}
    measure={s for s in [259200,604800,min(month,default=end)] if s<end}
    marks={*month,*measure,end,*cuts}
    need(all(type(x) is int and 0<x<=end for x in marks),'invalid cuts')
    if stop is not None:need(stop in marks and stop<end,'stop must be a declared checkpoint')
    lock=dict(state_version=recovery.VERSION,scenario=b.meta['scenario_id'],manifest=sig(b.meta),history=b.fingerprint,config=sig([cfg,C,P]),dependencies=sig(deps),
        rules=sig(jp.RULES),run=run,id=cp['lock']['id'] if cp else guard.uuid.uuid4().hex,detail=emit_host_power,
        inputs=inputs,design=exp,end=end,cuts=sorted(cuts),weather=sig(wx),actions=sig([]),
        prediction=sig([groups,power,{str(k):v for k,v in T.items()}]))
    timing=dict(input_s=t0-started,binding_s=t1-t0,train_s=t2-t1,gpu_s=t3-t2)
    def check():
        _sources(b,config,run,stress,design,lock,groups)
    tail=0;prior_logs={}
    previous=cp
    if cp:
        static_sha=cp['static_sha']
        _match(cp['lock'],lock)
        cursor=cp['cursor']
        need(cursor<end and (not stop or stop>cursor),'already complete or backward')
        active,counts=b.state(cursor)
        need(active_ref(b,active,cursor)==cp['running'] and counts==cp['counts'],'committed assignments or age')
        need(sha(out/'binding.json')==cp['binding_hash'],'binding receipt')
        th=cp['thermal'];prefix=list(cp['parts']);offset=cp['offset'];agg=Counter(cp['sums']);partial=Counter(cp['quarter']);hour=Counter(cp['hour'])
        q0=cursor//900*900
        extra=recovery.orphan(out,cp)
        _,tail=recovery.committed(out,cp,extra,allow_tail=True)
        recovery.replay(out,b,cp)
        prior_logs,_=telemetry.inspect(out,lock,cp['parts'])
        check()
        recovery.discard_suffix(out,cp,extra,tail)
    else:
        book=guard.effective(b,C,P,cfg,sel,end,lock,T,exp,config)
        out.mkdir(exist_ok=False,parents=True)
        save(out/'effective.json',book)
        cursor=0;prefix=[];offset=0;agg=Counter();partial=Counter();hour=Counter();q0=0
        active,counts=b.state(0)
        th=plant.initial(site,b.start)
        save(out/'binding.json',dict(versions=jp.RULES,raw=b.meta,explicit=cfg,site=site,profile=P,rates=rates,initial=th,lock=lock,dependencies=deps,
            diagnostics=dict(original=b.binding,gaps=['site','weather','hardware','training','features','metering','initial state'],original_center_kWh=None),actions=[],formal=False))
        save(out/'input.json',b.receipt)
        write(out/'binding_ledger.csv',ledger(b,C,P,cfg))
        save(out/'selection.json.gz',sel)
        save(out/'deployments.json.gz',groups)
        save(out/'training.json',dict(table=T,statistics=stats,calls=len(T),strategy='S01 F+C0',factor=factor))
        write(out/'training.csv.gz',jobs)
        write(out/'inference.csv.gz',inf)
        write(out/'weather.csv.gz',plant.mapping(site,b.start,b.iso(end)))
        static_sha=guard.seal_static(out,lock)
    if emit_host_power:
        instance_power={(r['group'],r['start']):r['used_W']/r['cards'] for r in inf}
        owners={i:g for g,instances in b.instances.items() for i in instances}
    del sel,short,jobs,inf
    bh=sha(out/'binding.json')
    grid=sorted({x for x in {*edges,*range(0,end,900),*marks} if cursor<=x<=(stop or end)})
    need(grid[0]==cursor,'unrecognized checkpoint')
    pt=plant.bind(site,b.start); t4=clock()
    timing['verification_setup_io_s']=t4-t3
    detail=[];zpart=[];wtime=ctime=0.;num=0;peak=rss()
    block=cursor;stamp=t4;start_count=fallbacks=0
    for t,u in zip(grid,grid[1:]):
        if t!=cursor and t in edges:
            leave,enter,counts=edges[t]
            for j in leave:active.remove(j)
            active.update(enter)
        recovery.boundary('before_dispatch',out,t)
        fallbacks+=int(th is None)
        r,th,dt=dispatch(b,C,rates,wx,T,power,active,t,u,counts,pt,th)
        ctime+=dt;num+=1
        if emit_host_power:
            vector={}
            for h in sorted(b.hosts):
                a=b.host(t,h); state=a['state'];job=a['job_id']
                if state in ('idle','standby','off'): watts=rates[state]
                else:
                    watts=(T[b.jobs[job]['N']]['Cp_W']+rates['Rp_W']) if job else rates['C_W']+rates['R_W']
                    for slot in a['slots']:
                        owner=slot['owner']
                        if owner is None:watts+=rates[slot['state']]
                        elif job:watts+=T[b.jobs[job]['N']]['scenario_W']
                        else:watts+=instance_power[owners[owner],b.iso(t//3600*3600)]
                vector[h]=watts
            need(math.isclose(math.fsum(vector.values()),r['server_kW']*1000,abs_tol=1e-6,rel_tol=1e-9),'host expansion')
            r['host_W']=dump(vector)
        facts=integrate(r)
        agg.update(facts);partial.update(facts);hour.update(facts)
        if u%900==0:
            zpart.append(window(b.iso(q0),b.iso(u),partial));q0=u;partial=Counter()
        if u%3600==0:hour=Counter()
        if t==block:
            io_buf=io.StringIO(newline='');writer=csv.DictWriter(io_buf,fieldnames=list(r))
            if not t:writer.writeheader()
        writer.writerow(r)
        if u in marks:
            before=clock(); raw=gzip.compress(io_buf.getvalue().encode('utf8'),compresslevel=2,mtime=0)
            io_buf.close()
            qp=out/'blocks'/f'{u}.json.gz'
            payload=gzip.compress(dump(zpart).encode('utf8'),compresslevel=3,mtime=0)
            prefix.append(dict(start=b.iso(block),end=b.iso(u),start_s=block,end_s=u,offset=offset,
                               bytes=len(raw),sha256=recovery.digest(raw),events=num-start_count,
                               quarters=qp.name,quarter_sha256=recovery.digest(payload),quarter_count=len(zpart)))
            zpart=[];start_count=num;offset+=len(raw)
            next_active,next_counts=b.state(u) if u<end else (active,counts)
            record=dict(static_sha=static_sha,version=recovery.VERSION,cursor=u,time=b.iso(u),lock=lock,
                        offset=offset,parts=list(prefix),binding_hash=bh,thermal=th,counts=next_counts,
                        running=active_ref(b,next_active,u),sums=dict(agg),quarter=dict(partial),hour=dict(hour))
            record['execution']=telemetry.capture(lock,cursor,tail,dict(**calls,training=len(T),**pt.counts),
                                                    plan,num,fallbacks,prior_logs)
            chk=out/'checkpoints'/f'{u}.json'
            if th is not None:
                recovery.commit(out,previous,record,raw,payload,check)
                previous=record
            else:
                recovery.diagnostic_commit(out,record,raw,payload)
            wtime+=clock()-before;peak=max(peak,rss())
            detail.append(dict(until=b.iso(u),elapsed_s=clock()-started,compute_s=clock()-t4,block_s=clock()-stamp,events=num,
                plant_s=ctime,io_s=wtime,peak_RSS=peak,output_bytes=offset,cp_bytes=chk.stat().st_size if chk.exists() else 0,
                estimated_full_s=t4-started+(clock()-t4)*(end-cursor)/(u-cursor)))
            print(run,b.meta['scenario_id'],u,num,round(clock()-started,2),flush=True)
            stamp=clock();block=u
    pt.check_sources()
    check()
    perf=dict(start=cursor,**telemetry.process(),phases=timing,calls=dict(**calls,training=len(T),**pt.counts),progress=detail)
    if stop:
        need(th is not None,'no valid thermal state')
        recovery.committed(out,record)
        _record(out,record,perf,started)
        telemetry.inspect(out,lock,record['parts'])
        return dict(paused=stop,checkpoint=chk.name)
    return _export(out,b,P,record,stats,check,perf,started)

def _record(d,cp,perf,started,missing=None):
    lock=cp['lock'];end=cp['cursor'];ex=cp['execution']
    start=perf['start'] if perf is not None else end
    docs={}
    if perf is not None:docs[f'timing_{start}.json']=perf
    if start:
        row=dict(run_id=lock['id'],**telemetry.process(),mode='resume' if perf else 'finalize',
                 truncated_bytes=ex['truncated_bytes'] if perf else 0,resume_from=start,resume_to=end,
                 new_integration_s=end-start,dispatches=ex['events'] if perf else 0,
                 estimated_calls=ex['calls']['L'] if perf else 0,training_calls=ex['calls']['training'] if perf else 0,
                 elapsed_s=clock()-started)
        if perf is None:row.update(missing_measurements=missing)
        docs[f'recovery_{start}.json']=row
    return telemetry.write(d,lock,start,end,docs,save,json_bytes)

def _match(expected,provided):
    for key,value in provided.items():
        need(value==expected.get(key),'checkpoint mismatch '+key)

def _sources(b,config,run,stress,design,lock,groups):
    need(lock['inputs']==guard.inputs(config) and lock['design']==guard.options(run,stress,design),'settings changed while running')
    need(lock['dependencies']==sig(guard.dependencies(groups)),'dependency drift')
    try:
        fingerprint=business.digest(business.identify(b.source)[2])
    except (OSError,ValueError) as exc:raise ValueError('workload identity '+str(exc)) from exc
    need(lock['history']==fingerprint,'workload drift')

def _export(out,b,P,cp,stats,check,perf,started):
    lock=cp['lock'];end=lock['end'];sealed=(out/'seal.json').exists()
    history=recovery.final_hashes(out,cp)
    if sealed:guard.verified_seal(out)
    prior,gaps=telemetry.inspect(out,lock,cp['parts'])
    recovery.boundary('before_generate',out,end)
    quarters=recovery.replay(out,b,cp,diagnostic=cp['thermal'] is None)
    outputs={}
    z=generate(out,quarters,b,lock['run'],checks=outputs,verify_only=sealed)
    need(cp['cursor']==z['duration_s']==end and len(quarters)*900==end,'missing interval')
    total=stats['all']
    need(z['active_node_s']==total['host_s'] and z['active_gpu_s']==total['card_s'],'training job coverage')
    need(math.isclose(z['train_gpu_kWh'],total['kWh'],abs_tol=1e-6,rel_tol=1e-9),'training independent job total')
    if cp['thermal'] is None:need(not z['energy_complete'] and not z['thermal_complete'],'invalid thermal completion')
    stress=lock['design']['tier'] if lock['design'] is not None else None
    z.update(run_id=lock['id'],stress=stress,limit_origin=P['limit_origin'],limit_W=hosts.rates(P)['limit_W'])
    outputs['summary.json']=recovery.digest(json_bytes(z))
    issued={}
    if not sealed:
        if perf is not None:
            perf.update(total_s=clock()-started,peak_RSS=rss(),disk_bytes=sum(p.stat().st_size for p in out.rglob('*') if p.is_file()))
            issued=_record(out,cp,perf,started)
        elif f'recovery_{end}.json' not in prior:
            issued=_record(out,cp,None,started,gaps)
        save(out/'summary.json',z)
    check()
    need(recovery.final_hashes(out,cp)==history,'history changed during export')
    guard.verify(out,issued)
    records,missing=telemetry.inspect(out,lock,cp['parts'],closed=True)
    state=telemetry.status(lock,missing,records)
    outputs['measurement_status.json']=recovery.digest(json_bytes(state))
    if not sealed:save(out/'measurement_status.json',state)
    receipt=dict(sorted({**history,**outputs,**records}.items()))
    guard.finish(out,lock,z,receipt)
    return z

def resume_annual(checkpoint,source,config,out,**options):
    return simulate_annual(source,config,out,resume=checkpoint,**options)
