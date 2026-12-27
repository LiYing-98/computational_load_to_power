"""Isolated copy test. Stage solver inputs only, no kit, receipts or earlier results."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]

BOOT = r'''
import runpy,sys
from pathlib import Path
root=Path.cwd().resolve()
blocked=Path(sys.argv[1]).resolve()
def guard(event,args):
    if event!="open" or not isinstance(args[0],(str,bytes)):
        return
    name=args[0]
    path=Path(name.decode() if isinstance(name,bytes) else name).resolve()
    if path==root or root in path.parents:
        return
    if blocked in path.parents or path.suffix.lower() in {".json",".csv",".gz",".zip"}:
        raise PermissionError("external project input refused: "+path.name)
sys.addaudithook(guard)
sys.path.insert(0,str(root))
sys.argv=sys.argv[2:]
runpy.run_path(str(root/sys.argv[0]),run_name="__main__")
'''


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def files(root):
    return {p.relative_to(root).as_posix():sha(p) for p in sorted(root.rglob("*")) if p.is_file()}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name",required=True)
    a=parser.parse_args()
    if not a.name.replace("_","").isalnum():
        raise ValueError("name must be alphanumeric or underscore")
    work=ROOT/".runtime"/a.name/"blank"/"study_root"
    dest=ROOT/"review"/(a.name+".json")
    if dest.exists():
        raise ValueError("receipt exists")
    work.mkdir(exist_ok=False,parents=True)
    for name in ("cooling","data","configs","examples"):
        shutil.copytree(ROOT/name,work/name,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
    for name in ("study.py","experiments.py","grid_study.py","supplement.py","independent.py",
                 "recompute.py","run.py","adapter.py","connect.py","failures.py","verify.py"):
        shutil.copyfile(ROOT/name,work/name)
    info=dict(passed=False,isolated_interpreter=True,inputs=files(work),formal=False,
              forbidden="old project tree and all JSON, CSV, GZ or ZIP files outside this work root")
    try:
        for args in [["study.py","--out","simulation"],
                     ["independent.py","--exports","simulation","--out","recheck.json"],
                     ["verify.py","--exports","simulation"]]:
            print("isolated",*args,flush=True)
            run=subprocess.run([sys.executable,"-I","-B","-X","utf8","-c",BOOT,str(ROOT.parent),
                                *args],cwd=work,check=False)
            if run.returncode:
                raise ValueError(f"exit {run.returncode} during {args[0]}")
        original=files(ROOT/"results/run_01")
        fresh=files(work/"simulation")
        delta=sorted(k for k in fresh.keys()|original.keys() if fresh.get(k)!=original.get(k))
        receipt=work/"recheck.json"
        ref=ROOT/"review/independent_01.json"
        info.update(recomputed_files=len(fresh),differences=delta,independent_sha256=sha(receipt),
                    independent_same=sha(ref)==sha(receipt))
        if delta or not info["independent_same"] or not json.loads(receipt.read_text(encoding="utf8"))["passed"]:
            raise ValueError("isolated comparison failed")
        info["passed"]=True
        print("Isolated computation, independent audit, and exact comparison passed",len(fresh))
    except Exception as exc:
        info["error"]=str(exc).replace(str(ROOT),"<REV>")
        raise
    finally:
        with dest.open("x",encoding="utf8",newline="\n") as f:
            json.dump(info,f,ensure_ascii=False,indent=2)
            f.write("\n")


if __name__=="__main__":
    main()
