"""Retain all old assertions. Resolve the subject by explicit candidate path."""
import json, sys, hashlib, subprocess, shutil
from pathlib import Path
from datetime import datetime
root=Path(__file__).resolve().parents[1]
prev=root.parent/"revision"
src=root/"src"
out=Path(sys.argv[1]).resolve()
out.mkdir(parents=True)
(out/"qa_year").mkdir()
shutil.copyfile(prev/"runs/03/qa_year/annual_case.json",out/"qa_year/annual_case.json")
def run(name,script,*args,save=None):
    cmd=[sys.executable,"-B","-X","utf8",str(script),*map(str,args)]
    t=datetime.now().astimezone()
    a=subprocess.run(cmd,cwd=root,capture_output=True)
    def clean(b):
        return b.decode("utf8","replace").replace(str(root.parent),"<step2>")
    if save:
        with (out/save).open("xb") as f:f.write(a.stdout)
    details=dict(when=t.isoformat(),exit=a.returncode,cmd=clean(("python "+" ".join(cmd[1:])).encode()),
                 stdout=save or clean(a.stdout),stderr=clean(a.stderr))
    with (out/(name+".log.json")).open("x",encoding="utf8") as f:json.dump(details,f,ensure_ascii=False,indent=2)
    print(name,a.returncode,details["stderr"][-190:])
    a.check_returncode()
checks=prev/"kit/checks"
for name,stem in (("physics","physics"),("switching","switch")):
    run(name+"_input",checks/(name+".py"),"generate",save=stem+"_inputs.json")
run("unit",root/"tests/test21.py")
run("probe",root/"tests/probe21.py",out)
for name,stem in (("physics","physics"),("switching","switch")):
    run(name,checks/(name+".py"),"check",out/(stem+"_actual.json"))
run("interface_generator",root/"tests/interface21.py",out)
run("interfaces",checks/"interfaces.py","check",out/"interfaces_actual.json")
meta=json.loads((out/"switch_report.json").read_text("utf8"))
assert meta["two_thresholds"]["switches"]==2
assert all(meta["single_"+str(j)]["switches"]==60 for j in (16,17,18))
for policy in ("fixed","capacity"):
    assert [meta[policy+"_cross_H"+str(h)]["switches"] for h in (0,2)]==[59,0]
    m=meta[policy+"_forced"]
    assert (m["switches"],m["protection_events"])==(59,30)
for name in ("unit","probe","interface_generator"):
    d=json.loads((out/(name+".log.json")).read_text("utf8"))
    assert "cooling21/2.1.1" in d["stdout"]
print("All migrated checks passed, including mandatory protective switching.")
