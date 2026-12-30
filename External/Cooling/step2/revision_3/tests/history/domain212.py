"""Observe the old domain rejection and the new physical boundary in isolated processes."""
import json,sys,hashlib,math
from pathlib import Path

n=Path(__file__).resolve().parents[2]
assert sys.argv[1] in ("revision_2","revision_3")
source=n.parent/sys.argv[1]/"src"
sys.path.insert(0,str(source))
import settings21, cooling21
assert all(Path(m.__file__).resolve().parent==source for m in (settings21,cooling21))
base=json.loads((n.parent/"revision/examples/manual.json").read_text(encoding="utf-8-sig"))
base["dx"]["outside_domain_C"]=[-10,45]
old=sys.argv[1]=="revision_2"
d={"version":settings21.VERSION,"configuration":base,
   "entry_sha256":hashlib.sha256((source/"cooling21.py").read_bytes()).hexdigest()}
assert settings21.VERSION==("cooling21/2.1.1" if old else "cooling21/2.1.2")
try:
    c=cooling21.Config(base)
except ValueError as e:
    d.update(rejected=True,error=str(e))
else:
    d["rejected"]=False
    d["observed"]=[]
    for t in (math.nextafter(-10.,-math.inf),-10.,45.,math.nextafter(45.,math.inf)):
        x=dict(start=c.t0.isoformat(),site_id=c.site,duration_s=5,T_out_C=t,
               boundary="site_IT_AC_input",it_kW=500,solar_W_m2=0,source="history_domain")
        d["observed"].append(dict(inputs=x,result=cooling21.step(None,x,{},5,c)))
with Path(sys.argv[2]).open("x",encoding="utf8") as out:
    json.dump(d,out,indent=2,ensure_ascii=False,allow_nan=False)
assert d["rejected"]==old
if not old:
    rows=[x["result"] for x in d["observed"]]
    assert [x["complete"] for x in rows]==[False,True,True,False]
    assert all(x["segments"][0]["DX_valid"] for x in rows[1:3])
print(settings21.VERSION, "rejected",d["rejected"])