"""Single-day planner. Pass a folder containing business/ and site/ and a fresh --out."""
from datetime import timedelta
from math import fsum
from pathlib import Path
from decimal import Decimal,localcontext
import argparse,sys,json,platform,hashlib
from jp_io import R,ROOT,K,read,span,index,write,sha,obj,require,dump,COLUMNS
from jp_metrics import PARTS,complete,coverage,aggregate,summary

def trace(biz,catalog,predictor):
    groups=index(biz['inference_groups'],'group_id')
    a,z=span(biz['manifest']);rows=[];issues=[]
    for load in biz['inference_load']:
        g=groups[load['group_id']]
        l,u=span(load);l=max(l,a);u=min(u,z)
        require(l<u,'no overlap')
        n=int(g['instances']);seconds=int((u-l).total_seconds())
        ans=predictor.predict(g,catalog,load['rho_exec'])
        r={k:load[k] for k in COLUMNS['inference_load']}
        r.update(ans)
        kw=r['group_gpu_kW']
        with localcontext() as ctx:
            ctx.prec=max(64,len(load['rho_exec'])+24)
            cap=Decimal(seconds*n)/3600;rho=Decimal(load['rho_exec'])
            r.update(start=l.isoformat(),duration_s=seconds,instances=n,
                     deployment_id=g['deployment_id'],service_id=g['service_id'],pool_mode=g['pool_mode'],
                     physical_gpu_model=g['gpu_model'],capacity_instance_h=str(cap),executed_instance_h=str(cap*rho),
                     remaining_instance_h=str(cap*(1-rho)),remaining_fraction=str(1-rho),
                     group_gpu_kWh=None if kw is None else kw*seconds/3600,
                     transfer_basis=catalog.get('batch_transfer',{}).get(g['deployment_id'],
                       'balanced shared pool on online curve; scenario' if g['pool_mode']=='shared' else 'original online curve'))
        if kw is None:issues.append(dict(severity='missing',code='GROUP_GPU_UNKNOWN',scope=g['group_id'],
                              start=r['start'],duration_s=seconds,reason=r['reason'],original_status=r['original_status']))
        else:require(abs(kw-r['planning_group_W']*n/1000)<=1e-10,'group scaling')
        rows.append(r)
    return rows,issues

def segment(biz,catalog,traces,t,s,start,end):
    m=biz['manifest'];dt=int((end-start).total_seconds())
    def now(row):
        a,b=span(row)
        return a<=start<b
    hosts=index(biz['hosts'],'host_id')
    states={r['host_id']:r['state'] for r in biz['host_states'] if now(r)}
    require(set(hosts)==set(states),'state integrity')
    profiles={h:catalog['profiles'][x['power_profile_id']] for h,x in hosts.items()}
    active=[h for h,x in states.items() if x=='inference']
    running=[r for r in traces if now(r)]
    gpu=complete(r['group_gpu_kW'] for r in running)
    known=fsum(r['group_gpu_kW'] for r in running if r['group_gpu_kW'] is not None)
    idle=fsum(profiles[h][x+'_kW'] for h,x in states.items() if x in ('idle','standby'))
    cards=[r for r in biz['card_states'] if now(r)]
    extra=fsum(catalog['card_profiles'][r['power_key']]['W'] for r in cards)/1000
    tr,train,issues=t.step(start,end)
    require({x['host_id'] for x in train}=={h for h,v in states.items() if v=='training'},'training occupancy')
    rec=dict(scenario_id=m['scenario_id'],site_id=m['site_id'],start=start.isoformat(),end=end.isoformat(),duration_s=dt,
             infer_gpu_kW=gpu,known_group_gpu_kW=known,
             infer_cpu_kW=fsum(profiles[h]['C_W'] for h in active)/1000,
             infer_residual_kW=fsum(profiles[h]['R_W'] for h in active)/1000,**tr,nonrun_gpu_kW=extra,idle_kW=idle,
             inference_hosts=len(active),installed_hosts=len(hosts),nonrun_cards=len(cards),
             off_hosts=sum(x=='off' for x in states.values()),idle_hosts=sum(x in ('idle','standby') for x in states.values()))
    rec['server_kW']=complete(rec[k+'_kW'] for k in PARTS[:8])
    external,problems=s.step(start,end,rec['server_kW'])
    rec.update(external)
    if rec['it_kW'] is not None:require(abs(rec['it_kW']-rec['shared_kW']-rec['server_kW'])<=1e-7,'IT balance')
    return rec,train,issues+problems

def hashes(folder):
    return {x.relative_to(folder).as_posix():sha(x) for d in ('business','site') for x in sorted((folder/d).rglob('*')) if x.is_file()}
def model_audit(root,biz,catalog):
    """Informational inventory of the complete trusted registry, independent of path selection."""
    from jp_rho import VERSION,LIVE_SHA
    paths={}
    issues=[]
    try:
        pin=obj(root/'cluster/step1/src/live_pins.json')
        digest=hashlib.sha256(json.dumps(pin,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        require(digest==VERSION,'unexpected weight registry')
        for k,v in {**pin,'cluster/step1/src/live.py':LIVE_SHA}.items():
            p=root/k
            actual=sha(p) if p.is_file() else None
            paths[k]=dict(expected=v,actual=actual,status='match' if actual==v else 'missing' if actual is None else 'mismatch')
            if actual!=v:issues.append(k)
    except (ValueError,OSError) as exc:
        issues.append(str(exc))
    expected=set(obj(K/'templates/new_deployment_L1.template.json')['features']['DEP_NEW_L1'])
    features=[]
    for g in biz['inference_groups']:
        if g['model_path']!='artifact':continue
        f=catalog.get('features',{}).get(g['features_key'])
        f=f if isinstance(f,dict) else {}
        features.append(dict(group_id=g['group_id'],ref_id=g['ref_id'],features_key=g['features_key'],
            missing_columns=sorted(expected-set(f)),unexpected=sorted(set(f)-expected),
            empty_required=sorted(k for k in expected&set(f) if f[k] in (None,'') and k!='x_hardware_precision_matched_peak_compute_tflops')))
    return dict(registration=VERSION,inventory=paths,file_anomalies=issues,artifact_features=features,
                scope='registered dependencies including unselected branches; actual calls and path failures in raw_inference')
def run(folder,out,branch=False,root=ROOT):
    folder=Path(folder).resolve();out=Path(out).resolve()
    require(not any(out.is_relative_to(folder/d) for d in ('business','site','expected')),'output inside input')
    out.mkdir(parents=True,exist_ok=False)
    try:
        before=hashes(folder)
        biz,catalog,site,weather,pre=read(folder,branch=branch)
        m=biz['manifest'];a,b=span(m)
        if not branch:
            import jp_site,jp_train
            s=jp_site.Site(biz,catalog,site,weather,root)
            t=jp_train.prepare(biz,catalog,root)
        from jp_rho import Predictor
        dump(out/'model_inventory.json',model_audit(Path(root),biz,catalog))
        predictor=Predictor(root)
        rows,issues=trace(biz,catalog,predictor)
        predictor.export(out/'raw_inference')
        cov=coverage(rows)
        write(out/'inference_trace.csv',rows,[*COLUMNS['inference_load'],'ref_id','instances','planning_method','planning_group_W','group_gpu_kW','group_gpu_kWh'])
        write(out/'method_coverage.csv',cov)
        manifest=dict(business=m,preflight=pre,scope='input_and_inference_only' if branch else 'single_day_chain',
                      catalog_commit=catalog['model_commit'],model_paths=sorted({g['model_path'] for g in biz['inference_groups']}),
                      python=platform.python_version(),source_sha256={x.name:sha(x) for x in [Path(__file__),*sorted(R.glob('jp_*.py')),K/'checks/check_business.py']},
                      input_sha256=before,inference=obj(out/'raw_inference/runtime.json'),formal=False,
                      registered_dependencies='model_inventory.json',session_sources_scope='loaded so far in this process')
        if branch:
            result=dict(scope=manifest['scope'],power_rows=len(rows),missing_rows=len(issues),formal=False)
        else:
            edges={a+timedelta(seconds=900*i) for i in range(pre['windows']+1)}|s.edges|t.edges
            for key in ('host_states','inference_load','training_jobs','training_slots','card_states'):
                for r in biz[key]:edges.update(span(r))
            stamps=sorted(x for x in edges if a<=x<=b)
            segments=[];training=[];issues.extend(t.issues);issues.extend(s.issues)
            for start,end in zip(stamps,stamps[1:]):
                rec,train,problem=segment(biz,catalog,rows,t,s,start,end)
                segments.append(rec);training.extend(train);issues.extend(problem)
            q=aggregate(m,segments,900);h=aggregate(m,segments,3600)
            result=summary(m,segments,q,h,cov,s.state)
            if result['infer_gpu_kWh'] is not None:
                require(abs(result['infer_gpu_kWh']-fsum(r['group_gpu_kWh'] for r in rows))<1e-7,'GPU energy balance')
            manifest.update(site=s.metadata,inventory=len(biz['hosts']),training_source='Training/step7/revision',training_receipt='raw_training.json')
            write(out/'segments.csv',segments)
            write(out/'windows_15min.csv',q);write(out/'hourly.csv',h)
            write(out/'training_trace.csv',training,['job_id','host_id','start','duration_s','active_gpus','G_W','Cp_W','Rp_W','N_W'])
            dump(out/'raw_training.json',t.raw);dump(out/'raw_site.json',s.raw)
        require(hashes(folder)==before,'input changed during run')
        dump(out/'issues.json',issues);dump(out/'run_manifest.json',manifest);dump(out/'summary.json',result)
        return result
    except Exception as exc:
        dump(out/'rejection.json',dict(status='rejected',error=type(exc).__name__,reason=str(exc),formal=False))
        raise
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path);p.add_argument('--out',required=True,type=Path)
    p.add_argument('--inference-only',action='store_true');p.add_argument('--root',type=Path,default=ROOT)
    a=p.parse_args()
    result=run(a.folder,a.out,a.inference_only,a.root)
    print(json.dumps({k:v for k,v in result.items() if k not in ('coverage','known_peak_starts','known_hour_peak_starts')},ensure_ascii=False))
