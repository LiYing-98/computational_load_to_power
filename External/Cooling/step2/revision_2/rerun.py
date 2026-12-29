"""Fresh, offline executions only. No writes to the baseline or to the supplied checkers."""
import argparse, sys, json, hashlib, subprocess, platform, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime

here=Path(__file__).resolve().parent
prev=here.parent/"revision"
kit=next((here/"kit").glob("*/checks"))
def save(p,d):
    with p.open("x",encoding="utf8")as f:json.dump(d,f,indent=2,ensure_ascii=False,allow_nan=False)
def run(name,*cmd):
    command=[sys.executable,"-B","-X","utf8",*map(str,cmd)]
    t=time.perf_counter()
    then=datetime.now().astimezone()
    p=subprocess.run(command,cwd=here,capture_output=True,encoding="utf8",errors="replace")
    def scrub(s):
        return s.replace(str(here.parent),"<step2>")
    save(root/"commands"/(name+".json"),dict(start=then.isoformat(),seconds=time.perf_counter()-t,
        command=scrub("python "+" ".join(command[1:])),exit=p.returncode,stdout=scrub(p.stdout),stderr=scrub(p.stderr)))
    print(name,p.returncode,p.stdout[-100:],p.stderr[-160:],flush=True)
    p.check_returncode()

def annual():
    run("year","tests/year211.py",root)
    run("independent","tests/independent211.py","--root",root)
def core():
    root.mkdir(parents=True)
    (root/"commands").mkdir()
    save(root/"environment.json",dict(version="cooling21/2.1.1",platform=platform.platform(),
         python=sys.version,formal=False,source={p.relative_to(here).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
           for p in sorted((here/"src").rglob("*")) if p.is_file() and p.suffix in (".py",".json")}))
    run("package",kit/"verify.py")
    run("baseline_hashes",kit/"verify.py","--baseline",prev)
    for label,phase,path in [("old","baseline",[]),("new","candidate",["--model","src","--module","cooling21"])]:
        run(label,kit/"check_cases.py",phase,"--baseline",prev,*path,"--out",root/label)
    with ThreadPoolExecutor(3)as ex:
        jobs=[ex.submit(annual),ex.submit(run,"regression","tests/history211.py",root/"regression")]
        for label in ("old","new"):
            jobs.append(ex.submit(run,"native_checked_"+label,"tests/native211.py",root,label))
        for j in jobs:j.result()

def supplemental():
    assert (root/"new/checks.json").is_file()
    with ThreadPoolExecutor(3)as ex:
        jobs=[ex.submit(run,k,"tests/"+f+"211.py","--out",root/k) for k,f in
              [("joint","joint"),("business","coverage"),("edges","edges")]]
        jobs.append(ex.submit(run,"arithmetic","tests/reckon211.py",root))
        jobs.append(ex.submit(run,"example","handoff/example.py",root/"example"))
        for j in jobs:j.result()
    run("summarize","tests/summary211.py",root)
    if not args.no_charts:
        run("figures","tests/charts211.py",root)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--part",choices=["core","supplemental","all"],default="all")
    parser.add_argument("--no-charts",action="store_true")
    args=parser.parse_args()
    root=args.out.resolve()
    if not root.is_relative_to(here/"runs"):raise ValueError("select new directory under runs/")
    if args.part!="supplemental":core()
    if args.part!="core":supplemental()
