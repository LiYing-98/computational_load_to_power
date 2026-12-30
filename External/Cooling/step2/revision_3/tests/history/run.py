"""History regression for N. Run from N, requiring the previous stages A and B."""
import argparse, hashlib, json, os, subprocess, sys, difflib, traceback
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from assess import summarize

D = Path(__file__).resolve().parent
N = D.parents[1]
A = N.parent / "revision"
B = N.parent / "revision_2"
KIT = A / "kit/checks"
Q = A / "runs/03/qa_year"

def rel(p):
    return Path(os.path.relpath(p, N)).as_posix()

def save(p, obj):
    with p.open("x", encoding="utf8", newline="\n") as out:
        json.dump(obj, out, indent=2, ensure_ascii=False, allow_nan=False)
        out.write("\n")

def read(p):
    return json.loads(p.read_text("utf-8-sig"))

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def clean(s):
    for path,tag in ((Path(sys.executable).parent,"<python>"),(N.parent,"<step2>")):
        s=s.replace(repr(str(path))[1:-1],tag).replace(str(path),tag).replace(path.as_posix(),tag)
    return s

def fingerprint():
    return {rel(f):digest(f) for name in ("src","configs") for f in sorted((N/name).rglob("*")) 
            if f.is_file() and "__pycache__" not in f.parts}

def run(tag, script, *args, redirect=None):
    cmd = ["-B","-X","utf8",rel(script),*(rel(x) if isinstance(x,Path) else x for x in args)]
    p = subprocess.run([sys.executable,*cmd],cwd=N,capture_output=True,env=env)
    stdout = clean(p.stdout.decode("utf8","replace"))
    if redirect and p.returncode == 0:
        with (O/redirect).open("xb") as f:
            f.write(p.stdout)
        stdout = redirect
    d = dict(command=["python",*cmd], script_sha256=digest(script), exit=p.returncode, stdout=stdout,
             stderr=clean(p.stderr.decode("utf8","replace")))
    save(O/(tag+".log.json"),d)
    print(tag, p.returncode, d["stderr"][-220:] if p.returncode else "",flush=True)
    p.check_returncode()
    return d

def interfaces():
    run("interface_generator", D/"interface21.py", O)
    run("interfaces", KIT/"interfaces.py", "check", O/"interfaces_actual.json")

def physics():
    for label,stem in [("physics","physics"),("switching","switch")]:
        run(label+"_input", KIT/(label+".py"), "generate",redirect=stem+"_inputs.json")
    run("probe", D/"probe21.py", O)
    for label,stem in [("physics","physics"),("switching","switch")]:
        run(label, KIT/(label+".py"), "check", O/(stem+"_actual.json"))

def seasonal():
    run("seasons",D/"seasons212.py","--root",O,"--data",Q)
    run("season_check",B/"tests/seasonal211.py","--data",Q,"--run",O/"seasons","--out",O/"season_check.json")

def units():
    run("old_unit", B/"tests/test21.py")
    run("old_guard", D/"domain212.py", "revision_2", O/"old_domain.json")
    run("unit", D/"test21.py")
    run("new_guard", D/"domain212.py", "revision_3", O/"new_domain.json")
    run("edges", D/"edges212.py", "--out", O/"edges")

def native():
    run("native",D/"native212.py",O)

def review():
    summary["source"]=fingerprint()
    first=read(F/"summary.json")
    assert first["ok"] and first["stage"] in ("candidate","release") and first["source"]==summary["source"]
    before=read(N/"runs/before/summary.json")
    assert before["ok"] and before["stage"]=="baseline"
    summary["baseline"]=before["source"]
    assert all(digest(B/k)==h for k,h in summary["baseline"].items())
    summary["evidence"]={rel(f):digest(f) for f in (F/"summary.json",F/"legacy/checks.json",
        F/"first60_corrected.json",A/"data/C.json",A/"examples/manual.json",
        Q/"annual_case.json",Q.parent/"seasons/drivers.csv",B/"tests/independent211.py",B/"tests/seasonal211.py")}
    summary["scripts"]={rel(f):digest(f) for f in sorted(D.glob("*.py"))}
    with (O/"test_changes.diff").open("x",encoding="utf8",newline="\n") as out:
        for name in ("test21.py","probe21.py","interface21.py","edges211.py","seasons211.py","native211.py","history211.py"):
            old=B/"tests"/name
            new=D/("run.py" if name=="history211.py" else name.replace("211.py","212.py"))
            delta=difflib.unified_diff(*(f.read_text("utf-8-sig").splitlines(True) for f in (old,new)),rel(old),rel(new))
            out.writelines(delta)
            summary["evidence"][rel(old)]=digest(old)
    (O/"qa_year").mkdir()
    (O/"qa_year/annual_case.json").write_bytes((Q/"annual_case.json").read_bytes())
    with ThreadPoolExecutor(3) as pool:
        tasks=[pool.submit(fn) for fn in [interfaces, physics, seasonal, native, units]]
        for job in tasks:
            job.result()
    summary.update(summarize(O,F,N,B))
    assert summary["source"]==fingerprint()
    assert all(digest(N/k)==v for group in ("scripts","evidence") for k,v in summary[group].items())
    summary["ok"]=True
    
if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Assertions are required. Disable Python optimization.")
    env=os.environ.copy()
    for key in ("PYTHONPATH","PYTHONOPTIMIZE"):
        env.pop(key,None)
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",required=True,type=Path,help="successful package candidate run")
    parser.add_argument("--out",required=True,type=Path,help="fresh runs/history_*")
    options=parser.parse_args()
    O,F=options.out.resolve(),options.source.resolve()
    if O.parent!=N/"runs" or not O.name.startswith("history") or F.parent!=N/"runs":
        parser.error("Use N/runs/history* for output and an existing run under N/runs for --source")
    O.mkdir()
    summary=dict(ok=False, time=datetime.now().astimezone().isoformat(),python=sys.version,
                 candidate=rel(F),version="cooling21/2.1.2")
    try:
        review()
    except Exception as error:
        summary.update(first_failure=clean(traceback.format_exc()))
        print(summary["first_failure"][-800:],file=sys.stderr)
    finally:
        save(O/"summary.json",summary)
    print(summary["ok"],summary.get("passed",{}))
    sys.exit(int(not summary["ok"]))
