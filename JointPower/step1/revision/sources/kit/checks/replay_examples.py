"""Reference calculation only for the two shipped examples. The frozen point CSV is a
test fixture from recheck_frozen.py, not a lookup path for production. No source edits.
Provide a verified repository as --root, or its JointPower/step1/upstream directory.
"""
import csv,sys,json,argparse,tempfile,subprocess,math
from pathlib import Path
from datetime import datetime,timedelta
from collections import defaultdict
from check_business import table,date,span,index,require,check
p=argparse.ArgumentParser()
p.add_argument('--root',type=Path,required=True)
p.add_argument('--out',type=Path,required=True)
p.add_argument('--verified',type=Path,default=Path(__file__).resolve().parents[1]/'verification')
a=p.parse_args()
root=a.root.resolve();pack=Path(__file__).resolve().parents[1]
a.out.mkdir(parents=True,exist_ok=False)
E=root/'External'
sys.path[:0]=[str(E/s/'step1')for s in ('IT','PSD','Auxiliary')]+[str(E/'Cooling/step1/revision')]
import external,psd,auxiliary,cooling
def read(p):return json.loads(p.read_text('utf-8-sig'))
def write(p,rows):
    with p.open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def put(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
points={(v['ref_id'],float(v['rho'])):v for v in table(a.verified/'frozen_points.csv')}
def calc(name):
    q=pack/'fixtures'/name;dst=a.out/name;dst.mkdir()
    bd=q/'business';fd=q/'site'
    checked=check(bd);m=read(bd/'manifest.json');cfg=read(fd/'site.json');pc=read(fd/'power_catalog.json')
    x0,x1=span(m);h=index(table(bd/'hosts.csv'),'host_id')
    gm=index(table(bd/'inference_groups.csv'),'group_id')
    st=table(bd/'host_states.csv');met=table(fd/'weather.csv')
    jobs=table(bd/'training_jobs.csv');slots=table(bd/'training_slots.csv')
    profile=lambda host:pc['profiles'][h[host]['power_profile_id']]
    assert len(jobs)==1 and len(h)==6 and len(gm)==2
    j=jobs[0];tmp=pc['templates'][j['template_id']]
    base=x0.replace(hour=0,minute=0,second=0)
    sec=lambda x:int((x-base).total_seconds())
    def edges(z):return dict(start_s=sec(span(z)[0]),end_s=sec(span(z)[1]))
    trhosts=sorted({v['host_id'] for v in slots})
    rp=profile(trhosts[0])
    job=dict(job=j['job_id'],configuration=tmp['configuration'],age_s=0,gpu_mode='F',cpu_mode='C1',
             scenario=dict(model='M0',basis=rp['rp_source'],cpu_domain='RAPL_top0+2_proxy',Rp_W=rp['Rp_W']),**edges(j))
    deps=[dict(host=k,job=j['job_id'],active=sorted(int(r['slot']) for r in slots if r['host_id']==k),state='active',exclusive=True,**edges(j)) for k in trhosts]
    req=dict(op='series',platform=tmp['platform'],midnight_date=str(base.date()),utc_offset_min=480,
             start_s=sec(x0),end_s=sec(x1),grid_s=900,inventory=trhosts,jobs=[job],deployments=deps)
    with tempfile.TemporaryDirectory() as tt:
        y=Path(tt)/'raw'
        r=subprocess.run([sys.executable,'-B','-X','utf8',str(root/'Training/step7/revision/prototype/run.py'),'-','--out',str(y),'--case-id',name],input=json.dumps(req).encode(),capture_output=True,check=True)
        res=json.loads(r.stdout)
        require(res['status']=='scenario',res.get('reason'))
        hosts=table(y/'hosts.csv')
        assert len(hosts)>=4
    traces=[];by=defaultdict(lambda:dict(rows=0,seconds=0,instance_s=0,gpu_kWh=0.))
    for row in table(bd/'inference_load.csv'):
        g=gm[row['group_id']];key=g['ref_id'];rr=points[key,float(row['rho_exec'])]
        n=int(g['instances']);t=int(row['duration_s']);gpu=float(rr['planning_group_W'])*n/1000
        rec=dict(**row,ref_id=key,instances=n,model_path='frozen',model_version=read(a.verified/'frozen_run.json')['model_version'],
                 **{k:v for k,v in rr.items() if k not in ('ref_id','rho')},group_gpu_kW=gpu,group_gpu_kWh=gpu*t/3600,
                 status='scenario',transfer_validation_status='not_yet_validated',power_rule=m['policy_version'])
        traces.append(rec);v=by[(row['group_id'],rr['planning_method'])]
        v['rows']+=1;v['seconds']+=t;v['instance_s']+=n*t;v['gpu_kWh']+=gpu*t/3600
    write(dst/'inference_trace.csv',traces)
    totals=defaultdict(float)
    for (g,kind),v in by.items():totals[g]+=v['gpu_kWh']
    write(dst/'method_coverage.csv',[dict(group_id=g,planning_method=k,**v,time_share=v['seconds']/(x1-x0).total_seconds(),gpu_energy_share=v['gpu_kWh']/totals[g]) for (g,k),v in sorted(by.items())])
    cfgDX=cooling.Model(read(root/cfg['thermal_config']))
    aux=auxiliary.point(fixed_kW=cfg['aux_kW'])['other_aux_kW']
    contains=lambda r,x:span(r)[0]<=x<span(r)[1]
    def isp(t):return t.isoformat(timespec='seconds')
    def segment(l,u):
        seconds=(u-l).total_seconds()
        infl=[z for z in traces if contains(z,l)]
        gpu=sum(z['group_gpu_kW'] for z in infl)
        states={s['host_id']:s['state']for s in st if contains(s,l)}
        assert len(infl)==2 and len(states)==len(h)
        inf=[k for k in h if states[k]=='inference']
        ready=[k for k in h if states[k]=='idle']
        act=[v for v in hosts if int(v['start_s'])<=sec(l)<int(v['end_s'])]
        assert {v['host'] for v in act}=={k for k in h if states[k]=='training'}
        parts=dict(infer_gpu=gpu,infer_cpu=sum(profile(k)['C_W'] for k in inf)/1000,
            infer_residual=sum(profile(k)['R_W'] for k in inf)/1000,
            train_gpu=sum(float(v['G_W']) for v in act)/1000,train_cp=sum(float(v['Cp_W']) for v in act)/1000,
            train_rp=sum(float(v['Rp_W']) for v in act)/1000,nonrun_gpu=0.,idle=sum(profile(k)['idle_kW'] for k in ready))
        server=sum(parts.values())
        win=dict(site=m['site_id'],series=name,slot=int((l-x0).total_seconds()//900),start=isp(l),duration_s=int(seconds),
                 spatial_level='site',boundary='AC_input',server_kW=server,hosts=len(h))
        ext=external.estimate(win,dict(profile=cfg['shared_profile']))
        assert ext['status']=='scenario',ext
        metrow=next(w for w in met if contains(w,l))
        env=dict(it_kW=ext['it_kW'],T_out_C=float(metrow['T_out_C']),solar_W_m2=float(metrow['solar_W_m2']))
        return (l,u,int(seconds),dict(parts,server=server,shared=ext['shared_kW'],it=ext['it_kW']),env,len(act))
    edgeset={x0+timedelta(seconds=900*i) for i in range(checked['windows']+1)}
    for r in st+traces+met:edgeset.update(span(r))
    edgeset=sorted(edgeset)
    segs=[segment(l,u) for l,u in zip(edgeset,edgeset[1:])]
    def therm(segs,state):
        rows=[]
        for l,u,seconds,pt,env,n in segs:
            z=cooling.step(state,env,{},seconds,cfgDX)
            require(z['complete'] and z['in_band'],'thermal failure')
            w=psd.point(pt['it'],z['P_cool_kW'],aux,eta_IT=cfg['eta_IT'],eta_nonIT=cfg['eta_nonIT'])
            vals=dict(pt,cooling=z['P_cool_kW'],other_aux=aux,supply_loss=w['supply_loss_kW'],center=w['center_kW'])
            assert abs(vals['it']+vals['cooling']+aux+vals['supply_loss']-vals['center'])<1e-10
            rows.append((l,seconds,vals,n,state,z['next_state']))
            state=z['next_state']
        return rows,state
    rows,final=therm(segs,cfg['initial'])
    # A second pass restarts each day using an actual serialized state.
    carry=cfg['initial'];drows=[]
    for dt in sorted(set(l.date()for l,u,*_ in segs)):
        part,carry=therm([s for s in segs if s[0].date()==dt],json.loads(json.dumps(carry)))
        drows.extend(part)
    assert rows==drows and final==carry
    def aggregate(step):
        buckets=defaultdict(list)
        for r in rows:buckets[int((r[0]-x0).total_seconds())//step].append(r)
        out=[]
        for i,block in buckets.items():
            assert sum(r[1] for r in block)==step
            v=dict(scenario_id=name,site_id=m['site_id'],start=isp(block[0][0]),duration_s=step,
                   active_train_host_s=sum(r[3]*r[1]for r in block))
            for k in block[0][2]:
                en=math.fsum(s*vals[k]/3600 for _,s,vals,*_ in block)
                v[k+'_kW']=en*3600/step;v[k+'_kWh']=en
            v.update(T_start_C=block[0][4]['T_C'],T_end_C=block[-1][5]['T_C'],Q_prev_end_kWth=block[-1][5]['Q_prev_kW'],
                     valid_s=step,missing_s=0,known_center_kWh=v['center_kWh'],temperature_in_band=True,thermal_status='within_domain',
                     status='scenario',source_resolution='hourly_hold_with_job_events',formal=False)
            out.append(v)
        return out
    q15=aggregate(900);hours=aggregate(3600)
    def energy(k):return math.fsum(x[k+'_kWh'] for x in q15)
    peak=max(z['center_kW'] for z in q15)
    assert abs(energy('center')-sum(z['center_kWh'] for z in hours))<1e-8
    assert abs(energy('infer_gpu')-sum(x['group_gpu_kWh']for x in traces))<1e-8
    assert [v['active_train_host_s'] for v in q15 if v['active_train_host_s']]==[2400,2400]
    assert abs(energy('train_gpu')-16*538.199172616534/3000)<1e-10
    summary=dict(scenario_id=name,site_id=m['site_id'],start=m['start'],end=m['end'],valid_s=int((x1-x0).total_seconds()),missing_s=0,
        window_count=len(q15),hour_count=len(hours),thermal_segments=len(segs),same_after_daily_restart_with_state=rows==drows,
        active_train_host_h=4800/3600,active_train_gpu_h=19200/3600,train_gpu_kWh=energy('train_gpu'),train_cp_kWh=energy('train_cp'),
        train_rp_kWh=energy('train_rp'),it_kWh=energy('it'),center_kWh=energy('center'),pue=energy('center')/energy('it'),
        max_15min_kW=peak,peak_starts=[v['start']for v in q15 if abs(v['center_kW']-peak)<=1e-8],
        next_state=final,training_raw_status=res['status'],training_warnings=res['warning_codes'],status='scenario',formal=False)
    write(dst/'windows_15min.csv',q15);write(dst/'hourly.csv',hours);put(dst/'summary.json',summary)
    put(dst/'issues.json',[dict(severity='info',code='unassigned_in_training_source',resolution='off or idle from host_states.csv',scope='T1-T4 outside J001')])
    print(name,len(q15),summary['center_kWh'],summary['max_15min_kW'])
for name in ['mini_2h','continuous_72h']:calc(name)
