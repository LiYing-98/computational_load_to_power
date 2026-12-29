"""Console quick start; a data folder for bridge21, and exact native-phase resume."""
from pathlib import Path
from datetime import timedelta
import sys
from years21 import read,save,table
from interface21 import driver
from bridge21 import map_initial,batch
from cooling21 import Config, step, simulate, initial

def main(out):
    out.mkdir(parents=True)
    cfg=read("examples/selected.json")
    model=Config(cfg,"fixed")
    site=dict(site_id=model.site,thermal_id=model.case,timezone=model.offset,formal=False,conditioned_zones=1)
    records=[(driver(model,i*900,900,T_out_C=to),{}) for i,to in enumerate((35,16,14.99,10))]
    save(out/"single.json",step(None,*records[0],900,model))
    rows=list(simulate(records,model))
    save(out/"end.json",rows[-1]["next_state"])
    print([(y["mode_end"],y["P_cool_kW"]) for y in rows])
    a={"cap_kW":110,"control_mode":"B"}
    part=step(None,driver(model,0,7),a,7,model)
    save(out/"state.json",part["next_state"])
    resumed=step(read(out/"state.json"),driver(model,7,8),a,8,Config(cfg,"fixed"))
    assert step(None,driver(model,0,15),a,15,model)["next_state"]==resumed["next_state"]
    # Registered legacy seed; no implicit default. Use only when the incoming mode is known.
    seed=map_initial(model,dict(site_id=model.site,thermal_id="DX_DAY_V1",
                                 initial=dict(T_C=24.25,Q_prev_kW=24)))
    save(out/"mapped_seed.json",seed)
    missing=step(seed,driver(model,T_out_C=None),{},5,model)
    assert missing["next_state"] is None and missing["E_cool_kWh"] is None
    # Synthetic external state at the next grid boundary, NOT imputed from the missing row.
    restored=initial(model,driver(model,5)["start"],24.2,80,"DX",True)
    after=step(restored,driver(model,5),{},5,model)
    save(out/"gap.json",dict(unknown=missing,external=restored,restart=after))
    (out/"site").mkdir()
    save(out/"site/site.json",site)
    save(out/"annual_case.json",dict(cfg,end_exclusive=driver(model,3600)["start"]))
    table(out/"site/weather.csv",[dict(start=x["start"],duration_s=900,T_out_C=x["T_out_C"],
        solar_W_m2=0,source="demonstration",available_kW=0 if i==1 else 800) for i,(x,_) in enumerate(records)])
    table(out/"it_hourly.csv",[dict(start=cfg["start"],duration_s=3600,it_kW=50,it_kWh=50,
          boundary=cfg["it_boundary"],site_id=model.site,evidence="illustration")])
    table(out/"actions.csv",[dict(start=driver(model,1797)["start"],duration_s=9,control_mode="B",
                                  available_kW=740,cap_kW=10)])

if __name__=="__main__":
    main(Path(sys.argv[1]))
