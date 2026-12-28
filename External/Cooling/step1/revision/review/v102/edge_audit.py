"""Audit public discrete trajectories. Rebuild intersections and expected values from raw flows.

Inputs are the selected model root and its demo files. No saved outputs or external
oracle tables are loaded. The requested destination must not already exist.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import sys
from copy import deepcopy
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

U = 1_000_000
EPS = 1e-6


def us(seconds):
    n = Decimal(str(seconds)) * U
    if n != int(n):
        raise ValueError("Non-integral microsecond")
    return int(n)


def equal(observed, expected, name):
    if type(expected) in (float, int):
        ok = type(observed) in (float, int) and abs(expected - observed) <= EPS
    else:
        ok = type(observed) == type(expected) and observed == expected
    if not ok:
        raise AssertionError(f"{name}: got {observed}, expected {expected}")


def clock(observed_s, expected_us, name):
    if (None if observed_s is None else us(observed_s)) != expected_us:
        raise AssertionError(f"{name}: got {observed_s}s, expected {expected_us} us")


def save(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def digest(path):
    with path.open("rb") as fin:
        return hashlib.file_digest(fin, "sha256").hexdigest()


def temp(tick, point, t):
    if t == tick.right:
        return point.T1_C
    return point.T0_C + (point.T1_C - point.T0_C) * ((t - tick.left) / (tick.right - tick.left))


def common(ref, run, until, cuts=()):
    """Two independent cursors. Each original row is a zero-order hold on flows."""
    i = j = t = 0
    marks = iter(sorted({u for u in cuts if 0 < u < until} | {until}))
    mark = next(marks)
    while t < until:
        a, b = ref.grid.ticks[i], run.grid.ticks[j]
        end = min(a.right, b.right, mark)
        if not (a.left <= t < end and b.left <= t):
            raise AssertionError("Noncontiguous trajectory")
        yield t, end, a, ref.points[i], b, run.points[j]
        if end == a.right:
            i += 1
        if end == b.right:
            j += 1
        if end == mark:
            mark = next(marks, None)
        t = end


def prefix(ref, run, end, label):
    """Match every common interval, including both endpoints and running integrals."""
    if end > min(ref.end_us, run.end_us):
        raise AssertionError("Incomplete prefix " + label)
    peaks = [0.] * 7
    n, de, dq = 0, 0., 0.
    for l, h, at, a, bt, b in common(ref, run, end):
        n += 1
        dp = b.P_cool_kW - a.P_cool_kW
        dh = b.Q_cool_kW - a.Q_cool_kW
        de += dp * ((h - l) / U / 3600)
        dq += dh * ((h - l) / U / 3600)
        values = (dp, dh, b.Q_load_kW - a.Q_load_kW, temp(bt,b,l) - temp(at,a,l),
                  temp(bt,b,h) - temp(at,a,h), de, dq)
        peaks = [max(peak, abs(v)) for peak, v in zip(peaks, values)]
    names = "P_kW Q_kWth load_kWth T0_K T1_K cumulative_kWh cumulative_kWhth".split()
    for key, v in zip(names, peaks):
        equal(v, 0., label + " " + key)
    return dict(comparison=label, through_us=end, intervals=n, **dict(zip(names, peaks)))


def physical(run, cfg):
    """Check zone energy, kW conversion, boundary, and variation budget per parent tick."""
    r, m, c = cfg["room"], cfg["mass"], cfg["control"]
    equal(m["mode"], "C1", "mass model")
    heat_cap = r["rho_kg_m3"] * r["air_volume_m3"] * r["cp_kJ_kgK"] * m["k_C"]
    prev, cursor, prev_q = c["initial_C"], 0, None
    peak = max_used = max_excess = used = 0.
    energy, heat, net, small = [], [], [], []
    grid = run.grid.parent or run.grid
    k = 0
    for t, row in run.pairs():
        if t.left == grid.ticks[k].right:
            k += 1
            used = 0.
        parent = grid.ticks[k]
        if not (parent.left <= t.left == cursor < t.right <= parent.right):
            raise AssertionError("Invalid parent step")
        dt = (t.right - t.left) / U
        cursor = t.right
        equal(row.T0_C, prev, "state carry")
        equal(row.C_kJ_K, heat_cap, "heat capacity")
        equal(row.Q_it_kW, t.span.it * r["it_heat_fraction"], "IT heat")
        load = math.fsum((row.Q_it_kW, row.Q_env_kW, row.Q_solar_kW,
                          row.Q_air_kW, row.Q_light_kW, row.Q_other_kW))
        equal(row.Q_load_kW, load, "load")
        equal(row.P_cool_kW, row.Q_cool_kW / row.cop, "COP")
        equal(row.P_pair_kW, t.span.it + row.P_cool_kW, "AC input")
        if prev_q is None:
            equal(c["q_initial"], "balanced", "initialization")
            prev_q = min(t.forcing.available_kW, max(0., load))
        if c["ramp_kWth_s"] is not None:
            used += abs(row.Q_cool_kW - prev_q)
            limit = c["ramp_kWth_s"] * (parent.right - parent.left) / U
            max_used = max(max_used, used)
            max_excess = max(max_excess, used - limit)
        equal(row.forced_jump, False, "no capacity drop in these probes")
        diff = (load - row.Q_cool_kW) * dt
        residual = heat_cap * (row.T1_C - prev) - diff
        equal(residual, 0., "segment heat residual kJ")
        peak = max(peak, abs(residual))
        prev, prev_q = row.T1_C, row.Q_cool_kW
        energy.append(row.P_cool_kW * dt)
        small.append((row.P_cool_kW + t.span.it) * dt)
        heat.append(row.Q_cool_kW * dt)
        net.append(diff)
    equal(max_excess, 0., "repeated ramp allowance kWth")
    closure = heat_cap * (prev - c["initial_C"]) - math.fsum(net)
    equal(closure, 0., "trajectory heat residual kJ")
    return dict(steps=len(net), until_us=cursor, known_cool_kWh=math.fsum(energy)/3600,
                known_pair_kWh=math.fsum(small)/3600, removed_kWhth=math.fsum(heat)/3600,
                peak_heat_residual_kJ=peak, heat_closure_kJ=closure,
                max_parent_variation_kWth=max_used if c["ramp_kWth_s"] is not None else None,
                excess_kWth=max_excess if c["ramp_kWth_s"] is not None else None)


def in_band(T0, T1, limits):
    return limits[0] - EPS <= min(T0, T1) <= max(T0, T1) <= limits[1] + EPS


def cause(cfg, a, ao, ae, b, bo, be, cap, sign):
    band = cfg["control"]["scenario_band_C"]
    domain = cfg["plant"]["room_domain_C"]
    if not in_band(ao, ae, band) or a.forced_jump:
        return "baseline_invalid"
    if not domain[0] <= be <= domain[1]:
        return "COP_domain"
    if not in_band(bo, be, band):
        return "temperature_band"
    if b.forced_jump:
        return "capacity_jump"
    if cap is not None and b.P_cool_kW - cap > EPS:
        return "ramp_cap_conflict"
    if sign and sign * (b.P_cool_kW - a.P_cool_kW) <= EPS:
        return "no_sustained_uplift" if sign > 0 else "no_sustained_shed"
    return ""


HEADER = """case path start_us end_us phase it_kW A_heat_kWth A_P_kW A_T0_C A_T1_C
heat_kWth P_kW T0_C T1_C load_kWth cop set_C cap_kW cap_active ramp_limited
A_cum_kWhth A_cum_kWh cum_kWhth cum_kWh heat_residual_kJ limit""".split()


def derive(key, path, base, run, policy, cfg, planned_release, writer):
    """Expected outcomes come from rows only. Do not call the model's decision helpers."""
    c = cfg["control"]
    prep, start, end = map(us, (policy.pre_start_s, policy.event_start_s, policy.event_end_s))
    horizon = base.grid.series.period_us
    finish = min(base.end_us, run.end_us)
    full = finish == horizon
    sums = {name: [] for name in ("prior", "pre", "event", "post")}
    held = count = event_us = 0
    first = wait = None
    au = av = bu = bv = 0.
    delivered = []
    for l, h, at, a, bt, b in common(base, run, finish, [prep,start,end,planned_release]):
        dt = (h-l) / U
        count += 1
        ao, ae = temp(at, a, l), temp(at, a, h)
        bo, be = temp(bt, b, l), temp(bt, b, h)
        dp = b.P_cool_kW - a.P_cool_kW
        phase = "post" if l >= planned_release else "event" if l >= start else "pre" if l >= prep else "prior"
        sums[phase].append(dp * dt)
        sign, cap = None, None
        target = c["normal_target_C"]
        if phase == "event":
            event_us += h - l
            cap = policy.cap_kW
            if policy.reduce_fraction is not None:
                cap = (1 - policy.reduce_fraction) * a.P_cool_kW
            if policy.direction:
                sign = 1 if policy.direction == "up" else -1
                delivered.append(sign * dp)
            if policy.event_target_C is not None:
                target = policy.event_target_C
        elif phase == "pre" and policy.pre_target_C is not None:
            target = policy.pre_target_C
        elif phase == "post" and wait is None:
            if abs(dp) <= c["recovery_tol_kWe"] and abs(be-ae) <= c["recovery_tol_K"]:
                held += h - l
                if held >= us(c["hold_s"]):
                    wait = h - held - planned_release
            else:
                held = 0
        equal(b.set_C, target, key + " target")
        equal(b.cap_kW, cap, key + " active interval cap")
        reason = cause(cfg, a, ao, ae, b, bo, be, cap, sign)
        if reason and first is None:
            first = (l,h,reason)
        au += a.Q_cool_kW * dt / 3600
        av += a.P_cool_kW * dt / 3600
        bu += b.Q_cool_kW * dt / 3600
        bv += b.P_cool_kW * dt / 3600
        closure = (be-bo)*b.C_kJ_K - dt*(b.Q_load_kW-b.Q_cool_kW)
        equal(closure, 0., key + " common segment thermal residual kJ")
        writer.writerow((key,path,l,h,phase,at.span.it,a.Q_cool_kW,a.P_cool_kW,ao,ae,
                         b.Q_cool_kW,b.P_cool_kW,bo,be,b.Q_load_kW,b.cop,b.set_C,cap,b.cap_active,
                         b.ramp_limited,au,av,bu,bv,closure,reason))
    if not full:
        wait = None
    if event_us != max(0, min(planned_release,finish)-start):
        raise AssertionError(key + " interval coverage")
    energies = {k: math.fsum(v)/3600 for k, v in sums.items()}
    de = math.fsum(row.P_cool_kW*((t.right-t.left)/U) for t,row in run.pairs())/3600
    da = math.fsum(row.P_cool_kW*((t.right-t.left)/U) for t,row in base.pairs())/3600
    if full:
        residual = de - da - math.fsum(energies[k] for k in ("pre", "event", "post"))
        equal(residual, 0., key + " electrical closure kWh")
        equal(energies["prior"], 0., key + " prehistory kWh")
    if first and first[0] < end:
        bound = max(0, first[0] - start)
    else:
        bound = max(0,min(end,finish)-start)
    feasible = first is None and full and wait is not None and event_us == end-start
    return dict(common_steps=count, first=first, complete=full, feasible=feasible if policy.direction else None,
                confirmed_recovery_wait_us=wait, applied_us=event_us,
                duration_bound_us=bound if policy.direction else None,
                actual_release_us=planned_release if finish>=planned_release else None,
                min_qualified_kW=min(delivered) if feasible and delivered else None,
                prefix_deltas_kWh=energies, cycle_delta_kWh=de-da if full else None,
                closure_kWh=residual if full else None)


def compare_result(api, run, z, x, release, path):
    strict = path == "strict"
    # No directional promise is inferred from an absolute cap alone.
    if run.policy.direction:
        equal(z["feasible"], x["feasible"], "feasible")
    equal(z["recovered"], x["confirmed_recovery_wait_us"] is not None, "recovered")
    clock(z["recovery_s"], x["confirmed_recovery_wait_us"], "recovery time")
    equal(z["stop_reason"], run.reason, "stop reason")
    clock(z["stop_s"], None if x["complete"] else x["physical"]["until_us"], "summary stop")
    if x["first"]:
        left, right, reason = x["first"]
        equal(z["first_limit"], reason, "first limit")
        clock(z["failure_s"], left, "failure time")
        if run.failure_us != left or run.first_limit != reason:
            raise AssertionError("First raw event and its timestamp must match")
    elif x["feasible"]:
        equal(z["first_limit"], "", "unexpected failure")
        equal(z["failure_s"], None, "unexpected failure time")
    q = x["min_qualified_kW"]
    if strict:
        equal(z["qualified_min_kW"], q, "strict capacity")
        clock(z["duration_bound_s"], x["duration_bound_us"], "duration bound")
        clock(z["release_s"], release, "strict release")
        if run.release_us != release:
            raise AssertionError("Unexpected strict release marker")
    elif run.policy.direction:
        equal(z["qualified_shed_kW"], q if run.policy.direction == "down" else None,
              "main shedding")
    if x["complete"]:
        d = x["prefix_deltas_kWh"]
        equal(z["pre_delta_kWh"], d["pre"], "pre energy")
        equal(z["recovery_delta_kWh"], d["post"], "post energy")
        if strict:
            equal(z["actual_event_delta_kWh"], d["event"], "strict event")
            if z["recovered"]:
                equal(z["cycle_delta_kWh"], x["cycle_delta_kWh"], "strict cycle")
        else:
            equal(z["event_reduction_kWh"], -d["event"], "event reduction")
            equal(z["day_delta_kWh"], x["cycle_delta_kWh"], "main cycle")
            equal(z["closure_kWh"], x["closure_kWh"], "closure")
    else:
        equal(z["cycle_delta_kWh" if strict else "day_delta_kWh"], None, "partial cycle")
        if not strict:
            equal(z["E_cool_kWh"], None, "unknown full-period energy")
    obs = api.summarize(run)
    equal(obs["known_cool_kWh"], x["physical"]["known_cool_kWh"], "prefix energy")
    equal(obs["known_pair_kWh"], x["physical"]["known_pair_kWh"], "prefix subtotal")
    clock(obs["first_stop_s"], None if x["complete"] else x["physical"]["until_us"], "stop")
    return dict(expected=x, observed=z, stop_s=obs["first_stop_s"])


def synth(api, pairs):
    t = 0
    rows = []
    for duration, kw in pairs:
        rows.append(dict(start_s=t, duration_s=duration, it_kW=kw, available_kW=800,
                         T_out_C=35, solar_W_m2=0, evidence="synthetic_scenario"))
        t += duration
    return api.declared_total(rows, site="probe", series="step", start="2026-01-01T00:00:00+08:00",
                              duration_s=t, boundary="site_IT_AC_input",
                              complete=True, evidence="synthetic_scenario")


def scenarios(api):
    P = api.Policy

    def limit(t, end, fraction=.1):
        return P("B", t, t, end, reduce_fraction=fraction, direction="down")

    for t in (50400,50400.1,50401):
        yield f"demo_{t}", "demo", limit(t,t+900)
    for t in (60,61,65):
        yield f"start_{t}", "step", limit(t,t+900)
    for d in (3,5):
        yield f"zero_{d}", "step", limit(60,60+d,0)
        yield f"five_{d}", "step", limit(60,60+d,.05)
    for d in (3,60):
        yield f"neutral_PRE_{d}", "step", P("PRE",61,61,61+d, event_target_C=24,direction="up")
    for t in (61.2,121.2):
        for end in (t+2.5, int(t)+4):
            yield f"inside_{t}_{end}", "step", limit(t,end,.05)
    yield "high_free", "step", P("high",61.2,61.2,63.7,cap_kW=1000)
    yield "high_down", "step", P("high",61.2,61.2,63.7,cap_kW=1000,direction="down")
    for t in (121.2,125):
        yield f"preC_{t}", "step", P("C",80.2,t,t+60,pre_target_C=23.5,
                                       reduce_fraction=.05,direction="down")
    yield "first_failure", "constant", limit(500,1000,1.)


def run_probes(api, out, sources, writer):
    cases, checks, histories, candidate, singles = {}, [], {}, {}, {}
    n_rows = 0
    for key, kind, p in scenarios(api):
        series, cfg = sources[kind]
        end = us(p.event_end_s)
        observed = api.paired(series,cfg,[p],extra_cuts_s=(60.1,61.2,62.1,63.6,64.5))
        a, b = observed["A"], observed[p.mode]
        case = dict(input=kind, policy=asdict(p), reference=physical(a,cfg))
        r = None
        for path in (("main","strict") if p.direction else ("main",)):
            if path == "main":
                run, release = b, end
                z = api.metrics(a,b,p)
            else:
                run, z = api.replay(a,p)
                first = case["main"]["expected"]["first"]
                release = first[1] if first and first[0]<end else end
                r = run
                checks.append(prefix(b, r, min(release,b.end_us), key+" main/strict"))
                if kind == "step":
                    candidate[key] = p
                    singles[key] = z
            x = derive(key,path,a,run,p,cfg,release,writer)
            x["physical"] = physical(run,cfg)
            n_rows += x["common_steps"]
            case[path] = compare_result(api,run,z,x,release,path)
            no_change = key.startswith(("zero_","neutral_PRE_","high_"))
            through = run.end_us if no_change else us(p.pre_start_s)
            checks.append(prefix(a,run,through,key+" "+path+"/A"))
            if p.direction and no_change:
                equal(x["feasible"],False,key)
                if x["duration_bound_us"] != 0:
                    raise AssertionError("A null action has no guaranteed delivery")
            if key == "five_5":
                # Q0 = steady sensible load, ΔQ = 30 × 5, COP = 4 at the rated point.
                equal(x["min_qualified_kW"],.05*(500+11*(.85+.335)+4+150)/4,key)
            if key == "first_failure":
                if x["first"] != (615*U,620*U,"temperature_band"):
                    raise AssertionError("Unexpected first event")
                if path == "main":
                    clock(case[path]["stop_s"],855*U,"COP stop")
                    if "COP" not in run.reason or run.points[-1].end_in_domain:
                        raise AssertionError("No domain exit at the end of the main path")
                elif run.release_us != 620*U or x["duration_bound_us"] != 115*U:
                    raise AssertionError("The first failed step does not count as delivery")
        if p.direction:
            equal(case["main"]["expected"]["feasible"],case["strict"]["expected"]["feasible"],
                  "agreement on eligibility")
        cases[key] = case
        if kind == "step":
            histories[key] = (b,r)
    for left, right, through in [
        ("five_3","five_5",63), ("zero_3","zero_5",63),
        ("inside_61.2_63.7","inside_61.2_65",63.7),
        ("inside_121.2_123.7","inside_121.2_125",123.7),
        ("preC_121.2","preC_125",121.2), ("neutral_PRE_3","neutral_PRE_60",64)
    ]:
        for i,path in enumerate(("main","strict")):
            checks.append(prefix(histories[left][i],histories[right][i],us(through),
                                 f"{left}/{right} {path}"))
    names = ["zero_3","high_down","neutral_PRE_3","five_5","inside_61.2_63.7","start_61"]
    orders = [names,names[::-1],names[2:]+names[:2]]
    # Reuse a baseline without declared observation cuts.
    base = api.paired(*sources["step"],[])["A"]
    batches = []
    for keys in orders:
        rows = api.evaluate_flex(base,[candidate[k] for k in keys])
        if len(rows)!=len(keys) or dict(zip(keys,rows))!={k:singles[k] for k in keys}:
            raise AssertionError("Mixed candidates depend on order or extra observations")
        batches.append(dict(order=keys, matches_single=True))
    try:
        api.evaluate_flex(base,[api.Policy("B",60,60,65,reduce_fraction=1.01,direction="down")])
    except ValueError as exc:
        invalid = str(exc)
    else:
        raise AssertionError("Invalid input was accepted")
    save(out/"batch.json",dict(single={k:singles[k] for k in names},orders=batches,invalid=invalid))
    save(out/"cases.json",cases)
    with (out/"prefix.csv").open("x", encoding="utf-8",newline="") as stream:
        table = csv.DictWriter(stream,fieldnames=checks[0].keys(),lineterminator="\n")
        table.writeheader()
        table.writerows(checks)
    return cases, checks, n_rows


def protective_cases(api, cfg, meta, root):
    """An incomplete clock, an unsafe A, and insufficient recovery time are distinct."""
    demo_it = api.load_csv(root/cfg["it"])
    gap = api.align(demo_it, api.load_csv(root/cfg["weather"])[:1], **meta["clock"])
    hot = deepcopy(cfg)
    hot["control"]["initial_C"] = 26.1
    rows = {}
    for name, series, params in (("missing", gap, cfg),
                                 ("unsafe_A", synth(api,[(900,500)]), hot),
                                 ("too_short", synth(api,[(65,500)]), cfg)):
        p = api.Policy("B",60,60,65,reduce_fraction=.05,direction="down")
        pair = api.paired(series, params, [p])
        main = api.metrics(pair["A"],pair["B"],p)
        playback, strict = api.replay(pair["A"],p)
        rows[name] = dict(main=main,strict=strict)
        for z, field in ((main,"qualified_shed_kW"),(strict,"qualified_min_kW")):
            equal(z[field],None,name)
            equal(z["feasible"],False,name)
            if name == "missing":
                equal(z["data_complete"],False,name)
                clock(z["failure_s"],900*U,name)
                clock(z["stop_s"],900*U,name)
                equal(z["cycle_delta_kWh" if z is strict else "day_delta_kWh"],None,name)
                if not z["stop_reason"]:
                    raise AssertionError("Missing stop diagnostic")
            elif name == "unsafe_A":
                equal(z["baseline_valid"],False,name)
                equal(z["first_limit"],"baseline_invalid",name)
                clock(z["failure_s"],0,name)
            else:
                equal(z["recovered"],False,name)
                equal(z.get("reason", z.get("status")),"unrecovered",name)
        if name=="missing":
            for run in (pair["B"],playback):
                bill=api.summarize(run)
                equal(bill["E_cool_kWh"],None,name)
                clock(bill["valid_s"],900*U,name)
                equal(bill["known_cool_kWh"],physical(run,cfg)["known_cool_kWh"],name)
    return rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root",required=True,type=Path)
    cli.add_argument("--out",required=True,type=Path)
    args = cli.parse_args()
    root, out = args.root.resolve(), args.out.resolve()
    sys.path.insert(0,str(root))
    import cooling
    from cooling.batch import load_case
    if Path(cooling.__file__).resolve() != root/"cooling"/"__init__.py":
        raise RuntimeError("Loaded the wrong model")
    day, cfg, _, meta = load_case(template="demo")
    no_ramp = deepcopy(cfg)
    no_ramp["control"]["ramp_kWth_s"] = None
    sources = {"demo": (day,cfg), "step": (synth(cooling,[(60,500),(3600,700)]),cfg),
               "constant": (synth(cooling,[(3940,500)]),no_ramp)}
    out.mkdir(parents=True,exist_ok=False)
    save(out/"inputs.json",dict(demo=meta,step=[asdict(s) for s in sources["step"][0].spans],
         constant=[asdict(s) for s in sources["constant"][0].spans],constant_ramp=None))
    with gzip.GzipFile(filename=str(out/"segments.csv.gz"),mode="xb",mtime=0,compresslevel=5) as gz:
        with io.TextIOWrapper(gz,encoding="utf-8",newline="") as stream:
            writer = csv.writer(stream,lineterminator="\n")
            writer.writerow(HEADER)
            cases, checks, count = run_probes(cooling,out,sources,writer)
    save(out/"protection.json",protective_cases(cooling,cfg,meta,root))
    paths = [case[k]["expected"] for case in cases.values() for k in ("main","strict") if k in case]
    summary = dict(version=cooling.__version__,formal=False,passed=True,absolute_tolerance=EPS,
                   cases=len(cases),trajectories=len(paths),segments=count,
                   protective_cases=3,batch_permutations=3,batch_keys=6,
                   prefix_checks=len(checks),prefix_intervals=sum(r["intervals"] for r in checks),
                   prefix_maxima={k:max(r[k] for r in checks) for k in list(checks[0])[3:]},
                   max_closure_kWh=max(abs(x["closure_kWh"]) for x in paths if x["complete"]),
                   max_heat_residual_kJ=max(x["physical"]["peak_heat_residual_kJ"] for x in paths),
                   max_heat_closure_kJ=max(abs(x["physical"]["heat_closure_kJ"]) for x in paths),
                   max_parent_ramp_excess_kWth=max(x["physical"]["excess_kWth"] or 0 for x in paths),
                   script_sha256=digest(Path(__file__)),
                   modules={p.name:digest(p) for p in sorted((root/"cooling").glob("*.py"))},
                   evidence={p.name:digest(p) for p in sorted(out.iterdir())})
    save(out/"summary.json",summary)
    print(json.dumps({k:v for k,v in summary.items() if k not in ("modules","evidence")},indent=2))


if __name__ == "__main__":
    main()

