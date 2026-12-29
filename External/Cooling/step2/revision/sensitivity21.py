"""Full-year physical perturbations with real status and raw event logs. No target fitting."""
from pathlib import Path
from copy import deepcopy
from math import fsum
from years21 import Config, step, read, table, save, load_year
from datetime import timedelta
import sys

def run(root,policy):
    out=root/"sensitivity"/policy
    out.mkdir(parents=True)
    spec,drivers=load_year(root/"qa_year")
    scenarios=[("B_nominal",spec),("C_nominal",read("data/C.json"))]
    for name,levels in dict(epsilon_net=(.63,.77),dp_eq_Pa=(432,528),eta_eq=(.54,.66),
                            Vmax_m3_s=(81,99),rho_kg_m3=(1.1,1.3),cp_J_kgK=(990,1020),
                            half_band_K=(0,2),entry_margin_K=(0,1,3)).items():
        for value in levels:
            s=deepcopy(spec)
            if name in ("half_band_K","entry_margin_K"):
                which="fixed" if name=="half_band_K" else policy
                s["strategies"][which][name]=value
            else:
                s["fc"][name]=value
            scenarios.append((name+"="+str(value),s))
    rows,events,stops=[],[],[]
    for label,config in scenarios:
        c=Config(config,policy)
        state=None
        energy,thermal,valid,fc,changes,safety,deficit=[],[],[],[],[],[],[]
        stop=None
        for i,x in enumerate(drivers):
            y=step(state,x,{},3600,c)
            state=y["next_state"]
            energy.append(y["known_cool_kWh"])
            thermal.append(y["Q_FC_kWh"]+y["Q_DX_kWh"])
            valid.append(y["valid_s"])
            fc.append(y["FC_s"])
            deficit.append(y["shortfall_kWh"])
            for a in y["segments"]:
                if a["switched"] or a["protection"]:
                    t=i*3600+a["start_s"]
                    events.append(dict(label=label,policy=policy,time_s=t,
                        time=(c.t0+timedelta(seconds=t)).isoformat(),**a))
                    if a["switched"]:changes.append(t)
                    if a["protection"]:safety.append(t)
            if not y["complete"]:
                stop=y["reason"]
                stops.append(dict(case=label,policy=policy,start=x["start"],valid_s=y["valid_s"],
                                  reason=stop,detail=y.get("failure")))
                break
        coverage=fsum(valid)
        times=[0]+changes+[coverage]
        dwell=[b-a for a,b in zip(times,times[1:])]
        rows.append(dict(label=label,policy=policy,K=c.K,a=c.a,h=c.h,H=c.H,config_hash=c.uid,
             complete=not stop,valid_h=coverage/3600,gap_h=8760-coverage/3600,reason=stop,
             known_kWh=fsum(energy),annual_kWh=None if stop else fsum(energy),
             net_kWhth=fsum(thermal) if not stop else None,FC_h=fsum(fc)/3600,switches=len(changes),
             protective=len(safety),shortest_s=min(dwell),shortfall_kWh=fsum(deficit),
             **{"reverse_"+str(m)+"min":sum(d<=60*m for d in dwell[1:-1]) for m in (5,15,60)}))
    save(out/"gaps.json",stops)
    table(out/"cases.csv",rows)
    table(out/"events.csv",events)
    print(policy,len(rows),len(stops))

if __name__=="__main__":
    run(Path(sys.argv[1]),sys.argv[2])
