"""Day-scale orchestrator shared by the command line and importable workflow."""
from dataclasses import asdict
from itertools import chain
from math import fsum
from pathlib import Path

from . import __version__
from .engine import paired, simulate, summarize, trace, windows
from .export import fresh, save, table
from .flex import metrics, primary_policies
from .inputs import align, load_csv, load_json, digest, SECOND
from .model import Model, steady
from .physics import only, require

ROOT = Path(__file__).resolve().parents[1]


def load_case(*, template=None, path=None, it_path=None, weather_path=None):
    """No implicit use of the synthetic day. Caller explicitly selects the template or case."""
    require((path is None) != (template is None), "choose one template or case file")
    if template is not None:
        require(template == "demo", "unknown template")
        path = ROOT/"configs/demo.json"
    path = Path(path).resolve()
    case = load_json(path)
    only(case, ("model", "clock", "origin", "notes", "input_root"), "case")
    cfg = case["model"]
    if isinstance(cfg, str):
        cfg = load_json(path.parent/cfg)
    require(cfg["formal"] is False, "planning only")
    require(case.get("origin") and case.get("notes"), "describe parameter sources")
    root = path.parent / case.get("input_root", ".")
    itfile = Path(it_path) if it_path else root / cfg["it"]
    weatherfile = Path(weather_path) if weather_path else root / cfg["weather"]
    schedule = load_json(root / cfg["schedule"])
    series = align(load_csv(itfile), load_csv(weatherfile), **case["clock"])
    metadata = dict(version=__version__, id=cfg["id"], formal=False, clock=case["clock"],
                    origin=case["origin"], notes=case["notes"], input_files={
                    role:dict(name=p.name, sha256=digest(p), overridden=over)
                    for role,p,over in (("IT",itfile,it_path is not None),
                                        ("weather",weatherfile,weather_path is not None))},
                    config=cfg, schedule=schedule)
    return series, cfg, schedule, metadata


def steady_rows(series, model):
    for x in series.spans:
        data = dict(it_kW=x.it, solar_W_m2=x.solar, T_out_C=x.outdoor, T_C=model.target)
        if x.available is not None:
            data["available_kW"] = x.available
        vals = steady(data, model)
        yield dict(slot=x.slot, start=series.timestamp(x.start_us), duration_s=(x.end_us-x.start_us)/SECOND,
                   **{**data, **vals})


def day_checks(runs):
    out = []
    for name, r in runs.items():
        def ev(k):
            return fsum(getattr(p,k)*t.sec for t,p in r.pairs())/3600
        e_it = fsum(t.sec*t.forcing.it_kW for t,p in r.pairs()) / 3600
        ec, ep = ev("P_cool_kW"), ev("P_pair_kW")
        delta = r.grid.model.C * (r.points[-1].T1_C - r.points[0].T0_C)
        q = fsum((p.Q_load_kW-p.Q_cool_kW)*t.sec for t,p in r.pairs())
        scale = fsum((abs(p.Q_load_kW)+abs(p.Q_cool_kW))*t.sec for t,p in r.pairs())
        res = dict(mode=name, E_it_kWh=e_it, E_cool_kWh=ec, E_pair_kWh=ep,
                   pair_res_kWh=ep-e_it-ec, storage_kJ=delta, integrated_net_kJ=q,
                   max_step_res_kJ=max(abs(x.residual_kJ) for x in r.points),
                   sum_res_kJ=fsum(x.residual_kJ for x in r.points), closure_kJ=delta-q,
                   heat_scale_kJ=scale, heat_tol_kJ=max(1e-6, 1e-9 * scale))
        for size in (900, 3600):
            parts = list(windows(r, size))
            require(len(parts) and abs(fsum(w["duration_s"] for w in parts)-r.end_us/SECOND)<1e-6, "duration")
            for col, expected in (("E_cool_kWh",ec), ("E_pair_kWh",ep), ("it_kWh",e_it)):
                diff = fsum(x[col] for x in parts)-expected
                require(abs(diff)<=max(1e-6,1e-9*abs(expected)), "aggregation mismatch")
                res[f"{size}s_{col}_diff"] = diff
        require(abs(res["closure_kJ"])<=res["heat_tol_kJ"] and res["max_step_res_kJ"]<=1e-6
                and abs(res["pair_res_kWh"])<=1e-6, "conservation failure")
        out.append(res)
    return out


def day_outputs(folder, runs, policies, *, compress=False):
    """Write both source-window records and elapsed-hour aggregates."""
    series = runs["A"].grid.series
    meta = {k:summarize(run) for k,run in runs.items()}
    save(folder/"state.json", meta)
    if not all(r.complete for r in runs.values()):
        for k,r in runs.items():
            if r.points:
                table(folder/f"known_{k}.csv", windows(r))
                table(folder/f"known_steps_{k}.csv.gz", trace(r))
        return None
    vals = [metrics(runs["A"], r, policies[0]) for r in runs.values()]
    table(folder/"metrics.csv", vals)
    table(folder/("trace.csv.gz" if compress else "trace.csv"),
          chain.from_iterable(trace(r) for r in runs.values()))
    table(folder/"windows.csv", chain.from_iterable(windows(r) for r in runs.values()))
    table(folder/"hourly.csv", chain.from_iterable(windows(r, 3600) for r in runs.values()))
    table(folder/"conservation.csv", day_checks(runs))
    table(folder/"steady.csv", steady_rows(series, runs["A"].grid.model))
    return vals


def solve_case(folder, series, config, schedule, metadata, *, paired_day=True, compress=False):
    """Batch entry. Existing folders cannot be reused. One-way cooling_kW output only."""
    model = Model(config)
    policies = primary_policies(schedule) if paired_day else []
    runs = paired(series, model, policies) if policies else {"A":simulate(series, model)}
    folder = fresh(folder)
    save(folder/"effective.json",dict(metadata, geometry=model.geometry, C_kJ_K=model.C,
                                       eta=model.curve.eta, available_kW=model.available,
                                       policies=[asdict(p) for p in policies]))
    if policies:
        day_outputs(folder,runs,policies,compress=compress)
    else:
        r = runs["A"]
        save(folder/"state.json", {"A":summarize(r)})
        if r.points:
            tag = "" if r.complete else "known_"
            table(folder/(tag+"windows.csv"), windows(r))
            table(folder/(tag+"trace.csv.gz"), trace(r))
    return runs
