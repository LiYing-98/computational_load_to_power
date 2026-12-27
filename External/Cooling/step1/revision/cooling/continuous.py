"""Fixed control clock with continuous heat ramp. SI seconds and integer microsecond edges.

The discrete regression path is deliberately separate. Observers integrate portions of the
stored ramp and never call a controller. A paired cycle reads the actual integral of A.
"""
from bisect import bisect_right
from dataclasses import dataclass, field
from math import fsum, isfinite
from typing import NamedTuple

from .engine import EPS_P, EPS_T, Policy
from .inputs import SECOND, micro
from .model import compile_model
from .physics import number, require


def ramp_value(q0, target, rate, t):
    if q0 == target:
        return target
    return min(target,q0+rate*t) if q0 < target else max(target,q0-rate*t)


def ramp_area(q0, target, rate, t):
    """Analytic integral in kJ of a linear heat ramp followed by its plateau."""
    if rate == 0 or q0 == target:
        return q0*t
    m = min(t, abs(target-q0)/rate)
    return (q0+ramp_value(q0,target,rate,m))*m/2 + target*(t-m)


class Part(NamedTuple):
    left: int
    right: int
    cycle: int
    T0: float
    T1: float
    initial: float
    target: float
    rate: float
    cop: float
    load: float
    heat: float
    it: float
    cap: object
    capacity: float
    capacity_kJ_K: float

    @property
    def seconds(self):
        return (self.right-self.left)/SECOND

    def q(self, us):
        return ramp_value(self.initial,self.target,self.rate,(us-self.cycle)/SECOND)

    def area(self, a, b):
        if a == self.left and b == self.right:
            return self.heat
        require(self.left <= a <= b <= self.right, "partial ramp outside numerical interval")
        return (ramp_area(self.initial,self.target,self.rate,(b-self.cycle)/SECOND)
                - ramp_area(self.initial,self.target,self.rate,(a-self.cycle)/SECOND))

    def temp(self, t):
        if t == self.right:
            return self.T1
        return self.T0 + (self.load*((t-self.left)/SECOND)-self.area(self.left,t))/self.capacity_kJ_K

    def trace(self):
        a, b = self.q(self.left), self.q(self.right)
        peak = max(a,b)/self.cop
        return dict(t_s=self.left/SECOND, dt_s=self.seconds, control_start_s=self.cycle/SECOND,
                    T0_C=self.T0,T1_C=self.T1, it_kW=self.it, available_kWth=self.capacity,
                    Q_load_kWth=self.load, q_target_kWth=self.target, q0_kWth=a, q1_kWth=b,
                    Q_removed_kJ=self.heat, cop=self.cop, cap_kW=self.cap,
                    E_cool_kWh=self.heat/self.cop/3600, P_peak_kW=peak,
                    excess_kW=None if self.cap is None else max(0,peak-self.cap),
                    heat_residual_kJ=self.capacity_kJ_K*(self.T1-self.T0)-self.load*self.seconds+self.heat)


@dataclass
class FixedRun:
    series: object
    model: object
    policy: Policy
    H: int
    h: int
    status: str
    reason: str
    cuts: tuple
    parts: list = field(default_factory=list)
    ends: list = field(default_factory=list)
    cycles: list = field(default_factory=list)
    first_band_us: object = None
    first_jump_us: object = None
    baseline: object = field(default=None,repr=False)

    @property
    def end_us(self):
        return self.ends[-1] if self.ends else 0

    @property
    def complete(self):
        return self.status == "ok" and self.end_us == self.series.period_us

    @property
    def valid(self):
        return self.complete and self.first_band_us is None and self.first_jump_us is None

    def pieces(self, start, end):
        require(0 <= start <= end <= self.end_us, "incomplete fixed observation")
        i = bisect_right(self.ends,start)
        while i < len(self.parts) and self.parts[i].left < end:
            p = self.parts[i]
            yield p, max(start,p.left), min(end,p.right)
            i += 1

    def energy(self, start, end):
        return fsum(p.area(a,b)/p.cop for p,a,b in self.pieces(start,end))/3600

    def state_at(self, t):
        require(0 <= t <= self.end_us and self.parts, "unknown state")
        p = self.parts[min(len(self.parts)-1,bisect_right(self.ends,t))]
        return p.temp(t), p.q(t)

    def observe(self, at_s=None):
        times = self.cuts if at_s is None else sorted({micro(t) for t in at_s})
        for us in times:
            require(us <= self.series.period_us, "observation outside period")
            known = self.parts and us <= self.end_us
            T, q = self.state_at(us) if known else (None,None)
            yield dict(t_s=us/SECOND,T_C=T,q_kWth=q,available=bool(known))

    def windows(self, period_s, *, include_cuts=False):
        width = micro(period_s,"output period",zero=False)
        a = 0
        cuts = self.cuts if include_cuts else ()
        while a < self.end_us:
            i = bisect_right(cuts,a)
            b = min(self.end_us, (a//width+1)*width, cuts[i] if i<len(cuts) else self.end_us)
            seconds = (b-a)/SECOND
            sub = list(self.pieces(a,b))
            load = fsum(p.load*((y-x)/SECOND) for p,x,y in sub)
            heat = fsum(p.area(x,y) for p,x,y in sub)
            ec = fsum(p.area(x,y)/p.cop for p,x,y in sub)/3600
            ei = fsum(p.it*((y-x)/SECOND) for p,x,y in sub)/3600
            ep = fsum((p.it*((y-x)/SECOND)+p.area(x,y)/p.cop) for p,x,y in sub)/3600
            peak = max(max(p.q(x),p.q(y))/p.cop for p,x,y in sub)
            t0, t1 = sub[0][0].temp(a), sub[-1][0].temp(b)
            yield dict(t_s=a/SECOND,duration_s=seconds,T0_C=t0,T1_C=t1,Q_gain_kJ=load,
                       Q_removed_kJ=heat,it_kWh=ei,E_cool_kWh=ec,E_pair_kWh=ep,
                       P_cool_kW=ec*3600/seconds,P_pair_kW=ep*3600/seconds,P_peak_kW=peak,
                       heat_residual_kJ=self.model.C*(t1-t0)-load+heat, pair_residual_kWh=ep-ec-ei)
            a = b


def fixed_run(series, config, policy=Policy(), *, dt_s=None, control_s=5, reference=None,
              extra_cuts_s=()):
    """Compute a trajectory. IT and weather update the heat equation at each physical boundary.

    Command changes take effect exactly. A physical change in available capacity interrupts
    the cycle. An unavoidable jump to a lower availability disqualifies the trajectory.
    """
    model = compile_model(config)
    H = micro(number(control_s,"control_s",positive=True,high=model.max_dt),"control_s",zero=False)
    h = micro(number(model.dt if dt_s is None else dt_s,"dt_s",positive=True,high=model.max_dt),
              "dt_s",zero=False)
    require(h<=H, "numerical step must fit inside control interval")
    require(model.ramp is not None, "continuous ramp requires explicit thermal slew rate")
    require(isinstance(policy,Policy), "expected Policy")
    a,b,c = policy.validate(model,series.period_us)
    cuts = tuple(sorted({micro(t,"output cut") for t in extra_cuts_s}))
    require(not cuts or cuts[-1] <= series.period_us, "observation outside period")
    if policy.reduce_fraction is not None and reference is None:
        reference = fixed_run(series,model,dt_s=h/SECOND,control_s=control_s)
    if reference is not None:
        require(reference.series is series and vars(reference.model)==vars(model)
                and reference.H==H and reference.h==h and reference.policy==Policy(),
                "inconsistent fixed baseline, forcing, parameters or clocks")
    run = FixedRun(series,model,policy,H,h,series.status,series.reason,cuts,baseline=reference)
    n = series.end_us
    if not n:
        return run
    if reference is not None and reference.end_us < n:
        run.status,run.reason,n = "invalid","reference stopped",reference.end_us
    normal = model.target
    before = normal if policy.pre_target_C is None else policy.pre_target_C
    during = normal if policy.event_target_C is None else policy.event_target_C
    limited = policy.reduce_fraction is not None or policy.cap_kW is not None
    interrupts = {at for at,active in ((a,before!=normal),(b,limited or before!=during),
                                      (c,limited or during!=normal)) if active and 0<at<n}
    forcings = []
    end = 0
    for span in series.spans:
        require(span.start_us==end < span.end_us <= series.period_us,"discontinuous forcing")
        f = model.forcing(dict(it_kW=span.it,T_out_C=span.outdoor,solar_W_m2=span.solar,
                         available_kW=model.available if span.available is None else span.available))
        if forcings and f.available_kW != forcings[-1].available_kW:
            interrupts.add(end)
        forcings.append(f)
        end = span.end_us
    require(series.status!="ok" or end==series.period_us,"invalid declared coverage")
    boundaries = sorted(interrupts | {n})
    T,q = model.initial_state(forcings[0])
    rate, mass = model.ramp, model.C
    lo,hi = model.band
    low,high = model.curve.room_domain
    j = t = 0
    if not lo-EPS_T <= T <= hi+EPS_T:
        run.first_band_us = 0
    while t<n:
        while t >= series.spans[j].end_us:
            j += 1
        f = forcings[j]
        start = t
        stop = min((start//H+1)*H, boundaries[bisect_right(boundaries,start)])
        event = b<=t<c
        setting = during if event else before if a<=t<b else normal
        cap = policy.cap_kW if event else None
        ref_mean = None
        if reference is not None:
            ref_mean = reference.energy(t,stop)*3600*SECOND/(stop-t)
            if event and policy.reduce_fraction is not None:
                cap = (1-policy.reduce_fraction)*ref_mean
        try:
            begin_cop = model.curve.at(T,f.T_out_C)[1]
            requested = model.flows(T,f)[-1] + mass*(T-setting)/model.tau
        except ValueError as exc:
            run.status,run.reason = "invalid",str(exc)
            break
        require(isfinite(requested),"nonfinite request")
        target = max(0., min(requested,f.available_kW))
        if cap is not None:
            target = min(target,cap*begin_cop)
        jump = q > f.available_kW
        if jump and run.first_jump_us is None:
            run.first_jump_us = t
        T0, q0 = T, min(f.available_kW,q)
        first = len(run.parts)
        while t<stop:
            while t>=series.spans[j].end_us:
                j += 1
            f = forcings[j]
            right = min(stop, start+((t-start)//h+1)*h,series.spans[j].end_us)
            try:
                cop = model.curve.at(T,f.T_out_C)[1]
                load = model.flows(T,f)[-1]
            except ValueError as exc:
                run.status,run.reason = "invalid",str(exc)
                break
            J = (ramp_area(q0,target,rate,(right-start)/SECOND)
                 - ramp_area(q0,target,rate,(t-start)/SECOND))
            nxt = T + (load*((right-t)/SECOND)-J)/mass
            require(isfinite(nxt), "nonfinite temperature")
            run.parts.append(Part(t,right,start,T,nxt,q0,target,rate,cop,load,J,f.it_kW,
                                  cap,f.available_kW,mass))
            run.ends.append(right)
            t,T = right,nxt
            if run.first_band_us is None and not lo-EPS_T <= T <= hi+EPS_T:
                run.first_band_us = t
            if not low<=T<=high:
                run.status,run.reason = "invalid","end outside COP domain"
                break
        if t==start:
            break
        group = run.parts[first:]
        seconds = (t-start)/SECOND
        q = ramp_value(q0,target,rate,seconds)
        e = fsum(p.heat/p.cop for p in group)/3600
        peak = max(max(p.q(p.left),p.q(p.right))/p.cop for p in group)
        run.cycles.append(dict(t_s=start/SECOND,duration_s=seconds,substeps=len(group),
              T0_C=T0,T1_C=T,set_C=setting,requested_kWth=requested,q_target_kWth=target,
              q0_kWth=q0,q1_kWth=q,cop_start=begin_cop,reference_mean_kW=ref_mean,cap_kW=cap,
              Q_removed_kJ=fsum(p.heat for p in group),E_cool_kWh=e,P_mean_kW=e*3600/seconds,
              P_peak_kW=peak,excess_kW=None if cap is None else max(0,peak-cap),forced_jump=jump))
        if t<stop or not low<=T<=high:
            break
    return run


def fixed_pair(series, config, policies, **kwargs):
    """No shared command list or observer can change an already computed trajectory."""
    base = fixed_run(series,config,**kwargs)
    out = {"A":base}
    for p in policies:
        require(p.mode not in out,"duplicate policy")
        out[p.mode] = fixed_run(series,base.model,p,reference=base,**kwargs)
    return out


def _excess(run, start, end):
    """Supremum on a half-open interval. The right limit uses the old COP and cap."""
    if start>=end or run.end_us<end:
        return None,None,None
    high, at, first = 0.,None,None
    for p,l,r in run.pieces(start,end):
        require(p.cap is not None, "missing active electric cap")
        x = p.q(l)/p.cop - p.cap
        y = p.q(r)/p.cop - p.cap
        if first is None and max(x,y)>EPS_P:
            if x>EPS_P:
                first = l/SECOND
            else:
                first = l/SECOND+(EPS_P-x)*p.cop/p.rate
        if max(x,y)>high:
            high = max(x,y)
            if y<=x:
                at = l/SECOND
            else:
                knee = p.cycle/SECOND+abs(p.target-p.initial)/p.rate
                at = min(r/SECOND,knee)
    return high,at,first


def response_metrics(run, grace_s=(0,2,5,10)):
    """Return raw tests and safety-qualified judgements from one unchanged full command."""
    base = run.baseline
    require(base is not None and run.policy.reduce_fraction is not None, "require paired relative limit")
    _, b, c = run.policy.edges()
    model = run.model
    limit = min(base.end_us,run.end_us)
    complete = base.complete and run.complete
    event_complete = limit>=c
    bmean = shed = reduction = onset = delta = endT = actual = allowed = None
    if limit > b:
        first = run.parts[bisect_right(run.ends,b)]
        onset = max(0.,first.q(b)/first.cop-first.cap)
    if event_complete:
        ea,ex = base.energy(b,c),run.energy(b,c)
        bmean,actual = (v*3600*SECOND/(c-b) for v in (ea,ex))
        allowed = fsum(p.cap*((r-l)/SECOND) for p,l,r in run.pieces(b,c))*SECOND/(c-b)
        require(abs(allowed-bmean*(1-run.policy.reduce_fraction))<=EPS_P,"cap integral")
        shed,reduction = bmean-actual,ea-ex
        endT = run.state_at(c)[0]
    rebound = rebound_t = recovery = None
    held = 0
    hold = micro(model.hold,zero=False)
    for t in range(c,limit-run.H+1,run.H):
        u = t+run.H
        dp = (run.energy(t,u)-base.energy(t,u))*3600*SECOND/run.H
        if rebound is None:
            rebound = 0.
        if dp>rebound:
            rebound,rebound_t = dp,t/SECOND
        if recovery is None:
            dT = run.state_at(u)[0]-base.state_at(u)[0]
            held = held+run.H if abs(dT)<=model.tol_T and abs(dp)<=model.tol_P else 0
            if held>=hold:
                recovery = (u-held-c)/SECOND
    if complete:
        delta = run.energy(0,limit)-base.energy(0,limit)
    else:
        recovery = None
    safe = base.valid and run.valid and recovery is not None
    raw_mean = actual <= allowed+EPS_P if event_complete else None
    reasons = []
    if not complete:
        reasons.append(run.reason or base.reason or "incomplete")
    if not base.valid:
        reasons.append("baseline_invalid")
    if run.first_band_us is not None:
        reasons.append("temperature_band")
    if run.first_jump_us is not None:
        reasons.append("capacity_jump")
    if recovery is None:
        reasons.append("recovery_not_confirmed")
    data = dict(mode=run.policy.mode,dt_s=run.h/SECOND,control_s=run.H/SECOND,
                onset_excess_kW=onset,end_C=endT,
                band_ok=run.first_band_us is None if run.parts else None,
                recovery_s=recovery,rebound5_kW=rebound if run.H==5*SECOND else None,
                base_mean_kW=bmean,mean_shed_kW=shed,event_reduction_kWh=reduction,
                day_delta_kWh=delta,mean_ok=bool(safe and raw_mean))
    detail = {}
    for g in grace_s:
        start = b+micro(g,"allowed response")
        k = f"{g:g}s"
        excess,tmax,first = _excess(run,start,c)
        raw = None if excess is None else excess<=EPS_P
        data["max_excess_"+k+"_kW"] = excess
        data["ok_"+k] = bool(safe and raw)
        detail["raw_ok_"+k] = raw
        detail["peak_at_"+k+"_s"] = tmax
        detail["first_miss_"+k+"_s"] = first
    data.update(detail,raw_mean_ok=raw_mean,actual_mean_kW=actual,allowed_mean_kW=allowed,
                mean_margin_kW=None if not event_complete else allowed-actual,
                base_valid=base.valid,complete=complete,data_complete=run.series.status=="ok",
                event_complete=event_complete,gate_ok=safe,gate_reason="|".join(reasons),
                recovered=recovery is not None,control_rebound_kW=rebound,rebound_t_s=rebound_t,
                recovery_confirmed_s=None if recovery is None else recovery+model.hold,
                T_min_C=min((min(p.T0,p.T1) for p in run.parts),default=None),
                T_max_C=max((max(p.T0,p.T1) for p in run.parts),default=None),
                first_band_s=None if run.first_band_us is None else run.first_band_us/SECOND,
                first_jump_s=None if run.first_jump_us is None else run.first_jump_us/SECOND,
                valid_s=run.end_us/SECOND,period_s=run.series.period_us/SECOND,
                known_cool_kWh=run.energy(0,run.end_us) if run.parts else None,
                E_cool_kWh=run.energy(0,run.end_us) if run.complete else None,
                formal=False)
    return data
