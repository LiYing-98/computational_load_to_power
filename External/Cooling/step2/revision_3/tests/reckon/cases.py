"""Deterministic test conditions, no calls to the model or package checkers."""
import copy
from datetime import datetime, timedelta


def fixture(c, name, strategy, intervals):
    # Fresh start, 5-s physical calls (no step compression, no held partial steps).
    state0 = dict(mode=c['initial_preference'], temperature=c['control']['initial_C'],
                  heat=c['control']['q_initial'], started=False, locked=False)
    t = datetime.fromisoformat(c['start'])
    trajectory = []
    for n, ambient, it, sun, act in intervals:
        for _ in range(n):
            inp = dict(start=t.isoformat(), duration_s=5, site_id=c['site_id'],
                       boundary='site_IT_AC_input', source='controlled_counterfactual_not_site_data',
                       T_out_C=ambient, it_kW=it, solar_W_m2=sun)
            trajectory.append(dict(inputs=inp, action=act))
            t += timedelta(seconds=5)
    return dict(name=name, config=c, strategy=strategy, initial=state0, trajectory=trajectory)


def cases(original):
    # P03 / P04. Each pair differs in the DX efficiency floor only.
    for strategy in ('fixed', 'capacity'):
        for device in ('DX','FC'):
            for floor in (15,10):
                c = copy.deepcopy(original)
                c['dx'].update(outside_domain_C=[-10,45], cop_min_outdoor_C=floor)
                c['fc']['enabled'] = device=='FC'
                # Leave the compressor available in the FC invariance comparison.
                yield fixture(c, f'{strategy}_{device}_{floor}', strategy,
                              [(12,-5,500,0,{}),(5,35,500,0,{})])

    # Two independent combinations. All physical quantities are explicit in the
    # input snapshots even when a source profile is provided in the template.
    a = copy.deepcopy(original)
    a['dx'].update(outside_domain_C=[-9.45,29.1],cop_min_outdoor_C=11.31,
                   n_enabled=5,q_rated_per_unit_kW=103,p_rated_per_unit_kW=26.3,
                   available_cooling_kW=487.63,cond_gap_K=9.31,evap_gap_K=12.61)
    a['fc'].update(outside_domain_C=[-8.34,23.82],Q_limit_kWth=355.7,
                   unit_m3_s=31.9,Vmax_m3_s=95.7,epsilon_net=.565,dp_eq_Pa=651,
                   eta_eq=.627,rho_kg_m3=1.197,cp_J_kgK=1008)
    a['strategies']['fixed'].update(center_C=14.37,half_band_K=.82,
                                    entry_margin_K=1.61,cap_reentry_fraction=.013)
    a['control'].update(restore_tau_s=148.8, ramp_kWth_s=25.1)
    a['mass']['k_C']=4.55
    a['room'].update(ach_per_h=.143, wall_U_W_m2K=.482)
    yield fixture(a, 'A','fixed',[
        (5,18.87,287.4,138.6,{}),(4,14.65,287.4,138.6,{}),
        (7,13.46,287.4,138.6,{}),(9,14.95,287.4,138.6,{}),
        (6,15.22,287.4,138.6,{}),(5,-9.22,287.4,60.5,{}),
        (8,11.78,308.3,86.2,{}),(3,11.78,368.1,86.2,{}),
        (4,11.78,362.0,86.2,{}),(10,11.78,316.1,86.2,{}),
        (10,20.12,588.3,42.6,{}),(12,10.811,534.9,0,{'available_kW':321.2}),
        (6,10.811,534.9,0,{}),(11,12.41,149.8,55.8,{})])

    b = copy.deepcopy(original)
    b['dx'].update(outside_domain_C=[-15.7,41.73],cop_min_outdoor_C=12.72,
                   n_enabled=6,q_rated_per_unit_kW=94.6,p_rated_per_unit_kW=22.89,
                   available_cooling_kW=337.1,cond_gap_K=10.4,evap_gap_K=11.45)
    b['fc'].update(outside_domain_C=[-18.7,24.2],Q_limit_kWth=460.2,
                   unit_m3_s=36.2,Vmax_m3_s=108.6,epsilon_net=.58,dp_eq_Pa=725,
                   eta_eq=.611,rho_kg_m3=1.223,cp_J_kgK=1001)
    b['strategies']['fixed'].update(center_C=9.23,half_band_K=.43)
    b['strategies']['capacity'].update(entry_margin_K=2.23,cap_reentry_fraction=.011)
    b['control'].update(restore_tau_s=246.6,ramp_kWth_s=29.3)
    b['mass']['k_C']=5.75
    b['room'].update(ach_per_h=.27, roof_U_W_m2K=.411, other_sensible_kW=1.8)
    yield fixture(b,'B','capacity',[
        (5,21.31,307.15,192.5,{}),(9,16.81,307.15,192.5,{}),
        (6,15.26,625.6,73.5,{}),(6,15.26,625.6,73.5,{'cap_kW':41.75,'control_mode':'B'}),
        (8,15.26,625.6,73.5,{}),(7,21.17,538.5,242.91,{}),
        (9,-17.21,527.9,121.2,{}),(7,11.66,134.7,159.2,{}),
        (6,20.47,186.9,61.3,{}),(7,23.67,316.8,91.6,{}),
        (6,26.21,227.9,71.1,{}),(9,13.57,253.9,118.8,{}),
        (8,18.87,291.6,212.3,{}),(7,21.72,291.6,212.3,{})])
