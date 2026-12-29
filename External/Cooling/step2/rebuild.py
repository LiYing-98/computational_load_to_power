"""Re-run from the original generators. Compare copies off-tree, keeping only digests."""
from argparse import ArgumentParser
from pathlib import Path
import tempfile
from time import perf_counter
import hashlib
import gzip
import subprocess
import sys
from run import read, save


def fingerprint(path):
    op = gzip.open if path.suffix == ".gz" else open
    with op(path, "rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def verify(out, part):
    evidence = dict(part=part, ok=False, commands=[], comparisons={}, failures=[])
    with tempfile.TemporaryDirectory(prefix="c2_rebuild_") as temp:
        tmp = Path(temp)
        def call(*cmd):
            t = perf_counter()
            test = subprocess.run([sys.executable, "-B", "-X", "utf8", *map(str,cmd)],
                                  capture_output=True, encoding="utf8", errors="replace")
            evidence["commands"].append(dict(cmd="python -B -X utf8 "+" ".join(map(str,cmd)).replace(temp,"<tmp>"),
                  exit=test.returncode, elapsed_s=perf_counter()-t,stdout=test.stdout.replace(temp,"<tmp>"),
                  stderr=test.stderr.replace(temp,"<tmp>")))
            test.check_returncode()
        def compare(p):
            lhs,rhs = fingerprint(p),fingerprint(tmp/p)
            evidence["comparisons"][p.as_posix()]=dict(reference=lhs,repeated=rhs)
            if lhs != rhs:
                evidence["failures"].append(str(p))
        try:
            if part=="checks":
                call("test_cooling2.py")
                call("probes.py",tmp/"probes_actual.json")
                call("review/kit/checks/check_probes.py",tmp/"probes_actual.json")
                assert read(tmp/"probes_actual.json") == read("review/probes_actual.json")
                call("demo.py","--out",tmp/"examples")
                call("bridge.py","--data",tmp/"examples/batch","--strategy","capacity",
                     "--out",tmp/"examples/bridge_result")
                for p in Path("examples").rglob("*"):
                    if p.is_file():
                        compare(p)
            else:
                data=Path("data/year_2026_01")
                call("review/kit/examples/make_year.py",tmp/data)
                for p in data.rglob("*"):
                    if p.is_file():
                        compare(p)
                dest = tmp/"results"
                if part in ("fixed","capacity"):
                    call("run.py","--strategy",part,"--data",tmp/data,"--results",dest)
                    call("run.py","--strategy",part,"--data",tmp/data,"--results",dest,
                         "--restarts",tmp/"review/restarts")
                    for p in (Path("review/restarts")/part).rglob("*"):
                        if p.is_file():
                            compare(p)
                else:
                    call("studies.py",part,"--data",tmp/data,"--results",dest)
                for p in (Path("results")/part).iterdir():
                    compare(p)
            evidence["ok"]=not evidence["failures"]
        finally:
            save(out,evidence)
        if not evidence["ok"]:
            raise AssertionError(evidence["failures"])
        print(part,len(evidence["comparisons"]),"matched")


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("part",choices=["fixed","capacity","seasons","sensitivity","checks"])
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    verify(args.out,args.part)
