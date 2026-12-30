"""Force 5 s windows in all hardware-limit tests, retaining each controller decision."""
import sys, json, gzip, hashlib
from pathlib import Path
from datetime import timedelta

root=Path(__file__).resolve().parents[2]
runs=Path(sys.argv[1]).resolve()
model=root/"src"
sys.path.insert(0,str(model))
import settings21 as sets, cooling21 as sim
assert Path(sim.__file__).resolve().parent==model and Path(sets.__file__).resolve().parent==model
original=json.loads((root.parent/"revision/data/C.json").read_text("utf-8-sig"))
target=runs/"native"
target.mkdir(parents=True)
meta=dict(version=sets.VERSION,path=Path(sim.__file__).relative_to(root.parent).as_posix(),
          sha256=hashlib.sha256(Path(sim.__file__).read_bytes()).hexdigest(),cases={})
assert sets.VERSION=="cooling21/2.1.2"
for tag in sorted(f"{strategy}_{var}_{limit}_{fraction}" for strategy in ("capacity","fixed")
        for var in ("T","IT") for limit,fraction in [(800,.005),(400,0.),(400,.001),(400,.005),(400,.01)]):
    policy,kind,u,b=tag.split("_")
    cfg=json.loads(json.dumps(original))
    cfg["fc"]["Q_limit_kWth"]=int(u)
    cfg["strategies"][policy]["cap_reentry_fraction"]=float(b)
    model_cfg=sim.Config(cfg,policy)
    meta["cases"][tag]=dict(config_hash=model_cfg.uid,config=json.loads(json.dumps(cfg)),strategy=policy)
    state=None
    with gzip.open(target/(tag+".jsonl.gz"),"xt",encoding="utf8") as f:
        for n in range(62*12):
            i=n//12
            sign=1 if i%2 else -1
            temp=15.5 + (sign*.02 if kind=="T" and i<60 else 0.)
            kw=(406.0725+(sign*.2 if kind=="IT" else 0.)) if i<60 else (404. if i==60 else 400.)
            x=dict(site_id=model_cfg.site,boundary="site_IT_AC_input",T_out_C=temp,solar_W_m2=0,
                   it_kW=kw,start=(model_cfg.t0+timedelta(seconds=n*5)).isoformat(),duration_s=5,source="synthetic_review")
            y=sim.step(state,x,{},5,model_cfg)
            assert y["complete"] and len(y["segments"])==1 and y["segments"][0]["repeat"]==1
            state=y["next_state"]
            f.write(json.dumps(dict(step=n,minute=i+1,inputs=x,segment=y["segments"][0],state=state),
                               ensure_ascii=False,allow_nan=False,separators=(",",":"))+"\n")
with (target/"metadata.json").open("x",encoding="utf8")as f:json.dump(meta,f,indent=2,ensure_ascii=False)
print(sets.VERSION,len(meta["cases"]),"waves",len(meta["cases"])*744,"native decisions")
