"""Review aids, using only Step2 inputs and previously published R1b segment outputs."""
from pathlib import Path
from argparse import ArgumentParser
from datetime import timedelta
from math import fsum
from copy import deepcopy
from run import load_year, read, readrows, table, save, DATA
from cooling2 import Config, step, simulate, initial, choose
from bridge import batch

def checks(out):
    spec,data=load_year(DATA)
    c=Config(spec)
    x=dict(data[0],duration_s=5,solar_W_m2=0,it_kW=500)
    first,second=[step(None,dict(x,T_out_C=v),{},5,c)["segments"][0] for v in (0,-10)]
    intermediate=second["Q_act_kW"]/first["COP"]
    parts=[intermediate-first["P_cool_kW"],second["P_cool_kW"]-intermediate]
    assert abs(sum(parts)-(second["P_cool_kW"]-first["P_cool_kW"])) < 1e-12
    def at(n):
        return (c.t0+timedelta(seconds=5*n)).isoformat()
    gap=list(simulate([(dict(x,start=at(i),T_out_C=t),{}) for i,t in enumerate([35,None,35])], c))
    assert gap[0]["complete"] and gap[1]["reason"]=="missing_input" and gap[2]["reason"]=="no_restart_state"
    state=initial(c,at(2),24.2,510,"DX",True)
    restored=step(state,dict(x,start=at(2),T_out_C=35),{},5,c)
    stopped=step(None,dict(x,duration_s=900,available_kW=0,T_out_C=35),{},900,c)
    stopped.pop("segments")
    assert stopped["first_out_s"] < stopped["stop_s"]
    low=deepcopy(spec)
    low["fc"]["K_scenario"]=60
    model=Config(low,"capacity")
    selectors=[choose(model,"DX",24,14,r,800) for r in (540,700)]
    save(out/"boundaries.json",dict(winter=dict(at_0=first,at_minus10=second,hold_COP_kW=intermediate,
        delta_load_effect_kW=parts[0],delta_efficiency_effect_kW=parts[1],delta_total_kW=sum(parts)),
        selectors=selectors,gap=gap,independent_synthetic_restart=restored,domain_stop=stopped))
    a,b=(readrows(Path("results")/p/"hourly.csv") for p in ("fixed","capacity"))
    diff=[dict(start=x["start"],T_out_C=x["T_out_C"],it_kW=x["it_kW"],fixed=x["mode_end"],capacity=y["mode_end"],
               E_fixed_kWh=x["E_cool_kWh"],E_capacity_kWh=y["E_cool_kWh"],
               delta_kWh=float(y["E_cool_kWh"])-float(x["E_cool_kWh"]))
          for x,y in zip(a,b) if x["mode_end"]!=y["mode_end"]]
    table(out/"different_hours.csv",diff)
    protected=[]
    state=None
    for x in data:
        y=step(state,x,{},3600,model)
        assert y["complete"]
        state=y["next_state"]
        for a in y["segments"]:
            if a["protection"]:
                protected.append(dict(hour=x["start"],T_out_C=x["T_out_C"],**a))
    assert len(protected)==14
    table(out/"K60_protections.csv",protected)


def r1b(out):
    root=Path("../../../JointPower/step1/revision")
    case=root/"cases/artifact/site"
    site,weather=read(case/"site.json"),readrows(case/"weather.csv")
    ref=readrows(root/"results/run_01/artifact/segments.csv")
    it=[dict(site_id=r["site_id"],start=r["start"],duration_s=r["duration_s"],it_kW=r["it_kW"],
             boundary="site_IT_AC_input",evidence=site["evidence"]) for r in ref]
    spec=read(DATA/"annual_case.json")
    spec.update(site_id=site["site_id"],start=it[0]["start"],end_exclusive=ref[-1]["end"])
    rows=[]
    for policy in ("fixed","capacity"):
        c=Config(spec,policy)
        seed=site["initial"]
        state=initial(c,spec["start"],seed["T_C"],seed["Q_prev_kW"],"DX",True)
        actual=list(batch(site,weather,it,c,spec["end_exclusive"],state=state))
        assert len(actual)==len(ref)
        for (a,_),r in zip(actual,ref):
            assert a["complete"] and a["start"]==r["start"] and a["duration_s"]==float(r["duration_s"])
            rows.append(dict(strategy=policy,start=a["start"],duration_s=a["duration_s"],it_kW=a["it_kW"],
                 T_out_C=a["T_out_C"],source=a["source"],mode=a["mode_end"],cooling_kW=a["cooling_kW"],
                 archived_kW=r["cooling_kW"],delta_kW=a["cooling_kW"]-float(r["cooling_kW"]),
                 delta_T_C=a["T1_C"]-float(r["T_end_C"]),delta_Q=a["Q_cool_kW"]-float(r["Q_cool_kWth"])))
    table(out/"r1b.csv",rows)
    metrics={k:max(abs(x[k]) for x in rows) for k in ("delta_kW","delta_T_C","delta_Q")}
    save(out/"r1b.json",dict(case="artifact",rows_per_strategy=len(ref),seconds=sum(float(r["duration_s"]) for r in ref),
          source="JointPower/step1/revision/results/run_01/artifact/segments.csv",
          max_abs=metrics,within_tolerance=max(metrics.values())<=1e-6))
    print(len(ref),metrics)


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("review"))
    args=p.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    checks(args.out)
    r1b(args.out)
