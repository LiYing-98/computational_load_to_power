"""Paired counterfactuals. A bound is discrete and conditional on the chosen controller."""
from collections import defaultdict
from dataclasses import replace
from math import fsum

from .engine import EPS_P, Policy, integrate, prepare, summarize, within
from .inputs import SECOND, micro
from .physics import number, require


def primary_policies(schedule):
    require(schedule["clock"] == "seconds_since_start", "schedule clock")
    a, b = schedule["pre_s"]
    start, end = schedule["event_s"]
    require(start == b and a < b < end, "invalid phase boundaries")
    require(set(schedule["modes"]) == set("ABCD") and schedule["modes"]["A"] == {}, "invalid baseline")
    return [Policy(m, a, b, end, **schedule["modes"][m]) for m in "BCD"]


def recovery(base, run, release_us):
    """Find the start (not end) of the first confirmed joint stability interval."""
    require(base.grid is run.grid, "different comparison grids")
    m = base.grid.model
    held, wait, peak, fall, observation, rebound_t = 0, None, 0, 0, 0, None
    hold = micro(m.hold, "hold", zero=False)
    for tick, a, b in zip(run.grid.ticks, base.points, run.points):
        if tick.left < release_us:
            continue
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
                for t, a, b in zip(run.grid.ticks, base.points, run.points)
                if left <= t.left < right) / 3600


def metrics(base, run, event_policy):
    require(run.grid is base.grid, "different comparison grids")
    a, b, c = event_policy.validate(run.grid.model, run.grid.series.period_us)
    require(c > b and all(x in run.grid.edges for x in (a, b, c)), "missing phase boundary")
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
    if not complete:
        return data
    end = run.grid.series.period_us
    pre, event, post = _delta(base,run,a,b), -_delta(base,run,b,c), _delta(base,run,c,end)
    delta = s["E_cool_kWh"] - fsum(t.sec * p.P_cool_kW for t,p in base.pairs()) / 3600
    x = [(u.P_cool_kW - v.P_cool_kW, v) for t,u,v in
         zip(run.grid.ticks, base.points, run.points) if b <= t.left < c]
    first, last = x[0][1].T0_C, x[-1][1].T1_C
    rec = recovery(base, run, c)
    status = "ok" if rec["recovered"] else "unrecovered"
    if s["first_out_of_band_s"] is not None or s["first_cap_miss_s"] is not None or s["first_jump_s"] is not None:
        status = "constraint"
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
    start = schedule["scan"]["start_s"]
    end = start + number(minutes, "minutes", positive=True) * 60
    if strategy == "PRE":
        return Policy(strategy, start, start, end, event_target_C=request, direction="up")
    require(strategy in ("B", "C"), "unknown grid strategy")
    prep = schedule["pre_s"][0] if strategy == "C" else start
    target = schedule["modes"]["C"]["pre_target_C"] if strategy == "C" else None
    return Policy(strategy, prep, start, end, pre_target_C=target, reduce_fraction=request, direction="down")


def scan_policies(schedule):
    s = schedule["scan"]
    require(s["include_recovery"] is True and s["upward_test"] == "pre_cooling", "scan contract")
    controls = []
    for kind in (*s["kind"], "PRE"):
        levels = s["pre_target_grid_C"] if kind == "PRE" else s["reduce_fractions"]
        for request in levels:
            for minutes in s["duration_min"]:
                controls.append(candidate(schedule, kind, request, minutes))
    require(len(controls) == len(set(controls)), "duplicate grid key")
    return controls


def assess(base, run):
    """Score the actual delivery. A failed tick is retained but does not count as sustained."""
    require(base.grid is run.grid, "flex must be paired")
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
    compliant = True
    deficit = 0
    for t, ref, row in zip(run.grid.ticks, base.points, run.points):
        if hot is None:
            hot = cold = row.T0_C
        hot, cold = max(hot, row.T1_C), min(cold, row.T1_C)
        if not within(row, model) or not within(ref, model) or row.forced_jump or ref.forced_jump:
            compliant = False
        delta = row.P_cool_kW - ref.P_cool_kW
        if t.left >= run.release_us:
            post.append(delta * t.sec)
        elif b <= t.left < c:
            values.append(sign * delta)
            event.append(delta * t.sec)
            if row.cap_kW is not None:
                deficit = max(deficit, row.P_cool_kW - row.cap_kW)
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
    reason = why
    if not complete:
        reason = reason or run.reason or base.reason or "incomplete"
    if not compliant:
        reason = reason or "out_of_band_or_forced_jump"
    if not rec["recovered"]:
        reason = reason or "unrecovered"
    if full:
        require(delivered is not None and delivered > EPS_P, "misclassified delivery")
    request = p.event_target_C if p.direction == "up" else p.reduce_fraction
    return dict(strategy=p.mode, mass_mode=model.mass_mode, direction=p.direction, request=request,
                duration_min=(c-b)/SECOND/60, delivered_min_kW=delivered,
                delivered_mean_kW=sign * energy * 3600 * SECOND / (c-b) if full else None,
                duration_bound_s=bound/SECOND, bound_type="right_censored" if full else "constraint",
                first_limit=why, peak_T_C=hot, min_T_C=cold, recovered=rec["recovered"],
                recovery_s=rec["recovery_s"], rebound_kW=rec["rebound_kW"], cycle_delta_kWh=cycle,
                feasible=not reason, reason=reason, release_s=run.release_us/SECOND,
                failure_s=None if stop is None else stop/SECOND, complete=complete, valid_s=run.end_us/SECOND,
                pre_delta_kWh=pre_e, actual_event_delta_kWh=energy, recovery_delta_kWh=post_e,
                post_drop_kW=rec["post_drop_kW"], cap_miss_peak_kW=deficit,
                observed_after_release_s=rec["observation_s"], event_step_count=len(values))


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
