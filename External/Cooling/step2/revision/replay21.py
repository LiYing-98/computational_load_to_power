"""Run in a fresh folder. No parent imports or writing into a reference tree."""
from pathlib import Path
import sys, argparse, subprocess, datetime, json, gzip, hashlib, concurrent.futures, time, platform
from threading import Lock

here=Path(__file__).resolve().parent
fixture=here/"kit"
c2=here/"history/01/isolated/C2"
p=argparse.ArgumentParser()
p.add_argument("--out",type=Path,required=True)
p.add_argument("--reference",type=Path)
p.add_argument("--workers",type=int,default=4)
p.add_argument("--numeric-only",action="store_true")
args=p.parse_args()
root=args.out.resolve()
root.mkdir(parents=True)
log=root/"logs"
log.mkdir()
lock=Lock()


def checksum(path):
    fn=gzip.open if path.suffix==".gz" else open
    with fn(path,"rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def put(path,x):
    with path.open("x",encoding="utf8") as f:
        json.dump(x,f,ensure_ascii=False,indent=2,allow_nan=False)


def call(tag,*cmd,wd=here,save_to=None):
    t=time.perf_counter()
    started=datetime.datetime.now().astimezone().isoformat()
    command=[sys.executable,"-B","-X","utf8",*map(str,cmd)]
    out=subprocess.run(command,cwd=wd,capture_output=True)
    def clean(s):
        return s.replace(str(root),"<run>").replace(str(here),"<revision>")
    if save_to:
        with save_to.open("xb") as w:
            w.write(out.stdout)
    put(log/(tag+".json"),dict(start=started,elapsed_s=time.perf_counter()-t,exit=out.returncode,
        cwd=clean(str(wd)),cmd=clean("python "+" ".join(command[1:])),stderr=clean(out.stderr.decode("utf8","replace")),
        stdout=save_to.name if save_to else clean(out.stdout.decode("utf8","replace"))))
    with lock:
        print(tag,out.returncode,flush=True)
    out.check_returncode()


def annual(group,strategy):
    label=group+"_"+strategy
    path=root/group/strategy
    if group=="A":
        call(label,"run.py","--results",root/group,"--strategy",strategy,wd=c2)
        call(label+"_restart","run.py","--results",root/group,"--strategy",strategy,"--restarts",root/group/"restarts",wd=c2)
    else:
        cfg=["--config","data/C.json"] if group=="C" else []
        params=["years21.py","--data",root/"qa_year","--out",root/group,"--strategy",strategy,*cfg]
        call(label,*params)
        call(label+"_restart",*params,"--restart")
    extra=["--fixture"] if group=="B" else []
    call(label+"_test","checks/year.py",path,strategy,*extra,wd=fixture)
    if group!="A":
        call(label+"_independent","independent21.py","--data",root/"qa_year","--run",path,
             "--out",root/group/(strategy+"_audit.json"),*cfg)


def seasons():
    call("seasons","seasons21.py","--root",root)
    call("seasonal_audit","seasonal21.py","--data",root/"qa_year","--run",root/"seasons",
         "--out",root/"seasonal_audit.json")


def interfaces():
    call("interface","interface21.py",root)
    call("interface_test","checks/interfaces.py","check",root/"interfaces_actual.json",wd=fixture)


def execute():
    put(root/"environment.json",dict(python=sys.version,platform=platform.platform(),
        sources={p.name:checksum(p) for p in here.glob("*.py")},old=str(c2.relative_to(here))))
    call("kit","checks/verify_package.py",wd=fixture)
    for key in ("physics","switching","interfaces"):
        call("selftest_"+key,"checks/"+key+".py","selftest",wd=fixture)
    call("historical","history.py","--kit",fixture,"--snapshot",here/"history/01","--out",root/"history")
    call("baseline","checks/switching.py","baseline",c2,wd=fixture)
    call("input","examples/make_year.py",root/"qa_year",wd=fixture)
    for item,name in (("physics","physics"),("switching","switch")):
        call("input_"+item,"checks/"+item+".py","generate",wd=fixture,save_to=root/(name+"_inputs.json"))
    call("probes","probe21.py",root)
    for item,name in (("physics","physics"),("switching","switch")):
        call("check_"+item,"checks/"+item+".py","check",root/(name+"_actual.json"),wd=fixture)
    call("migrated","test21.py")
    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        jobs=[pool.submit(annual,g,s) for g in ("A","B") for s in ("fixed","capacity")]
        jobs.extend([pool.submit(interfaces),pool.submit(seasons),
                     pool.submit(call,"refined","seasons21.py","--root",root,"--refine"),
                     pool.submit(call,"joint","joint_check.py","--kit",fixture,"--snapshot",here/"history/01",
                                 "--config",root/"qa_year/annual_case.json","--out",root/"joint/closure")])
        for j in jobs[:4]: j.result()
        for s in ("fixed","capacity"):
            jobs.append(pool.submit(annual,"C",s))
            jobs.append(pool.submit(call,"sensitivity_"+s,"sensitivity21.py",root,s))
        for j in jobs: j.result()
    call("boundaries","edges21.py",root)
    if not args.numeric_only:
        call("charts","plots21.py","--root",root,"--out",root/"figures")
    call("tables","tables21.py",root)
    if args.reference:
        ref=args.reference.resolve()
        checks={}
        for name in ("A","B","C","interface","seasons","seasons_refined","sensitivity","qa_year"):
            for f in sorted((ref/name).rglob("*")):
                if not f.is_file() or f.name.endswith("_audit.json"): continue
                rel=f.relative_to(ref)
                checks[rel.as_posix()]=checksum(f)==checksum(root/rel)
        for k in ["physics_actual.json","switch_actual.json","interfaces_actual.json","switch_trace.csv.gz","switch_events.csv"]:
            checks[k]=checksum(ref/k)==checksum(root/k)
        put(root/"rebuild.json",dict(count=len(checks),match=sum(checks.values()),all_equal=all(checks.values()),
            failures=[k for k,v in checks.items() if not v],content=checks))
        if not all(checks.values()):raise ValueError("see rebuild.json")


if __name__=="__main__":
    execute()
