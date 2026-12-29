"""Versioned v2.0.0 reproduction. Read only named upstream files. Runs only on an isolated copy."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import csv
import hashlib
import json
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile


HERE = Path(__file__).resolve().parent
C2 = HERE.parent
C1 = C2.parent / "step1/revision"
REPO = C2.parents[2]
JP = REPO / "JointPower/step1/revision"
RUNS = REPO.parent / ".runtime"
PINS = {"C2":"a2f236068bc496c98b8ca129c31bb4a0cbdc2e5f",
        "C1":"466652b3e2d18ebb42453099a380461c6457c90d",
        "JP":"d6d05cc2a2bb8415f1a3cfd49d70b430d49e51c8"}


def read(p):
    return p.read_text(encoding="utf-8-sig")


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def save(path, val):
    with path.open("x", encoding="utf8", newline="\n") as file:
        json.dump(val,file,indent=2,ensure_ascii=False,allow_nan=False)
        file.write("\n")


def need(cond, msg):
    if not cond:
        raise ValueError(msg)


def git(path, *cmd):
    p = subprocess.run(["git","--no-optional-locks","--no-lazy-fetch","-C",str(path),*cmd],
                        capture_output=True)
    return p.stdout if p.returncode == 0 else None


def input_files():
    names = {
        "C2":["settings2.py","cooling2.py","bridge.py","probes.py","test_cooling2.py","run.py",
              "review/kit/checks/check_probes.py","review/kit/checks/probes.json","review/r1b.csv",
              "data/year_2026_01/annual_case.json","examples/batch/site/site.json",
              "data/year_2026_01/input_summary.json","data/year_2026_01/it_hourly.csv",
              "data/year_2026_01/site/weather.csv","results/fixed/hourly.csv",
              "results/capacity/hourly.csv","results/sensitivity/cases.csv"],
        "C1":["data/weather.csv","data/it_day.csv","examples/modes.json","results/run_04/windows.csv"],
        "JP":[f"cases/{name}/site/{file}" for name in ["artifact","mixed","weather_gap"]
             for file in ["site.json","weather.csv"]] +
             [f"results/batch_A/{name}/segments.csv" for name in ["artifact","mixed","weather_gap"]]}
    return names


def versions(out):
    cache={"C2":RUNS/"cool2_1cd9/release_f825/read.git",
           "C1":RUNS/"cooling_102_b3f1/publish_v102_01/check.git",
           "JP":RUNS/"jpr_pub_9c48b/readback/.git"}
    dirs={"C2":C2,"C1":C1,"JP":JP}
    more={"C2":["API.md","report.md","acceptance.md","crosscheck.py","independent.py",
                "review/final_run.json","review/SHA256SUMS.txt","External_Cooling_step2_review_v2.0.0.zip"],
          "C1":["cooling/model.py","cooling/engine.py","examples/day.json","API.md"],
          "JP":["jp_site.py","planning.py","interface.md","README.md"]}
    files=input_files()
    records={}
    for name,base in dirs.items():
        rel=base.relative_to(REPO).as_posix()
        keys=files[name]+more[name]
        columns={}
        for loc in [cache[name],REPO]:
            raw=git(loc,"ls-tree","-r","-z",PINS[name]+":"+rel,"--",*keys) if loc.exists() else None
            if raw:
                for entry in raw.rstrip(b"\0").split(b"\0"):
                    fields,tail=entry.split(b"\t")
                    columns[tail.decode()]=fields.split()[-1].decode()
                break
        details={}
        for key in keys:
            path=base/key
            if not path.is_file():
                details[key]={"file_exists":False}
                continue
            data=path.read_bytes()
            blob=hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
            details[key]=dict(sha256=sha(path),local_blob=blob,pinned_blob=columns.get(key),
                              matches=blob==columns[key] if key in columns else None,
                              used_as_input=key in files[name])
            if key in files[name]:
                target=out/"isolated"/name/key
                target.parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(path,target)
        records[name]=dict(path=rel,commit=PINS[name],source="local Git object" if columns else "local files only",
                           detail=details)
    spec=git(REPO,"status","--porcelain=v1","--branch","-unormal","--",
             *(v.relative_to(REPO).as_posix() for v in dirs.values()))
    save(out/"versions.json",dict(head=(git(REPO,"rev-parse","HEAD") or b"").decode().strip(),
         scope_status=(spec or b"").decode(errors="replace").splitlines(),comparisons=records))
    for name,row in records.items():
        diff=[k for k,v in row["detail"].items() if not v.get("matches")]
        print(name,len(row["detail"]),"mismatches or unverified",diff,flush=True)


def compare(new,old):
    import math
    report=dict(numeric=0,max_abs=0,first_difference=None,failures=[])
    def walk(x,y,path):
        if type(x) in (float,int) and type(y) in (float,int):
            report["numeric"]+=1
            report["max_abs"]=max(abs(x-y),report["max_abs"])
            if x!=y and report["first_difference"] is None:
                report["first_difference"]=dict(path=path,current=x,archived=y)
            if math.isclose(x,y,abs_tol=1e-6,rel_tol=1e-9):
                return
        elif isinstance(x,dict) and isinstance(y,dict) and x.keys()==y.keys():
            for k in x: walk(x[k],y[k],path+"."+k)
            return
        elif isinstance(x,list) and isinstance(y,list) and len(x)==len(y):
            for i,(a,b) in enumerate(zip(x,y)): walk(a,b,path+f"[{i}]")
            return
        elif type(x)==type(y) and x==y:
            return
        if len(report["failures"])<10:
            report["failures"].append(dict(path=path,current=str(x)[:120],archived=str(y)[:120]))
    walk(new,old,"$")
    return report


def restore_inputs(snapshot,out):
    """Reproduce the audit from individually hashed files, without requiring a Git clone."""
    v=json.loads(read(snapshot/"versions.json"))
    more=snapshot/"additions.json"
    additions=json.loads(read(more)) if more.is_file() else {}
    for name,keys in input_files().items():
        canonical=v["comparisons"][name]["detail"]
        for k in keys:
            path=snapshot/"isolated"/name/k
            expected=canonical.get(k,{}).get("sha256") or additions[k]["local_sha256"]
            need(sha(path)==expected,"snapshot drift "+k)
            target=out/"isolated"/name/k
            target.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(path,target)
    v["archived_context"]=True
    save(out/"versions.json",v)
    if additions:
        save(out/"additions.json",additions)


def main(kit,out,snapshot):
    kit=kit.resolve()
    out=out.resolve()
    need(out.is_relative_to(HERE),"choose a new revision subfolder")
    out.mkdir(parents=True)
    os.environ["TMP"]=os.environ["TEMP"]=os.environ["TMPDIR"]=str(out)
    c2=out/"isolated/C2"
    c1=out/"isolated/C1"
    jp=out/"isolated/JP"
    audit=kit/"reference/audit"
    logs={}
    def label(x):
        return str(x).replace(str(kit),"<kit>").replace(str(out),"<out>").replace(str(REPO),"<repo>")
    def launch(name,cmd,cwd):
        start=datetime.now().astimezone()
        job=subprocess.run([sys.executable,"-I","-B","-X","utf8",*map(str,cmd)],cwd=cwd,capture_output=True)
        logs[name]=dict(command=["python","-I","-B","-X","utf8",*map(label,cmd)],cwd=label(cwd),
                         start=start.isoformat(),elapsed_s=(datetime.now().astimezone()-start).total_seconds(),
                         exit_code=job.returncode,stderr=label(job.stderr.decode("utf-8",errors="replace")))
        with (out/name).open("xb") as stream:stream.write(job.stdout)
        if job.returncode:
            print("FAILED",name,logs[name]["stderr"][-500:],flush=True)
        return job.returncode
    try:
        need(not launch("package.log",[kit/"checks/verify_package.py"],kit),"manifest")
        if snapshot:
            restore_inputs(snapshot,out)
        else:
            versions(out)
        stub=("from pathlib import Path; import sys,runpy; "
              "sys.path.insert(0,str(Path.cwd())); import cooling2,settings2,bridge,run; "
              "print({m.__name__:str(Path(m.__file__).relative_to(Path.cwd())) "
              "for m in [cooling2,settings2,bridge,run]},settings2.VERSION,file=sys.stderr); "
              "sys.argv=sys.argv[1:]; runpy.run_path(sys.argv[0],run_name='__main__')")
        def launch_basics():
            launch("unit.log",["-c",stub,"test_cooling2.py"],c2)
            if not launch("probes.log",["-c",stub,"probes.py",out/"probes_actual.json"],c2):
                launch("check_probes.log",["review/kit/checks/check_probes.py",out/"probes_actual.json"],c2)
        jobs={"chatter.jsonl":["chatter.py",c2],"cold_limits.jsonl":["cold_limits.py",c2],
              "bridge.jsonl":["edge_bridge.py",c2],"controls.json":["review_controls.py",c2,"--annual"],
              "dx.jsonl":["replay_dx.py",c2,c1],"joint.jsonl":["replay_joint.py",c2,jp],
              "72h.jsonl":["replay_72h.py",c2,kit/"reference/JP72_fixture.zip"],
              "annual.json":["annual_review.py",c2]}
        with ThreadPoolExecutor(3) as pool:
            tests=pool.submit(launch_basics)
            futures=[pool.submit(launch,name,cmd,audit) for name,cmd in jobs.items()]
            tests.result()
            for f in futures:f.result()
        def data(p):
            if p.suffix==".jsonl":
                return [json.loads(line) for line in read(p).splitlines()]
            return json.loads(read(p))
        reports={name:compare(data(out/name),data(audit/name)) for name in jobs if not logs[name]["exit_code"]}
        save(out/"comparisons.json",reports)
        need(all(not v["exit_code"] for v in logs.values()) and len(logs)==12,"script failures")
        need("Ran 23 tests" in logs["unit.log"]["stderr"] and "PASS" in read(out/"check_probes.log"),"QA")
        print("comparisons",[(k,len(v["failures"]),v["max_abs"]) for k,v in reports.items()],flush=True)
        need(not any(v["failures"] for v in reports.values()),"non-reproducible results")
    finally:
        save(out/"commands.json",dict(python=sys.version,invocations=logs))


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("--kit",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--snapshot",type=Path,help="read preserved inputs instead of the parent project")
    opt=parser.parse_args()
    main(opt.kit,opt.out,opt.snapshot)
