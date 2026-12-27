"""State-carrying integration. An integer microsecond clock preserves partial steps."""
from dataclasses import dataclass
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
    """Union of input, command, aggregation and terminal boundaries, with local remainders."""
    model = compile_model(config)
    period, dt = series.period_us, micro(model.dt, "integration dt", zero=False)
    cuts = {0, period}
    for policy in policies:
        cuts.update(policy.validate(model, period))
    for length in output_periods_s:
        every = micro(length, "aggregation interval", zero=False)
        cuts.update(range(every, period, every))
    for x in extra_cuts_s:
        cut = micro(x, "cut")
        require(cut <= period, "output cut outside period")
        cuts.add(cut)
    breaks = sorted(cuts)
    ticks = []
    prev = 0
    j = 1
    for span in series.spans:
        require(span.start_us == prev < span.end_us <= period, "discontinuous forcing")
        data = dict(it_kW=span.it, T_out_C=span.outdoor, solar_W_m2=span.solar)
        if span.available is not None:
            data["available_kW"] = span.available
        forcing = model.forcing(data)
        while prev < span.end_us:
            while breaks[j] <= prev:
                j += 1
            limit = min(span.end_us, breaks[j])
            while prev < limit:
                right = min(prev + dt, limit)
                ticks.append(Tick(prev, right, (right - prev) / SECOND, span, forcing))
                prev = right
    require(series.status != "ok" or prev == period, "incomplete forcing marked valid")
    return Grid(series, model, tuple(ticks), frozenset(t.left for t in ticks) | {prev}, dt)


def within(point, model):
    a, b = model.band
    return (point.end_in_domain and min(point.T0_C, point.T1_C) >= a - EPS_T
            and max(point.T0_C, point.T1_C) <= b + EPS_T)


def _limit(policy, point, ref, event, model):
    if not ref.end_in_domain or not within(ref, model):
        return "baseline_invalid"
    if not point.end_in_domain:
        return "COP_domain"
    if not within(point, model):
        return "temperature_band"
    if point.forced_jump:
        return "capacity_jump"
    if event:
        if point.cap_missed:
            return "ramp_cap_conflict"
        delivered = ref.P_cool_kW - point.P_cool_kW
        if policy.direction == "down" and delivered <= EPS_P:
            return "no_sustained_shed"
        if policy.direction == "up" and -delivered <= EPS_P:
            return "no_sustained_uplift"
    return ""


def integrate(grid, policy=Policy(), reference=None, *, release_on_failure=False):
    """Never clip state. Flex tests release *after* recording the first failed step."""
    model, series = grid.model, grid.series
    a, b, c = policy.validate(model, series.period_us)
    require(all(t in grid.edges or t > series.end_us for t in (a, b, c)),
            "cut the paired grid at each command boundary")
    if reference is not None:
        require(reference.grid is grid and reference.policy == Policy(), "baseline must use the same grid")
    require(reference is not None or (policy.reduce_fraction is None and not release_on_failure),
            "a paired reference is required")
    if release_on_failure:
        require(policy.direction in ("down", "up"), "flex direction missing")
    normal = model.target
    event_target = normal if policy.event_target_C is None else policy.event_target_C
    prep_target = normal if policy.pre_target_C is None else policy.pre_target_C
    run = Run(grid, policy, [], series.status, series.reason, c)
    state = None
    for i, tick in enumerate(grid.ticks):
        t = tick.left
        if reference is not None and i >= len(reference.points):
            run.status, run.reason = "invalid", "paired reference unavailable"
            break
        ref = reference.points[i] if reference is not None else None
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
            row = model.tick(state, tick.forcing, target, cap, tick.sec)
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


def paired(series, config, policies, *, output_periods_s=(900, 3600)):
    policies = tuple(policies)
    require(len(set(p.mode for p in policies) | {"A"}) == len(policies) + 1, "duplicate strategy id")
    grid = prepare(series, config, policies, output_periods_s=output_periods_s)
    ref = integrate(grid)
    return {"A": ref, **{p.mode: integrate(grid, p, ref) for p in policies}}


def trace(run):
    for tick, row in run.pairs():
        f = tick.forcing
        yield dict(mode=run.policy.mode, t_s=tick.left / SECOND, dt_s=tick.sec,
                   slot=tick.span.slot, it_kW=f.it_kW, T_out_C=f.T_out_C,
                   solar_W_m2=f.solar_W_m2, **row._asdict(), available_kW=f.available_kW)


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
                complete=complete, valid_s=run.end_us/SECOND, period_s=run.grid.series.period_us/SECOND,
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


def windows(run, period_s=None):
    """Aggregate completed substeps by source window or by aligned elapsed time."""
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
    for tick, pt in run.pairs():
        if size:
            require(tick.left // size == (tick.right - 1) // size, "add output period to prepare()")
        tag = tick.left // size if size else tick.span.slot
        if block and key != tag:
            yield emit()
            block.clear()
        key = tag
        block.append((tick, pt))
    if block:
        yield emit()
