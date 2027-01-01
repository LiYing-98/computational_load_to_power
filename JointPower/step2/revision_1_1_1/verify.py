"""Independent, standard-library only. Reconstruct from sealed receipts, never import prediction code."""
from pathlib import Path
from datetime import datetime,timedelta
from decimal import Decimal,localcontext
from collections import defaultdict,Counter
from itertools import zip_longest
import argparse,json,csv,gzip,hashlib,math,sys,time
N=Path(__file__).resolve().parent
E='infer_gpu train_gpu bare cpu_split residual_split direct whole server shared it cooling aux loss center infer_pre train_pre infer_model train_cpu train_residual infer_cpu infer_residual'.split()
T='duration_s active_node_s active_gpu_s unused_gpu_s inference_gpu_s whole_gpu_s train_capped_s infer_capped_s standby_s idle_s off_s center_valid_s valid_s unmet_s out_band_s DX_s FC_s switches'.split()
K=T+[k+'_kWh' for k in E]+['shortfall_kWh','heat_deficit_kWh']
def need(x,msg):
    if not x:raise ValueError(msg)
def get(p):
    if p.suffix=='.gz':
        with gzip.open(p,'rb') as f:return json.load(f)
    return json.loads(p.read_bytes())
def rows(p):
    with (gzip.open(p,'rt',encoding='utf-8-sig',newline='') if p.suffix=='.gz' else p.open('r',encoding='utf-8-sig',newline='')) as f:
        r=csv.DictReader(f);need(len(set(r.fieldnames))==len(r.fieldnames),'header')
        for v in r:
            need(None not in v and None not in v.values(),'width')
            yield v
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def sig(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def verify_seal(d,n='seal.json'):
    if n=='seal.json':
        import importlib.util
        spec=importlib.util.spec_from_file_location('telemetry',N/'src/telemetry.py')
        trace=importlib.util.module_from_spec(spec);spec.loader.exec_module(trace)
        trace.audit(d)
    m=get(d/n)
    for name,value in m.items():
        need((d/name).resolve().is_relative_to(d.resolve()) and sha(d/name)==value,'digest '+name)
    return len(m)
def reject(f,why):
    try:f()
    except ValueError as e:
        need(why in str(e),str(e));return str(e)
    raise AssertionError('not rejected '+why)
def check(d):
    total=verify_seal(d)
    z=get(d/'summary.json');cfg=get(d/'binding.json');rate=cfg['rates'];site=cfg['site']
    root=N/'audit/biz'/z['scenario_id']
    auth=get(root/'verification.json')
    need(auth['status']=='PASS' and z['business_version']==auth['business_version'],'business')
    lock=cfg['lock']
    need(lock['run']==d.name==z['run'] and lock['id']==z['run_id']==get(d/'complete.json')['run_id'],'trajectory identity')
    need(sha(d/'seal.json')==get(d/'complete.json')['seal'],'final seal')
    need(lock['inputs']['binding']==sha(N/'configs'/(d.parent.name+('_rated' if d.name.startswith('rated') else '')+'.json')),'configuration receipt')
    for name in ('hardware','site'):
        need(lock['inputs'][name]==sha(N/'configs'/cfg['explicit'][name]),'bound '+name)
    for name,h in cfg['dependencies'].items():
        if name.startswith('JointPower/step2/revision_1_1_1/'):need(sha(N/name.split('/',3)[3])==h,'code changed '+name)
    need(sig(cfg['dependencies'])==lock['dependencies'],'dependencies')
    need(z['energy_complete'] is True and z['formal'] is False and z['scope']=='planning','coverage')
    need(z['duration_s']==z['center_valid_s'] and z['duration_s']==z['valid_s'],'effective seconds')
    origin=datetime.fromisoformat(z['start']);stamp=datetime.fromisoformat
    need(origin.utcoffset()==timedelta(hours=8) and origin.isoformat()==z['start'],'zone')
    errs={};count=Counter()
    def eq(x,y,unit,key,where):
        a=float(x);b=float(y);dif=abs(a-b);count[unit]+=1
        if unit not in errs or dif>errs[unit]['max']:errs[unit]=dict(max=dif,field=key,at=where)
        if unit in ('s','count'):ok=a==b
        elif unit=='ratio':ok=math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-10)
        else:ok=math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-6)
        if not math.isfinite(a+b) or not ok:raise ValueError(f'{where} {key} {x} vs {y}')
    # Regenerate card readings from raw factors and the pre-cap reference.
    groups=get(d/'deployments.json.gz')
    width=cfg['profile']['cards']; cap=cfg['profile']['limit_W'] if cfg['profile'].get('limit_W') is not None else cfg['profile']['gpu_tdp_W']
    load={(r['start'],r['group_id']):r for r in rows(root/'loads.csv')}
    powers=defaultdict(Counter);seen=set();max_infer=0;max_train=0
    addresses=set();infer_hosts=set()
    for g,m in groups.items():
        for i,pairs in m['instances'].items():
            for h,k in pairs:
                need((h,k) not in addresses and 0<=k<width,'assignment '+i)
                addresses.add((h,k));infer_hosts.add(h)
    with localcontext() as ctx:
        ctx.prec=128
        for r in rows(d/'inference.csv.gz'):
            at=r['start'];g=r['group'];key=(at,g);m=groups[g]
            need(key not in seen and key in load,'inference duplicate or missing')
            seen.add(key)
            for v in ('rho_exec','rho_online_exec','rho_batch_exec','end','unit'):need(r[v]==load[key][v],'load '+v)
            u=Decimal(r['rho_exec']);need(u==Decimal(r['rho_online_exec'])+Decimal(r['rho_batch_exec']) and 0<=u<=1,'exact ratio')
            k=1 if u==1 else float(r['k_raw'])
            eq(r['k_used'],k,'ratio','endpoint',at)
            raw=m['reference']['total_w'];n=int(r['cards']);p=raw*k/n;mult=len(m['instances'])
            need(len(m['strata'])==1 and int(r['instances'])==mult and len(m['strata'][0]['limits'])==n,'stratum')
            used=0;hit=0;max_infer=max(max_infer,p)
            for card in json.loads(r['sample_meter']):
                need(card['limit_W']==cap and card['limit_source']==('TDP' if cfg['profile']['limit_W'] is None else 'actual_limit'),'cap')
                w=min(p,cap);eq(card['used_W'],w,'W','card',at)
                used+=w;hit+=int(w<p)
            eq(r['used_W'],used,'W','instance',at);need(hit==int(r['capped']),'hit')
            powers[at].update(dict(infer_gpu=used*mult,infer_pre=raw*k*mult,infer_model=raw*float(r['k_raw'])*mult,hit=hit*mult))
    need(len(seen)==len(groups)*z['hours'],'inference hours')
    del load
    lib=get(d/'training.json');table=lib['table'];tp={};jobs=defaultdict(list);stop=z['end']
    ex=lock['design']
    if ex:
        need(ex['tier']==z['stress'] and ex['sha256']==sha(N/'configs/stress.json') and lib['factor']==ex['parameters'][z['stress']],'experiment receipt')
    else:need(z['stress'] is None and lib['factor']==1,'no stress')
    need(z['limit_W']==cap and z['limit_origin']==('omitted' if d.name.startswith('rated') else 'explicit'),'limit origin')
    for key,v in table.items():
        n=int(key);l=v['lower_cards'];h=v['upper_cards']
        a=v['lower']['W'];b=v['upper']['W'];t=(n-l)/(h-l) if l!=h else 0
        w=(1-t)*a+t*b
        eq(w,v['card_W'],'W','reference',n)
        ratio=cfg['profile']['gpu_tdp_W']/v['source_gpu_tdp_W']
        pre=w*ratio
        eq(pre,v['precap_W'],'W','transfer',n)
        if n>64 and v['method']=='above':pre*=lib['factor']
        eq(pre,v['scenario_pre_W'],'W','stress',n)
        cp=v['cpu_source']['W']*sum(cfg['profile']['cpu_tdps_W'])/v['source_cpu_total_W']
        eq(cp,v['Cp_W'],'W','cpu policy',n)
        max_train=max(max_train,pre)
        tp[n]=(min(cap,pre),pre,cp,int(pre>cap))
    byjob=Counter()
    for j in rows(root/'job_placement.csv.gz'):
        l=max(j['start'],z['start']);h=min(j['end'],stop)
        if h<=l:continue
        n=int(j['allocated_gpus']);nodes=int(j['nodes'])
        used,pre,cp,hits=tp[n];jid=j['job_id']
        vals=(jid,n,nodes,used*n,pre*n,cp*nodes,hits*n)
        jobs[l].append((1,vals));jobs[h].append((-1,vals))
        dt=int((stamp(h)-stamp(l)).total_seconds())
        byjob.update(dict(active_gpu_s=n*dt,active_node_s=nodes*dt,train_gpu_kWh=used*n*dt/3600000,train_capped_s=hits*n*dt,jobs=1))
    for f in ('active_gpu_s','active_node_s','train_gpu_kWh','train_capped_s'):eq(z[f],byjob[f],'s' if f.endswith('_s') else 'kWh',f,'jobs')
    need(byjob['jobs']==lib['statistics']['all']['jobs'],'job count')
    rates=cfg['profile']['states_W']
    base=get(N/'audit/cross/whole.json.gz')['segments'] if d.parent.name=='C' and d.name=='compat750' else None
    windows={k:iter(rows(d/(k+'.csv'))) for k in ['quarter','hour','day','month']}
    physical=iter(rows(root/'quarter.csv')); acc={k:Counter() for k in windows}
    left={k:z['start'] for k in windows};full=Counter();end=z['start'];thermal=cfg['initial'];active={};extremes={'quarter':[],'hour':[]};checked=Counter();lo=math.inf;hi=-math.inf
    def compare(r,a,start,end,k):
        need(r is not None and r['start']==start and r['end']==end,k+' clock '+start)
        for name in ('server','shared','it','cooling','aux','loss','center'):
            eq(r[name+'_valid_s'],a['duration_s'],'s',name+' complete '+k,start)
            eq(r['known_'+name+'_kWh'],a[name+'_kWh'],'kWh','known '+name,start)
        for name in K:eq(r[name],a[name],'s' if name in T else 'kWh',name,start)
    for i,row in enumerate(rows(d/'segments.csv.gz')):
        t=row['start'];u=row['end'];dt=int(row['duration_s'])
        need(end==t and dt>0 and stamp(t)+timedelta(seconds=dt)==stamp(u) and (stamp(t).minute%15)*60+stamp(t).second+dt<=900,'event time '+t)
        need(json.loads(row['thermal_before'])==thermal,'thermal gap '+t)
        thermal=json.loads(row['thermal_after'])
        need(thermal['start']==u and thermal['mode']==row['mode_end'],'thermal clock '+u)
        eq(thermal['T_C'],row['T1_C'],'C','thermal',t)
        lo=min(lo,float(row['T_min_C']));hi=max(hi,float(row['T_max_C']))
        need(float(row['center_valid_s'])==float(row['valid_s'])==dt,'invalid seconds')
        for sign,values in sorted(jobs.pop(t,[])):
            jid=values[0]
            if sign<0:need(active.pop(jid)==values,'job release')
            else:need(jid not in active,'duplicate job');active[jid]=values
        need(row['jobs_sha256']==sig(sorted(active)),'job hash '+t)
        cards,nodes,tr,pre,cp,hit=[math.fsum(a[k] for a in active.values()) for k in range(1,7)]
        eq(row['active_node_s'],nodes*dt,'s','node',t);eq(row['active_gpu_s'],cards*dt,'s','training',t)
        inf=powers[t[:13]+':00:00+08:00']
        eq(row['train_capped_s'],hit*dt,'s','training cap',t);eq(row['infer_capped_s'],inf['hit']*dt,'s','infer cap',t)
        eq(row['inference_gpu_s'],len(addresses)*dt,'s','residence',t)
        eq(sum(int(row[k]) for k in ['active_gpu_s','inference_gpu_s','unused_gpu_s','whole_gpu_s']),site['n_cards']*dt,'s','all slots',t)
        eq(float(row['bare_s'])+float(row['inactive_s']),row['unused_gpu_s'],'s','unused split',t)
        val=dict(infer_gpu=inf['infer_gpu'],infer_pre=inf['infer_pre'],infer_model=inf['infer_model'],train_gpu=tr,train_pre=pre,train_cpu=cp,
            train_residual=nodes*rate['Rp_W'],infer_cpu=len(infer_hosts)*rate['C_W'],infer_residual=len(infer_hosts)*rate['R_W'],direct=0,
            whole=sum(rates[k]*int(row[k+'_s'])/dt for k in ['standby','off','idle']),bare=sum(rates[k]*int(row[k+'_s']) for k in ['bare','inactive'])/dt)
        val.update(cpu_split=cp+val['infer_cpu'],residual_split=val['train_residual']+val['infer_residual'])
        v={k:x/1000 for k,x in val.items()};v['server']=math.fsum(v[k] for k in E[:7])
        v.update(shared=float(row['shared_kW']),cooling=float(row['cooling_kW']),aux=site['aux_kW'])
        v['it']=v['server']+v['shared'];v['center']=v['it']/site['eta_IT']+(v['cooling']+v['aux'])/site['eta_nonIT']
        v['loss']=v['center']-v['it']-v['cooling']-v['aux']
        for k in E:eq(row[k+'_kW'],v[k],'kW',k,t)
        eq(float(row['center_kW']),sum(float(row[k+'_kW']) for k in ('it','cooling','loss','aux')),'kW','AC',t)
        if base:
            src=base[i];need(src['start']==t and src['end']==u and src['facility']['next_state']==thermal,'C state')
            for k in E:
                if k in src['power_kW']:eq(src['power_kW'][k],float(row[k+'_kW']),'kW','Step1 '+k,t)
        a={k+'_kWh':p*dt/3600 for k,p in v.items()}
        a.update({k:float(row[k]) for k in T+['shortfall_kWh','heat_deficit_kWh']})
        for k in ('cooling','loss','center'):eq(row['known_'+k+'_kWh'],a[k+'_kWh'],'kWh','valid '+k,t)
        end=u;full.update(a)
        for unit,at in [('quarter',int(u[14:16])%15==0 and u[17:19]=='00'),('hour',t[:13]!=u[:13]),('day',t[:10]!=u[:10]),('month',t[:7]!=u[:7])]:
            acc[unit].update(a)
            if at or u==stop:
                x=next(windows[unit],None);compare(x,acc[unit],left[unit],u,unit);checked[unit]+=1
                if unit=='quarter':
                    raw=next(physical);need(raw['start']==x['start'],'physical clock')
                    for f,g in [('training_s','active_node_s'),('train_gpu_s','active_gpu_s'),('infer_gpu_s','inference_gpu_s'),('whole_gpu_s','whole_gpu_s'),('standby_s','standby_s'),('idle_s','idle_s'),('off_s','off_s')]:eq(raw[f],x[g],'s',g,x['start'])
                    eq(int(raw['bare_s'])+int(raw['inactive_s']),x['unused_gpu_s'],'s','unused',x['start'])
                if unit in extremes:extremes[unit].append((acc[unit]['center_kWh']*(4 if unit=='quarter' else 1),x['start']))
                acc[unit].clear();left[unit]=u
    need(all(next(g,None) is None for g in windows.values()) and end==stop and not (set(jobs)-{stop}),'calendar coverage')
    compare(z,full,z['start'],stop,'totals')
    for unit,label in [('quarter','15m'),('hour','hour')]:
        power=extremes[unit];peak=max(a for a,t in power)
        eq(z['peak_'+label+'_kW'],peak,'kW','peak',unit)
        need(z['peak_'+label+'_at']==next(t for a,t in power if a==peak),'peak time '+unit)
        eq(z['peak_'+label+'_ties'],sum(a==peak for a,t in power),'count','ties',unit)
        mag=sorted(a for a,t in power)
        eq(z['min_'+label+'_kW'],mag[0],'kW','min',unit)
        for pct in [50,95,99]:
            j,m=divmod(pct*(len(mag)-1),100)
            eq(z[f'p{pct}_{label}_kW'],mag[j]+(mag[j+1]-mag[j])*m/100,'kW','quantile',unit)
    eq(z['pue'],full['center_kWh']/full['it_kWh'],'ratio','pue','total')
    eq(z['load_factor'],full['center_kWh']/z['hours']/z['peak_15m_kW'],'ratio','load','total')
    final=get(d/'checkpoints'/(str(z['duration_s'])+'.json'))
    need(final['thermal']==thermal and final['lock']==cfg['lock'],'checkpoint final')
    for p in (d/'checkpoints').glob('*.json'):
        cp=get(p);need(cp.pop('checksum')==sig(cp) and cp['lock']==cfg['lock'],'signed checkpoint')
    need(z['cooling_satisfied']==(z['unmet_s']==0) and z['within_band']==(z['out_band_s']==0),'cooling flag')
    need(all(float(q['used_W'])==min(float(q['precap_W']),cap) for q in table.values()),'training raw')
    if not ex:need(max_infer<cfg['profile']['gpu_tdp_W'] and max_train<cfg['profile']['gpu_tdp_W'],'uncapped exceeds rated')
    eq(z['mean_kW'],full['center_kWh']/z['hours'],'kW','mean','total')
    for u in ('infer','train'):
        need(z[u+'_pre_kWh']+1e-6>=z[u+'_gpu_kWh'],'negative clipped energy')
    measured=errs.copy();checks=dict(count)
    neg=[]
    bad=dict(next(rows(d/'quarter.csv')));ref={k:float(bad[k]) for k in K};bad['center_kWh']=float(bad['center_kWh'])+1
    neg.append(reject(lambda:compare(bad,ref,bad['start'],bad['end'],'quarter'),'center_kWh'))
    neg.append(reject(lambda:compare(None,{},stop,stop,'hour'),'hour clock'))
    neg.append(reject(lambda:eq(z['peak_15m_kW']+1,max(x for x,t in extremes['quarter']),'kW','peak','bad'),'peak'))
    neg.append(reject(lambda:eq(z['pue'],z['center_kWh']/z['server_kWh'],'ratio','pue','bad'),'pue'))
    return dict(status='PASS',case=z['scenario_id'],run=z['run'],files=total,events=i+1,checked=checked,training_jobs=byjob['jobs'],min_C=lo,max_C=hi,
        maximum_W=dict(infer=max_infer,train=max_train),clipped_kWh={u:z[u+'_pre_kWh']-z[u+'_gpu_kWh'] for u in ('infer','train')},checks=checks,max_abs=measured,negative=neg,step1=bool(base))
def main():
    ap=argparse.ArgumentParser();ap.add_argument('cases',nargs='*');ap.add_argument('--record',action='store_true');ap.add_argument('--files',action='store_true');a=ap.parse_args()
    if a.files:
        print('files',verify_seal(N,'index.json'))
        if not a.cases:return
    for item in a.cases or [r['case']+'/'+r['track'] for r in rows(N/'JointPower_step2_revision_执行包/reference/tracks.csv')]:
        p=N/'results'/item;t=time.perf_counter();e=check(p)
        file=N/'audit'/('independent_'+item.replace('/','_')+'.json')
        if a.record:
            import sys
            sys.path.insert(0,str(N/'tests'))
            import stable111
            stable111.atomic(file,stable111.encode(e))
        else:need(e==get(file),'offline discrepancy '+item)
        print(item,e['status'],e['events'],round(time.perf_counter()-t,2),flush=True)
if __name__=='__main__':main()
