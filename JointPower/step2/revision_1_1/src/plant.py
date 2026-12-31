"""Synthetic calendar adapter. Electrical and thermal solvers are unchanged JP-1.3.2 functions."""
from __future__ import annotations

import csv
from datetime import timedelta
from hashlib import sha256
import io
from math import isfinite
from pathlib import Path

from JointPower.step1.revision_1_3_2.src import facility as _f

NEW = Path(__file__).resolve().parents[1]
SOURCE = NEW.parents[2] / "External/Cooling/step2/data/year_2026_01/site/weather.csv"
SHA256 = "0556cecfc7454778cdb0cb54d9fbaaf55ec59bc54c0578fdac5ac73014169c00"
initial, point, validate = _f.initial, _f.point, _f.validate
HOUR = timedelta(hours=1)


from copy import deepcopy
import json

# User-facing schema. Solver-only keys are reconstructed below after collision checks.
RETIRED=('hold_s','recovery_tol_K','recovery_tol_kWe')
ALIASES={'initial_C':'T_C','q_initial':'Q_prev_kW'}
WEATHER_POLICY=dict(source='synthetic_hourly_hold',path=SOURCE.relative_to(_f.ROOT).as_posix(),
                    sha256=SHA256,calendar='month_day_hour',leap='mean_feb28_mar01',
                    timezone='+08:00',source_year=2026)
def insist(test,name,value,rule):
    if not test:raise ValueError(f'site.{name} got {value!r}, expected {rule}')

def keys(obj,name,required,optional=''):
    a=set(required.split()); b=set(optional.split())
    insist(type(obj) is dict,name,obj,'object')
    for k in obj:
        if k not in a|b:insist(False,name+'.'+k,obj[k],'supported keys '+str(sorted(a|b)))
    for k in sorted(a-set(obj)):insist(False,name+'.'+k,None,'required')
    return obj

def migrate(raw):
    """Explicit old template adapter. Never silently ignore a user-supplied control."""
    d=deepcopy(raw); log=[]
    c=d['spec']['control']; init=d['initial']
    for old,new in ALIASES.items():
        if old in c:
            value=c.pop(old)
            insist(type(value) in (float,int) and value==init.get(new),'spec.control.'+old,value,'same as initial.'+new)
            log.append(dict(path='spec.control.'+old,raw=value,source='initial.'+new,status='derived'))
    for k in RETIRED:
        if k in c:log.append(dict(path='spec.control.'+k,raw=c.pop(k),status='retired',reason='unused by cooling21/2.1.2'))
    return d,log

def ext_probe(d):
    w=dict(site=d['site_id'],series=d['layout_version'],slot=0,start=d['spec']['start'],duration_s=1,
           hosts=d['n_hosts'],spatial_level='site',boundary='AC_input',server_kW=0.)
    ext=_f.external.estimate(w,d['plan'])
    insist(ext['status']!='rejected','plan',d['plan'],ext['reason'])
    return ext

def normalize(raw,origin=None):
    d=deepcopy(raw)
    keys(d,'$','site_id facility_id layout_version n_hosts n_cards thermal_id legacy spec strategy initial plan eta_IT eta_nonIT aux_kW evidence conditioned_zones formal timezone')
    for k in ('site_id','facility_id','thermal_id','layout_version'):
        v=d[k];insist(type(v) is str and v.strip() and not v.casefold().startswith(('pending','unspecified')),k,v,'resolved identifier')
    insist(d['legacy'] is False,'legacy',d['legacy'],'false')
    insist(type(d['conditioned_zones']) is int and d['conditioned_zones']==1,'conditioned_zones',d['conditioned_zones'],'one zone')
    s=keys(d['spec'],'spec','case_id site_id formal room mass dx fc shared_capacity_kWth control control_mode strategies weather_source timezone start it_boundary','evidence template_note parameter_role initial_preference')
    for k in ('evidence','template_note','parameter_role'):
        if k in s:insist(type(s[k]) is str and s[k].strip(),'spec.'+k,s[k],'nonempty metadata')
    for k,expect in (('control_mode','A'),('weather_source',WEATHER_POLICY['source']),('timezone',WEATHER_POLICY['timezone'])):
        insist(s[k]==expect,'spec.'+k,s[k],expect)
    if origin is not None:insist(s['start']==origin,'spec.start',s['start'],origin)
    _f._clock(s['start'])
    room=keys(s['room'],'spec.room','length_m width_m height_m wall_U_W_m2K roof_U_W_m2K solar_area_m2 solar_effective_fraction ach_per_h light_W_m2 other_sensible_kW it_heat_fraction rho_kg_m3 cp_kJ_kgK','wall_exposed_m2 roof_exposed_m2 air_volume_m3')
    mass=keys(s['mass'],'spec.mass','mode','k_C components')
    if mass.get('components') is not None:
        parts=mass['components']
        insist(type(parts) is list and parts and mass['mode']=='C2','spec.mass.components',parts,'C2 array')
        for i,p in enumerate(parts):
            keys(p,'spec.mass.components.'+str(i),'id mass_kg cp_kJ_kgK alpha')
            insist(type(p['id']) is str and p['id'].strip(),'spec.mass.components.id',p['id'],'nonempty')
    init=keys(d['initial'],'initial','T_C Q_prev_kW mode started')
    ctrl=keys(s['control'],'spec.control','normal_target_C scenario_band_C restore_tau_s ramp_kWth_s dt_s refine_dt_s')
    ctrl.update({k:init[v] for k,v in ALIASES.items()})
    fc=keys(s['fc'],'spec.fc','enabled kind room_domain_C outside_domain_C','Q_limit_kWth parameter_source epsilon_net rho_kg_m3 cp_J_kgK Vmax_m3_s dp_eq_Pa eta_eq Vmax_m3_h cp_kJ_kgK n_enabled unit_m3_s unit_m3_h profile')
    insist(fc.get('n_enabled',1)!=0,'spec.fc.n_enabled',fc.get('n_enabled'),'positive installed count or use enabled=false')
    insist(fc.get('profile','ok') is not None,'spec.fc.profile',None,'named table or omit key')
    if fc['enabled'] is False:
        # A disabled branch is conditional, but cannot conceal malformed dimensions.
        trial=deepcopy(s)
        trial['fc']['enabled']=True
        _f.validate(dict(d,spec=trial),s['start'])
    keys(d['plan'],'plan','','total_kW groups')
    ext_probe(d)
    validate(d,s['start'])
    initial(d,s['start'])
    return d

def site(code_or_path,origin=None):
    path=(NEW/'configs'/f'site_{code_or_path}.json' if code_or_path in ('A','B','C','D') else Path(code_or_path))
    try:
        raw=_f.external.read_json(path)
        return normalize(raw,origin)
    except (ValueError,TypeError,KeyError,OverflowError,AttributeError) as exc:
        raise ValueError(f'site {path.name}: {exc}') from exc

def leaves(x,p=''):
    if isinstance(x,(dict,list)) and x:
        for k,v in (x.items() if isinstance(x,dict) else enumerate(x)):
            yield from leaves(v,(p+'.' if p else '')+str(k))
    else:yield p,x

def unit(path):
    k=path.split('.')[-1 if not path.split('.')[-1].isdigit() else -2]
    for tag,u in (('_m3_s','m³/s'),('_m3_h','m³/h'),('_kWth_s','kWth/s'),('_W_m2K','W/(m²·K)'),('_W_m2','W/m²'),('_per_h','1/h'),('_kg_m3','kg/m³'),('_kJ_kgK','kJ/(kg·K)'),('_J_kgK','J/(kg·K)'),('_m3','m³'),('_m2','m²'),('_kg','kg'),('_m','m'),('_Pa','Pa'),('_kWth','kWth'),('_kW','kW'),('_W','W'),('_s','s'),('_K','K'),('_C','℃')):
        if k.endswith(tag) and k!='k_C':return u
    if k in ('q_initial','network','storage','rack_it'):return 'kW'
    return '1'

def consumer(path):
    groups={'spec.dx':'settings21.Config._plant → cooling21.feasible','spec.fc':'settings21.FreeCooling → cooling21.choose/electric',
        'spec.mass':'settings21.Config._building → cooling21.heat','spec.room':'settings21.Config._building → cooling21.heat',
        'spec.strategies':'settings21.Config → cooling21.choose','spec.control':'settings21.Config → cooling21.step',
        'spec.weather_source':'plant.mapping → facility._drive','plan':'external.estimate','initial':'facility.initial',
        'aux_kW':'auxiliary.point','eta_':'psd.point','spec.start':'bridge.view → plant.normalize','strategy':'cooling21.choose',
        'spec.initial_preference':'cooling21.choose','spec.shared_capacity_kWth':'cooling21.choose',
        'weather_policy':'plant._source → plant.mapping'}
    return next((node for key,node in groups.items() if path.startswith(key)),'facility.validate / site registration')

def ledger(d):
    s=d['spec']; c=validate(d,s['start']); ext=ext_probe(d)
    r=s['room']; area=r['length_m']*r['width_m']; raw=dict(leaves(d)); values=dict(raw)
    derived={'spec.room.air_volume_m3':area*r['height_m'],'spec.room.wall_exposed_m2':2*(r['length_m']+r['width_m'])*r['height_m'],
             'spec.room.roof_exposed_m2':area,'spec.initial_preference':c.pref,'spec.fc.parameter_source':'physical'}
    for k,v in derived.items():values.setdefault(k,v)
    sources={k:'geometry/default' for k in set(values)-set(raw)}
    for k,item in c.audit.items():
        if not isinstance(item['effective'],list):
            values['spec.'+k]=item['effective'];sources['spec.'+k]=item['source']
    if c.enabled:
        for k,item in c.device.audit['fields'].items():
            p='spec.fc.'+k; values[p]=item['value'];sources[p]=item['source'] if p in raw or item['source']!='manual' else 'converted or unit × count'
    for k,v in WEATHER_POLICY.items():values['weather_policy.'+k]=v
    evidence={'C_kJ_K':c.C,'Genv_kW_K':c.Genv,'Gair_kW_K':c.Gair,'solar':c.solar,'light_kW':c.light,'other_kW':c.other,
        'eta_dx':c.eta,'dx_kWth':c.dx,'fc_K':c.K,'fc_a':c.a,'dt_us':c.control_us,'refine_us':c.refine_us,
        'fc_reentry_kW':c.reentry_kW,'strategy':c.strategy,'initial':{k:d['initial'][k] for k in d['initial']}}
    records=[]
    for p,v in values.items():
        src=sources.get(p,'explicit')
        if p.startswith('weather_policy.'):src='locked synthetic calendar'
        if p in ('spec.control.initial_C','spec.control.q_initial'):
            src='initial.'+ALIASES[p.split('.')[-1]]
        status,reason='used','professional input'
        if p.startswith('spec.strategies.') and p.split('.')[2]!=d['strategy']:status,reason='inactive','other strategy'
        if p.startswith('spec.fc.') and not c.enabled and p!='spec.fc.enabled':status,reason='inactive','FC disabled'
        if p in ('spec.control.refine_dt_s','spec.dx.n_enabled','spec.control.initial_C','spec.control.q_initial','spec.control_mode','legacy','formal','spec.formal','conditioned_zones','spec.it_boundary','spec.dx.kind','spec.dx.auxiliary_included','spec.dx.part_load_factor','spec.fc.kind','spec.fc.parameter_source','spec.room.it_heat_fraction','spec.start'):
            status,reason='validated','registration, safety or solver contract'
        if p in ('spec.evidence','spec.template_note','evidence','spec.parameter_role'):
            status,reason='recorded','metadata'
        if v is None and (p.startswith('plan.') or p=='aux_kW'):status,reason='missing','unresolved electrical input'
        who=consumer(p)
        if p in ('site_id','facility_id','layout_version','thermal_id','spec.case_id','spec.site_id','n_hosts','n_cards','timezone','spec.timezone'):
            status,reason='validated','registration, time base or inventory verification'
        if p.startswith('plan.groups.') and p.endswith('.id'):
            status,reason,who='recorded','equipment identity and trace, device key selects power','external.estimate identity'
        if p.startswith('spec.mass.'):
            mode=s['mass']['mode']
            if p=='spec.mass.k_C' and mode!='C1' or p=='spec.mass.components' and mode!='C2':
                status,reason,who='validated',mode+' mutually exclusive field','settings21.Config._building validation'
            elif p.endswith('.id'):
                status,reason,who='recorded','component identifier only','settings21.Config._building identity'
            elif p=='spec.mass.mode':
                reason='active heat capacity branch '+mode
        if p in ('spec.fc.n_enabled','spec.fc.unit_m3_h','spec.fc.unit_m3_s') and c.enabled and any(k in s['fc'] for k in ('Vmax_m3_h','Vmax_m3_s')):
            status,reason='validated','paired flow consistency against the explicit total flow'
        if p.startswith('spec.fc.') and not c.enabled and p!='spec.fc.enabled':
            status,reason='inactive','FC disabled'
        proof=ext['trace'] if p.startswith('plan.') else evidence if p.startswith('spec.') else None
        records.append(dict(path=p,raw=raw.get(p) if not src.startswith('initial.') else None,effective=v,
            accepted=v,adopted=v if status=='used' else None,status=status,consumer=who,reason=reason,unit=unit(p),source=src,driver=proof))
    return records

def _source(file):
    data = Path(file).read_bytes()
    if sha256(data).hexdigest() != SHA256:
        raise ValueError("weather source SHA-256 differs from pinned synthetic calendar")
    source = csv.DictReader(io.StringIO(data.decode("utf-8-sig"),newline=""))
    if source.fieldnames != ["start","duration_s","T_out_C","solar_W_m2","source"]:
        raise ValueError("weather fields or units")
    dt = _f._clock("2026-01-01T00:00:00+08:00")
    rows = {}
    for i,row in enumerate(source,2):
        if (row["start"] != dt.isoformat() or row["duration_s"]!="3600" or
                row["source"]!="synthetic_hourly_hold" or None in row):
            raise ValueError(f"weather row {i}: clock, source or columns")
        temp,solar = float(row["T_out_C"]),float(row["solar_W_m2"])
        if not (isfinite(temp) and isfinite(solar) and temp > -273.15 and solar >= 0):
            raise ValueError(f"weather row {i}: temperature or radiation")
        rows[dt.month,dt.day,dt.hour] = (i,row["start"],temp,solar)
        dt += HOUR
    if dt.isoformat() != "2027-01-01T00:00:00+08:00":
        raise ValueError("incomplete or extra weather rows")
    return rows


def mapping(site, start, end, *, leap="mean"):
    """Source line numbers count the header as line 1. No gap filling outside Feb 29."""
    if leap!="mean" or site["spec"]["weather_source"]!=WEATHER_POLICY["source"]:
        raise ValueError("invalid leap rule")
    a,b = _f._clock(start),_f._clock(end)
    if a>=b or site["timezone"]!="+08:00":
        raise ValueError("weather period or timezone")
    rows = _source(SOURCE)
    result = []
    while a<b:
        h = a.replace(minute=0,second=0)
        u = min(h+HOUR,b)
        rule,src2 = "month_day_hour",None
        if (h.month,h.day)==(2,29):
            src = rows[2,28,h.hour]
            src2 = rows[3,1,h.hour]
            rule = WEATHER_POLICY["leap"]
        else:
            src = rows[h.month,h.day,h.hour]
        result.append(dict(start=a.isoformat(),end=u.isoformat(),duration_s=int((u-a).total_seconds()),
            site_id=site["site_id"],facility_id=site["facility_id"],layout_version=site["layout_version"],
            timezone=site["timezone"],source="synthetic_hourly_hold",
            T_out_C=(src[2]+src2[2])/2 if src2 else src[2],
            solar_W_m2=(src[3]+src2[3])/2 if src2 else src[3],
            rule=rule,source_line=src[0],source_start=src[1],
            source_line2=src2[0] if src2 else None,source_start2=src2[1] if src2 else None,
            source_sha256=SHA256))
        a = u
    return result


def weather(site, start, end, *, leap="mean"):
    """Step1 native, half-open +08:00 windows; preserve all non-weather provenance separately."""
    omit = {"rule","source_line","source_start","source_line2","source_start2","source_sha256"}
    return [{k:v for k,v in row.items() if k not in omit}
            for row in mapping(site,start,end,leap=leap)]


def bind(site, origin):
    """Return a private per-run point callable. Cache two immutable reads only.

    Reuse the actual JP point / estimate / _calculate code objects, with local
    namespaces. Neither module variables nor Python's import state are patched.
    The per-run site includes the plan, branch efficiencies and thermal config;
    a changed site or start requires a fresh binding and a legitimate restart.
    """
    from copy import deepcopy
    from types import FunctionType, SimpleNamespace

    def local(fn, **bindings):
        view = FunctionType(fn.__code__, dict(fn.__globals__, **bindings), fn.__name__,
                            fn.__defaults__, fn.__closure__)
        view.__kwdefaults__ = fn.__kwdefaults__
        return view

    def check_sources():
        for rel, expected in _f.ENTRIES.items():
            if sha256((_f.ROOT/rel).read_bytes()).hexdigest() != expected:
                raise ValueError("plant dependency changed: "+rel)

    check_sources()
    key = _f.settings.digest(site)
    config = validate(site,origin)
    catalog = _f.external._catalog()
    check_sources()
    counts = dict(bound_points=0,config_reads=1,catalog_reads=1,config_hits=0,catalog_hits=0,
                  unavailable_state_fallbacks=0)

    def validated(obj, at):
        if at != origin:
            raise ValueError("plant origin mismatch")
        counts["config_hits"] += 1
        return config

    def lookup():
        counts["catalog_hits"] += 1
        return catalog

    calc = local(_f.external._calculate, _catalog=lookup)
    estimate = local(_f.external.estimate, _calculate=calc)
    execute = local(point, validate=validated, external=SimpleNamespace(estimate=estimate))

    def bound(site, start, dt_s, server_kW, weather, action, state):
        if _f.settings.digest(site) != key:
            raise ValueError("plant site or planning assumptions changed")
        if state is None:
            counts["unavailable_state_fallbacks"] += 1
            return point(site,start,dt_s,server_kW,weather,action,state)
        out = execute(site,start,dt_s,server_kW,weather,action,state)
        # A caller may edit the returned diagnostics without affecting a later interval.
        out["thermal"]["diagnostics"] = deepcopy(out["thermal"]["diagnostics"])
        counts["bound_points"] += 1
        return out

    bound.counts = counts
    bound.check_sources = check_sources
    bound.original_code = (execute.__code__ is point.__code__ and
                           estimate.__code__ is _f.external.estimate.__code__ and
                           calc.__code__ is _f.external._calculate.__code__)
    return bound
