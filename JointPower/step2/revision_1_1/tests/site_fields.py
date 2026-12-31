"""Semantic facility controls on C. Tests use archived server load and new
professional calls. No audit value is passed to the production annual path."""
from pathlib import Path
import csv,sys,gzip,json,math,hashlib,tempfile,os
from copy import deepcopy
N=Path(__file__).resolve().parents[1];sys.path.insert(0,str(N.parents[2]))
from JointPower.step2.revision_1_1.src import plant
A=N/'audit/site';K=N/'JointPower_step2_revision_执行包'
def read(p):return json.loads(p.read_bytes())
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=1,allow_nan=False),'utf8')
def close(x,y):return math.isclose(x,y,rel_tol=1e-9,abs_tol=1e-6)
def check(ok,s):
    if not ok:raise AssertionError(s)
def field(obj,p):
    a=p.split('.')
    for k in a[:-1]:obj=obj[int(k) if k.isdigit() else k]
    return obj,int(a[-1]) if a[-1].isdigit() else a[-1]
DEL='(remove)'
def edit(obj,mods):
    x=deepcopy(obj)
    for path,v in mods.items():
        node,key=field(x,path)
        if v==DEL:
            if type(node)==list or key in node:del node[key]
        else:node[key]=deepcopy(v)
    return x
with gzip.open(N.parent/'results/C/base/segments.csv.gz','rt',encoding='utf8') as f:
    row=next(csv.DictReader(f))
start=row['start'];load=float(row['server_kW'])
base=read(N/'configs/site_C.json')
old=read(N.parent/'configs/site_C.json')
defaults=dict(plant.leaves(old))
wx=plant.weather(plant.site('C'),start,row['end'])[0]
tests=[];register={};plans={}
def declare(path,change,*,seed=None,omission=False,bad=True,driver=None,kind='input',rule=None):
    seed=seed or {}
    key=path.split('.')[-1]
    if type(change)!=dict:change={path:change}
    if type(bad)!=dict:bad={path:bad}
    mode='R3.16'
    if path.startswith('initial.'):mode='R3.12'
    if path.startswith('spec.strategies.') or path in ('strategy','spec.initial_preference'):mode='R3.14'
    if path in ('spec.control.dt_s','spec.control.refine_dt_s','spec.dx.cop_min_outdoor_C','spec.dx.outside_domain_C.0') or key=='cap_reentry_fraction':mode='R3.15'
    plans[path]=(mode,seed,change,omission,bad,driver or {},kind,rule)
for k,v in dict(length_m=11,width_m=5,height_m=4,wall_exposed_m2=20,roof_exposed_m2=15,wall_U_W_m2K=.75,roof_U_W_m2K=.8,
    solar_area_m2=25,solar_effective_fraction=.06,ach_per_h=.4,light_W_m2=1,other_sensible_kW=.05,air_volume_m3=100,
    rho_kg_m3=1.3,cp_kJ_kgK=1.2).items():
    seed={'aux_kW':1}
    if k=='height_m':seed['spec.room.air_volume_m3']=DEL
    if k=='roof_U_W_m2K':seed['spec.room.roof_exposed_m2']=20
    declare('spec.room.'+k,v,seed=seed,driver={'solar_W_m2':220,'T_out_C':28},
        omission=k in ('wall_exposed_m2','roof_exposed_m2','air_volume_m3'))
part=dict(id='solid',mass_kg=200,cp_kJ_kgK=.85,alpha=.7)
m2={'spec.mass.mode':'C2','spec.mass.k_C':None,'spec.mass.components':[part]}
declare('spec.mass.mode',{'spec.mass.mode':'C0','spec.mass.k_C':None},seed={'initial.T_C':25})
declare('spec.mass.k_C',7,seed={'initial.T_C':25})
declare('spec.mass.components',m2,omission=True,seed={'initial.T_C':25})
for k,v in dict(id='partition',mass_kg=300,cp_kJ_kgK=.95,alpha=.4).items():
    declare('spec.mass.components.0.'+k,v,seed={**m2,'initial.T_C':25},kind='metadata' if k=='id' else 'input')
for k,v in {'n_enabled':6,'q_rated_per_unit_kW':11,'p_rated_per_unit_kW':3,'t_in_rated_C':23,'t_out_rated_C':37,
              'evap_gap_K':13,'cond_gap_K':11,'room_domain_C.0':21,'room_domain_C.1':29,'outside_domain_C.0':-8,
              'outside_domain_C.1':42,'available_cooling_kW':22,'cop_min_outdoor_C':15}.items():
    declare('spec.dx.'+k,v,driver={'T_out_C':2 if k=='cop_min_outdoor_C' else 35},seed={'spec.fc.enabled':False},omission=k=='cop_min_outdoor_C')
for k,v in {'enabled':False,'room_domain_C.0':21,'room_domain_C.1':29,'outside_domain_C.0':-8,'outside_domain_C.1':24,
             'Q_limit_kWth':5,'unit_m3_s':6,'n_enabled':2,'epsilon_net':.61,'rho_kg_m3':1.3,'cp_J_kgK':1010,
             'dp_eq_Pa':900,'eta_eq':.75,'Vmax_m3_s':6}.items():
    seed={}
    if k in ('unit_m3_s','n_enabled'):seed={'spec.fc.Vmax_m3_s':DEL}
    if k=='Vmax_m3_s':seed={'spec.fc.unit_m3_s':DEL,'spec.fc.n_enabled':DEL}
    declare('spec.fc.'+k,v,seed=seed,omission=k=='Q_limit_kWth',bad=1 if k=='enabled' else True)
for key,alt,val,val2 in [('unit_m3_s','unit_m3_h',18000,21600),('Vmax_m3_s','Vmax_m3_h',18000,21600),('cp_J_kgK','cp_kJ_kgK',1.005,1.15)]:
    seed={'spec.fc.'+key:DEL,'spec.fc.'+alt:val}
    if alt=='unit_m3_h':seed['spec.fc.Vmax_m3_s']=DEL
    if alt=='Vmax_m3_h':seed.update({'spec.fc.unit_m3_s':DEL,'spec.fc.n_enabled':DEL})
    declare('spec.fc.'+alt,val2,seed=seed,bad={'spec.fc.'+key:val if 'cp' in key else 5})

profile='dry_plate_3x34'
declare('spec.fc.profile',{'spec.fc.profile':profile,'spec.fc.dp_eq_Pa':DEL},seed={'spec.fc.dp_eq_Pa':820,'spec.fc.profile':profile},bad='unknown',omission=True,kind='recommended')
declare('spec.shared_capacity_kWth',10)
for k,v in {'normal_target_C':25,'scenario_band_C.0':22.8,'scenario_band_C.1':25.2,'restore_tau_s':300,'ramp_kWth_s':.2,
             'dt_s':1,'refine_dt_s':1}.items():
    declare('spec.control.'+k,v,seed={'initial.T_C':25} if k=='restore_tau_s' else {})
declare('spec.initial_preference','FC',seed={'spec.shared_capacity_kWth':10},omission=True)
declare('strategy','capacity',driver={'T_out_C':17})
for policy in ('fixed','capacity'):
    options={'entry_margin_K':3,'cap_reentry_fraction':.05}
    if policy=='fixed':options.update(center_C=20,half_band_K=2)
    for k,v in options.items():declare('spec.strategies.'+policy+'.'+k,v,seed={'strategy':policy},driver={'T_out_C':17},omission=k=='cap_reentry_fraction')
declare('initial.T_C',25,bad=31)
declare('initial.Q_prev_kW',32,seed={'initial.started':True},bad=-1)
declare('initial.mode','FC')
declare('initial.started',True,bad=1)
for group in ('network','storage','rack_it'):
    path='plan.groups.'+group
    item=path+'.0.'
    declare(item+'id',group+'_changed',bad='',kind='metadata')
    declare(item+'count',2,omission=True,bad=-1)
    declare(item+'device',{item+'device':DEL,item+'unit_W':400},omission=True,bad='aten_kg0016_220' if group=='network' else 'dell_z9864f_atis',
            rule='查库或以显式单耗替代，未知规格保留缺项，错组拒绝')
    declare(item+'unit_W',610,seed={item+'device':DEL,item+'unit_W':420},omission=True)
    declare(path,1.6,seed={path:1.4},omission=True)
declare('plan.total_kW',1.5,seed={'plan':{'total_kW':1.9}},bad={'plan.groups':base['plan']['groups']},omission=True)
unit='plan.groups.network.0.'
manual={unit+'device':DEL,unit+'unit_W':420}
declare(unit+'optics_excluded',{unit+'optics_excluded':True,unit+'extra_optics_W':40},seed={**manual,unit+'optics_excluded':False},bad=1,omission=True)
declare(unit+'extra_optics_W',15,seed={**manual,unit+'optics_excluded':True,unit+'extra_optics_W':40},omission=True)
for p,v in dict(eta_IT=.9,eta_nonIT=.91,aux_kW=1.226).items():declare(p,v)
titles={}
with (K/'prior/pa_site/site_fields.csv').open(encoding='utf-8-sig',newline='') as f:
    titles={r['path']:r['effective'] for r in csv.DictReader(f)}
def doc(p,kind,tests,ref,rule):
    policy=rule or titles.get(p,'运行时显式专业参数，缺失时仅按原专业分支处理')
    if p.startswith('spec.control.') and p.split('.')[-1] in plant.RETIRED:policy='旧模板迁移时删除，专业求解未使用，运行时拒绝'
    if p.startswith('spec.control.') and p.split('.')[-1] in plant.ALIASES:policy='仅迁移器接受一致双写，运行时从 initial 唯一推导'
    if p in ('spec.weather_source','spec.start','spec.control_mode'):policy='已锁定合成逐时保持、业务起点及动作 A，冲突拒绝'
    node=plant.consumer(p) if kind!='retired' else 'plant.migrate 迁移删除，plant.normalize 拒绝'
    register[p]=dict(kind=kind,consumer=node,unit=plant.unit(p),policy=policy,tests=tests,test_ref=ref)
for p,(criterion,seed,change,omitted,bad,dr,kind,rule) in plans.items():
    refs={k:'site.'+p+'.'+k for k in ('baseline','change','omitted','invalid')}
    doc(p,kind,refs,refs['change'],rule)
retired={'spec.control.'+x for x in plant.RETIRED}
aliases={'spec.control.'+x for x in plant.ALIASES}
for p in sorted(set(defaults)-set(plans)):
    kind='contract'
    if p in ('spec.evidence','evidence','spec.template_note','spec.parameter_role'):kind='metadata'
    if p in ('n_hosts','n_cards','layout_version'):kind='upstream'
    if p in retired:kind='retired'
    if p in aliases:kind='derived'
    if p in ('spec.dx.auxiliary_included','spec.dx.kind','spec.dx.part_load_factor','spec.room.it_heat_fraction','spec.fc.parameter_source','spec.fc.kind'):kind='model'
    doc(p,kind,{},'site.'+p+'.guard',None)
save(A/'register.json',register)
def record(test,criterion,raw,expected,actual,ok,negative=False,**kw):
    item=dict(id=test,criterion=criterion,entry='plant.site → facility.initial → plant.bind → facility.point',raw=raw,
              expected=expected,actual=actual,status='PASS' if ok else 'FAIL',negative=negative,**kw)
    tests.append(item)
    if not ok:print('FAIL',test,expected,str(actual)[:350],flush=True)
    return item
def reject_reason(p,err):
    # Domain failures are accepted only at the strict site ingress. Non-ValueError
    # exceptions, unrelated file errors and numerical or downstream failures escape.
    if not err.startswith('site trial.json: '):return False
    detail=err.partition(': ')[-1]; key=p.split('.')[-1]
    spec=p.rsplit('.',1)[0] if key.isdigit() else p
    key=spec.split('.')[-1]
    permitted=['site.'+spec,'site.$.'+spec,'site.spec.'+key,'required','unsupported field','missing field',"'"+key+"'","invalid number","finite number","expected positive","two endpoints","not enough values to unpack"]
    if spec.startswith('plan.'):permitted=['site.plan got','site.plan.profile got']
    if spec.startswith('spec.fc.'):permitted+=['dry indirect only','FC','flow','efficiency','duplicate unit','n_enabled','temperature','missing FC quantities','invalid or expanded domain']
    if spec.startswith('spec.dx.'):permitted+=['dx.','DX','lift','invalid or expanded domain']
    if spec.startswith('spec.strategies.'):permitted+=['strategies.']
    if spec.startswith('spec.mass'):permitted+=['site.spec.mass.components.id','thermal mass','duplicate mass','C2','C0']
    if spec.startswith('spec.control'):permitted+=['internal step','invalid or expanded domain']
    if spec.startswith('initial.'):permitted+=['state mode','before startup']
    if spec=='strategy':permitted+=['scenario only']
    if spec=='spec.initial_preference':permitted+=['unknown initial preference']
    if spec in ('eta_IT','eta_nonIT','aux_kW'):permitted+=['auxiliary heat exceeds','site.eta']
    if spec in ('site_id','thermal_id','facility_id','layout_version','timezone','spec.site_id','spec.case_id','spec.formal','formal','n_cards','n_hosts','evidence'):permitted+=['site.registration','site.inventory','scenario only','expected hosts 需非负有限数值']
    if spec=='spec.it_boundary':permitted+=['site AC']
    if spec=='spec.room.it_heat_fraction':permitted+=['heat fraction']
    if spec=='spec.fc.parameter_source':permitted+=['physical inputs']
    return any(t in detail for t in permitted)

def evidence(d,dr,path):
    w=dict(wx,**dr)
    cfg=plant.validate(d,start)
    state=plant.initial(d,start)
    pt=plant.bind(d,start);y=pt(d,start,900,load,w,{},state)
    assert pt.original_code and pt.counts['bound_points']==1
    z=y['thermal'];r=z['segments']
    ledger={i['path']:i for i in plant.ledger(d)}
    item=ledger.get(path)
    obs={k:y[k] for k in 'shared_kW it_kW aux_kW cooling_kW center_kW loss_kW T0_C T1_C valid_s center_valid_s unmet_s mode_end reason'.split()}
    if y['center_kW'] is not None:
        calc=y['it_kW']/d['eta_IT']+(y['aux_kW']+y['cooling_kW'])/d['eta_nonIT']
        assert close(y['center_kW'],calc) and close(calc-y['it_kW']-y['aux_kW']-y['cooling_kW'],y['loss_kW'])
        obs['independent_center_kW']=calc
    obs.update(effective=item['effective'] if item else None,source=item['source'] if item else 'not supplied',
        processing=item['status'] if item else 'omitted',site_solver_input=dict(plant.leaves(d)).get(path),
        solver=dict(C=cfg.C,Genv=cfg.Genv,Gair=cfg.Gair,solar=cfg.solar,light=cfg.light,other=cfg.other,shared=cfg.shared,
            dx_eta=cfg.eta,dx=cfg.dx,indoor=cfg.indoor,outdoor=cfg.outdoor,cop_floor=cfg.cop_min_outdoor_C,fc_enabled=cfg.enabled,
            fc_K=cfg.K,fc_a=cfg.a,fc_cap=cfg.hardware,FC_reentry=cfg.cap_reentry_fraction,reentry_kW=cfg.reentry_kW,
            center=cfg.center,h=cfg.h,H=cfg.H,pref=cfg.pref,flow=cfg.device.flow if cfg.enabled else None,
            fc_indoor=cfg.fin if cfg.enabled else None,fc_outdoor=cfg.fout if cfg.enabled else None,mechanical_lift_K=[cfg.de,cfg.dc],
            dt_us=cfg.control_us,refine_us=cfg.refine_us,tau=cfg.tau,ramp=cfg.ramp,target=cfg.target,band=cfg.band),
        steps=sum(i["repeat"] for i in r),compressed_segments=len(r),control=z.get('control_mode'),strategy=cfg.strategy,
        weather=w,therm0={k:state[k] for k in ('T_C','Q_prev_kW','mode','started')},
        first={k:r[0].get(k) for k in 'Q_req_kW Q_act_kW Q_env_kW Q_light_kW Q_solar_kW Q_air_kW Q_other_kW P_cool_kW reason FC_valid DX_valid entry_C exit_C T_out_eff_C'.split()} if r else {},
        ext=y['external']['trace'] if path.startswith('plan.') else None,
        psd=y['psd_input'],driver=y['cooling_input'])
    if path=='spec.mass.components' and isinstance(d['spec']['mass'].get('components'),list):
        # The leaf iterator cannot return a nonempty parent list. Capture the branch itself and every leaf.
        parts=d['spec']['mass']['components']
        assert d['spec']['mass']['mode']=='C2' and parts
        for i,part in enumerate(parts):
            for key,value in part.items():
                leaf=ledger[path+'.'+str(i)+'.'+key]
                if key=='id':assert leaf['adopted'] is None and leaf['status']=='recorded'
                else:assert leaf['adopted']==value and leaf['status']=='used'
        obs.update(site_solver_input=parts,effective=parts,processing='used',source='C2 component list')
    if path=='spec.fc.profile':
        audit=cfg.device.audit
        pressure=audit['fields']['dp_eq_Pa']
        obs['profile_pressure']=pressure
        if 'dp_eq_Pa' not in d['spec']['fc']:
            assert pressure['source']=='dry_plate_3x34' and pressure['value']==700
        else:
            assert pressure['source']=='manual' and pressure['value']==820
    return obs

def test_file(tmp,test,p,criterion,mods,dr,negative,expected=None):
    obj=edit(base,mods)
    save(tmp,obj)
    exp=expected or ('ValueError at plant.site for '+p if negative else 'facility input accepted; solver and PSD reconciled')
    raw={'edits':mods,'driver':dr,'path':p}
    try:d=plant.site(tmp,start)
    except ValueError as exc:
        err=str(exc)
        return record(test,criterion,raw,exp,err,negative and reject_reason(p,err),negative,error=err)
    if negative:return record(test,criterion,raw,exp,'accepted',False,True)
    obs=evidence(d,dr,p)
    ok=obs['strategy']==obj['strategy'] and obs['control'] in ('A',None)
    raw['value']=dict(plant.leaves(obj)).get(p)
    if p=='spec.mass.components' and p not in dict(plant.leaves(obj)):
        raw['value']=obj['spec']['mass'].get('components')
        ok=ok and raw['value']==obs['site_solver_input']==obs['effective']
    if p in dict(plant.leaves(obj)):
        ok=ok and raw['value']==obs['site_solver_input'] and obs['effective']==raw['value']
    return record(test,criterion,raw,exp,obs,ok,False)

def main():
    with tempfile.TemporaryDirectory(dir=A) as tmp:
        tmp=Path(tmp)/'trial.json'
        for p,(criterion,seed,change,omission,bad,dr,kind,rule) in plans.items():
            for mode,delta in [('baseline',{}),('change',change),('omitted',{p:DEL}),('invalid',bad)]:
                negative=mode=='invalid' or mode=='omitted' and not omission
                test_file(tmp,register[p]['tests'][mode],p,criterion,{**seed,**delta},dr,negative)
        for p in sorted(set(defaults)-set(plans)):
            v={'site_id':'pending','thermal_id':'pending','facility_id':'pending','layout_version':'pending',
               'n_cards':-1,'n_hosts':-1,'spec.case_id':'conflict','spec.site_id':'conflict',
               'spec.control_mode':'C','spec.dx.part_load_factor':.8,'spec.dx.auxiliary_included':False,
               'spec.room.it_heat_fraction':.9,'spec.start':'2027-01-02T00:00:00+08:00','timezone':'+00:00','spec.timezone':'+00:00',
               'spec.weather_source':'alternative_external','conditioned_zones':2,'spec.control.initial_C':25,
               'spec.control.q_initial':3,'spec.control.hold_s':1,'spec.control.recovery_tol_K':-10,'spec.control.recovery_tol_kWe':-10}
            criterion='R3.16'
            if p in aliases or p=='spec.start':criterion='R3.12'
            if p in retired:criterion='R3.15'
            if p in ('timezone','spec.timezone','spec.weather_source'):criterion='R3.13'
            if p=='spec.control_mode':criterion='R3.14'
            test_file(tmp,register[p]['test_ref'],p,criterion,{p:v.get(p,True)}, {},True)
        for p,v in {'spec.control_mode':'B','spec.control.cap_kW':.1,'spec.control.set_C':23,'spec.control.available_kW':3,
                    'actions':[{'control_mode':'C'}],'spec.strategy':'capacity','spec.room.light_W_m2_typo':99,
                    'spec.control.dt_s_typo':7,'spec.unknown_field':2026,'aux_kW_typo':123,'spec.dx.n_enabled_typo':7,
                    'initial.T_F':70,'initial.Q_prev_W':50,'leap':'feb28','spec.weather_file':'custom','area_m2':42,
                    'plan.profile':'example','spec.fc.n_enabled':0,'spec.fc.Vmax_m3_s':99,'spec.room.air_volume_m3':150,
                    'spec.dx.available_cooling_kW':100,'spec.control.refine_dt_s':35,'aux_kW':0,'spec.initial_preference':'B'}.items():
            crit='R3.14' if p.startswith('spec.control.') or p in ('actions','spec.strategy','spec.control_mode') else 'R3.13' if p in ('leap','spec.weather_file') else 'R3.12' if p.startswith('initial.') else 'R3.16'
            test_file(tmp,'site.explicit.'+p,p,crit,{p:v},{},True)
        # Same legacy template vs changed aliases: the normalizer is explicit and does not overwrite.
        for name,val in (('initial_C',25),('q_initial',3)):
            x=edit(old,{'spec.control.'+name:val})
            try:plant.migrate(x)
            except ValueError as exc:err=str(exc)
            else:err='accepted'
            record('site.migration.'+name,'R3.12',{name:val},'alias conflict',err,'same as initial.' in err,True)
        for name in 'ABCD':
            previous=read(N.parent/'configs'/f'site_{name}.json')
            modern,changes=plant.migrate(previous)
            record('site.migration.'+name,'R3.12',name,'exact migration + 5 records',changes,
                modern==read(N/'configs'/f'site_{name}.json') and len(changes)==5)
        for name,v in [('missing',None),('duplicate',None),('short',None),('timezone',None)]:
            lines=plant.SOURCE.read_bytes().splitlines(keepends=True)
            if name=='missing':lines.pop(20)
            if name=='duplicate':lines.insert(20,lines[20])
            if name=='short':lines.pop()
            if name=='timezone':lines[1]=lines[1].replace(b'+08:00',b'+00:00')
            tmp.write_bytes(b''.join(lines))
            try:plant._source(tmp)
            except ValueError as exc:err=str(exc)
            else:err='accepted'
            record('site.weather.'+name,'R3.13',{'change':name,'sha256':hashlib.sha256(tmp.read_bytes()).hexdigest()},
                 'locked source digest rejection',err,'SHA-256 differs' in err,True)
        leap=plant.site('B')
        bounds=('2040-02-29T00:00:00+08:00','2040-03-01T00:00:00+08:00')
        try:plant.mapping(leap,*bounds,leap='feb28')
        except ValueError as exc:err=str(exc)
        else:err='accepted'
        record('site.weather.feb28','R3.13','feb28','invalid leap rule',err,err=='invalid leap rule',True)
        with plant.SOURCE.open(encoding='utf-8-sig') as f:wxrows=list(csv.DictReader(f))
        mapped=plant.mapping(leap,*bounds)
        expected=[]
        for h in range(24):
            x=[r for r in wxrows if r['start'][5:10] in ('02-28','03-01') and int(r['start'][11:13])==h]
            assert len(x)==2
            expected.append([sum(float(z[k]) for z in x)/2 for k in ('T_out_C','solar_W_m2')])
        actual=[[r['T_out_C'],r['solar_W_m2']] for r in mapped]
        record('site.weather.mapping','R3.13',plant.WEATHER_POLICY,expected,actual,expected==actual and all(r['duration_s']==3600 for r in mapped))
        regimes=[
         ('initial_original','R3.12',{}, {},'center_kW',15.005264378628858),
         ('initial_modified','R3.12',{'initial.T_C':25},{},'center_kW',15.045965),
         ('mild_fixed','R3.14',{}, {'T_out_C':17},'mode_end','DX'),
         ('mild_capacity','R3.14',{'strategy':'capacity'},{'T_out_C':17},'mode_end','FC'),
         ('dx_floor10','R3.15',{'spec.fc.enabled':False},{'T_out_C':2},'cooling_kW',.791172),
         ('dx_floor15','R3.15',{'spec.fc.enabled':False,'spec.dx.cop_min_outdoor_C':DEL},{'T_out_C':2},'cooling_kW',1.285654),
         ('lower_allowed','R3.15',{'spec.fc.enabled':False},{'T_out_C':-9},'mode_end','DX'),
         ('lower_excluded','R3.15',{'spec.fc.enabled':False,'spec.dx.outside_domain_C.0':-8},{'T_out_C':-9},'valid_s',0),
         ('default_margin','R3.15',{'spec.strategies.fixed.cap_reentry_fraction':DEL},{},'solver.FC_reentry',.005),
         ('changed_margin','R3.15',{'spec.strategies.fixed.cap_reentry_fraction':.1},{},'solver.reentry_kW',4),
         ('new_efficiency','R3.16',{'eta_IT':.9},{},'center_kW',15.786584),
         ('aux_gain','R3.16',{'aux_kW':1.226},{},'center_kW',16.025673),
         ('refine','R3.15',{'spec.control.refine_dt_s':1},{},'steps',180),
         ('dt','R3.15',{'spec.control.dt_s':1},{},'steps',900)]
        for name,crit,mods,dr,k,ref in regimes:
            o=evidence(plant.normalize(edit(base,mods),start),dr,'strategy'); value=o
            for kk in k.split('.'):value=value[kk]
            record('site.branch.'+name,crit,{'edits':mods,'weather':dr}, {k:ref},o,
                    value==ref or type(value) in (float,int) and type(ref) in (float,int) and close(value,ref))
        for policy in ('fixed','capacity'):
            edits={'strategy':policy,'spec.shared_capacity_kWth':10}
            o=evidence(plant.normalize(edit(base,edits),start),{},'strategy')
            record('site.short.'+policy,'R3.14',edits,'unmet_s > 0',o,o['unmet_s']>0)
        # Trigger the hardware lock directly in the unchanged professional decision function.
        for frac,want in ((.005,'FC'),(.1,'DX')):
            d=edit(base,{'spec.strategies.fixed.cap_reentry_fraction':frac})
            cfg=plant.validate(plant.normalize(d,start),start)
            z=plant._f.cooling.choose(cfg,'DX',24,5,38,40,fc_cap_lock=True)
            record('site.reentry.'+str(frac),'R3.15',dict(Ti=24,To=5,req=38,available=40,fc_cap_lock=True,frac=frac),
                   want,z,z['selected']==want,layer='professional decision only')
    failures=[r['id'] for r in tests if r['status']!='PASS']
    save(A/'fields.json',dict(script=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        source='OLD C segment 0, archived server only; new JP132 facility calls',base='configs/site_C.json',
        n=len(tests),plan=list(register),tests=tests,failures=failures,status='FAIL' if failures else 'PASS'))
    print(len(tests),'tests',len(failures),'failures')
    if failures:raise ValueError(failures)
if __name__=='__main__':main()

