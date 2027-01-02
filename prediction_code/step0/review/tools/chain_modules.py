"""Additional, isolated Phase 0 module checks. Reads this run's C and D outputs, no archived predictions."""
import argparse,sys,os,traceback
from pathlib import Path
from copy import deepcopy
from uuid import uuid4

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from chain import read,save,rows,table,sha,near,check,now,json,math,datetime,timedelta,Decimal,REV

def probe(name,topic,subject,expectation,fn):
    stamp=now();ev='evidence/chain/module_'+name+'.json'
    rec=dict(test_id='M_'+name,module=topic,execution='live',input=subject,expected=expectation,begin_utc=stamp,
             backend=REV,command='python -I -B -X utf8 tools/chain_modules.py --root LAB --chain CHAIN --out OUT --review REVIEW'+(' --bundle BUNDLE' if arg.bundle else ''),
             wd='launcher',interpreter='Python '+sys.version.split()[0],evidence=ev)
    details={}
    try:
        details,rec['actual']=fn()
        rec.update(status='PASS',exit_code=0,remaining='仅所列合成输入，未验证现场精度')
    except Exception as exc:
        traceback.print_exc()
        rec.update(status='BLOCKED' if isinstance(exc,(FileNotFoundError,PermissionError,ImportError)) else 'FAIL',
                   exit_code=1,actual=str(exc).replace(str(ROOT),'LAB').replace(str(OUT),'OUT').replace(str(CHAIN),'CHAIN'),remaining='复测本项')
    rec['end_utc']=now()
    save(REVIEW/ev,dict(result=rec,details=details))
    result.append(rec)
    print(name,rec['status'],rec['actual'],flush=True)

def project_receipt(d):
    z=read(d/'summary.json');c=read(d/'complete.json');seal=read(d/'seal.json')
    check(c['run_id']==z['run_id'] and c['seal']==sha(d/'seal.json') and all(sha(d/f)==h for f,h in seal.items()),'verified current run required')
    return dict(run_id=z['run_id'],seal=c['seal'],energy_complete=z['energy_complete'],hours=z['hours'])

def inference():
    data=list(rows(C/'inference.csv.gz'))
    mixed=next(x for x in data if x['group']=='Mixed')
    zero=[x for x in data if Decimal(x['rho_exec'])==0]
    check(Decimal(mixed['rho_online_exec'])+Decimal(mixed['rho_batch_exec'])==Decimal(mixed['rho_exec'])==Decimal('0.95'),'mixed executed ratio')
    check(mixed['cards']=='2' and mixed['instances']=='1' and len(json.loads(mixed['sample_meter']))==2,'physical allocation')
    check(round(float(mixed['ref_W']),3)==1911.434 and round(float(mixed['precap_W']),3)==1980.167,'reference and pre-cap')
    near(mixed['used_W'],1500,'used')
    check(zero and all(float(i['used_W'])>0 for i in zero),'resident power')
    first=next(rows(C/'segments.csv.gz'))
    near(first['infer_gpu_kW'],6,'site gpu')
    hourly={}
    for r in data:
        key=r['start'][:13]
        hourly[key]=hourly.get(key,0)+float(r['used_W'])*int(r['instances'])/1000
    for p in rows(C/'segments.csv.gz'):near(p['infer_gpu_kW'],hourly[p['start'][:13]],'station inference')
    check(len(data)==216 and len(hourly)==72,'group coverage')
    def clean(q):return {k:v for k,v in q.items() if k not in {'start','end','rho_online_exec','rho_batch_exec','group_id'}}
    return dict(**project_receipt(C),mixed=clean(mixed),zero=list(map(clean,zero)),checks=len(data)),f"Mixed 0.95，双卡单实例 {mixed['ref_W']} → {mixed['precap_W']} → {mixed['used_W']} W，首小时全站 6 kW。零执行组 {zero[0]['group']} 仍为 {zero[0]['used_W']} W/实例"

def ledger():
    z=project_receipt(C); records=read(C/'effective.json')['rows']
    facts=[]
    for g in ('Mixed','Live','Batch'):
        for field,status,value in [('x_deployment_max_num_seqs','used',128),('x_p5_max_num_seqs_per_gpu','used',64),('x_workload_max_output_tokens','not_triggered',None)]:
            selected=[r for r in records if r['path']=='profiles.P0399.features.'+field and r.get('group')==g]
            check(len(selected)==1,f'{field} group {g}')
            row=selected[0]
            check(row['run_id']==z['run_id'] and row['status']==status and row['effective']==value,'feature status')
            if value is None:check(row['raw']==4096 and not row['projection'],'inactive token cap')
            facts.append(row)
    for k,expected in [('cpu_model','validated'),('inference.C_W','used'),('inference.R_W','used'),('residual.difference','recorded')]:
        rec=next(r for r in records if r['path']=='hardware.'+k)
        check(rec['status']==expected,'unexpected consumer '+k)
        facts.append(rec)
    return dict(**z,rows=facts),'三组各自保留并发 128、每卡推导 64，4096 输出上限在 L1+B3 未触发。CPU 型号用于兼容校验，C_W 和 R_W 进入计量，difference 保留迁移说明'

def host_split():
    h=read(C/'binding.json');p=h['profile'];rates=h['rates']
    c=p['inference']['C_W'];r=p['inference']['R_W']
    check((c,r)==(200,150) and p['residual']['donor']=='inference' and p['residual']['difference'] and rates['Rp_W']==r,'donor')
    names=[a for a in rows(CSRC/'business/inference_slots.csv') if a['host_id']=='H03']
    check(len(names)==4 and {a['group_id'] for a in names}=={'Mixed','Live'},'placement')
    z=read(C/'summary.json');first=next(rows(C/'segments.csv.gz'))
    v=json.loads(first['host_W'])
    near(v['H03'],4*750+c+r,'H03')
    near(first['infer_cpu_kW'],2*c/1000,'shared CPU')
    near(first['infer_residual_kW'],2*r/1000,'shared R')
    near(z['train_residual_kWh'],z['active_node_s']*r/36e5,'borrowed R')
    near(z['infer_cpu_kWh'],2*72*c/1000,'host CPU')
    near(z['infer_residual_kWh'],2*72*r/1000,'host R')
    return dict(**project_receipt(C),rates=rates,difference=p['residual']['difference'],H03_groups=sorted({a['group_id'] for a in names}),H03_W=v['H03'],training_R_kWh=z['train_residual_kWh']),f"H03 的 Mixed、Live 共用 4 卡，3000+200+150={v['H03']} W。训练余项借用 150 W/活动主机，72 h 合计 {z['train_residual_kWh']} kWh"

def training():
    data={};errors=[];methods=set()
    for d in [C,D]:
        z=read(d/'training.json')
        evidence={}
        for k,u in z['table'].items():
            n=int(k);lo,hi=u['lower_cards'],u['upper_cards']
            check(u['N']==n and u['template']=='B0' and u['cpu_source']['ref']=='candidate.C0.pooled.all' and u['cpu_domain']=='RAPL_top0+2_proxy','B0/C0')
            if n in (3,5,6,64) or n>64:
                target={3:('below',4,4),5:('interpolation',4,8),6:('interpolation',4,8),64:('exact',64,64)}.get(n,('above',64,64))
                check((u['method'],lo,hi)==target,'training branch')
            if n in (3,5,6):check(u['job_id']=={3:'C3',5:'C1',6:'C2'}[n],'job identity')
            a=0 if lo==hi else (n-lo)/(hi-lo)
            near(u['weight'],a,'interpolation weight',True)
            w=(1-a)*u['lower']['W']+a*u['upper']['W']
            errors.extend([near(u['card_W'],w,'per GPU'),near(u['precap_W'],w*1000/700,'GPU migration'),
                near(u['job_gpu_W'],min(750,w*1000/700)*n,'actual count'),near(u['Cp_W'],u['cpu_source']['W'],'CPU ratio')])
            methods.add(u['method'])
            evidence[k]={f:u[f] for f in ('job_id','template','N','lower_cards','upper_cards','lower','upper','method','weight','card_W','used_W','precap_W','job_gpu_W','cpu_source','Cp_W','cpu_domain','validated_on_target','reply_sha256')}
        jobs=list(rows(d/'training.csv.gz'))
        actual=read(d/'summary.json')
        for f,g in [('train_gpu_kWh','kWh'),('train_cpu_kWh','cpu_kWh'),('active_gpu_s','card_s')]:
            errors.append(near(actual[f],math.fsum(float(j[g]) for j in jobs),f))
        data[d.name]=dict(**project_receipt(d),evidence=evidence,jobs=len(jobs))
    check({'below','interpolation','exact','above'}<=methods,'tiers')
    check({'64','80','128','256'}<=set(data[D.name]['evidence']),'D upper cases')
    return dict(data,max_W_kWh_s_error=max(errors)),'C1/C2 为 5/6 卡插值，C3 为 3 卡借 4 卡档。D 的 64 卡命中，80、128、256 卡借 64 卡档，仍按实际卡数计。训练 B0 为 S01 F 查表，与推理 B0 分开'

def migration():
    q=read(CFG/'hosts_C.json')
    receipts=[]
    for mode in ('ratio','keep'):
        raw=deepcopy(q)
        raw['cpu_tdps_W']=[280,320]
        raw['training'].update(gpu_policy=mode,cpu_policy=mode)
        p=hosts.normalize(raw)
        for stress in ('low','high'):
            mult=hosts.stress(CFG/'stress.json',stress)[stress]
            records=hosts.table(p,[5,64,80])
            profiles.train_profile(records,mult,hosts.UPPER)
            for n,x in records.items():
                cr=600/720 if mode=='ratio' else 1
                gr=1000/700 if mode=='ratio' else 1
                factor=mult if n>64 else 1
                near(x['Cp_W'],x['cpu_source']['W']*cr,'CPU policy')
                near(x['cpu_ratio'],cr,'socket sum',True)
                before=x['card_W']*gr*factor
                near(x['scenario_pre_W'],before,'stress order')
                near(x['scenario_W'],min(before,750),'cap')
                near(x['factor'],factor,'tier',True)
                receipts.append(dict(policy=mode,n=n,stress=stress,cpu_ratio=x['cpu_ratio'],cpu_W=x['Cp_W'],card_W=x['card_W'],factor=factor,
                     pre_W=x['scenario_pre_W'],post_W=x['scenario_W'],limit_W=x['limit_W'],reply_sha256=x['reply_sha256']))
    above=next(x for x in receipts if x['n']==80 and x['policy']=='ratio' and x['stress']=='high')
    check(above['pre_W']>750 and above['post_W']==750,'stress must trigger cap')
    return dict(source_tdp_W=[360,360],target_tdp_W=[280,320],receipts=receipts),f"12 次专业调用，CPU 插槽总额定功率比 600/720 与 keep 分离。仅 >64 卡施加 0.9/1.1，80 卡 ratio 高试验每卡 {above['pre_W']} W 限为 750 W"

def balances():
    data={};errs=[]
    for d in [C,D]:
        z=read(d/'summary.json');h=read(d/'binding.json')
        rs=list(rows(d/'segments.csv.gz'))
        cs=h['site']; rates=h['rates']; prev=h['initial']
        for r in rs:
            check(prev==json.loads(r['thermal_before']),'thermal continuity')
            prev=json.loads(r['thermal_after'])
            def pw(k):return float(r[k+'_kW'])
            dt=int(r['duration_s'])
            errs.append(near(pw('bare'),sum(int(r[k+'_s'])*rates[k] for k in ('bare','inactive'))/dt/1000,'spare cards'))
            errs.append(near(pw('whole'),sum(int(r[k+'_s'])*rates[k] for k in ('idle','standby','off'))/dt/1000,'whole'))
            errs.append(near(pw('server'),sum(json.loads(r['host_W']).values())/1000,'hosts'))
            errs.append(near(pw('server'),sum(pw(k) for k in ('infer_gpu','train_gpu','cpu_split','residual_split','whole','bare','direct')),'AC'))
            it=pw('server')+pw('shared')
            aux=pw('aux');cool=pw('cooling')
            center=it/cs['eta_IT']+(cool+aux)/cs['eta_nonIT']
            errs.extend([near(pw('it'),it,'IT'),near(pw('center'),center,'PSD'),near(pw('loss'),center-it-aux-cool,'loss'),near(aux,cs['aux_kW'],'aux')])
        for k in ('server','shared','it','cooling','loss','aux','center','bare','whole'):
            total=math.fsum(float(r[k+'_kW'])*int(r['duration_s'])/3600 for r in rs)
            errs.append(near(z[k+'_kWh'],total,k))
        near(z['center_kWh']/72,z['mean_kW'],'mean')
        near(z['center_kWh']/z['it_kWh'],z['pue'],'PUE',True)
        data[d.name]=dict(**project_receipt(d),segments=len(rs),eta_IT=cs['eta_IT'],eta_nonIT=cs['eta_nonIT'],
              energy={k:v for k,v in z.items() if k.endswith('_kWh')},mean_kW=z['mean_kW'],pue=z['pue'])
    return dict(data,max_abs_kW_or_kWh=max(errs)),f"重读 {sum(x['segments'] for x in data.values())} 事件段及逐机明细，逐段核算整机、余卡、IT 和入口双支路，积分分项及核对均值、PUE。功率/电量最大绝对误差 {max(errs):.3g}"

def state_case(idle):
    from engine.driver import plan
    from engine.base import load,save as wl_save
    spec=load(WL/'configs/C72.json')
    spec['synthetic_layout'].update(idle_host_state=idle,unused_slot_state='bare')
    cfg=OUT/('wl_'+idle+'.json');wl_save(cfg,spec)
    path=WL/'scratch'/('phase0_'+idle+'_'+uuid4().hex[:8])
    check(not path.exists(),'new Workload output')
    src=plan(cfg,BUNDLE,str(path),test_hours=72)
    m=read(src/'business/manifest.json')
    p=OUT/('cfg_'+idle)
    root=read(CFG/'C.json');hardware=read(CFG/'hosts_C.json');site=read(CFG/'site_C.json')
    root.update(business_version=m['business_version'],layout_version=m['layout_version'])
    hardware['business_version']=m['business_version']
    site['layout_version']=m['layout_version']
    for f,v in [('C.json',root),(root['hardware'],hardware),(root['site'],site)]:save(p/f,v)
    d=OUT/('supplement_'+idle)
    z=jp.simulate_annual(src,p/'C.json',d,hours=1,run='state_'+idle,emit_host_power=True)
    check(z[idle+'_s']==3600 and z['unused_gpu_s']==10800 and z['formal'] is False,'state seconds')
    near(z['whole_kWh'],hardware['states_W'][idle]/1000,'whole host states')
    near(z['bare_kWh'],3*hardware['states_W']['bare']/1000,'bare energy')
    first=next(rows(d/'segments.csv.gz'));v=json.loads(first['host_W'])
    near(v['H05'],hardware['states_W'][idle],'whole host')
    check(int(first['bare_s'])==2700 and int(first['inactive_s'])==0,'bare trigger')
    return dict(**project_receipt(d),states=hardware['states_W'],first_power_W=v,whole_kWh=z['whole_kWh'],bare_kWh=z['bare_kWh'],
             source=src.relative_to(ROOT).as_posix(),business_version=m['business_version'],config=sha(cfg),binding=sha(p/'C.json'),
             changes=dict(idle_host_state=idle,unused_slot_state='bare',test_hours=72)),f"H05 整机 {idle} {v['H05']} W，活动主机余 3 卡 bare 合计 {z['bare_kWh']} kWh"

def standby():
    z=read(C/'summary.json');v=json.loads(next(rows(C/'segments.csv.gz'))['host_W'])
    sec=sum(int(r['inactive_s']) for r in rows(C/'segments.csv.gz'))
    check(sec==z['unused_gpu_s'] and z['standby_s']>0 and v['H05']==170,'standby/inactive')
    near(z['bare_kWh'],sec*60/36e5,'inactive')
    near(z['whole_kWh'],z['standby_s']*170/36e5,'standby')
    return dict(**project_receipt(C),standby_s=z['standby_s'],inactive_s=sec,whole_kWh=z['whole_kWh'],bare_kWh=z['bare_kWh']),f"待机 {z['standby_s']} 台秒，inactive {sec} 卡秒计入 bare_kWh {z['bare_kWh']}"

def shared():
    q=read(CFG/'site_C.json')
    catalog={r['device']:r for r in rows(ROOT/'External/IT/step1/data/catalog.csv')}
    units={g:float(catalog[items[0]['device']]['unit_W'])/1000 for g,items in q['plan']['groups'].items()}
    check(set(units)=={'network','storage','rack_it'},'catalog groups')
    full=math.fsum(units.values());sub=full-units['network']
    probes={}
    for tag in ('groups','total','count_unknown','unit_unknown','count_zero'):
        p=deepcopy(q);n=p['plan']['groups']['network'][0]
        if tag=='count_unknown':n['count']=None
        if tag=='count_zero':n['count']=0
        if tag=='unit_unknown':n.pop('device');n['unit_W']=None
        if tag=='total':p['plan']={'total_kW':full}
        origin=p['spec']['start'];site=plant.normalize(p,origin)
        wx=plant.weather(site,origin,'2027-01-01T01:00:00+08:00')[0]
        reply=plant.point(site,origin,5,float(next(rows(C/'segments.csv.gz'))['server_kW']),wx,{},plant.initial(site,origin))
        x=reply['external']
        probes[tag]=dict(input=p['plan'],reply=x,center_kW=reply['center_kW'],center_valid_s=reply['center_valid_s'])
        near(x['known_shared_kW'],full if tag in ('groups','total') else sub,'known subtotal')
        if tag.endswith('unknown'):
            check(x['status']=='partial' and x['reason'] and x['shared_kW'] is x['it_kW'] is reply['center_kW'] is None and reply['center_valid_s']==0,'unknown not zero')
        else:
            near(reply['shared_kW'],sub if tag=='count_zero' else full,'total')
            check(reply['complete'] and reply['center_valid_s']==5,'full coverage')
        if tag=='groups':
            for g,v in units.items():near(x[g+'_kW'],v,g)
    near(probes['total']['center_kW'],probes['groups']['center_kW'],'aggregate versus itemized')
    return dict(probes=probes,unit_kW=units,catalog=sha(ROOT/'External/IT/step1/data/catalog.csv')),f"分项与总量 {full} kW。网络数量或单耗未知时仅保留 {sub:.5f} kW 已知小计，零台则入口可计"

def cooling():
    rated=OUT/'C_rated'
    z=jp.simulate_annual(CSRC,'C_rated',rated,hours=72,run='rated')
    near(z['center_kWh'],1240.0079622807875,'rated C')
    records={}
    for d in [C,rated]:
        a=read(d/'summary.json')
        check(a['FC_s']==259200 and a['DX_s']==0 and a['switches']==0,'C only FC')
        records[d.name]=dict(**project_receipt(d),FC_s=a['FC_s'],DX_s=a['DX_s'],switches=a['switches'],center_kWh=a['center_kWh'])
    cp=read(C/'checkpoints/450.json');segs=list(rows(C/'segments.csv.gz'))
    check(json.loads(segs[0]['thermal_after'])==cp['thermal']==json.loads(segs[1]['thermal_before']),'thermal checkpoint')
    z=read(C/'summary.json')
    near(z['aux_kWh'],0.226*72,'auxiliary energy')
    return dict(records=records,resumed=cp['thermal'],auxiliary_kWh=z['aux_kWh']),f"C 两档各 FC 259200 s。450 s 断点热态与前段末态和后段初态相同。辅助电量 {z['aux_kWh']} kWh"

def strategies():
    result={};p=read(CFG/'site_C.json')
    start=p['spec']['start'];a=datetime.fromisoformat(start)
    def tick(i):return (a+timedelta(seconds=i*5)).isoformat()
    power=float(next(rows(C/'segments.csv.gz'))['server_kW'])
    for st in ('fixed','capacity'):
        q=plant.normalize(dict(p,strategy=st),start)
        state=plant.initial(q,start);steps=[]
        for i,temp in enumerate([4,15,35,4]):
            y=plant.point(q,tick(i),5,power,dict(T_out_C=temp,solar_W_m2=100,source='synthetic_hourly_hold'),{},state)
            check(y['thermal_complete'] and len(y['thermal']['segments'])==1,'5 s step')
            seg=y['thermal']['segments'][0]
            check(seg['duration_s']==5,'control period')
            near(seg['Q_it_kW'],power+y['shared_kW'],'IT heat')
            near(seg['Q_light_kW']+seg['Q_other_kW'],0.226,'lights and sensible')
            near(seg['Q_load_kW'],sum(seg[t] for t in ('Q_it_kW','Q_env_kW','Q_air_kW','Q_solar_kW','Q_light_kW','Q_other_kW')),'sensible balance')
            near(seg['Q_solar_kW'],31.5*0.02*100/1000,'sun')
            near(y['aux_kW'],0.226,'aux power')
            near(y['center_kW'],y['it_kW']/0.95+(y['cooling_kW']+0.226)/0.98,'electrical balance')
            state=y['next_state']
            steps.append(seg)
        modes=[x['mode'] for x in steps]
        check(modes==(['FC','DX','DX','FC'] if st=='fixed' else ['FC','FC','DX','FC']),'strategy modes '+str(modes))
        check(sum(s['switched'] for s in steps)==2,'actual transitions')
        result[st]=steps
    return dict(strategies=result,server_kW=power,config=sha(CFG/'site_C.json')), '5 s 控制步长，专业温度探针 4 / 15 / 35 / 4 ℃。固定策略 FC→DX→DX→FC，能力策略 FC→FC→DX→FC，均切换两次。照明和其他显热合计 0.226 kW'

def dx_floor():
    p=read(CFG/'site_C.json');p['spec']['fc']['enabled']=False
    p['spec']['dx']['available_cooling_kW']=12
    origin=p['spec']['start'];s=plant.normalize(p,origin);records={}
    for t in [-11,-10,5,10,20]:
        out=plant.point(s,origin,5,15,dict(T_out_C=t,solar_W_m2=0,source='synthetic_hourly_hold'),{},plant.initial(s,origin))
        if t<-10:
            check(out['center_kW'] is None and out['next_state'] is None and not out['thermal_complete'] and out['thermal']['failure']['DX_status']=='outside_domain','DX operating floor')
            records[t]=out['thermal']['failure']
        else:
            a=out['thermal']['segments'][0]
            check(a['mode']=='DX' and a['T_out_eff_C']==max(t,10),'COP effective temperature')
            near(a['Q_DX_max_kW'],12,'DX availability')
            near(a['Q_act_kW'],12,'applied limit')
            expected=4*(35+10-(24-12))/(max(10,t)+10-(24-12))
            near(a['COP'],expected,'DX COP',True)
            records[t]=a
    return dict(steps=records,FC=False,available_kWth=12),'关闭 FC 后，DX 在 −10 ℃ 仍可运行，−11 ℃ 触发设备运行域限制。10 ℃ 仅用于 COP 下限。12 kWth 可用冷量约束实际出力'

def leap():
    p=plant.site('C')
    days=plant.mapping(p,'2040-02-29T00:00:00+08:00','2040-03-01T00:00:00+08:00')
    source=list(rows(plant.SOURCE));diff=[]
    check(len(days)==24,'Feb29')
    for j,x in enumerate(days):
        check(x['rule']=='mean_feb28_mar01' and x['duration_s']==3600 and x['source_sha256']==sha(plant.SOURCE),'leap mapping')
        u,v=source[x['source_line']-2],source[x['source_line2']-2]
        check(u['start'][5:13]==f'02-28T{j:02d}' and v['start'][5:13]==f'03-01T{j:02d}','source day/hour')
        for k in ['T_out_C','solar_W_m2']:diff.append(near(x[k],(float(u[k])+float(v[k]))/2,'Feb29 '+k))
    return dict(max_abs=max(diff),mapped=days),f"2040-02-29 全 24 小时的室外温度、日射均取登记年相邻两日同小时均值，最大误差 {max(diff)}"

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ['root','out','chain','review','bundle']:ap.add_argument('--'+key,type=Path,required=key!='bundle')
    ap.add_argument('--only',nargs='+',help='probe names to repeat in a new review folder')
    arg=ap.parse_args()
    ROOT=arg.root.resolve();OUT=arg.out.resolve();CHAIN=arg.chain.resolve();REVIEW=arg.review.resolve()
    WL=ROOT/'Workload/step2';CFG=ROOT/REV/'configs';C=CHAIN/'new_C_compat750';D=CHAIN/'new_D_compat750'
    BUNDLE=arg.bundle.resolve() if arg.bundle else ROOT/'Workload/step1/source/Workload_step1_执行包'
    CSRC=ROOT/next(x for x in read(CHAIN/'chain_summary.json') if x['test_id']=='new_C')['source']
    check(not sys.flags.optimize and CSRC.is_relative_to(WL/'scratch'),'chain inputs')
    OUT.mkdir(exist_ok=False,parents=True)
    save(OUT/'invocation.json',dict(argv=sys.argv,interpreter=sys.executable,cwd=str(Path.cwd()),utc=now()))
    for k in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
    sys.path[:0]=[str(ROOT),str(WL)]
    from JointPower.step2 import revision_1_1_1 as jp
    from JointPower.step2.revision_1_1_1.src import hosts,profiles,plant
    tests=[
        ('gpu','推理','新 C 72 h','Mixed 比例 0.95，只计一个双卡实例，零执行保留驻留',inference),
        ('ledger','参数溯源','新 C effective.json','按 run_id、组、路径逐一核验，确认未触发项',ledger),
        ('cpu','CPU 与余项','新 C H03 和训练池','双实例不重复加 CPU 或余项，训练借用推理余项',host_split),
        ('tiers','训练','新 C/D 72 h','S01 F 与 C0，插值、命中、上下端借档后按实际卡数汇总',training),
        ('transfer','训练迁移','C 硬件副本，CPU 插槽 280+320 W，5/64/80 卡','核对 keep 与 ratio，先超档试验后限功',migration),
        ('standby','整机与余卡','新 C','待机整机计量，inactive 按卡计量',standby),
        ('idle','整机与余卡','C72 变体 idle/bare','闲置整机计量，bare 按卡计量',lambda:state_case('idle')),
        ('off','整机与余卡','C72 变体 off/bare','关机整机零功率，bare 按卡计量',lambda:state_case('off')),
        ('it','共享 IT','C 首段服务器功率，5 类专业探针','核对网络、存储、机架，区分数量未知、单耗未知和零台',shared),
        ('thermal','制冷恢复','新 C 两档 72 h','FC 全期及断点前后热态连续',cooling),
        ('strategy','控制、辅助显热','C 站点，专业切换探针','DX 与 FC 均触发，两种策略分离，室内显热计入一次',strategies),
        ('dx','机械制冷','C 站点，关闭 FC，5 组温度','区分运行域、可用冷量及 COP 计算下限',dx_floor),
        ('leap','气象','2040 闰日专业映射','核对登记年温度与日照 48 值',leap),
        ('balance','供配电、辅助及物理平衡','新 C/D 事件段与汇总','逐段双支路与分项守恒，独立积分 kWh、均值和 PUE',balances)]
    result=[]
    for case in tests:
        if not arg.only or case[0] in arg.only:probe(*case)
    table(REVIEW/'modules.csv',result)
    raise SystemExit(int(not result or any(x['status']!='PASS' for x in result)))

