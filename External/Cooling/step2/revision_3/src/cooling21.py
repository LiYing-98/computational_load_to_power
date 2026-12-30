"""Dry indirect air / DX. Each decision uses only the current input and carried state."""
from math import fsum, isclose
from datetime import timedelta
from settings21 import Config, VERSION, MODES, num, inside, require, stamp, micros, digest, temperature


def feasible(c, mode, ti, to, req, maximum, previous, delta, cap):
    """Pure single-source trial. No state update, event or ramp debit here."""
    lower = max(0., previous-delta)
    raw = min(req,maximum)
    physical = min(max(raw,lower),previous+delta,maximum)
    cop = None
    if physical:
        cop = c.device.cop(ti-to) if mode=="FC" else c.eta*c.ideal(ti,c.effective(to))
    actual = physical if cap is None or not physical else min(physical,max(lower,cap*cop))
    return raw,physical,actual,cop


def choose(c, last, ti, to, req, available, fc_cap_lock=False, *,
           previous=0., delta=float("inf"), cap=None, active=True):
    """Select on unrounded heat limits. Use delivered heat only for a double shortage."""
    require(last in MODES, "unknown previous mode")
    require(type(fc_cap_lock) is bool, "capacity lock must be boolean")
    num(ti,*c.indoor)
    temperature("T_out_C",to)
    num(req,0)
    lim = min(c.shared,num(available,0))
    real_dx = inside(to,c.outdoor)
    dx_valid = bool(real_dx and c.dx>0 and lim and c.effective(to)+c.dc>ti-c.de>-273.15)
    dx = min(lim,c.dx) if dx_valid else 0.
    real_fc,fc = c.device.capacity(ti,to,c.shared,available) if c.enabled else (False,0.)
    fc_valid = bool(real_fc and fc>0)
    dx_reason = ("disabled" if not c.dx else "outside_domain" if not real_dx else
                 "common_off" if not lim else "available" if dx_valid else "invalid_lift")
    fc_reason = ("disabled" if not c.enabled or not c.fc else "room_domain" if not inside(ti,c.fin)
                 else "outside_domain" if not inside(to,c.fout) else "nonpositive_delta" if to>=ti
                 else "common_off" if not lim else "available")
    enough = fc_valid and fc>=req
    dx_sufficient = dx_valid and dx>=req
    critical = ti-req/c.K if c.enabled else None
    margin = ti-to-req/c.K if c.enabled else None
    fixed = c.strategy=="fixed"
    entry = critical-c.H if c.enabled else None
    if fixed and entry is not None:
        entry = min(entry,c.center-c.h)
    exit_temp = c.center+c.h if fixed else critical
    high = fixed and (to>=exit_temp if c.h else to>exit_temp)
    # Comparing on the heat side preserves exact equalities even when division rounds.
    admit = c.enabled and c.K*(ti-to-c.H)>=req and (not fixed or to<=c.center-c.h)
    raw_capacity = c.K*max(0.,ti-to)
    clipped = fc_valid and c.hardware is not None and c.hardware<=raw_capacity
    gated = fc_cap_lock and last=="DX" and c.hardware is not None and dx_sufficient
    blocked = gated and fc < req+c.reentry_kW
    holding_fc = last=="FC" and active
    prefer_fc = enough and (not high if holding_fc else admit and not blocked)
    both_short = dx_valid and fc_valid and not (enough or dx_sufficient)
    protect = limited = tie = False
    trial_dx = trial_fc = None
    if not lim or (not c.dx and (not c.enabled or not c.fc)):
        mode,why = None,"equipment_off"
    elif not dx_valid and not fc_valid:
        mode,why = None,"no_valid_mode"
    elif both_short:
        trial_dx = feasible(c,"DX",ti,to,req,dx,previous,delta,cap)[2]
        trial_fc = feasible(c,"FC",ti,to,req,fc,previous,delta,cap)[2]
        tie = isclose(trial_dx,trial_fc,abs_tol=1e-6,rel_tol=1e-9)
        if tie:
            mode = last if active else c.pref
            why = "short_keep" if active else "short_preference"
        else:
            mode = "FC" if trial_fc>trial_dx else "DX"
            why = "short_max_delivery"
    elif prefer_fc:
        mode,why = "FC","fc_hold" if holding_fc else "fc_entry"
    elif enough and not dx_sufficient:
        mode,protect = "FC",True
        why = "dx_outside" if not real_dx else "dx_short"
    elif not dx_valid:
        limited = to<c.outdoor[0]
        mode,why = "FC","fc_limited_low_ambient" if limited else "fc_only_limited"
    else:
        mode = "DX"
        why = ("dx_only_limited" if not dx_sufficient else "fc_exit_temp" if high and last=="FC"
               else "fc_short_or_invalid" if not enough else "dx_hold")
    if mode=="DX" and blocked and admit and enough:
        why = "fc_reentry_blocked"
    return dict(selected=mode, reason=why, protection=int(protect), delta_K=ti-to,
                DX_status=dx_reason, FC_status=fc_reason, both_short=both_short, tied=tie,
                trial_DX_kW=trial_dx,trial_FC_kW=trial_fc, thermal_short=bool(mode and max(dx,fc)<req),
                cap_reentry_fraction=c.cap_reentry_fraction, fraction_source=c.fraction_source,
                reentry_margin_kW=c.reentry_kW, fc_cap_lock_before=fc_cap_lock,
                fc_reentry_blocked=blocked and admit and enough, fc_limited=limited,
                fc_hardware_clipped=clipped, fc_temp_exit=(last=="FC" and high),
                fc_cap_exit_eligible=(last=="FC" and clipped and c.hardware<req and dx_sufficient),
                critical_C=critical, entry_C=entry, exit_C=exit_temp, T_decision_C=ti, T_out_C=to,
                r_K=margin, Q_margin_kW=fc-req, Q_unclipped_kW=raw_capacity,
                shared_kWth=c.shared, hardware_kWth=c.hardware, entry_feasible=admit,
                DX_valid=dx_valid, FC_valid=fc_valid,Q_DX_max_kW=dx, Q_FC_max_kW=fc, Q_req_kW=req)


def heat(c, ti, it, to, sun, target):
    env = c.Genv*(to-ti)+fsum(g*(adj-ti) for g, adj in c.adjacent.values())
    air, solar, internal = c.Gair*(to-ti), c.solar*sun, c.fraction*it
    load = internal+env+solar+air+c.light+c.other
    req = max(0., load+c.C*(ti-target)/c.tau)
    return dict(Q_it_kW=internal, Q_env_kW=env, Q_air_kW=air, Q_solar_kW=solar,
                Q_light_kW=c.light, Q_other_kW=c.other, Q_load_kW=load, Q_req_kW=req)


def initial(config, at, ti, previous, mode, started):
    """An independent measured restart is valid only on a native control boundary."""
    c = config if isinstance(config, Config) else Config(config)
    t = stamp(at, c.offset)
    require(t>=c.t0,"state before configured start")
    require(round((t-c.t0).total_seconds()*1e6) % c.control_us == 0, "off-grid initial state")
    require(mode in MODES and type(started) is bool, "state mode")
    s = dict(version=VERSION, uid=c.uid, site_id=c.site, start=t.isoformat(),
             T_C=num(ti, *c.indoor), Q_prev_kW=num(previous, 0, c.shared), mode=mode,
             active=started and previous > 0, started=started, phase_us=0,
             remaining_kW=0, hold=None, fc_cap_lock=False, fc_limited=False)
    return seal(s)


def seal(s):
    return dict(s, checksum=digest(s))


def continuation(held, s):
    # Report cuts preserve the held decision but never duplicate an instantaneous event.
    return dict(held["row"], previous_mode=s["mode"], event="", protection=0, switched=0,
                fc_cap_lock_before=s["fc_cap_lock"], fc_lock_set=False, fc_lock_cleared=False,
                fc_limited_entry=False, fc_limited_takeover=False)


def decide(c, s, driver, budget, horizon, held):
    ti, previous, last = s["T_C"], s["Q_prev_kW"], s["mode"]
    it, to, sun, avail, target, cap = driver
    if held and held["driver"] == driver:
        return continuation(held, s), budget
    # A reporting cut never spends ramp budget twice. For a real change of
    # electrical limit, double shortages must compete again on the residual budget.
    pure_cap = (held and held["driver"][:-1]==driver[:-1] and
                not held["row"]["cap_active"] and not held["row"]["both_short"])
    delta = min(budget,c.ramp*horizon)
    lower = max(0.,previous-delta)
    if pure_cap:
        a = continuation(held,s)
        if cap is None or a["P_cool_kW"]<=cap:
            a.update(cap_missed=False,cap_active=False)
            return a,budget
        mode,cop = a["mode"],a["COP"]
        maximum = raw = physical = previous
        actual = min(physical,max(lower,cap*cop))
    else:
        a = heat(c,ti,it,to,sun,target)
        req = a["Q_req_kW"]
        a.update(choose(c,last,ti,to,req,avail,s["fc_cap_lock"],previous=previous,
                        delta=delta,cap=cap,active=s["active"]))
        if not req and previous<=delta:
            a.update(selected=None,reason="no_request",protection=0)
        if a["reason"]=="no_valid_mode":
            return a,budget
        mode = a["selected"]
        maximum = a["Q_"+mode+"_max_kW"] if mode else 0.
        raw,physical,actual,cop = feasible(c,mode,ti,to,req,maximum,previous,delta,cap)
    volume=0.
    if mode=="FC":
        cop,power,volume=c.device.electric(actual,a["delta_K"],a["Q_FC_max_kW"])
    else:
        power=actual/cop if actual else 0.
    active = actual > 0
    if not active:
        mode, cop = None, None
    changed = active and s["started"] and mode != last
    event = ("init" if active and not s["started"] else "resume" if active and not s["active"]
             else "switch" if changed else "off" if not active and s["active"] else "")
    # Commit transitions only after the actual output is known. No lock on an idle source.
    lock_set = bool(s["active"] and changed and mode=="DX" and a["fc_cap_exit_eligible"])
    lock_clear = bool(s["fc_cap_lock"] and mode=="FC")
    lock = (s["fc_cap_lock"] or lock_set) and not lock_clear
    limited_entry = bool(a["fc_limited"] and active and not s["fc_limited"])
    a.update(T_out_eff_C=c.effective(to) if mode=="DX" else None, fc_cap_lock=lock, fc_lock_set=lock_set, fc_lock_cleared=lock_clear,
             fc_limited_entry=limited_entry,
             fc_limited_takeover=bool(limited_entry and s["active"] and last=="DX"),
             previous_mode=last, mode=mode, switched=int(changed), event=event,
             protection=int(active and (not s["active"] or changed) and a["protection"]), COP=cop, Q_act_kW=actual,
             V_req_m3_s=volume, P_cool_kW=power, forced_jump=maximum < lower, ramp_limited=physical != raw,
             cap_active=actual < physical, cap_missed=cap is not None and power > cap+1e-9)
    return a, max(0., budget-abs(previous-actual))


def excursion(t0, t1, secs, band):
    """Linear interpolation on each Euler segment, strictly outside the closed band."""
    if t0 == t1:
        return (0., None) if inside(t0, band) else (secs, 0.)
    times = sorted((v-t0)/(t1-t0) for v in band)
    left, right = [min(1., max(0., x)) for x in times]
    return (left+1-right)*secs, (0. if left else right*secs if right < 1 else None)


def ratio(a, b):
    return a/b if b else None


def totals(rows, duration, reason=None):
    """All reported powers use the original window. Partial electrical totals stay separate."""
    valid = fsum(a["duration_s"] for a in rows)
    complete = reason is None and abs(valid-duration) < 1e-8
    def integral(k):
        return fsum(a[k]*a["duration_s"] for a in rows)/3600
    e, q = integral("P_cool_kW"), integral("Q_act_kW")
    first = next((a["window_first_out_s"] for a in rows if a["first_out_s"] is not None), None)
    temps = [rows[0]["T0_C"]]+[a["T1_C"] for a in rows] if rows else []
    out = dict(duration_s=duration, valid_s=valid, complete=complete, reason=reason,
               E_cool_kWh=e if complete else None, known_cool_kWh=e, Q_cool_kWh=q if complete else None,
               P_cool_kW=e*3600/duration if complete else None,
               Q_cool_kW=q*3600/duration if complete else None,
               T0_C=temps[0] if temps else None, T1_C=temps[-1] if temps else None,
               T_min_C=min(temps, default=None), T_max_C=max(temps, default=None),
               in_band=first is None if rows else None, first_out_s=first,
               out_band_s=fsum(a["out_band_s"] for a in rows), stop_s=None if complete else valid,
               shortfall_kWh=integral("short_kW"), heat_deficit_kWh=integral("deficit_kW"),
               mode_end=rows[-1]["mode"] or rows[-1]["previous_mode"] if rows else None,
               switches=sum(a["switched"] for a in rows), protections=sum(a["protection"] for a in rows))
    out.update(fc_cap_lock=rows[-1]["fc_cap_lock"] if rows else None,
               fc_lock_sets=sum(a["fc_lock_set"] for a in rows),
               fc_lock_clears=sum(a["fc_lock_cleared"] for a in rows),
               fc_limited_s=fsum(a["duration_s"] for a in rows if a["fc_limited"]),
               fc_limited_entries=sum(a["fc_limited_entry"] for a in rows),
               fc_limited_takeovers=sum(a["fc_limited_takeover"] for a in rows),
               unmet_s=fsum(a["duration_s"] for a in rows if a["short_kW"]>0),
               ramp_limited_s=fsum(a["duration_s"] for a in rows if a["ramp_limited"]),
               capped_s=fsum(a["duration_s"] for a in rows if a["cap_active"]),
               signed_heat_kWh=fsum((a["Q_load_kW"]-a["Q_act_kW"])*a["duration_s"] for a in rows)/3600)
    out.update(double_short_s=fsum(a["duration_s"] for a in rows if a["both_short"]),
               thermal_short_s=fsum(a["duration_s"] for a in rows if a["thermal_short"]))
    for m in MODES:
        subset = [a for a in rows if a["mode"] == m]
        t = fsum(a["duration_s"] for a in subset)
        em, qm = (fsum(a[key]*a["duration_s"] for a in subset)/3600 for key in ("P_cool_kW", "Q_act_kW"))
        out.update({m+"_s":t, "E_"+m+"_kWh":em, "Q_"+m+"_kWh":qm,
                    "COP_"+m:ratio(qm, em), "P_"+m+"_kW":em*3600/duration if complete else None})
    out["cooling_operating_mode"] = out["mode_end"]
    out["cooling_kW"], out["cooling_kWh"] = out["P_cool_kW"], out["E_cool_kWh"]
    return out


def step(state, inputs, action, dt_s, config):
    """One constant-input interval. A missing driver returns a stopped trajectory."""
    c = config if isinstance(config, Config) else Config(config)
    span = micros(dt_s)
    t = stamp(inputs["start"], c.offset)
    require(t>=c.t0,"window before configured start")
    require(inputs["site_id"] == c.site and inputs["boundary"] == "site_IT_AC_input", "site/IT boundary")
    require(micros(inputs["duration_s"]) == span, "input duration")
    require(set(action) <= {"control_mode", "cap_kW", "set_C", "available_kW"}, "unknown control")
    policy = action.get("control_mode", "A")
    require(policy in ("A", "B", "C"), "invalid policy")
    if "thermal_id" in inputs:
        require(inputs["thermal_id"]==c.case,"thermal model mismatch")
    if state is not None:
        s = state.copy()
        require(s.pop("checksum",None) == digest(s), "corrupt state")
        require((s["version"], s["site_id"], s["uid"], s["start"]) ==
                (VERSION, c.site, c.uid, t.isoformat()), "state clock/site/config mismatch")
        require(all(type(s.get(k)) is bool for k in ("fc_cap_lock","fc_limited","active","started")),
                "invalid checkpoint flags")
        require(not s["fc_cap_lock"] or (c.hardware is not None and s["mode"]=="DX"), "inconsistent lock")
        require(not s["fc_limited"] or (s["active"] and s["mode"]=="FC"), "inconsistent limited state")
        require(s["mode"] in MODES and 0 <= s["phase_us"] < c.control_us, "bad control phase")
        require(s["phase_us"]==round((t-c.t0).total_seconds()*1e6)%c.control_us and
                bool(s["phase_us"])==bool(s["hold"]), "checkpoint phase conflict")
        num(s["remaining_kW"],0,c.ramp*c.control_us/1e6+1e-9)
        num(s["T_C"], *c.indoor)
        num(s["Q_prev_kW"], 0, c.shared)
    else:
        require(t == c.t0, "independent state required for restart")
    for k,lo in (("it_kW",0),("T_out_C",-273.15),("solar_W_m2",0),("available_kW",0)):
        if inputs.get(k) is not None:
            if k=="T_out_C":
                temperature(k,inputs[k])
            else:
                num(inputs[k],lo)
    if (any(inputs.get(k) is None for k in ("it_kW", "T_out_C", "solar_W_m2")) or
            inputs.get("available_kW",0) is None or action.get("available_kW",0) is None):
        return dict(totals([], dt_s, "missing_input"), segments=[], next_state=None,
                    start=t.isoformat(), failure=None, diagnostics=c.diagnostics, control_mode=policy, it_kW=inputs.get("it_kW"))
    require(isinstance(inputs.get("source"), str) and inputs["source"].strip(), "weather source")
    it, to, sun = (inputs[k] for k in ("it_kW","T_out_C","solar_W_m2"))
    cap = action.get("cap_kW")
    if cap is not None:
        num(cap, 0)
    available = min(num(inputs.get("available_kW", c.shared), 0),
                    num(action.get("available_kW", c.shared), 0))
    target = num(action.get("set_C", c.target), *c.indoor)
    # JSON encodes 614 and 614.0 differently. Keep the sealed hold identical for
    # a numeric caller and the file adapter, after the same validation in both.
    it, to, sun, available, target = map(float, (it, to, sun, available, target))
    cap = None if cap is None else float(cap)
    driver = [it, to, sun, available, target, cap]
    if state is None:
        q = c.q0
        if q == "balanced":
            q = min(c.shared, available, max(0., heat(c, c.initial, it, to, sun, target)["Q_load_kW"]))
        s = initial(c, t.isoformat(), c.initial, q, c.pref, False)
        del s["checksum"]
    rows, elapsed, reason, failed = [], 0, None, None
    while elapsed < span:
        phase = s["phase_us"]
        left = c.control_us-phase
        budget = s["remaining_kW"] if phase else c.ramp*left/1e6
        a, budget = decide(c, s, driver, budget, left/1e6, s["hold"])
        if a["reason"] == "no_valid_mode":
            reason, failed = a["reason"], a
            break
        ti, actual = s["T_C"], a["Q_act_kW"]
        mode = a["mode"] or s["mode"]
        us = min(left, span-elapsed)
        # Skip only exact fixed points with unchanged input, mode, power and temperature.
        repeat = 1
        if (phase == 0 and us == left and not a["event"] and not a["protection"]
                and not (a["fc_limited_entry"] or a["fc_lock_set"] or a["fc_lock_cleared"])
                and actual == s["Q_prev_kW"] == a["Q_load_kW"] and mode == s["mode"]):
            repeat = (span-elapsed)//left
            us *= repeat
        secs = us/1e6
        # Integrate from the last physical decision to avoid roundoff introduced
        # by a reporting cut changing a later exact mode boundary.
        held = s["hold"]
        if (held and held["driver"][:-1] == driver[:-1] and
                actual == held["row"]["Q_act_kW"] and a["Q_load_kW"] == held["row"]["Q_load_kW"]):
            anchor, origin = held["anchor"], held["origin_us"]
        else:
            anchor, origin = ti, phase
        end = anchor+(a["Q_load_kW"]-actual)*((phase+us-origin)/1e6)/c.C
        if not inside(end, c.indoor):
            # Restrict the prefix to the physical boundary, independent of the reporting cut.
            end = c.indoor[0] if end < c.indoor[0] else c.indoor[1]
            secs = max(0., min(secs, (end-anchor)*c.C/(a["Q_load_kW"]-actual) - (phase-origin)/1e6))
            reason = "room_outside"
            if not secs:
                break
        outside, first = excursion(ti, end, secs, c.band)
        rows.append(dict(a, start_s=elapsed/1e6, duration_s=secs, repeat=repeat, T0_C=ti, T1_C=end,
                         short_kW=max(0., a["Q_req_kW"]-actual), deficit_kW=max(0., a["Q_load_kW"]-actual),
                         out_band_s=outside, first_out_s=first,
                         window_first_out_s=None if first is None else elapsed/1e6+first,
                         control_mode=policy, set_C=target, cap_kW=cap, available_kW=available))
        elapsed += us
        phase = (phase+us) % c.control_us
        s.update(T_C=end, Q_prev_kW=actual, mode=mode, active=actual > 0,
                 fc_cap_lock=a["fc_cap_lock"], fc_limited=a["fc_limited"] and actual>0,
                 started=s["started"] or actual > 0, phase_us=phase,
                 remaining_kW=budget if phase else 0,
                 hold=None)
        if phase:
            # Only the originating report owns the event. Canonicalize immediately
            # so that reading a checkpoint within this step cannot change its hash.
            s["hold"] = dict(driver=driver,row=continuation({"row":a},s),anchor=anchor,origin_us=origin)
        if reason:
            break
    s["start"] = (t+timedelta(microseconds=elapsed)).isoformat()
    return dict(totals(rows, dt_s, reason), segments=rows, diagnostics=c.diagnostics, failure=failed, it_kW=it, start=t.isoformat(),
                control_mode=policy, next_state=None if reason else seal(s))


def simulate(records, config, state=None):
    """Continuous iterator. Records are (inputs, action), with explicit gaps if any."""
    c = config if isinstance(config, Config) else Config(config)
    stopped = False
    cursor = stamp(state["start"], c.offset) if state else c.t0
    for inputs, action in records:
        dt = inputs["duration_s"]
        require(stamp(inputs["start"],c.offset) == cursor, "missing or repeated interval")
        cursor += timedelta(microseconds=micros(dt))
        if stopped:
            require(inputs["site_id"] == c.site and inputs["boundary"] == "site_IT_AC_input", "site/IT boundary")
            if inputs.get("it_kW") is not None:
                num(inputs["it_kW"],0)
            yield dict(totals([], dt, "no_restart_state"), it_kW=inputs.get("it_kW"),
                       start=inputs["start"], segments=[], next_state=None, diagnostics=c.diagnostics)
            continue
        out = step(state, inputs, action, dt, c)
        state = out["next_state"]
        stopped = state is None
        yield out
