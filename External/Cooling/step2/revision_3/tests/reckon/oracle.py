"""Outside-model reference for the explicit, positive-load, native-step fixtures.

This file reads submitted inputs and results only. It uses neither production
imports nor values from the candidate trajectory to advance the reference.
"""
import json
import math
from pathlib import Path
import sys
from collections import Counter


def constants(c):
    b,m,d,f=c['room'],c['mass'],c['dx'],c['fc']
    if m['mode']!='C1' or b.get('adjacent') or c['control']['dt_s']!=5:
        raise ValueError('fixture outside the reference scope')
    air=b['air_volume_m3']*b['rho_kg_m3']*b['cp_kJ_kgK']
    wall=b['wall_exposed_m2']*b['wall_U_W_m2K']
    roof=b['roof_exposed_m2']*b['roof_U_W_m2K']
    heat_capacity=air*m['k_C']
    loss=(wall+roof)/1000+air*b['ach_per_h']/3600
    fixed=b['length_m']*b['width_m']*b['light_W_m2']/1000+b['other_sensible_kW']
    sun=b['solar_area_m2']*b['solar_effective_fraction']/1000
    # Derive DX inverse COP coefficient from electric and cooling nameplate powers.
    evap=273.15+d['t_in_rated_C']-d['evap_gap_K']
    lift=d['t_out_rated_C']+d['cond_gap_K']+d['evap_gap_K']-d['t_in_rated_C']
    eta=lift/evap*d['q_rated_per_unit_kW']/d['p_rated_per_unit_kW']
    # FC via the sensible enthalpy drop per unit reference-side flow.
    enthalpy=f['epsilon_net']*f['rho_kg_m3']*f['cp_J_kgK']/1000
    flow=f['unit_m3_s']*f['n_enabled']
    if abs(flow-f['Vmax_m3_s'])>1e-10:
        raise ValueError('inconsistent installed flow')
    return dict(C=heat_capacity,G=loss,fixed=fixed,solar=sun,eta=eta,
                enthalpy=enthalpy,K=enthalpy*flow,fan_per_flow=f['dp_eq_Pa']/1000/f['eta_eq'])


def forward(case):
    c=case['config']
    strategy=case['strategy']
    d,f,k=c['dx'],c['fc'],c['control']
    rule=c['strategies'][strategy]
    u=constants(c)
    t,q_prev,last,active,locked=(case['initial'][v] for v in ('temperature','heat','mode','started','locked'))
    if active or locked or q_prev!='balanced':
        raise ValueError('independent start must be inactive and balanced')
    for j,sample in enumerate(case['trajectory']):
        x,act=sample['inputs'],sample['action']
        amb=float(x['T_out_C'])
        sec=float(x['duration_s'])
        if sec!=5 or 'set_C' in act:
            raise ValueError('reference covers 5-s native steps with the specified target')
        shared=min(c['shared_capacity_kWth'],act.get('available_kW',math.inf))
        heat=(u['fixed']+x['it_kW']*c['room']['it_heat_fraction']+
              x['solar_W_m2']*u['solar']-u['G']*(t-amb))
        need=heat+(t-k['normal_target_C'])*u['C']/k['restore_tau_s']
        if need<=0:
            raise ValueError('unexpected nonpositive request')
        if not j:
            q_prev=min(shared,heat)
        teff=max(amb,d['cop_min_outdoor_C'])
        lift=teff+d['cond_gap_K']+d['evap_gap_K']-t
        dx_cop=u['eta']*(273.15+t-d['evap_gap_K'])/lift
        dx_ok=d['outside_domain_C'][0]<=amb<=d['outside_domain_C'][1]
        dx_max=min(shared,d['available_cooling_kW'],d['n_enabled']*d['q_rated_per_unit_kW']) if dx_ok else 0.
        drop=u['enthalpy']*(t-amb)
        fc_ok=(f['enabled'] and f['outside_domain_C'][0]<=amb<=f['outside_domain_C'][1]
               and f['room_domain_C'][0]<=t<=f['room_domain_C'][1] and drop>0)
        fc_raw=drop*f['n_enabled']*f['unit_m3_s']
        fc_max=min(shared,f['Q_limit_kWth'],fc_raw) if fc_ok else 0.
        limits={'FC':fc_max,'DX':dx_max}
        actual={}
        cap=act.get('cap_kW',math.inf)
        lo=max(0,q_prev-sec*k['ramp_kWth_s'])
        hi=q_prev+sec*k['ramp_kWth_s']
        for mode,maximum in limits.items():
            if maximum<=0:
                continue
            gain=dx_cop if mode=='DX' else drop/u['fan_per_flow']
            actual[mode]=min(hi,maximum,max(lo,min(need,cap*gain)))

        # First partition the legal modes by the purely thermal requirement.
        enough={m for m in actual if limits[m]>=need}
        branch=''
        if not actual:
            raise ValueError('fixture has no live source')
        if len(actual)==1:
            chosen=next(iter(actual))
            branch='only'
        elif not enough:
            if math.isclose(actual['DX'],actual['FC'],abs_tol=1e-6,rel_tol=1e-9):
                chosen=last if active else c['initial_preference']
                branch='dual_tie'
            else:
                chosen=max(actual,key=actual.get)
                branch='dual_electric' if math.isfinite(cap) else 'dual'
        elif len(enough)==1:
            chosen=next(iter(enough))
            branch='sufficient'
        else:
            enter=u['K']*(t-amb-rule['entry_margin_K'])>=need
            keep=True
            if strategy=='fixed':
                center=rule['center_C']
                h=rule['half_band_K']
                enter=enter and amb<=center-h
                keep=amb<center+h if h>0 else amb<=center
            blocked=locked and fc_max<need+f['Q_limit_kWth']*rule['cap_reentry_fraction']
            want_fc=keep if last=='FC' else enter and not blocked
            chosen='FC' if want_fc else 'DX'
            branch='locked' if blocked and enter and last=='DX' else 'policy'
        q=actual[chosen]
        if q<=0:
            raise ValueError('unexpected idle source')
        if chosen=='FC':
            flow=q/drop
            power=flow*u['fan_per_flow']
        else:
            flow=0.
            power=q/dx_cop
        changed=int(active and chosen!=last)
        set_lock=bool(changed and last=='FC' and chosen=='DX' and 'DX' in enough
                      and fc_ok and need>f['Q_limit_kWth'] and fc_raw>=f['Q_limit_kWth'])
        locked=(set_lock or locked) and chosen!='FC'
        end=t+sec*(heat-q)/u['C']
        ref=dict(mode=chosen,T_out_C=amb,Q_load_kW=heat,COP=q/power,
                 Q_DX_max_kW=dx_max,Q_FC_max_kW=fc_max,Q_req_kW=need,
                 V_req_m3_s=flow,Q_act_kW=q,P_cool_kW=power,
                 T0_C=t,T1_C=end,duration_s=sec,switched=changed,
                 short_kW=max(0.,need-q),deficit_kW=max(0.,heat-q),
                 fc_lock_set=set_lock,fc_cap_lock=locked)
        ref['event']='init' if not active else 'switch' if changed else ''
        ref['both_short']=branch.startswith('dual')
        ref['tied']=branch=='dual_tie'
        ref['trial_FC_kW']=actual['FC'] if branch.startswith('dual') else None
        ref['trial_DX_kW']=actual['DX'] if branch.startswith('dual') else None
        ref['T_out_eff_C']=teff if chosen=='DX' else None
        totals=dict(complete=True,valid_s=sec,known_cool_kWh=sec*power/3600,
                    E_cool_kWh=sec*power/3600,cooling_kWh=sec*power/3600,
                    P_cool_kW=power,cooling_kW=power,Q_cool_kWh=sec*q/3600,
                    shortfall_kWh=sec*max(0.,need-q)/3600,
                    signed_heat_kWh=sec*(heat-q)/3600,
                    T1_C=end,switches=changed)
        yield dict(index=j,start=x['start'],branch=branch,candidates_kW=actual,
                   segment=ref,totals=totals)
        t,q_prev,last,active=end,q,chosen,True


def compare(case, meas, reference):
    n=0
    maximum, location={},{}
    mismatches=[]
    def test(index,key,x,y):
        nonlocal n
        n+=1
        if type(y) in (int,float) and key not in ('switched','totals.switches'):
            ok=(type(x) in (float,int) and math.isfinite(x))
            if ok:
                dif=abs(x-y)
                if key not in maximum or dif>maximum[key]:
                    maximum[key],location[key]=dif,index
                ok=math.isclose(x,y,abs_tol=1e-6,rel_tol=1e-9)
        else:
            ok=type(x)==type(y) and x==y
        if not ok:
            mismatches.append(dict(index=index,key=key,actual=x,expected=y))
    u=constants(case['config'])
    test(-1,'eta',meas['eta'],u['eta'])
    samples=meas['steps']
    if len(samples)!=len(reference):
        raise ValueError('trajectory truncated')
    flux,scale,residuals,threshold=[],[],[],[]
    for j,(calc,pred) in enumerate(zip(samples,reference,strict=True)):
        if len(calc['segments'])!=1:
            raise ValueError('wrong number of 5-s segments')
        g=calc['segments'][0]
        for key,value in pred['segment'].items():
            test(j,key,g[key],value)
        for key,value in pred['totals'].items():
            test(j,'totals.'+key,calc[key],value)
        next_state=calc['next_state']
        for key,tag in [('T_C','T1_C'),('mode','mode'),('Q_prev_kW','Q_act_kW'),('fc_cap_lock','fc_cap_lock')]:
            test(j,'state.'+key,next_state[key],pred['segment'][tag])
        test(j,'start',calc['start'],pred['start'])
        test(j,'continuity',g['T0_C'],float(samples[j-1]['T1_C'] if j else case['initial']['temperature']))
        dt=g['duration_s']
        cool=g['Q_act_kW']
        heat=g['Q_load_kW']
        flux.append((heat-cool)*dt)
        scale.append((abs(heat)+abs(cool))*dt)
        residuals.append(u['C']*(g['T1_C']-g['T0_C'])-flux[-1])
        threshold.append(max(1e-6,1e-9*max(1,scale[-1])))
        test(j,'segment_energy_closure',abs(residuals[-1])<=threshold[-1],True)
        pred['segment_residual_kJ']=residuals[-1]
        pred['segment_budget_kJ']=threshold[-1]
    total=u['C']*(samples[-1]['T1_C']-case['initial']['temperature'])-math.fsum(flux)
    tolerance=max(1e-6,1e-9*max(1,math.fsum(scale)))
    test(len(samples)-1,'whole_energy_closure',abs(total)<=tolerance,True)
    for field in ('E_cool_kWh','Q_cool_kWh','shortfall_kWh','signed_heat_kWh'):
        test(len(samples)-1,'interval.'+field,math.fsum(s[field] for s in samples),
             math.fsum(s['totals'][field] for s in reference))
    return dict(ok=not mismatches,first=mismatches[0] if mismatches else None,
                mismatch_count=len(mismatches),steps=len(samples),checks=n,constants=u,
                max_abs=maximum,argmax=location,peak_abs_segment_kJ=max(map(abs,residuals)),
                peak_fraction_segment=max(abs(a)/b for a,b in zip(residuals,threshold)),
                whole_residual_kJ=total,whole_tolerance_kJ=tolerance,
                mode_counts=Counter(x['segments'][0]['mode'] for x in samples),
                branch_counts=Counter(x['branch'] for x in reference),
                switches=sum(x['switches'] for x in samples),
                protections=sum(x['protections'] for x in samples),
                unmet_s=sum(x['unmet_s'] for x in samples),
                cooling_kWh=math.fsum(x['E_cool_kWh'] for x in samples),
                cooling_ref_kWh=math.fsum(x['totals']['E_cool_kWh'] for x in reference))


def verify(inputs, outputs, dest):
    raw=json.loads(outputs.read_text('utf8'))
    cases=json.loads(inputs.read_text('utf8'))
    details={}
    refs={}
    for x in cases:
        refs[x['name']]=list(forward(x))
        details[x['name']]=compare(x,raw['cases'][x['name']],refs[x['name']])
    with dest.with_suffix('.steps.json').open('x',encoding='utf8') as f:
        json.dump(refs,f,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    report=dict(ok=all(v['ok'] for v in details.values()),cases=details,
                steps=sum(t['steps'] for t in details.values()),checks=sum(t['checks'] for t in details.values()))
    with dest.open('x',encoding='utf8') as f:
        json.dump(report,f,indent=2,allow_nan=False,ensure_ascii=False)
    print('comparison',report['ok'],report['steps'],report['checks'])
    return report['ok']


if __name__=='__main__':
    sys.exit(0 if verify(*(Path(arg) for arg in sys.argv[1:])) else 2)
