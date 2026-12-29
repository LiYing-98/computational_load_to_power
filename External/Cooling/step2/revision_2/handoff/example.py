"""Run from revision_2 using python -B -X utf8 handoff/example.py runs/example-new."""
from datetime import timedelta
import sys, json, math
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"src"))
from cooling21 import Config, step, simulate
from bridge21 import batch

def save(path,v):
    with path.open("x",encoding="utf8") as f:json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False)
def read(path):return json.loads(path.read_text(encoding="utf-8-sig"))
out=Path(sys.argv[1])
out.mkdir(parents=True)
cfg=read(root/"configs/C.json")
model=Config(cfg,"fixed")
site=dict(thermal_id=model.case,site_id=model.site,formal=False,timezone=model.offset)
def driver(start,dt,it):
    return dict(start=(model.t0+timedelta(seconds=start)).isoformat(),duration_s=dt,
        site_id=model.site,boundary="site_IT_AC_input",it_kW=it,T_out_C=14.99,
        source="example_only",solar_W_m2=0)

first=step(None,driver(0,900,150),{},900,model)
seed=first["next_state"]
a=dict(control_mode="B",cap_kW=120,available_kW=790)
whole=step(seed,driver(900,900,614),a,900,model)
prefix=step(seed,driver(900,7,614),a,7,model)
save(out/"at_907.json",prefix["next_state"])
tail=step(read(out/"at_907.json"),driver(907,893,614),a,893,Config(cfg,"fixed"))
assert whole["next_state"]==tail["next_state"]
for key in ("E_cool_kWh","Q_cool_kWh","shortfall_kWh","heat_deficit_kWh","fc_limited_entries","fc_limited_s","unmet_s"):
    assert math.isclose(whole[key],prefix[key]+tail[key],abs_tol=1e-6,rel_tol=1e-9),key

weather=[dict(start=driver(900,900,614)["start"],duration_s=900,T_out_C=14.99,solar_W_m2=0,source="example_only")]
powers=[dict(start=weather[0]["start"],duration_s=900,it_kW=614,site_id=model.site,
             evidence="synthetic_example",boundary="site_IT_AC_input")]
actions=[dict(a,start=weather[0]["start"],duration_s=900)]
end=driver(1800,5,0)["start"]
replay=list(batch(site,weather,powers,model,end,actions=actions,state=seed))
assert len(replay)==1 and replay[0][1]==whole["next_state"]
assert replay[0][0]["P_cool_kW"]==whole["cooling_kW"]
assert whole["complete"] and whole["unmet_s"]>0 and whole["in_band"]
save(out/"batch.json",dict(site=site,weather=weather,it=powers,actions=actions,end=end,initial=seed,
                           row=replay[0][0],next_state=replay[0][1]))
interrupted,unknown=simulate([(driver(900,900,1050),{}),(driver(1800,900,150),{})],model,seed)
assert interrupted["next_state"] is None and interrupted["known_cool_kWh"]>0
assert interrupted["P_cool_kW"] is None and unknown["reason"]=="no_restart_state"
assert unknown["E_cool_kWh"] is None
save(out/"results.json",dict(steady=first,whole=whole,prefix=prefix,tail=tail,
                             interrupted=interrupted,unknown=unknown))
print("split and batch matched",model.uid,whole["E_cool_kWh"],interrupted["valid_s"])
