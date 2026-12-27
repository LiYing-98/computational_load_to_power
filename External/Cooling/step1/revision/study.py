"""Reproduce the synthetic study without any upstream model or audit kit."""
import argparse
import platform
from pathlib import Path

from supplement import supplement
from cooling import __version__
from cooling.batch import ROOT, load_case, solve_case
from cooling.export import save, table
from cooling.flex import primary_policies
from cooling.inputs import load_json, digest
from cooling.physics import require
from experiments import steady_sweeps, perturbations, day_decomposition, transfer, vary
from grid_study import grid_results, save_grid, refine, resolution_comparison


def study(folder):
    series, cfg, schedule, info = load_case(template="demo")
    masses = load_json(ROOT/"examples/mass.json")
    require(series.status == "ok" and cfg["mass"] in masses, "check the demonstration inputs")
    runs = solve_case(folder,series,cfg,schedule,info)
    require(all(r.complete for r in runs.values()),"incomplete day")
    policies = primary_policies(schedule)
    day_decomposition(folder,runs,cfg,policies)
    print("day and hourly balances complete",flush=True)
    steady_sweeps(folder,cfg)
    perturbations(folder,cfg,masses,series,schedule)
    transfer(folder)
    print("geometry, COP, step, inertia and transfer complete",flush=True)
    n_fixed,n_shifted = supplement(folder,series,cfg,schedule)
    coarse, stress = grid_results(series,cfg,schedule,masses,stress=True)
    save_grid(folder,coarse)
    table(folder/"stress_up.csv",stress)
    refine(folder,runs,cfg,schedule)
    fine_cfg = vary(cfg,control=dict(dt_s=cfg["control"]["refine_dt_s"]))
    fine, _ = grid_results(series,fine_cfg,schedule,masses)
    save_grid(folder/"refined",fine)
    resolution_comparison(folder,coarse,fine)
    save(folder/"completed.json",dict(id=cfg["id"],version=__version__,python=platform.python_version(),formal=False,
         response_rows=n_fixed,scenarios_rows=n_shifted,
         inputs_sha256={q.relative_to(ROOT).as_posix():digest(q) for d in ("configs","data","examples")
                        for q in sorted((ROOT/d).glob("*")) if q.suffix in (".csv",".json")},
         trace_steps=sum(len(v.points) for v in runs.values()),flex_rows=len(coarse),
         feasible=sum(x["feasible"] for x in coarse),refined_feasible=sum(x["feasible"] for x in fine),
         field_accuracy_verified=False,sha256={p.relative_to(folder).as_posix():digest(p)
                    for p in sorted(folder.rglob("*")) if p.is_file()}))
    print("Study exports complete. Run the independent audits separately.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=Path,required=True,help="new directory")
    study(ap.parse_args().out)
