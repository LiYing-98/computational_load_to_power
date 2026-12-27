"""Read a frozen IT export without importing or rerunning upstream code. Never writes in place."""
import argparse
import math
from pathlib import Path

from cooling import Model, align, load_csv, load_json, simulate, summarize, windows
from cooling.batch import ROOT, load_case
from cooling.export import table, fresh, save
from cooling.inputs import digest, elapsed, stamp, micro, empty
from cooling.physics import require


def attach(it_rows, weather, clock, config):
    """Fill only cooling_kW and append local indicators. Keep every input row, even after a gap."""
    series = align(it_rows, weather, **clock)
    run = simulate(series,config)
    mapped = {(elapsed(stamp(w["start"]),series.origin),micro(w["duration_s"])):w for w in windows(run)}
    results = []
    for x in it_rows:
        require(empty(x.get("cooling_kW")), "cooling_kW already populated")
        k = (elapsed(stamp(x["start"]),series.origin),micro(x["duration_s"]))
        w = mapped.get(k)
        added = dict(cooling_kWh=None, P_pair_kW=None, E_pair_kWh=None,
                     T_min_C=None, T_max_C=None, T_end_C=None, cooling_formal=False,
                     cooling_status=run.status, cooling_reason=run.reason)
        require(not any(name in x for name in added), "prior cooling interface fields")
        result = dict(x,cooling_kW=None)
        if w is not None:
            result["cooling_kW"] = w["P_cool_kW"]
            added.update(cooling_kWh=w["E_cool_kWh"],P_pair_kW=w["P_pair_kW"],E_pair_kWh=w["E_pair_kWh"],
                         T_min_C=w["T_min_C"],T_max_C=w["T_max_C"],T_end_C=w["T_end_C"],
                         cooling_status="scenario" if w["in_band"] else "out_of_band",cooling_reason="")
        elif k[0] > run.end_us:
            added.update(cooling_status="stopped",cooling_reason="no independent thermal restart state")
        results.append(dict(result,**added))
    return results,summarize(run)


def verify_local(it_folder, folder):
    src = Path(it_folder)
    data = src/"revision/run_01/after_02/original/results"
    check = load_json(ROOT/"review/upstream.json")
    expected = check["upstream_local_sha256"]
    for path in (data/"demo.csv",data/"v02_model_it.csv",data/"v02_gap_it.csv",src/"external.py",src/"batch.py",ROOT/"data/it_day.csv"):
        require(digest(path)==expected[path.name],f"frozen input differs: {path.name}")
    projection = load_csv(ROOT/"data/it_day.csv")
    original = load_csv(data/"demo.csv")
    require(len(original)==len(projection)==96 and all(x[k]==y[k] for x,y in zip(original,projection)
            for k in check["frozen_columns"]), "IT projection differs")
    site, cfg, _, info = load_case(template="demo")
    weather = load_csv(ROOT/"data/weather.csv")
    projected,equilibrium=attach(load_csv(ROOT/"data/it_day.csv"),weather,info["clock"],cfg)
    dest=fresh(folder)
    comparison={}
    for name in ["demo","v02_model_it","v02_gap_it"]:
        file=data/(name+".csv")
        inputs=load_csv(file)
        gap = name=="v02_gap_it"
        # Explicitly define a distinct weather scenario for the gap demonstration.
        clock = dict(info["clock"],series="gap" if gap else "day")
        met = [dict(w,series="gap") for w in weather] if gap else weather
        if gap:
            table(dest/"synthetic_gap_weather.csv",met)
        results, summary = attach(inputs,met,clock,cfg)
        path=dest/(name+"_cooling.csv")
        table(path,results)
        back=load_csv(path)
        keep=[k for k in inputs[0] if k!="cooling_kW"]
        require(len(inputs)==len(back)==96 and all(x[k]==y[k] for x,y in zip(inputs,back)
                for k in keep), "IT roundtrip mismatch")
        usable=[(i,r) for i,r in enumerate(back) if r["cooling_kW"]]
        require(len(usable)==(40 if gap else 96), "unexpected coverage")
        dc=max(abs(float(x["cooling_kW"])-projected[i]["cooling_kW"]) for i,x in usable)
        dp=max(abs(float(x["P_pair_kW"])-projected[i]["P_pair_kW"]) for i,x in usable)
        require(max(dc,dp)<=1e-6, "local effective inputs changed")
        if gap:
            require(summary["status"]=="incomplete" and summary["E_pair_kWh"] is None and
                    summary["valid_s"]==36000 and all(not r["cooling_kW"] for r in back[40:]),"cross-gap")
        else:
            require(summary["complete"], "incomplete comparison")
        if name.startswith("v02"):
            require(all(not r[k] for r in back for k in ("supply_loss_kW","other_aux_kW","center_kW")),
                    "populated unrelated prediction ports")
        comparison[name]=dict(input_sha256=digest(file),unchanged_columns=len(keep),
            output_sha256=digest(path),calculated_windows=len(usable),max_abs_cooling_diff_kW=dc,
            max_abs_pair_diff_kW=dp,summary=summary)
    save(dest/"connection.json",dict(frozen_version=check["it_version"],reference=equilibrium,
         projection_cells=len(projection)*len(check["frozen_columns"]),
         gap_weather="new synthetic gap scenario, same values and times as the day scenario",
         primary=association(src),sources=comparison,formal=False,passed=True))
    print("Local link verified", {k:v["calculated_windows"] for k,v in comparison.items()})


def association(src):
    a=load_json(src/"revision/run_01/after_02/summary.json")
    require(a["result"]=="PASS" and a["module_version"]=="1.0.1","upstream status")
    return dict(version=a["module_version"],checks=a["passed"],batch="after_02")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",required=True,type=Path)
    cli.add_argument("--it-root",type=Path,default=ROOT.parents[2]/"IT/step1")
    args=cli.parse_args()
    verify_local(args.it_root,args.out)
