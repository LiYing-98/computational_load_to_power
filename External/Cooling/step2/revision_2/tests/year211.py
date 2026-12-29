"""Four independent scenario/strategy pairs, same inputs as 819a7c4."""
import sys, json, subprocess, concurrent.futures, time, datetime
from pathlib import Path

base=Path(__file__).resolve().parents[1]
previous=base.parent/"revision"
pkg=next((base/"kit").glob("*/checks"))
tree=Path(sys.argv[1]).resolve()
logs=tree/"year_logs"
logs.mkdir(parents=True)

def call(name,*args):
    cmd=[sys.executable,"-B","-X","utf8",*map(str,args)]
    start=datetime.datetime.now().astimezone()
    t=time.perf_counter()
    job=subprocess.run(cmd,capture_output=True,encoding="utf8",errors="replace",cwd=base)
    def scrub(s): return s.replace(str(base.parent),"<step2>")
    with (logs/(name+".json")).open("x",encoding="utf8")as f:
        json.dump(dict(command=scrub("python "+" ".join(cmd[1:])),start=start.isoformat(),
            seconds=time.perf_counter()-t,exit=job.returncode,stdout=scrub(job.stdout),stderr=scrub(job.stderr)),f,indent=2,ensure_ascii=False)
    print(name,job.returncode,job.stdout[-100:],job.stderr[-200:],flush=True)
    job.check_returncode()

def pair(key):
    g,s=key
    tag=g+"_"+s
    cfg=["--config",previous/"data/C.json"] if g=="C" else []
    params=["src/years21.py","--data",previous/"runs/03/qa_year","--out",tree/"year"/g,"--strategy",s,*cfg]
    call(tag,*params)
    call(tag+"_check",previous/"kit/checks/year.py",tree/"year"/g/s,s,*(["--fixture"] if g=="B" else []))
    call(tag+"_restart",*params,"--restart")

if __name__=="__main__":
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(pair,[(g,s)for g in "BC" for s in ("fixed","capacity")]))
    call("compare",pkg/"compare_year.py",previous/"runs/03",tree/"year",tree/"year_compare.json")
