"""JointPower 1.2, single-zone AC branch. No GPU fitting or cooling logic here."""
from __future__ import annotations

from datetime import datetime, timedelta
from hashlib import sha256
from importlib import import_module
from pathlib import Path
import json
import math
import sys

from External.IT.step1 import external
from External.Auxiliary.step1 import auxiliary
from External.PSD.step1 import psd

ROOT = Path(__file__).resolve().parents[4]
C = ROOT / "External/Cooling/step2/revision_3"
J = ROOT / "JointPower/step1/revision_1_1"
TEMPLATE = C / "configs/C_winter.json"


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


# The frozen solver has absolute sibling imports. Refuse any namesake version.
sys.path.insert(0, str(C/"src"))
try:
    settings, cooling, years, bridge = [import_module(k) for k in
                                       ("settings21", "cooling21", "years21", "bridge21")]
finally:
    sys.path.pop(0)

VERSIONS = dict(shared=external.VERSION, auxiliary=auxiliary.__version__, psd=psd.__version__,
                cooling=settings.VERSION)
need(VERSIONS == dict(shared="1.0.1", auxiliary="1.0.0", psd="1.0.0",
                      cooling="cooling21/2.1.2"), "facility.version")
ENTRIES = {}
for _module, _file in ((external, ROOT/"External/IT/step1/external.py"),
                       (auxiliary, ROOT/"External/Auxiliary/step1/auxiliary.py"),
                       (psd, ROOT/"External/PSD/step1/psd.py"),
                       *((m, C/"src"/(m.__name__+".py")) for m in (settings,cooling,bridge,years))):
    need(Path(_module.__file__).resolve() == _file, "facility.import " + _module.__name__)
    ENTRIES[_file.relative_to(ROOT).as_posix()] = sha256(_file.read_bytes()).hexdigest()


for _parameter in (C/"src/data/profiles.json", C/"src/data/compatibility.json",
                   ROOT/"External/IT/step1/data/catalog.csv", TEMPLATE):
    ENTRIES[_parameter.relative_to(ROOT).as_posix()] = sha256(_parameter.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text("utf-8-sig"))


def make_site(n_hosts, n_cards, strategy="fixed", legacy=False):
    """Two explicit synthetic fixtures. n_cards is site-wide installed GPU count."""
    need(type(n_hosts) is type(n_cards) is int and 0 < n_hosts <= n_cards, "site.inventory")
    need(type(legacy) is bool and strategy in ("fixed", "capacity"), "site.policy")
    spec = read(TEMPLATE)
    if legacy:
        need((n_hosts, n_cards) == (6,32), "legacy fixture requires mixed 6 hosts and 32 GPUs")
        prior = read(J/"cases/mixed/site/site.json")
        # Same installed units as the old demonstration, made explicit as equipment.
        quantities = (2, 1, 2)
        label, fid, version = prior["site_id"], prior["facility_id"], prior["layout_version"]
        eta_it, eta_other = prior["eta_IT"], prior["eta_nonIT"]
        aux, seed = prior["aux_kW"], prior["initial"]
        basis = "JP1.1 mixed regression only: equipment, two-field seed, C_winter replay"
    else:
        # Deliberate short-case scenario, not a sizing or capacity planning calculation.
        label, fid, version = "JP12", "JP12-air", "JP12-v1"
        quantities = (math.ceil(n_hosts/16), math.ceil(n_hosts/16), math.ceil(n_hosts/16))
        eta_it, eta_other = .95, .98
        length = 6 + 1.5*max(0, n_hosts-2)
        area = 4*length
        capacity = 10*math.ceil((1.1*n_cards+.6*n_hosts+4)/10)
        room = spec["room"]
        room.update(length_m=length, width_m=4, height_m=3, air_volume_m3=area*3,
                    wall_exposed_m2=length*3, roof_exposed_m2=0, solar_area_m2=length*3,
                    other_sensible_kW=.1)
        aux = area*room["light_W_m2"]/1000 + room["other_sensible_kW"]
        seed = dict(T_C=24., Q_prev_kW=0., mode="DX", started=False)
        spec.update(case_id="JP12_small_air", shared_capacity_kWth=capacity,
                    template_note="Synthetic site for short runs. See contracts/facility.md")
        spec["dx"].update(n_enabled=capacity//10, q_rated_per_unit_kW=10,
                          p_rated_per_unit_kW=2.5, available_cooling_kW=capacity)
        fc = spec["fc"]
        fc.pop("profile")
        fc.update(n_enabled=1, unit_m3_s=capacity/8, Vmax_m3_s=capacity/8,
                  Q_limit_kWth=capacity)
        spec["control"].update(ramp_kWth_s=capacity/5, q_initial=seed["Q_prev_kW"])
        basis = "JP12_small_air synthetic case, equipment N1 S1 R1, see contracts/facility.md"
    spec["site_id"] = label
    for k in ("annual_it_kWh", "end_exclusive"):
        spec.pop(k, None)
    groups = {g:[dict(id="JP12-"+g, count=n, device=k)] for g,k,n in zip(
        ("network","storage","rack_it"),
        ("dell_z9864f_atis","ibm_fs5300_12","aten_kg0016_220"),quantities,strict=True)}
    return dict(site_id=label, facility_id=fid, layout_version=version,
                n_hosts=n_hosts, n_cards=n_cards, thermal_id=spec["case_id"], legacy=legacy,
                spec=spec, strategy=strategy, initial=seed, plan=dict(groups=groups),
                eta_IT=eta_it, eta_nonIT=eta_other, aux_kW=aux, evidence=basis,
                conditioned_zones=1, formal=False, timezone="+08:00")


def _clock(stamp):
    t = datetime.fromisoformat(stamp)
    need(t.utcoffset() == timedelta(hours=8) and t.isoformat(timespec="seconds") == stamp,
         "site.clock must be ISO seconds +08:00")
    return t


def validate(site, origin):
    """Bind the original control phase. Do not reset it at every report boundary."""
    _clock(origin)
    spec = site["spec"]
    need(site["site_id"] == spec["site_id"] and site["thermal_id"] == spec["case_id"]
         and site["timezone"] == spec["timezone"] == "+08:00" and site["formal"] is False
         and site["conditioned_zones"] == 1
         and all(isinstance(site[k],str) and site[k].strip() for k in
                 ("site_id","facility_id","layout_version","evidence")), "site.registration")
    need(type(site["n_hosts"]) is type(site["n_cards"]) is int
         and 0 < site["n_hosts"] <= site["n_cards"], "site.inventory")
    for k in ("eta_IT","eta_nonIT"):
        need(type(site[k]) in (int,float) and 0 < site[k] <= 1, "site."+k)
    c = cooling.Config(dict(spec, start=origin), site["strategy"])
    need(c.fraction == 1, "single-zone IT heat fraction")
    if site["aux_kW"] is not None:
        need(type(site["aux_kW"]) in (int,float) and math.isfinite(site["aux_kW"])
             and site["aux_kW"]+1e-10 >= c.light+c.other, "auxiliary heat exceeds AC input")
    return c


def initial(site, start):
    """Explicit synthetic or measured initial condition, never a replacement for a checkpoint."""
    if site.get("initial") is None:
        return None
    c = validate(site,start)
    if site.get("legacy"):
        seed = bridge.map_initial(c,site)
    else:
        raw = site["initial"]
        need(set(raw)=={"T_C","Q_prev_kW","mode","started"}, "site.initial fields")
        need(raw["started"] or raw["Q_prev_kW"]==0, "positive output before startup")
        seed = cooling.initial(c,start,raw["T_C"],raw["Q_prev_kW"],raw["mode"],raw["started"])
    return dict(seed,_origin=start)


def _power(y):
    need(y["cooling_kW"] == y["P_cool_kW"] and y["cooling_kWh"] == y["E_cool_kWh"],
         "cooling aliases disagree")
    if not y["complete"] or y["valid_s"] != y["duration_s"]:
        need(y["next_state"] is None and y["P_cool_kW"] is None and y["E_cool_kWh"] is None,
             "invalid thermal continuation")
        return None
    p = y["P_cool_kW"]
    need(y["next_state"] is not None and math.isclose(p*y["duration_s"]/3600,
         y["E_cool_kWh"], rel_tol=1e-9,abs_tol=1e-6), "cooling integral")
    return p


def _drive(site,start,dt_s,it,weather,action):
    weather = {} if weather is None else weather
    action = {} if action is None else action
    meta = {"start","end","duration_s","site_id","facility_id","layout_version","timezone"}
    for row, fields in ((weather,{"T_out_C","solar_W_m2","source","available_kW"}),
                        (action,{"control_mode","cap_kW","set_C","available_kW"})):
        need(isinstance(row,dict) and set(row) <= fields|meta, "weather/action fields or units")
        for k in ("site_id","facility_id","layout_version","timezone"):
            need(row.get(k,site[k])==site[k], "weather/action."+k)
    x = dict(site_id=site["site_id"], start=start, duration_s=dt_s, thermal_id=site["thermal_id"],
             boundary="site_IT_AC_input", it_kW=it, T_out_C=weather.get("T_out_C"),
             solar_W_m2=weather.get("solar_W_m2"), source=weather.get("source"))
    if "available_kW" in weather:
        x["available_kW"] = weather["available_kW"]
    return x, {k:v for k,v in action.items() if k not in meta}


def point(site, start, dt_s, server_kW, weather, action, state):
    """Compute one requested interval. Keep full-window output and valid-prefix energy distinct."""
    _clock(start)
    need(type(dt_s) is int and dt_s>0, "site.duration_s")
    origin = state.get("_origin") if state is not None else start
    need(isinstance(origin,str), "missing checkpoint origin")
    c = validate(site,origin)
    window = dict(site=c.site, scope_id=c.site, series=site["layout_version"],
                  slot=int((_clock(start)-_clock(origin)).total_seconds()), start=start, duration_s=dt_s,
                  hosts=site["n_hosts"], spatial_level="site", boundary="AC_input", server_kW=server_kW)
    ext = external.estimate(window,site["plan"])
    need(ext["status"] != "rejected", "external.estimate " + ext["reason"])
    it = ext["it_kW"]
    if it is not None:
        need(it == server_kW + ext["shared_kW"], "shared IT duplicated")
    x, act = _drive(site,start,dt_s,it,weather,action)
    if state is None:
        y = dict(cooling.totals([],dt_s,"no_restart_state"),start=start,it_kW=it,
                 next_state=None,segments=[],diagnostics=c.diagnostics)
    else:
        raw = {k:v for k,v in state.items() if k != "_origin"}
        y = cooling.step(raw,x,act,dt_s,c)
    cool = _power(y)
    aux = auxiliary.point(fixed_kW=site["aux_kW"])
    a = aux["other_aux_kW"]
    supply = dict(it_kW=it,cooling_kW=cool,other_aux_kW=a,eta_IT=site["eta_IT"],eta_nonIT=site["eta_nonIT"])
    meter = psd.point(**supply)
    if meter["center_kW"] is not None:
        inlet = meter["center_kW"]
        for calculation in (it/site["eta_IT"] + (cool+a)/site["eta_nonIT"],
                            it+cool+a+meter["supply_loss_kW"]):
            need(math.isclose(inlet,calculation,abs_tol=1e-6,rel_tol=1e-9), "AC reconciliation")
    # Integrate PSD for the valid prefix only, using the same constant branch efficiencies.
    valid = y["valid_s"]
    prefix = None
    if valid and cool is None:
        prefix = psd.point(**dict(supply,cooling_kW=3600*y["known_cool_kWh"]/valid))
    covered = prefix or meter
    center_s = valid if covered["center_kW"] is not None else 0
    full = meter["center_kW"] is not None
    diagnostics = {k:y[k] for k in ("unmet_s","in_band","out_band_s","switches","protections",
                                     "DX_s","FC_s","mode_end","stop_s","T0_C","T1_C","capped_s")}
    diagnostics["cap_missed"] = any(r["cap_missed"] for r in y["segments"]) if valid else None
    # Preserve native event times after the joint report condenses the thermal substeps.
    diagnostics["mode_reasons"] = list(dict.fromkeys(a["reason"] for a in y["segments"]))
    fields = ("start_s","previous_mode","mode","event","reason","switched","protection",
              "fc_lock_set","fc_lock_cleared","fc_limited_entry","fc_limited_takeover")
    diagnostics["events"] = [{k:a[k] for k in fields} for a in y["segments"] if
                             a["event"] or any(a[k] for k in fields[5:])]
    nxt = dict(y["next_state"],_origin=origin) if y["next_state"] is not None else None
    return dict(start=start,duration_s=dt_s,formal=False,versions=VERSIONS.copy(),strategy=c.strategy,
                shared_kW=ext["shared_kW"],it_kW=it,cooling_kW=cool,aux_kW=a,
                loss_kW=meter["supply_loss_kW"],center_kW=meter["center_kW"],
                next_state=nxt,complete=full,thermal_complete=y["complete"],valid_s=valid,
                center_valid_s=center_s,reason=y["reason"] or (None if full else "aux_missing"),
                known_cooling_kWh=y["known_cool_kWh"],
                known_loss_kWh=covered["supply_loss_kW"]*center_s/3600 if center_s else None,
                known_center_kWh=covered["center_kW"]*center_s/3600 if center_s else None,
                window=window,external=ext,cooling_input=x,action=act,thermal=y,auxiliary=aux,
                psd_input=supply,psd=meter,psd_prefix=prefix,**diagnostics)
