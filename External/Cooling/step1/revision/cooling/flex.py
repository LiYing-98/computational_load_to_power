"""Paired counterfactuals. A bound is discrete and conditional on the chosen controller."""
from collections import defaultdict
from dataclasses import replace
from math import fsum

from .engine import comparisons, compatible, EPS_P, Policy, integrate, physical_limit, prepare, summarize, within
from .inputs import SECOND, micro
from .physics import number, require


def _mapping(parent, key):
    require(isinstance(parent, dict) and isinstance(parent.get(key), dict), f"{key}: object required")
    return parent[key]


def _sequence(parent, key, pair=False):
    x = parent.get(key) if isinstance(parent,dict) else None
    require(isinstance(x,(list,tuple)) and len(x)>0 and (not pair or len(x)==2),
            f"{key}: non-empty sequence required")
    return x


def _level(mode, k, v):
    return number(v, f"{mode}.{k}", low=0, high=1) if k=="reduce_fraction" else number(v,f"{mode}.{k}")


def primary_policies(schedule):
    modes = _mapping(schedule, "modes")
    require(schedule.get("clock") == "seconds_since_start", "schedule clock")
    a, b = (number(x,"pre_s",low=0) for x in _sequence(schedule, "pre_s", True))
    start, end = (number(x,"event_s",low=0) for x in _sequence(schedule, "event_s", True))
    require(start == b and a < b < end, "invalid phase boundaries")
    require(set(modes) == set("ABCD") and modes["A"] == {}, "invalid baseline")
    spec = {"B":{"reduce_fraction"}, "C":{"reduce_fraction","pre_target_C"}, "D":{"event_target_C"}}
    ans = []
    for mode, keys in spec.items():
        action = _mapping(modes, mode)
        require(set(action)==keys, f"{mode}: expected {sorted(keys)}")
        for k,v in action.items():
            _level(mode,k,v)
        ans.append(Policy(mode,a,b,end,**action))
    return ans


def _invalid_event(run):
    for t, row in run.pairs():
        why = physical_limit(row, run.grid.model)
        if why:
            return t.left, why
    return (None, "") if run.complete else (run.end_us, run.reason or "incomplete")


def _earliest(*events):
    # Stable order resolves exact ties. Never combine a time with a later stop message.
    return min((e for e in events if e[0] is not None), key=lambda e:e[0], default=(None,""))


def _diagnosis(base, run):
    failed, _ = _invalid_event(base)
    first, cause = _earliest((failed, "baseline_invalid"), _invalid_event(run),
                             (run.failure_us, run.first_limit))
    return dict(data_complete=run.grid.series.status=="ok", baseline_valid=failed is None,
                baseline_failure_s=None if failed is None else failed/SECOND,
                temperature_ok=all(within(row,run.grid.model) for row in run.points) if run.points else None,
                physical_complete=run.complete, no_forced_jump=not any(x.forced_jump for x in run.points),
                first_limit=cause, failure_s=None if first is None else first/SECOND)


def recovery(base, run, release_us):
    """Find the start (not end) of the first confirmed joint stability interval."""
    compatible(base, run)
    m = base.grid.model
    held, wait, peak, fall, observation, rebound_t = 0, None, 0, 0, 0, None
    hold = micro(m.hold, "hold", zero=False)
    for tick, a, b in comparisons(base, run, release_us):
        dp = b.P_cool_kW - a.P_cool_kW
        if dp > peak:
            peak, rebound_t = dp, tick.left / SECOND
        fall = max(fall, -dp)
        observation += tick.right - tick.left
        if wait is None:
            if abs(dp) <= m.tol_P and abs(b.T1_C - a.T1_C) <= m.tol_T:
                held += tick.right - tick.left
                if held >= hold:
                    wait = (tick.right - held - release_us) / SECOND
            else:
                held = 0
    if not (base.complete and run.complete):
        wait = None
    return dict(recovered=wait is not None, recovery_s=wait,
                rebound_kW=peak if observation else None, rebound_t_s=rebound_t,
                post_drop_kW=fall if observation else None, observation_s=observation / SECOND)


def _delta(base, run, left, right):
    return fsum((b.P_cool_kW-a.P_cool_kW)*t.sec
                for t, a, b in comparisons(base, run, left, right)) / 3600


def metrics(base, run, event_policy):
    compatible(base, run)
    a, b, c = event_policy.validate(run.grid.model, run.grid.series.period_us)
    require(c > b, "missing phase boundary")
    s = summarize(run)
    complete = run.complete and base.complete
    data = dict(mode=run.policy.mode, pre_delta_kWh=None, event_reduction_kWh=None,
                recovery_delta_kWh=None, day_delta_kWh=None, min_shed_kW=None, avg_shed_kW=None,
                rebound_kW=None, recovery_s=None, T_min_C=None, T_max_C=None, E_cool_kWh=s["E_cool_kWh"],
                E_pair_kWh=s["E_pair_kWh"], status=run.status if not run.complete else base.status,
                peak_shed_kW=None, event_start_C=None, event_end_C=None, event_rise_K=None,
                event_peak_C=None, closure_kWh=None, observed_s=s["valid_s"],
                first_cap_miss_s=s["first_cap_miss_s"], first_out_of_band_s=s["first_out_of_band_s"],
                first_capacity_limit_s=s["first_capacity_limit_s"], first_ramp_limit_s=s["first_ramp_limit_s"],
                first_cap_active_s=s["first_cap_active_s"], peak_step_cool_kW=s["peak_step_cool_kW"],
                peak_step_s=s["peak_step_s"], rebound_t_s=None, recovery_confirmed_s=None)
    data.update(_diagnosis(base,run), period_s=s["period_s"], request_met=None, recovered=False,
                feasible=False, qualified_shed_kW=None, stop_reason=run.reason or base.reason,
                stop_s=None if complete else min(run.end_us,base.end_us)/SECOND)
    if not complete:
        return data
    end = run.grid.series.period_us
    pre, event, post = _delta(base,run,a,b), -_delta(base,run,b,c), _delta(base,run,c,end)
    delta = s["E_cool_kWh"] - fsum(t.sec * p.P_cool_kW for t,p in base.pairs()) / 3600
    x = [(u.P_cool_kW - v.P_cool_kW, v) for t,u,v in
         comparisons(base, run, b, c)]
    first, last = x[0][1].T0_C, x[-1][1].T1_C
    rec = recovery(base, run, c)
    status = "ok" if rec["recovered"] else "unrecovered"
    request_met = not any(v.cap_missed for _,v in x)
    if run.policy.direction:
        sign = 1 if run.policy.direction=="down" else -1
        request_met = request_met and all(sign*val > EPS_P for val,_ in x)
    if not request_met or not data["temperature_ok"] or not data["no_forced_jump"]:
        status = "constraint"
    if not data["baseline_valid"]:
        status = "baseline_invalid"
    if status!="ok" and not data["first_limit"]:
        data.update(first_limit=status,failure_s=end/SECOND)
    data.update(request_met=request_met,recovered=rec["recovered"],feasible=status=="ok",
                qualified_shed_kW=min(k for k,_ in x) if status=="ok" and min(k for k,_ in x)>EPS_P else None)
    data.update(pre_delta_kWh=pre, event_reduction_kWh=event, recovery_delta_kWh=post,
                day_delta_kWh=delta, closure_kWh=delta-(pre-event+post),
                min_shed_kW=min(k for k,_ in x), avg_shed_kW=event*3600*SECOND/(c-b),
                peak_shed_kW=max(k for k,_ in x), T_min_C=s["observed_min_C"], T_max_C=s["observed_max_C"],
                event_start_C=first, event_end_C=last, event_rise_K=last-first,
                event_peak_C=max(max(p.T0_C,p.T1_C) for _,p in x), status=status,
                rebound_kW=rec["rebound_kW"], rebound_t_s=rec["rebound_t_s"], recovery_s=rec["recovery_s"],
                recovery_confirmed_s=rec["recovery_s"]+run.grid.model.hold if rec["recovered"] else None)
    return data


def candidate(schedule, strategy, request, minutes):
    require(strategy in ("B","C","PRE"), "unknown grid strategy")
    start = number(_mapping(schedule,"scan").get("start_s"),"start_s",low=0)
    end = start + number(minutes, "minutes", positive=True) * 60
    if strategy == "PRE":
        return Policy(strategy,start,start,end,event_target_C=number(request,"PRE.target"),direction="up")
    prep,target = start,None
    if strategy == "C":
        prep = number(_sequence(schedule,"pre_s",True)[0],"pre_s",low=0)
        require(prep < start, "empty pre-cooling interval")
        target = number(_mapping(_mapping(schedule,"modes"),"C").get("pre_target_C"),"C.pre_target_C")
    return Policy(strategy, prep, start, end, pre_target_C=target,
                  reduce_fraction=number(request,"reduce_fraction",low=0,high=1), direction="down")


def scan_policies(schedule):
    s = _mapping(schedule,"scan")
    require(s.get("include_recovery") is True and s.get("upward_test")=="pre_cooling","scan contract")
    controls = []
    kinds = _sequence(s,"kind")
    require(all(k in ("B","C") for k in kinds),"expected B or C in grid")
    for kind in (*kinds, "PRE"):
        levels = _sequence(s, "pre_target_grid_C" if kind == "PRE" else "reduce_fractions")
        for request in levels:
            for minutes in _sequence(s,"duration_min"):
                controls.append(candidate(schedule,kind,request,minutes))
    require(len(controls)==len(set(controls)), "duplicate grid key")
    return controls


def assess(base, run):
    """Score the actual delivery. A failed tick is retained but does not count as sustained."""
    compatible(base, run)
    p, model = run.policy, run.grid.model
    a, b, c = p.edges()
    why = run.first_limit
    stop = run.failure_us
    if not why and run.end_us < c:
        why, stop = run.reason or "incomplete", run.end_us
    full = not why
    bound = c - b if full else max(0, min(stop, c) - b)
    sign = 1 if p.direction == "up" else -1
    values, pre, event, post = [], [], [], []
    hot = cold = None
    deficit = 0
    baseline_ok = base.complete
    band_ok, jump, missed = True, False, False
    first_bad, base_bad = (None, ""), None
    for t, ref, row in comparisons(base, run):
        if hot is None:
            hot = cold = row.T0_C
        hot, cold = max(hot, row.T1_C), min(cold, row.T1_C)
        if not within(ref, model) or ref.forced_jump:
            baseline_ok = False
            if base_bad is None:
                base_bad = t.left
        if not within(row, model) or row.forced_jump:
            if first_bad[0] is None:
                first_bad = (t.left, physical_limit(row, model))
            band_ok = band_ok and within(row,model)
            jump = jump or row.forced_jump
        delta = row.P_cool_kW - ref.P_cool_kW
        if t.left >= run.release_us:
            post.append(delta * t.sec)
        elif b <= t.left < c:
            values.append(sign * delta)
            event.append(delta * t.sec)
            if row.cap_kW is not None:
                deficit = max(deficit, row.P_cool_kW - row.cap_kW)
                missed = missed or row.cap_missed
        elif a <= t.left < b:
            pre.append(delta * t.sec)
    rec = recovery(base, run, run.release_us)
    energy = fsum(event) / 3600
    delivered = min(values) if full and values else None
    pre_e, post_e = fsum(pre) / 3600, fsum(post) / 3600
    complete = base.complete and run.complete
    cycle = _delta(base, run, 0, run.grid.series.period_us) if rec["recovered"] else None
    if cycle is not None:
        require(abs(cycle-(pre_e+energy+post_e)) <= 1e-6, "flex energy decomposition failed")
    if base_bad is not None or run.end_us < base.end_us or not base.complete:
        # Baseline evidence is dated on its own native steps, never on policy cuts.
        base_bad, _ = _invalid_event(base)
        baseline_ok = base_bad is None
    stop, why = _earliest((base_bad, "baseline_invalid"), first_bad, (stop, why),
                          (None if run.complete else run.end_us, run.reason or "incomplete"))
    if stop is not None and stop < c:
        full, bound, delivered = False, max(0, stop-b), None
    if not why and not rec["recovered"]:
        stop, why = run.grid.series.period_us, "unrecovered"
    reason = why
    if full:
        require(delivered is not None and delivered > EPS_P, "misclassified delivery")
    request = p.event_target_C if p.direction == "up" else p.reduce_fraction
    raw_ok = (not missed and bool(values) and min(values)>EPS_P and run.release_us>=c
              and run.end_us>=c)
    if not baseline_ok:
        delivered = None
    return dict(strategy=p.mode, mass_mode=model.mass_mode, direction=p.direction, request=request,
                duration_min=(c-b)/SECOND/60, delivered_min_kW=delivered,
                delivered_mean_kW=sign * energy * 3600 * SECOND / (c-b) if full and baseline_ok else None,
                duration_bound_s=bound/SECOND, bound_type="right_censored" if full else "constraint",
                first_limit=why, peak_T_C=hot, min_T_C=cold, recovered=rec["recovered"],
                recovery_s=rec["recovery_s"], rebound_kW=rec["rebound_kW"], cycle_delta_kWh=cycle,
                feasible=not reason, reason=reason, release_s=run.release_us/SECOND,
                failure_s=None if stop is None else stop/SECOND, complete=complete, valid_s=run.end_us/SECOND,
                pre_delta_kWh=pre_e, actual_event_delta_kWh=energy, recovery_delta_kWh=post_e,
                post_drop_kW=rec["post_drop_kW"], cap_miss_peak_kW=deficit,
                observed_after_release_s=rec["observation_s"], event_step_count=len(values),
                data_complete=run.grid.series.status=="ok", period_s=run.grid.series.period_us/SECOND,
                baseline_valid=baseline_ok, temperature_ok=band_ok if run.points else None,
                no_forced_jump=not jump, request_met=raw_ok if run.end_us>=c or missed else None,
                qualified_min_kW=delivered if not reason else None, stop_reason=run.reason or base.reason,
                stop_s=None if complete else min(run.end_us,base.end_us)/SECOND)


def replay(base, policy):
    run = integrate(base.grid, policy, base, release_on_failure=True)
    return run, assess(base, run)


def evaluate_flex(base, candidates):
    """Return summaries only. replay() also returns every retained thermal step."""
    return [replay(base, p)[1] for p in candidates]


def envelope(rows, commitments=(1, 5, 10, 15, 20, 25, 30, 40)):
    """Finite-grid frontiers without interpolation or combining different strategies."""
    groups = defaultdict(list)
    for row in rows:
        groups[row["mass_mode"], row["strategy"], row["direction"]].append(row)
    by_length, by_request, by_power = [], [], []
    for (m, s, d), group in groups.items():
        key = dict(mass_mode=m, strategy=s, direction=d)
        ok = [x for x in group if x["feasible"]]
        for minutes in sorted({r["duration_min"] for r in group}):
            choices = [r for r in ok if r["duration_min"] == minutes]
            best = max(choices, key=lambda r:r["delivered_min_kW"], default=None)
            by_length.append(dict(**key, duration_min=minutes, feasible_count=len(choices),
                                  max_sustained_kW=best["delivered_min_kW"] if best else None,
                                  request=best["request"] if best else None,
                                  cycle_delta_kWh=best["cycle_delta_kWh"] if best else None))
        for level in sorted({r["request"] for r in group}):
            choices = [x for x in ok if x["request"] == level]
            by_request.append(dict(**key, request=level, feasible_count=len(choices),
                                   max_feasible_duration_min=max((x["duration_min"] for x in choices), default=None)))
        for power in commitments:
            choices = [r for r in ok if r["delivered_min_kW"] >= power]
            by_power.append(dict(**key, sustained_target_kW=power, feasible_count=len(choices),
                                 max_feasible_duration_min=max((x["duration_min"] for x in choices), default=None)))
    return by_length, by_request, by_power
