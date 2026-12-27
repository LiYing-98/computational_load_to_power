"""Controlled experiments outside the formal four-strategy reference. Standard library only."""
from copy import deepcopy
from math import fsum, isclose

from cooling.batch import ROOT, load_case
from cooling.engine import Policy, integrate, paired, prepare, simulate, summarize, windows
from cooling.export import table, save
from cooling.flex import candidate, metrics, primary_policies, replay
from cooling.inputs import SECOND, declared_total, load_csv, load_json
from cooling.model import Model, steady, step
from cooling.physics import require


def vary(cfg, **parts):
    other = deepcopy(cfg)
    for name, changes in parts.items():
        require(set(changes) <= other[name].keys() or name == "room", "check override names")
        other[name].update(changes)
    return other


def step_series():
    data = load_csv(ROOT/"data/step.csv")
    return declared_total(data, site="synthetic_zone", series="load_step",
                          start="2026-01-01T00:00:00+08:00", duration_s=3300,
                          boundary="site_IT_AC_input", complete=True, evidence="synthetic_scenario")


def thermal_designs(masses):
    for m in masses:
        if m["mode"] == "C1":
            for k in [1, 2, 5, 10]:
                yield "C1x" + str(k), dict(m, k_C=k)
        else:
            yield m["mode"], m


def steady_sweeps(folder, cfg):
    model = Model(cfg)
    only_it = dict(wall_U_W_m2K=0, roof_U_W_m2K=0, ach_per_h=0, solar_effective_fraction=0,
                   light_W_m2=0, other_sensible_kW=0)
    reduced = dict(air_volume_m3=2500, geometry_note="同一房间，假设隔断使有效体积减半")
    variants = {
        "all": {}, "no_envelope":dict(wall_U_W_m2K=0,roof_U_W_m2K=0),
        "no_outside_air":dict(ach_per_h=0), "no_solar":dict(solar_effective_fraction=0),
        "no_light":dict(light_W_m2=0), "no_other":dict(other_sensible_kW=0),
        "half_exposed":dict(wall_exposed_m2=350,roof_exposed_m2=500,
                            geometry_note="等效传热面积减半，独立固定日射得热以隔离传热项"),
        "half_air":reduced, "only_IT":only_it, "only_IT_half_air":dict(only_it,**reduced),
        "interior_no_sun":dict(wall_exposed_m2=0,roof_exposed_m2=0,solar_area_m2=0,
                               geometry_note="内区无室外暴露面，单独保留新风"),
        "larger_floor":dict(length_m=60, geometry_note="面积增至 1200 m²，固定外露面、日射及有效体积"),
    }
    save(folder/"geometry_changes.json", variants)
    detail = []
    for case, change in variants.items():
        m = Model(vary(cfg,room=change))
        for it, out, sun in [(50,35,600),(550,35,600),(0,15,0),(850,35,600)]:
            x = dict(it_kW=it, T_out_C=out, solar_W_m2=sun, T_C=24)
            result = steady(x, m)
            detail.append(dict(case=case, **m.geometry, C_kJ_K=m.C, **x, **result,
                               non_IT_kW=result["Q_load_kW"]-it))
    table(folder/"geometry.csv", detail)
    efficiency = []
    for inside in (22,24,26):
        for outside in range(15,46,5):
            ideal, performance = model.curve.at(inside,outside)
            q = 550
            fixed = cfg["plant"]["q_rated_per_unit_kW"]/cfg["plant"]["p_rated_per_unit_kW"]
            efficiency.append(dict(T_C=inside,T_out_C=outside,Te_C=inside-model.curve.dTe,
                                   Tc_C=outside+model.curve.dTc,carnot=ideal,eta=model.curve.eta,
                                   cop=performance,Q_cool_kW=q,P_cool_kW=q/performance,
                                   fixed_cop=fixed,P_fixed_kW=q/fixed,delta_kW=q/performance-q/fixed))
    table(folder/"cop_sweep.csv", efficiency)


def perturbations(folder,cfg,masses,series,schedule):
    jump = step_series()
    design, curves, jumps, inertia = [], [], [], []
    for label, mass in thermal_designs(masses):
        params = dict(cfg,mass=mass)
        m = Model(params)
        # Adiabatic cabin with cooling disabled and exactly 100 kW of IT heat.
        adiabatic = vary(params,room=dict(wall_U_W_m2K=0,roof_U_W_m2K=0,ach_per_h=0,
                                        solar_effective_fraction=0,light_W_m2=0,other_sensible_kW=0),
                         plant=dict(available_cooling_kW=0))
        off = Model(adiabatic)
        state = None
        for dt in [5] * 12 + [0.3]:
            p = step(state,dict(it_kW=100,T_out_C=35,solar_W_m2=0),{},dt,off)
            state = p["next_state"]
        expected = 24 + 100*60.3/m.C
        require(isclose(state["T_C"], expected, abs_tol=1e-10,rel_tol=0), "closed-form heating")
        design.append(dict(label=label, C_kJ_K=m.C, C_air_kJ_K=Model(dict(cfg,mass=masses[0])).C,
                           gap_kWth=100, heating_K_min=6000/m.C, time_1K_s=m.C/100,
                           buffer_2K_kWhth=2*m.C/3600, actual_60p3_C=state["T_C"],
                           expected_60p3_C=expected,error_K=state["T_C"]-expected))
        for control, ramp in [("ramp",m.ramp), ("ideal",None)]:
            response = simulate(jump,vary(params,control=dict(ramp_kWth_s=ramp)))
            require(response.complete, "step test incomplete")
            for t, pt in response.pairs():
                curves.append(dict(label=label,control=control,t_s=t.left/SECOND,dt_s=t.sec,
                                   it_kW=t.span.it, T_out_C=t.span.outdoor,**pt._asdict()))
            for left, right in [(600,1500),(1500,2400),(2400,3300)]:
                sub = [(t,p) for t,p in response.pairs() if left<=t.left/SECOND<right]
                initial = sub[0][1]
                peak_i = max(range(len(sub)),key=lambda i:abs(sub[i][1].T1_C-m.target))
                peak = sub[peak_i][1]
                # Last departure from a 0.001 K band, judged at step ends.
                outside = [t.right/SECOND for t,p in sub if abs(p.T1_C-m.target)>0.001]
                settled = 0 if not outside else (outside[-1]+m.dt-left if outside[-1]<right else None)
                jumps.append(dict(label=label,control=control,t_s=left,initial_T_C=initial.T0_C,
                                  Q_load_kW=initial.Q_load_kW,Q_req_kW=initial.Q_req_kW,
                                  Q_cool_kW=initial.Q_cool_kW,P_cool_kW=initial.P_cool_kW,
                                  T_peak_deviation_K=peak.T1_C-m.target,
                                  peak_s=sub[peak_i][0].right/SECOND,
                                  end_T_C=sub[-1][1].T1_C,settle_0p001K_s=settled,
                                  limited_s=fsum(t.sec for t,p in sub if p.ramp_limited),
                                  E_cool_kWh=fsum(t.sec*p.P_cool_kW for t,p in sub)/3600))
        test = [candidate(schedule,s,.1,d) for s in ("B","C") for d in (15,60)]
        a = integrate(prepare(series,m,test))
        for pol in test:
            tr, row = replay(a,pol)
            inertia.append(dict(label=label,C_kJ_K=m.C,**row))
    table(folder/"heat_capacity.csv",design)
    table(folder/"step_response.csv",curves)
    table(folder/"step_summary.csv",jumps)
    table(folder/"inertia_flex.csv",inertia)


def transfer(folder):
    series, other, modes, info = load_case(path=ROOT/"configs/interior.json")
    controls = primary_policies(modes)
    alt = paired(series, other, controls)
    vals = [metrics(alt["A"],r,controls[0]) for r in alt.values()]
    save(folder/"transfer.json",dict(**info,geometry=alt["A"].grid.model.geometry,metrics=vals))
    table(folder/"transfer_windows.csv",(x for r in alt.values() for x in windows(r)))


def day_decomposition(folder,runs,config,phases):
    detail, events = [], []
    fixed = config["plant"]["q_rated_per_unit_kW"]/config["plant"]["p_rated_per_unit_kW"]
    pre, left, end = phases[0].edges()
    daily = []
    for name,r in runs.items():
        amounts = {k[:-3]+"_kWhth": fsum(getattr(p,k)*t.sec for t,p in r.pairs())/3600
                   for k in ("Q_it_kW","Q_env_kW","Q_solar_kW","Q_air_kW","Q_light_kW","Q_other_kW",
                             "Q_load_kW","Q_cool_kW")}
        heat = amounts["Q_cool_kWhth"]
        kwh = fsum(p.P_cool_kW*t.sec for t,p in r.pairs())/3600
        w = list(windows(r))
        extreme = max(w, key=lambda x:x["P_cool_kW"])
        daily.append(dict(mode=name,**amounts,E_cool_kWh=kwh,weighted_cop=heat/kwh if kwh else None,
                          min_cop=min(p.cop for p in r.points),max_cop=max(p.cop for p in r.points),
                          E_fixed_same_cooling_kWh=heat/fixed,variable_minus_fixed_kWh=kwh-heat/fixed,
                          peak_window_kW=extreme["P_cool_kW"],peak_window_start=extreme["start"],
                          max_step_pair_kW=max(p.P_pair_kW for p in r.points),
                          max_window_pair_kW=max(x["P_pair_kW"] for x in w),
                          unavailable_capacity_s=fsum(t.sec for t,p in r.pairs() if p.capacity_limited),
                          cap_missed_s=fsum(t.sec for t,p in r.pairs() if p.cap_missed)))
        for tag,l,h in (("prepare",pre,left),("event",left,end),("after",end,r.grid.series.period_us)):
            ps = [(t,p,ref) for t,p,ref in zip(r.grid.ticks,r.points,runs["A"].points) if l<=t.left<h]
            duration = (h-l)/SECOND
            energy = fsum(t.sec*p.P_cool_kW for t,p,q in ps)/3600
            delta = fsum(t.sec*(p.P_cool_kW-q.P_cool_kW) for t,p,q in ps)/3600
            detail.append(dict(mode=name, phase=tag, start_s=l/SECOND,end_s=h/SECOND,
                               E_cool_kWh=energy,E_delta_vs_A_kWh=delta,mean_cool_kW=energy*3600/duration,
                               Q_load_kWhth=fsum(t.sec*p.Q_load_kW for t,p,q in ps)/3600,
                               Q_cool_kWhth=fsum(t.sec*p.Q_cool_kW for t,p,q in ps)/3600,
                               stored_kWhth=r.grid.model.C*(ps[-1][1].T1_C-ps[0][1].T0_C)/3600,
                               initial_C=ps[0][1].T0_C,end_C=ps[-1][1].T1_C,
                               peak_cool_kW=max(p.P_cool_kW for t,p,q in ps)))
        for t,p,ref in zip(r.grid.ticks, r.points,runs["A"].points):
            if pre-300*SECOND <= t.left < end+1800*SECOND:
                events.append(dict(mode=name,t_s=t.left/SECOND,dt_s=t.sec,T0_C=p.T0_C,T1_C=p.T1_C,
                                   set_C=p.set_C,cap_kW=p.cap_kW,P_cool_kW=p.P_cool_kW,
                                   A_minus_strategy_kW=ref.P_cool_kW-p.P_cool_kW,
                                   Q_load_kW=p.Q_load_kW,Q_cool_kW=p.Q_cool_kW,cop=p.cop))
    table(folder/"heat_and_power.csv",daily)
    table(folder/"phase_balance.csv",detail)
    table(folder/"event_series.csv",events)
