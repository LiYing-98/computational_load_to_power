"""Frozen predictions for stationary homogeneous domains. Per-run, no serialized model cache."""
from .bridge import *
from collections import Counter,defaultdict
from decimal import Decimal
def checked(r,mode):
    need(r['unit']=='fraction','annual ratio unit')
    x=jp.ratio(r)
    need(mode in ('shared','batch_only','online_only'),'pool mode')
    for pool,key in [('batch_only','rho_online_exec'),('online_only','rho_batch_exec')]:
        need(mode!=pool or Decimal(r[key])==0,'dedicated pool '+pool+' '+r.get('start',''))
    return x
def estimate(b,C,config,selection,nh):
    energy=[[0.]*4 for _ in range(nh)]
    receipts=[]; groups={};calls=Counter()
    for g,d in C['deployments'].items():
        a=selection[g]; l=d['L'];k=d['B']
        need(a['readiness']['instance_metering_ready'],f'not ready {g} {l} {k} '+str(a['missing_inputs']))
        xl=gpu._validate(a['values'],l); xb=gpu._validate(a['values'],k)
        lr=gpu.reference(l).predict(gpu.pd.DataFrame([xl])).to_dict('records')[0]
        need(lr['fit_id']==gpu.ref.PINS[l]['fit_id'] and lr['target']=='G-perGPU','L identity')
        loads=b.loads[g][:nh];mode=config['groups'][g]['pool_mode']
        unique={r['rho_exec']:checked(r,mode) for r in loads}
        vals=gpu.raw.predict_many(k,list(unique.values()),xb)
        pred=dict(zip(unique,vals,strict=True)); win=gpu.binding(k)
        calls.update(L=1,B_batch=1,B_rows=len(vals),raw_reuse=nh*len(d['instances'])-len(vals),instance_hours=nh*len(d['instances']))
        strata=defaultdict(list)
        for i,z in b.instances[g].items():
            limits=tuple(schema.limit(C['hosts'][h],ix) for h,ix in z)
            need(None not in (x[0] for x in limits) and len(z)==d['cards'],'incomplete physical vector '+i)
            strata[limits].append(i)
        groups[g]=dict(g=g,version=d['version'],reference=lr,L=l,B=k,ratio_model=win,inputs_L=xl,inputs_B=xb,instances=b.instances[g],
              strata=[dict(limits=limits,instances=ids) for limits,ids in strata.items()])
        for j,r in enumerate(loads):
            v=pred[r['rho_exec']]
            need(v['level']==k and v['policy_version']=='raw_ratio_v2' and v['prediction_available'] and v['rho_request']==unique[r['rho_exec']] and v['candidate_id']==win['candidate_id'] and v['sha256']==win['sha256'],'B identity')
            meter=gpu.meter(lr['total_w'],v['k'],v['rho_request'],None)
            for ix,(limits,ids) in enumerate(strata.items()):
                z=gpu._physical(meter,b.instances[g][ids[0]],limits)
                m=len(ids); hits=z['capped_cards']; w=z['used_W']
                calls['meter_vectors']+=1
                for t,x in enumerate((w,meter['precap_W'],hits,meter['model_W'])):energy[j][t]+=x*m
                receipts.append(dict(**r,stratum=ix,instances=m,cards=d['cards'],L=l,B=k,fit_id=lr['fit_id'],ratio_id=win['candidate_id'],ref_W=meter['ref_W'],model_W=meter['model_W'],k_raw=v['k'],k_used=meter['k_used'],precap_W=meter['precap_W'],used_W=w,capped=hits,endpoint=meter['endpoint_override'],sample_meter=dump(z['card_meter'])))
    return energy,receipts,groups,dict(calls)
def train_profile(table,factor,threshold):
    need(type(threshold) is int and threshold==hosts.UPPER,'training threshold mismatch')
    need(type(factor) in (float,int) and 0<factor<2,'training factor')
    for x in table.values():
        need((x['N']>threshold)==(x['method']=='above'),'frozen training tier mismatch')
        mult=factor if x['N']>threshold and x['method']=='above' else 1.
        before=x['precap_W']*mult
        used=min(before,x['limit_W'])
        if mult==1:need(used==x['used_W'],'baseline limit')
        x.update(factor=mult,scenario_pre_W=before,scenario_W=used,scenario_capped=used<before)
def train_statistics(b,table,end):
    rows=[];bins=defaultdict(Counter)
    for jid,j in b.jobs.items():
        lo=b.offset(j['start']); hi=b.offset(j['end'])
        s=min(end,hi)-max(lo,0)
        if s<=0:continue
        n=j['N']; t=table[n]; count=b.job_hosts(jid); card=n*s
        facts=dict(jobs=1,card_s=card,host_s=count*s,pre_kWh=t['scenario_pre_W']*card/36e5,kWh=t['scenario_W']*card/36e5,
              capped_card_s=card*int(t['scenario_capped']),cpu_kWh=t['Cp_W']*s*count/36e5)
        for group in ('all',t['method'],f'N>{hosts.UPPER}' if n>hosts.UPPER else f'N<={hosts.UPPER}',f'N={n}',t['gpu_policy']+'/'+t['cpu_policy']):
            bins[group].update(facts)
        rows.append(dict(job_id=jid,N=n,start=j['start'],end=j['end'],age_open_s=max(-lo,0),remaining_s=max(0,hi-end),remaining_gpu_s=n*max(0,hi-end),nodes=count,method=t['method'],**facts))
    for k in ('exact','above','below','interpolation','direct','native',f'N>{hosts.UPPER}','all'):
        bins[k].update({f:0 for f in ['jobs','card_s','host_s','kWh','pre_kWh','capped_card_s','cpu_kWh']})
    return rows,dict(bins)
def ledger(b,c,P,cfg):
    rows=[]
    def add(src,target,field,old,v,unit,origin,mode,scope,assumption,checked=False):
        rows.append(dict(source_id=src,effective_id=target,field=field,original=dump(old),effective=dump(v),unit=unit,source_key=origin,method=mode,scope=scope,assumption=assumption,confirmed=checked,version=cfg['version'],start=b.start,end=b.end))
    for k,v in c['site'].items():
        add(b.meta['site_id'],c['site']['site_id'],k,b.meta.get(k),v,{'aux_kW':'kW','n_hosts':'台','n_cards':'卡','light_kW':'kW'}.get(k,'SI / key'),cfg['site']+'#'+k,'design','site','single equivalent zone, synthetic calendar')
    for k,v in P.items():
        src=next(iter(b.hosts.values()))
        add(src['hardware_id'],P['hardware_id'],k,src.get(k),v,'W if marked',cfg['hardware']+'#'+k,'declared scenario',str(len(b.hosts))+' hosts',P['hardware_source'])
    for g,d in c['deployments'].items():
        m=cfg['groups'][g];p=m['profile']
        row,base=hosts.source_row(cfg,p)
        for k,v in dict(d['features'],L=d['L'],B=d['B'],cards=d['cards'],ref_id=b.groups[g]['ref_id']).items():
            add(m['features_key'],p,k,base.get(k),v,'model native',cfg['source']+'#'+row+'/'+k if k in base else 'groups.'+g+'.'+k,'projection' if k in base and base[k]==v else 'scenario',g+' '+str(len(d['instances']))+' instances',cfg['basis'])
    for n in sorted({j['N'] for j in b.jobs.values()}):
        add('pending_training_'+str(n),'S01 F + C0','template',None,hosts.job(P,n),'W/card, W/host',cfg['hardware']+'#training','transfer','N='+str(n),P['training']['basis'])
    return rows
