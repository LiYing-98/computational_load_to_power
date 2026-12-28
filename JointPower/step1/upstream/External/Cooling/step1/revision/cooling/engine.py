"""State-carrying integration. An integer microsecond clock preserves partial steps."""
from dataclasses import dataclass, replace
from bisect import bisect_right
from math import fsum
from typing import NamedTuple, Optional

from .inputs import micro, SECOND, Segment, Series
from .model import Forcing, Model, Output, State, compile_model
from .physics import require, number

EPS_P = 1e-6
EPS_T = 1e-6


@dataclass(frozen=True)
class Policy:
    mode: str = "A"
    pre_start_s: float = 0
    event_start_s: float = 0
    event_end_s: float = 0
    pre_target_C: Optional[float] = None
    event_target_C: Optional[float] = None
    reduce_fraction: Optional[float] = None
    cap_kW: Optional[float] = None
    direction: Optional[str] = None

    def edges(self):
        return tuple(micro(x, "policy time") for x in
                     (self.pre_start_s, self.event_start_s, self.event_end_s))

    def validate(self, model, period):
        a, b, c = self.edges()
        require(isinstance(self.mode, str) and self.mode.strip(), "missing policy name")
        require(0 <= a <= b <= c <= period, "policy outside declared period or bad order")
        if self.mode in ("A","B","C","D","PRE"):
            supplied = {k for k in ("pre_target_C","event_target_C","reduce_fraction","cap_kW")
                        if getattr(self,k) is not None}
            spec = {"A":set(), "B":{"reduce_fraction"}, "C":{"reduce_fraction","pre_target_C"},
                    "D":{"event_target_C"}, "PRE":{"event_target_C"}}
            require(supplied == spec[self.mode], f"{self.mode}: incomplete or conflicting standard action")
            expected = {"B":"down","C":"down","PRE":"up"}.get(self.mode)
            require(self.direction is None or self.direction == expected, "standard direction conflict")
        if self.pre_target_C is not None:
            require(a < b, "empty preparation period")
        if any(v is not None for v in (self.reduce_fraction, self.cap_kW, self.event_target_C, self.direction)):
            require(b < c, "empty event")
        for v in (self.pre_target_C, self.event_target_C):
            if v is not None:
                number(v, "set_C", low=model.curve.room_domain[0], high=model.curve.room_domain[1])
        if self.reduce_fraction is not None:
            number(self.reduce_fraction, "reduce_fraction", low=0, high=1)
            require(self.cap_kW is None, "use either relative or absolute electric cap")
        if self.cap_kW is not None:
            number(self.cap_kW, "cap_kW", low=0)
        require(self.direction in (None, "up", "down"), "invalid direction")
        return a, b, c


class Tick(NamedTuple):
    left: int
    right: int
    sec: float
    span: Segment
    forcing: Forcing


@dataclass(frozen=True)
class Grid:
    series: Series
    model: Model
    ticks: tuple
    edges: frozenset
    dt_us: int
    cuts: tuple = ()
    reports: tuple = ()
    parent: object = None
    positions: tuple = ()


@dataclass
class Run:
    grid: Grid
    policy: Policy
    points: list
    status: str
    reason: str
    release_us: int
    first_limit: str = ""
    failure_us: Optional[int] = None

    @property
    def end_us(self):
        return self.grid.ticks[len(self.points) - 1].right if self.points else 0

    @property
    def complete(self):
        return self.status == "ok" and self.end_us == self.grid.series.period_us

    def pairs(self):
        return zip(self.grid.ticks, self.points)


def prepare(series, config, policies=(), *, output_periods_s=(900, 3600), extra_cuts_s=()):
    """Declare observers separately. Only forcing spans and the internal step build the base."""
    model = compile_model(config)
    period, dt = series.period_us, micro(model.dt, "integration dt", zero=False)
    require(dt/SECOND <= model.max_dt, "unsafe integration step")
    for policy in policies:
        require(isinstance(policy, Policy), "expected Policy")
        policy.validate(model, period)
    reports = tuple(micro(length, "aggregation interval", zero=False) for length in output_periods_s)
    cuts = tuple(sorted({micro(x, "cut") for x in extra_cuts_s}))
    require(not cuts or cuts[-1] <= period, "output cut outside period")
    ticks = []
    prev = 0
    for span in series.spans:
        require(span.start_us == prev < span.end_us <= period, "discontinuous forcing")
        data = dict(it_kW=span.it, T_out_C=span.outdoor, solar_W_m2=span.solar)
        if span.available is not None:
            data["available_kW"] = span.available
        forcing = model.forcing(data)
        while prev < span.end_us:
            right = min(prev + dt, span.end_us)
            ticks.append(Tick(prev, right, (right - prev) / SECOND, span, forcing))
            prev = right
    require(series.status != "ok" or prev == period, "incomplete forcing marked valid")
    return Grid(series, model, tuple(ticks), frozenset(t.left for t in ticks) | {prev}, dt,
                cuts, reports)


def _private(grid, policy, a, b, c):
    # Keep the original update clock. Split only at this trajectory's changes of action.
    normal = grid.model.target
    prep = policy.pre_target_C if policy.pre_target_C is not None else normal
    # An unchanged setpoint is still a real delivery window. It must be measured
    # at its exact edges, but must not refresh feedback, COP or ramp allowance.
    active = any(x is not None for x in (policy.cap_kW, policy.reduce_fraction,
                                        policy.event_target_C, policy.direction))
    edges = {at for at,needed in ((a,prep != normal),(b,active or prep != normal),(c,active))
             if needed and at not in grid.edges and at < grid.series.end_us}
    if not edges:
        return grid
    ticks, indices = [], []
    for i, tick in enumerate(grid.ticks):
        left = tick.left
        cuts = sorted(x for x in edges if left < x < tick.right)
        for right in (*cuts, tick.right):
            ticks.append(tick if not cuts else Tick(left,right,(right-left)/SECOND,tick.span,tick.forcing))
            indices.append(i)
            left = right
    return replace(grid, ticks=tuple(ticks), edges=grid.edges | edges, parent=grid, positions=tuple(indices))


def _piece(tick, row, left, right, model):
    """A zero-order hold on flows implies linear temperature between computed endpoints."""
    if left == tick.left and right == tick.right:
        return tick, row
    require(tick.left <= left < right <= tick.right, "empty or disjoint observation")
    rate = (row.T1_C - row.T0_C)/(tick.right-tick.left)
    t0 = row.T0_C + rate*(left-tick.left)
    t1 = row.T1_C if right == tick.right else row.T0_C + rate*(right-tick.left)
    lo, hi = model.band
    seconds = (right-left)/SECOND
    part = row._replace(T0_C=t0, T1_C=t1, in_band=lo<=min(t0,t1) and max(t0,t1)<=hi,
                        end_in_domain=model.curve.room_domain[0]<=t1<=model.curve.room_domain[1],
                        residual_kJ=model.C*(t1-t0)-(row.Q_load_kW-row.Q_cool_kW)*seconds)
    return Tick(left,right,seconds,tick.span,tick.forcing), part


def compatible(base, run):
    require(base.policy == Policy() and (base.grid is run.grid or run.grid.parent is base.grid),
            "use one independent baseline from the same preparation")


def comparisons(base, run, left=0, right=None):
    """Common observations. Never integrate or change baseline state here."""
    compatible(base, run)
    if right is None:
        right = min(base.end_us, run.end_us)
    if base.grid is run.grid and left in run.grid.edges and right in run.grid.edges:
        for tick, ref, row in zip(run.grid.ticks, base.points, run.points):
            if tick.left >= right:
                return
            if left <= tick.left:
                yield tick, ref, row
        return
    for i, (tick, row) in enumerate(run.pairs()):
        if tick.left >= right:
            break
        if tick.right <= left:
            continue
        j = run.grid.positions[i] if run.grid.positions else i
        if j >= len(base.points):
            break
        lo, hi = max(left, tick.left), min(right, tick.right)
        t, part = _piece(tick, row, lo, hi, run.grid.model)
        _, ref = _piece(base.grid.ticks[j], base.points[j], lo, hi, run.grid.model)
        yield t, ref, part


def within(point, model):
    a, b = model.band
    return (point.end_in_domain and min(point.T0_C, point.T1_C) >= a - EPS_T
            and max(point.T0_C, point.T1_C) <= b + EPS_T)


def physical_limit(point, model):
    """First cause for a single retained interval, in deterministic priority order."""
    if not point.end_in_domain:
        return "COP_domain"
    if not within(point, model):
        return "temperature_band"
    if point.forced_jump:
        return "capacity_jump"
    return ""


def _limit(policy, point, ref, event, model):
    if ref.forced_jump or not within(ref, model):
        return "baseline_invalid"
    physical = physical_limit(point, model)
    if physical:
        return physical
    if event:
        if point.cap_missed:
            return "ramp_cap_conflict"
        delivered = ref.P_cool_kW - point.P_cool_kW
        if policy.direction == "down" and delivered <= EPS_P:
            return "no_sustained_shed"
        if policy.direction == "up" and -delivered <= EPS_P:
            return "no_sustained_uplift"
    return ""


def _switch(model, native, tick, state, target, cap, hold, remaining):
    """Dispatch on the original horizon. Future command times never enter the decision.

    hold stores the uncut prediction to the native right edge. Below a slack
    limit the original heat flows, COP and state interpolant remain in force.
    remaining measures seconds of unspent variation at the specified ramp.
    """
    first = tick.left == native.left
    if first:
        remaining = native.sec
    else:
        _, last = hold
    horizon = (native.right - tick.left) / SECOND
    budget = min(horizon, remaining)
    if first or target != last.set_C or last.cap_active:
        # Regular dispatch, new target, or release of a binding cap.
        decision = model.tick(state, tick.forcing, target, cap, horizon, ramp_seconds=budget)
    elif cap is not None and cap < last.P_cool_kW:
        decision = model.limit_held(last, state, tick.forcing, cap, horizon, budget)
    else:
        decision = None
        hold = (hold[0], last._replace(cap_kW=cap, cap_active=False, cap_missed=False))
    if decision is not None:
        if model.ramp:
            used = abs(decision.Q_cool_kW-state.Q_prev_kW)/model.ramp
            remaining = max(0., remaining-used)
        hold = (Tick(tick.left, native.right, horizon, tick.span, tick.forcing), decision)
    # Only the realised intersection is advanced, checked and charged.
    row = _piece(*hold, tick.left, tick.right, model)[1]
    return row, hold, remaining


def integrate(grid, policy=Policy(), reference=None, *, release_on_failure=False):
    """Never clip state. Flex tests release *after* recording the first failed step."""
    model, series = grid.model, grid.series
    a, b, c = policy.validate(model, series.period_us)
    grid = grid.parent if grid.parent is not None else grid
    if reference is not None:
        require(reference.grid is grid and reference.policy == Policy(), "baseline must use the same grid")
    require(reference is not None or (policy.reduce_fraction is None and not release_on_failure),
            "a paired reference is required")
    if release_on_failure:
        require(policy.direction in ("down", "up"), "flex direction missing")
    grid = _private(grid, policy, a, b, c)
    normal = model.target
    event_target = normal if policy.event_target_C is None else policy.event_target_C
    prep_target = normal if policy.pre_target_C is None else policy.pre_target_C
    run = Run(grid, policy, [], series.status, series.reason, c)
    state = hold = remaining = None
    for i, tick in enumerate(grid.ticks):
        t = tick.left
        j = grid.positions[i] if grid.positions else i
        if reference is not None and j >= len(reference.points):
            run.status, run.reason = "invalid", "paired reference unavailable"
            break
        ref = reference.points[j] if reference is not None else None
        if ref is not None and grid.positions:
            ref = _piece(reference.grid.ticks[j],ref,tick.left,tick.right,model)[1]
        event = b <= t < c and t < run.release_us
        target, cap = normal, None
        if event:
            target, cap = event_target, policy.cap_kW
            if policy.reduce_fraction is not None:
                cap = ref.P_cool_kW * (1 - policy.reduce_fraction)
        elif a <= t < b and t < run.release_us:
            target = prep_target
        try:
            if state is None:
                state = model.initial_state(tick.forcing)
            native = grid.parent.ticks[j] if grid.positions else tick
            if tick is native:
                row = model.tick(state, tick.forcing, target, cap, tick.sec)
            else:
                row, hold, remaining = _switch(model, native, tick, state, target, cap,
                                               hold, remaining)
        except ValueError as exc:
            run.status, run.reason = "invalid", f"{exc} at {t/SECOND:g}s"
            break
        run.points.append(row)
        if ref is not None and a <= t < c and not run.first_limit:
            why = _limit(policy, row, ref, event, model)
            if why:
                run.first_limit, run.failure_us = why, t
                if release_on_failure:
                    run.release_us = tick.right
        if not row.end_in_domain:
            run.status, run.reason = "invalid", f"end outside COP domain at {tick.right/SECOND:g}s"
            break
        state = State(row.T1_C, row.Q_cool_kW)
    return run


def simulate(series, config, policy=Policy(), *, extra_cuts_s=(), output_periods_s=(900, 3600)):
    """For shared-grid comparisons call paired(). Relative limits always use a fresh baseline."""
    grid = prepare(series, config, [policy], extra_cuts_s=extra_cuts_s, output_periods_s=output_periods_s)
    ref = None if policy.reduce_fraction is None else integrate(grid)
    return integrate(grid, policy, ref)


def paired(series, config, policies, *, output_periods_s=(900, 3600), extra_cuts_s=()):
    policies = tuple(policies)
    require(len(set(p.mode for p in policies) | {"A"}) == len(policies) + 1, "duplicate strategy id")
    grid = prepare(series, config, policies, output_periods_s=output_periods_s, extra_cuts_s=extra_cuts_s)
    ref = integrate(grid)
    return {"A": ref, **{p.mode: integrate(grid, p, ref) for p in policies}}


def trace(run):
    previous = None
    for i, (tick, row) in enumerate(run.pairs()):
        f = tick.forcing
        if previous is None:
            previous = run.grid.model.initial_state(f).Q_prev_kW
        # The decision uses the remaining native horizon, not the reporting piece.
        right = run.grid.parent.ticks[run.grid.positions[i]].right if run.grid.positions else tick.right
        rate = (row.Q_cool_kW-previous)/((right-tick.left)/SECOND)
        ramp = run.grid.model.ramp
        previous = row.Q_cool_kW
        yield dict(mode=run.policy.mode, t_s=tick.left / SECOND, dt_s=tick.sec,
                   slot=tick.span.slot, it_kW=f.it_kW, T_out_C=f.T_out_C,
                   solar_W_m2=f.solar_W_m2, **row._asdict(), available_kW=f.available_kW,
                   at_capacity=abs(row.Q_cool_kW-f.available_kW)<=1e-9,
                   actual_ramp_kWth_s=rate, at_ramp=(ramp is not None and not row.forced_jump
                                      and abs(abs(rate)-ramp)<=1e-8),
                   cap_commanded=row.cap_kW is not None, heat_deficit=row.Q_short_kW>1e-9)


def summarize(run):
    """A stopped trajectory has known energy but never an invented full-period total."""
    points = run.points
    complete = run.complete
    cool = fsum(p.P_cool_kW * t.sec for t, p in run.pairs()) / 3600 if points else None
    pair = fsum(p.P_pair_kW * t.sec for t, p in run.pairs()) / 3600 if points else None
    power = max((p.P_cool_kW for p in points), default=None)
    def first(key, flag=True, right=False):
        return next(((t.right if right else t.left) / SECOND for t, p in run.pairs()
                     if getattr(p, key) == flag), None)
    return dict(mode=run.policy.mode, status=run.status, reason=run.reason, formal=False,
                complete=complete, data_complete=run.grid.series.status=="ok",
                first_stop_s=None if complete else run.end_us/SECOND, valid_s=run.end_us/SECOND, period_s=run.grid.series.period_us/SECOND,
                known_cool_kWh=cool, known_pair_kWh=pair, E_cool_kWh=cool if complete else None,
                E_pair_kWh=pair if complete else None, mean_cool_kW=cool*3600*SECOND/run.end_us if complete else None,
                peak_step_cool_kW=power if complete else None,
                peak_step_s=next((t.left/SECOND for t,p in run.pairs() if p.P_cool_kW == power), None)
                if complete else None,
                observed_min_C=min((min(p.T0_C, p.T1_C) for p in points), default=None),
                observed_max_C=max((max(p.T0_C, p.T1_C) for p in points), default=None),
                first_out_of_band_s=next(((t.left if not run.grid.model.band[0] <= p.T0_C
                                          <= run.grid.model.band[1] else t.right)/SECOND
                                          for t,p in run.pairs() if not p.in_band),None),
                first_capacity_limit_s=first("capacity_limited"), first_ramp_limit_s=first("ramp_limited"),
                first_cap_active_s=first("cap_active"), first_cap_miss_s=first("cap_missed"),
                first_jump_s=first("forced_jump"), first_domain_exit_s=first("end_in_domain", False, True),
                max_heat_deficit_kW=max((p.Q_short_kW for p in points), default=None),
                heat_deficit_kWhth=fsum(t.sec*p.Q_short_kW for t,p in run.pairs())/3600 if points else None)


def windows(run, period_s=None, *, include_cuts=False):
    """Observe source slots or any duration, optionally subdivided at declared cuts."""
    size = None if period_s is None else micro(period_s, zero=False)
    series = run.grid.series
    block = []
    def emit():
        first, last = block[0][0], block[-1][0]
        seconds = (last.right - first.left) / SECOND
        ei = fsum(t.forcing.it_kW*t.sec for t, _ in block) / 3600
        ec = fsum(p.P_cool_kW*t.sec for t, p in block) / 3600
        ep = fsum(p.P_pair_kW*t.sec for t, p in block) / 3600
        heat = {k[:-3] + "_kWhth": fsum(getattr(p, k)*t.sec for t,p in block)/3600
                for k in ("Q_it_kW", "Q_env_kW", "Q_solar_kW", "Q_air_kW", "Q_light_kW",
                          "Q_other_kW", "Q_load_kW", "Q_cool_kW", "Q_short_kW")}
        return dict(mode=run.policy.mode, site=series.site, series=series.series, slot=first.span.slot,
                    start=series.timestamp(first.left), duration_s=seconds,
                    it_kW=ei*3600/seconds, P_cool_kW=ec*3600/seconds, P_pair_kW=ep*3600/seconds,
                    it_kWh=ei, E_cool_kWh=ec, E_pair_kWh=ep,
                    T_min_C=min(min(p.T0_C, p.T1_C) for _,p in block),
                    T_max_C=max(max(p.T0_C, p.T1_C) for _,p in block),
                    combined_it_status=first.span.combined, shared_status=first.span.shared,
                    external_formal=first.span.formal, evidence=series.evidence,
                    T_end_C=block[-1][1].T1_C, in_band=all(p.in_band for _,p in block),
                    step_peak_kW=max(p.P_cool_kW for _,p in block), **heat)
    key = None
    cuts = run.grid.cuts if include_cuts else ()
    for tick, pt in run.pairs():
        pos = tick.left
        while pos < tick.right:
            stop = min(tick.right, (pos//size+1)*size) if size else tick.right
            i = bisect_right(cuts, pos)
            if i < len(cuts):
                stop = min(stop, cuts[i])
            tag = (pos//size if size else tick.span.slot, i)
            if block and key != tag:
                yield emit()
                block.clear()
            key = tag
            block.append(_piece(tick, pt, pos, stop, run.grid.model))
            pos = stop
    if block:
        yield emit()


def observations(run, at_s=None):
    """States at declared (or on-demand) cuts. No invented state past a gap."""
    cuts = run.grid.cuts if at_s is None else sorted({micro(x, "observation") for x in at_s})
    it = iter(run.pairs())
    pair = next(it, None)
    for cut in cuts:
        require(cut <= run.grid.series.period_us, "cut outside period")
        while pair and cut > pair[0].right:
            pair = next(it, None)
        z = None
        if pair:
            t, p = pair
            z = p.T0_C if cut == t.left else _piece(t,p,t.left,cut,run.grid.model)[1].T1_C
        yield dict(t_s=cut/SECOND, T_C=z, available=z is not None)
