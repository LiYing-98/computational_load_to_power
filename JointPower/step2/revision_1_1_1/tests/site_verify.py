"""Independent standard-library audit. No imports from simulation code.
Initial build: python -I -S -B -X utf8 tests/site_verify.py --record
Read-only audit: python -I -S -B -X utf8 tests/site_verify.py
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
import csv,gzip,hashlib,json,sys,math,argparse
from pathlib import Path
from datetime import datetime,timedelta
from copy import deepcopy
N=Path(__file__).resolve().parents[1]
A=N/'audit/site';D=A/'partial';K=N/'JointPower_step2_revision_执行包'
NAMES='server shared it cooling aux loss center'.split()
PRIMARY='control unknown_count zero_count mixed aux_zero aux_unknown thermal_prefix'.split()
CASES=PRIMARY+['disjoint','boundary','interrupted','repaired']
def need(ok,why):
    if not ok:raise ValueError(why)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):
    b=p.read_bytes()
    return json.loads(gzip.decompress(b) if p.suffix=='.gz' else b)
def table(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def plus(t,d):return (datetime.fromisoformat(t)+timedelta(seconds=d)).isoformat()
def near(x,y,label):
    need(type(x) in (float,int,str) and x!='' and math.isclose(float(x),y,rel_tol=1e-9,abs_tol=1e-6),label+' '+str(x)+' != '+str(y))
def row_check(row,series):
    span=sum(x[2] for x in series)
    need(row['start']==series[0][0] and row['end']==series[-1][1] and int(row['duration_s'])==span,'clock')
    gaps=json.loads(row['missing']) if row['missing'] else {}
    for k in NAMES:
        valid=math.fsum(x[3][k][0] for x in series)
        known=math.fsum(x[3][k][1] for x in series)
        if valid.is_integer():need(float(row[k+'_valid_s'])==valid,k+' coverage')
        else:near(row[k+'_valid_s'],valid,k+' coverage')
        v=row['known_'+k+'_kWh']
        near(0 if v in (None,'') and not valid else v,known,k+' known')
        if valid==span:
            near(row[k+'_kWh'],known,k+' total')
            need(k not in gaps,k+' spurious missing')
        else:
            need(row[k+'_kWh'] in (None,''),k+' incomplete')
            m=next(x for x in series if x[3][k][0]<x[2])
            iso,why,start,orig=gaps[k]
            need(why and start==m[0] and orig==m[3][k][0] and iso==plus(start,orig),k+' first missing')
def events(items):
    refs=[]
    for i,it in enumerate(items):
        a=it['active'];y=it['receipt'];r=it['event'];s=r['start'];n=r['duration_s']
        if i:
            need(refs[-1][1]==s,'event order')
            need(items[i-1]['after']==it['before'],'state continuity')
        need(y['next_state']==it['after'] and s==y['start'] and y['duration_s']==n,'event identity')
        if it['before'] is None:need(not it['after'] and not y['valid_s'],'invalid restart')
        else:need(it['before']['start']==s,'state clock')
        server=math.fsum(r[k+'_kW'] for k in ('infer_gpu','train_gpu','bare','cpu_split','residual_split','direct','whole'))
        need(r['direct_kW']==0,'direct/split conflict')
        near(r['server_kW'],server,'server kW')
        near(y['window']['server_kW'],server,'facility input')
        shared=0.;complete=True
        for group in y['external']['trace']['items']:
            g=group['group'];req=a['plan']['groups'][g][0]
            need(group['id']==req['id'] and group['count']==req['count'] and group['device']==req['device'],'group identity')
            if group['count'] is None:complete=False
            else:shared+=group['count']*group['unit_W']/1000
        near(y['external']['known_shared_kW'],shared,'known shared')
        if complete:near(y['it_kW'],server+shared,'IT kW')
        else:need(y['it_kW'] is y['shared_kW'] is None,'incomplete IT')
        valid=0.;cool=0.
        for step in y['thermal']['segments']:
            near(step['start_s'],valid,'thermal prefix order')
            valid+=step['duration_s']
            cool+=step['P_cool_kW']*step['duration_s']/3600
        near(valid,y['valid_s'],'thermal duration')
        near(y['known_cooling_kWh'],cool,'thermal integral')
        need(valid<=n and (valid==n)==(it['after'] is not None),'thermal state completeness')
        ax=a['aux_kW'];need(ax==y['aux_kW'],'aux receipt')
        overlap=valid if complete and ax is not None else 0.
        ei=(server+shared)*overlap/3600
        ef=cool+ax*overlap/3600 if overlap else 0.
        loss=ei*(1/a['eta_IT']-1)+ef*(1/a['eta_nonIT']-1)
        center=ei/a['eta_IT']+ef/a['eta_nonIT']
        near(center,ei+ef+loss,'PSD')
        met=dict(server=(n,server*n/3600),shared=(n if complete else 0,shared*n/3600),
                 it=(n if complete else 0,(server+shared)*n/3600),cooling=(valid,cool),
                 aux=(0 if ax is None else n,(ax or 0)*n/3600),loss=(overlap,loss),center=(overlap,center))
        ref=(s,plus(s,n),n,met)
        row_check(r,[ref]);refs.append(ref)
    return refs
def verify_case(k):
    d=D/k;data=read(d/'events.json.gz');refs=events(data)
    n=len(refs)
    need(n==(4 if k in PRIMARY+['disjoint'] else 10),'segment count')
    counts={}
    for step in ('quarter','hour','day','month','summary'):
        rows=table(d/(step+'.csv')) if step!='summary' else [read(d/'summary.json')]
        counts[step]=len(rows)
        pos=0
        for q in rows:
            lo=pos
            while pos<n and refs[pos][1]<=q['end']:pos+=1
            need(pos>lo,'empty group')
            row_check(q,refs[lo:pos])
            if step!='summary':need(bool(q['reason'])==bool(q['missing']),'reason')
        need(pos==n,'incomplete groups')
    z=rows[0];whole=k in ('control','zero_count','repaired')
    need(whole==z['energy_complete'],'energy mask')
    if whole:
        near(z['pue'],z['center_kWh']/z['it_kWh'],'PUE')
        near(z['mean_kW'],z['center_kWh']*3600/z['duration_s'],'mean')
    else:
        for key in 'pue mean_kW load_factor peak_15m_kW peak_hour_kW'.split():need(z[key] is None,key+' not masked')
    if n==10:
        need(counts==dict(quarter=8,hour=2,day=2,month=2,summary=1),'boundary counts')
        for cut in (3150,4050):
            snap=read(d/(str(cut)+'.json'));covered=[x for x in refs if x[1]<=snap['time']]
            need(sum(x[2] for x in covered)==cut and snap['state']==data[len(covered)-1]['after'],'snapshot clock')
            need(snap['can_continue']==(k!='interrupted' or cut==3150),'snapshot recovery')
            for name,subset in [('quarter',covered[-1:]),('hour',[r for r in covered if r[0][:13]==snap['time'][:13]]),('sum',covered)]:
                acc=snap[name]
                for col in NAMES:
                    near(acc[col+'_valid_s'],math.fsum(r[3][col][0] for r in subset),name+' '+col+' seconds')
                    near(acc[col+'_kWh'],math.fsum(r[3][col][1] for r in subset),name+' '+col+' known')
    if k=='disjoint':need(z['aux_valid_s']==z['it_valid_s']==1800 and z['center_valid_s']==0,'intersection')
    if k=='thermal_prefix':
        near(z['center_valid_s'],423.7087326169067,'fractional seconds')
        near(z['known_center_kWh'],1.6944112460885845,'prefix energy')
    if k in ('unknown_count','zero_count'):
        near(z['known_it_kWh'],12.296829788408623,'known IT')
        near(z['known_shared_kWh'],.6966,'known shared')
    if k=='mixed':need(z['shared_valid_s']==1800 and z['known_shared_kWh']>1,'mixed coverage')
    return dict(segments=n,counts=counts,source=sha(d/'events.json.gz'),
                components={p:[z[p+'_kWh'],z['known_'+p+'_kWh'],z[p+'_valid_s']] for p in NAMES},
                first_missing=z['missing'],thermal_complete=z['thermal_complete'],energy_complete=z['energy_complete'])
def mutation(k,field,val,reason):
    data=read(D/k/'events.json.gz')
    if field=='before':data[1]['before']=deepcopy(data[0]['before'])
    else:data[0]['event'][field]=val
    try:events(data)
    except ValueError as e:
        need(reason in str(e),'wrong rejection '+str(e));return str(e)
    raise ValueError('missed negative '+field)
def readback_inputs(edits):
    x=read(N/'configs/site_C.json')
    for path,v in edits.items():
        u=x
        keys=path.split('.')
        for name in keys[:-1]:u=u[int(name) if name.isdigit() else name]
        k=int(keys[-1]) if keys[-1].isdigit() else keys[-1]
        if v=='(remove)':
            if type(u)==list or k in u:del u[k]
        else:u[k]=deepcopy(v)
    return x

def verify_driver(t):
    ident=t['id'];a=t['actual'];raw=t['raw']
    v=readback_inputs(raw['edits']);s=v['spec']
    r=s['room'];c=a['solver'];f=s['fc'];m=s['mass'];d=s['dx'];ct=s['control']
    l=r['length_m'];w=r['width_m'];h=r['height_m'];area=l*w;vol=r.get('air_volume_m3',area*h)
    wall=r.get('wall_exposed_m2',2*(l+w)*h);roof=r.get('roof_exposed_m2',area)
    cap=vol*r['rho_kg_m3']*r['cp_kJ_kgK']
    if m['mode']=='C1':cap*=m['k_C']
    elif m['mode']=='C2':cap+=sum(i['mass_kg']*i['cp_kJ_kgK']*i['alpha'] for i in m['components'])
    cold=d['t_in_rated_C']-d['evap_gap_K'];hot=d['t_out_rated_C']+d['cond_gap_K']
    cfg=dict(C=cap,Genv=(wall*r['wall_U_W_m2K']+roof*r['roof_U_W_m2K'])/1000,
         Gair=vol*r['rho_kg_m3']*r['cp_kJ_kgK']*r['ach_per_h']/3600,
         light=r['light_W_m2']*area/1000,other=r['other_sensible_kW'],solar=r['solar_area_m2']*r['solar_effective_fraction']/1000,
         dx_eta=d['q_rated_per_unit_kW']/d['p_rated_per_unit_kW']*(hot-cold)/(cold+273.15),
         dx=d['available_cooling_kW'],cop_floor=d.get('cop_min_outdoor_C',15),shared=s['shared_capacity_kWth'],
         dt_us=ct['dt_s']*1e6,refine_us=ct['refine_dt_s']*1e6,tau=ct['restore_tau_s'],ramp=ct['ramp_kWth_s'],target=ct['normal_target_C'],
         H=s['strategies'][v['strategy']]['entry_margin_K'],center=s['strategies']['fixed']['center_C'],h=s['strategies']['fixed']['half_band_K'],
         FC_reentry=s['strategies'][v['strategy']].get('cap_reentry_fraction',.005))
    if f['enabled']:
        cp=f['cp_J_kgK'] if 'cp_J_kgK' in f else 1000*f['cp_kJ_kgK']
        flow=f.get('Vmax_m3_s',f.get('Vmax_m3_h',0)/3600)
        if 'n_enabled' in f:flow=f['n_enabled']*f.get('unit_m3_s',f.get('unit_m3_h',0)/3600)
        cfg.update(fc_K=f['epsilon_net']*f['rho_kg_m3']*cp*flow/1000,flow=flow,
                   fc_a=f['epsilon_net']*f['rho_kg_m3']*cp*f['eta_eq']/f.get('dp_eq_Pa',700))
        need(c['fc_cap']==f.get('Q_limit_kWth') and c['fc_indoor']==f['room_domain_C'] and c['fc_outdoor']==f['outside_domain_C'],ident+' FC bounds')
    need(c['fc_enabled']==f['enabled'] and c['indoor']==d['room_domain_C'] and c['outdoor']==d['outside_domain_C'] and
         c['band']==ct['scenario_band_C'] and c['pref']==s.get('initial_preference','DX') and a['therm0']==v['initial'],ident+' domains/seed')
    for k,val in cfg.items():near(c[k],val,ident+' '+k)
    if a['first']:
        t=v['initial']['T_C'];to=a['weather']['T_out_C'];sun=a['weather']['solar_W_m2']
        for k,val in dict(Q_env_kW=cfg['Genv']*(to-t),Q_air_kW=cfg['Gair']*(to-t),Q_solar_kW=cfg['solar']*sun,
                          Q_light_kW=cfg['light'],Q_other_kW=cfg['other']).items():near(a['first'][k],val,ident+' '+k)
    p=v['plan'];shared=p.get('total_kW')
    if 'groups' in p:
        shared=0.;complete=True
        for g in ('network','storage','rack_it'):
            rows=p['groups'].get(g)
            if rows is None:complete=False;continue
            if type(rows)!=list:shared+=rows;continue
            for item in rows:
                n=item.get('count')
                w=item.get('unit_W',{'dell_z9864f_atis':1063.73,'ibm_fs5300_12':662,'aten_kg0016_220':34.6}.get(item.get('device')))
                extra=item.get('extra_optics_W') if item.get('optics_excluded') else 0
                if None in (n,w,extra):complete=False;continue
                shared+=n*(w+extra)/1000
        if not complete:shared=None
    if shared is None:need(a['shared_kW'] is a['it_kW'] is a['center_kW'] is None,ident+' missing')
    else:
        near(a['shared_kW'],shared,ident+' shared')
        near(a['it_kW'],11.600229788408623+shared,ident+' IT')
    need(v['aux_kW']==a['aux_kW'] and a['psd']['eta_IT']==v['eta_IT'] and a['psd']['eta_nonIT']==v['eta_nonIT'],ident+' branch')
    if a['center_kW'] is not None:
        load=a['it_kW']/v['eta_IT']+(a['cooling_kW']+a['aux_kW'])/v['eta_nonIT']
        near(a['center_kW'],load,ident+' independent inlet')
        near(a['loss_kW'],load-a['cooling_kW']-a['it_kW']-a['aux_kW'],ident+' independent loss')
def run():
    tests=[]
    def add(num,criterion,want,actual,entry,negative=False,**extra):
        need(actual is not None and want is not None,num)
        tests.append(dict(id=num,criterion=criterion,expected=want,actual=actual,entry=entry,status='PASS',negative=negative,**extra))
    def evidence(label):
        path=N/'logs'/('site_'+label+'.json')
        log=read(path)
        script=N/'tests'/('site_'+label+'.py') if label!='control' else K/'controls/check_partial.py'
        need(log['exit']==0 and log['stdout'] and log['script_sha256']==sha(script),'stale '+label)
        return log
    logs={x:evidence(x) for x in ('old','partial','fields','control','api')}
    probe=read(A/'old_probe_site.json');missing=read(A/'old_probe_missing.json')
    need(probe['exit']==missing['exit']==0 and probe['stdout']['n']==49,'old probes')
    need(probe['stdout']['tests']['spec.control.initial_C']['same_numeric_window_as_original'],'legacy alias')
    legacy=missing['stdout']['cases']['unknown_count']['hour']
    need(legacy['shared_kWh']==legacy['it_kWh']==0,'legacy subtotal')
    add('site.legacy.missing','R4.01','legacy misreports unknown as complete zero',legacy,'baseline reproduction')
    F=read(A/'fields.json');reg=read(A/'register.json')
    need(F['script']==logs['fields']['script_sha256'] and F['plan']==list(reg) and not F['failures'],'field source')
    ids={t['id'] for t in F['tests']}
    need(len(ids)==len(F['tests'])==F['n'] and F['status']=='PASS','duplicate field test')
    for r in reg.values():
        need(r['test_ref'] in ids and set(r['tests'].values())<=ids,'test link')
        if r['kind'] in ('input','recommended'):need(set(r['tests'])=={'baseline','omitted','change','invalid'},'quartet')
    for t in F['tests']:
        need(t['status']=='PASS' and t['id'] and t['criterion'] and t['actual'] and t['expected'],'field evidence')
        a=t['actual'];p=t['id'];ref=t['expected']
        if t['negative']:need(type(a)==str and a!='accepted' and t.get('error',a)==a,'negative '+p)
        if type(a)==dict and 'solver' in a and 'edits' in t['raw']:verify_driver(t)
        if p.startswith('site.branch.'):
            for k,target in ref.items():
                value=a
                for kk in k.split('.'):value=value[kk]
                if type(target)==str:need(value==target,p)
                else:near(value,target,p)
        if p.startswith('site.short.'):need(a['unmet_s']>0,p)
        if p.startswith('site.reentry.'):need(a['selected']==ref,p)
        if p=='site.weather.mapping':need(ref==a and len(a)==24,p)
        tests.append(t)
    export=read(N/'audit/partial_windows.json')
    external=json.loads(logs['control']['stdout']);need(external['mode']=='check_export' and external['input_sha256']==sha(N/'audit/partial_windows.json') and external['status']=='PASS','partial checker')
    add('site.external.R4','R4.03','check_export 7 × 5 × 7',external,'KIT/controls/check_partial.py')
    for k in CASES:
        a=verify_case(k)
        if k in PRIMARY:
            for path,h in export['cases'][k]['refs'].items():need(sha(D/k/path)==h,k+' export source')
        criterion='R4.03' if k in PRIMARY else 'R4.02' if k=='disjoint' else 'R4.01'
        add('site.trajectory.'+k,criterion,'clock + independent thermal and electrical balance + all levels',a,'uncached control versus revision accumulator')
    interrupted=read(D/'interrupted/events.json.gz');repaired=read(D/'repaired/events.json.gz')
    need(interrupted[:4]==repaired[:4] and interrupted[4]['after'] is None and repaired[4]['after'] is not None,'reliable point')
    add('site.repaired.R4','R4.03','shared prefix ends at 3150 s and fault replay only from intact state',
        dict(last_reliable=interrupted[3]['after']['start'],invalid=interrupted[4]['after'],fixed=repaired[4]['after']['start']),'lower-level checkpoint')
    prefix=read(D/'thermal_prefix/summary.json')
    need(not prefix['thermal_complete'] and not prefix['cooling_satisfied'] and not prefix['within_band'] and prefix['pue'] is None,'status separation')
    add('site.mask.R4','R4.04','separate validity, unmet, band and extrema',prefix,'period export')
    for k,field,value,why in [
            ('unknown_count','shared_kWh',0,'shared incomplete'),('unknown_count','known_shared_kWh',0,'shared known'),
            ('thermal_prefix','known_center_kWh',2*prefix['known_center_kWh'],'center known'),
            ('unknown_count','server_valid_s',0,'server coverage'),('thermal_prefix','before','seed','state continuity')]:
        err=mutation(k,field,value,why)
        add('site.mutation.'+field,'R4.05',why,err,'independent mutation guard',True,error=err,raw={k:{field:value}})
    api=read(A/'api/checks.json')
    need(set(api)=={'aux_unknown','unknown_count'},'API controls')
    for k,info in api.items():
        out=N/info['output']
        need(sha(out/'seal.json')==info['seal'] and info['run']==read(out/'complete.json')['run_id'],'public seal')
        for f,h in read(out/'seal.json').items():need(sha(out/f)==h,'sealed '+f)
        for f,h in read(out/'binding.json')['dependencies'].items():
            if f.startswith('JointPower/step2/revision_1_1_1/'):need(sha(N/f.removeprefix('JointPower/step2/revision_1_1_1/'))==h,'stale API dependency '+f)
        qp=A/'api'/k/'query.json';q=read(qp);z=read(out/'summary.json')
        need(sha(qp)==info['query'] and q['diagnostic'] and info['run']==q['run_id']==z['run_id'] and q['ledger_sha256']==sha(out/'effective.json'),'query identity')
        need(not z['energy_complete'] and z['pue'] is None and info['resumed']==z['thermal_complete']==(k=='aux_unknown'),'thermal mask')
        need(len(q['segments'])==5 and all(r['record']['missing'] for r in q['segments']),'diagnostic details')
        lower=read(D/k/'summary.json')
        for g in NAMES:
            for key in (g+'_valid_s','known_'+g+'_kWh'):
                near(z[key],lower[key],'API agreement '+key)
                near(sum(float(r['record'][key] or 0) for r in q['segments']),lower[key],'query agreement '+key)
        add('site.api.'+k,'R4.01','public run, all-interval readback, diagnostic query and ledger',info,'REV simulated C short window')
        need(info['refusal']=='incomplete: request diagnostic=True','diagnostic required')
        add('site.api.refusal.'+k,'R4.04','incomplete: request diagnostic=True',info['refusal'],'public query',True,error=info['refusal'])
    need(len({t['id'] for t in tests})==len(tests),'duplicate sites')
    for t in tests:
        category=('api' if t['id'].startswith('site.api.') else 'fields' if t['id'] in ids else 'old' if t['id'].startswith('site.legacy.') else 'control' if t['id']=='site.external.R4' else 'partial')
        t.update(command=logs[category]['command'],exit=logs[category]['exit'],evidence='logs/site_'+category+'.json',sha256=sha(N/'logs'/('site_'+category+'.json')))
    refs={p.relative_to(N).as_posix():sha(p) for p in sorted(A.rglob('*')) if p.is_file() and p.name!='check.json' and not {'historical_B','shortage'}&set(p.parts)}
    return dict(status='PASS',tests=tests,n=len(tests),negative=sum(t['negative'] for t in tests),
                station=sha(N/'configs/site_C.json'),verifier=sha(Path(__file__)),refs=refs)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--record',action='store_true')
    args=ap.parse_args()
    z=run()
    if args.record:stable111.save_text(A/'check.json',json.dumps(z,ensure_ascii=False,allow_nan=False,indent=1),'utf8')
    else:need(z==read(A/'check.json'),'site receipt mismatch')
    print('PASS',z['n'],'including',z['negative'],'expected refusals,',len(z['refs']),'evidence files')

