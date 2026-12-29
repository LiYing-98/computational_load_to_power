"""Clean-interpreter path trace. The interpreter is started with -I -B."""
from pathlib import Path
import json,sys
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from years21 import Config,load_year,trajectory
calls=[]
def profile(frame,event,arg):
    if event=="call" and frame.f_code.co_name in {"resolve","__init__","_plant","step","choose","capacity","electric","cop","decide","trajectory","heat","_building"}:
        path=Path(frame.f_code.co_filename)
        if path.parent==root:
            calls.append([path.name,frame.f_code.co_name,frame.f_lineno])
sys.setprofile(profile)
config,drivers=load_year(Path(sys.argv[1]))
model=Config(config,"fixed")
s,x,y=next(trajectory(model,drivers))
sys.setprofile(None)
assert not {"cooling2","settings2","cooling","independent21"}.intersection(sys.modules)
assert {"resolve","_plant","choose","step","capacity","electric","cop","trajectory"}.issubset(set(a[1] for a in calls))
print(json.dumps(dict(isolated=sys.flags.isolated,fc=config["fc"],calls=calls,first=y["segments"][0],
                      config_hash=model.uid,loaded=[Path(m.__file__).name for m in list(sys.modules.values())
                      if getattr(m,"__file__",None) and Path(m.__file__).parent==root])))
