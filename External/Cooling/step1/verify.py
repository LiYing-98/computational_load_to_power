"""Read-only check for the Step 1 review deliverable. This is not the independent model.
Use --compare results/new_run for a strict fresh-run byte comparison on the same environment.
"""
import argparse
import csv
import gzip
import hashlib
import json
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parent
REV=ROOT/"review"
RUN=ROOT/"results/run_01"


def check(value,msg):
    if not value:
        raise ValueError(msg)


def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):
            h.update(b)
    return h.hexdigest()


def doc(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def entries(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def manifest():
    paths={}
    for raw in (REV/"SHA256SUMS.txt").read_text(encoding="utf8").splitlines():
        h,name=raw.split("  ",1)
        p=(ROOT/name).resolve()
        check(ROOT in p.parents and not Path(name).is_absolute() and name not in paths,"bad manifest path")
        check(len(h)==64 and p.is_file() and digest(p)==h,"file changed or missing: "+name)
        paths[name]=h
    for name in ("README.md","report.md","review/README.md","verify.py","adapter.py",
                 "independent.py","results/run_01/completed.json","review/acceptance.json"):
        check(name in paths,"index missing "+name)
    for name in paths:
        if name.endswith(".md"):
            p=ROOT/name
            for item in re.findall(r"\]\(([^)]+)\)",p.read_text(encoding="utf8")):
                if item.startswith(("https://","#")): continue
                target=(p.parent/item.split("#")[0]).resolve()
                check(ROOT in target.parents and (target==REV/"SHA256SUMS.txt" or target.relative_to(ROOT).as_posix() in paths),
                      "unlisted local reference "+item)
    return len(paths)


def run_files(folder):
    expected=doc(REV/"repeat.json")["sha256"]
    records={p.relative_to(folder).as_posix():digest(p) for p in folder.rglob("*") if p.is_file()}
    differences=sorted(n for n in set(expected)|set(records) if expected.get(n)!=records.get(n))
    check(not differences,"byte differences, check Python version and data: "+str(differences))
    records.pop("completed.json")
    check(records==doc(folder/"completed.json")["sha256"],"completed.json mismatch")
    return len(records)+1


def core():
    for name in ("run_01","run_02"):
        probe=doc(REV/name/"probe.json")
        day=doc(REV/name/"day.json")
        flex=doc(REV/name/"flex.json")
        check(probe["passed"]==probe["total"]==50 and len(probe["results"])==50 and
              sum(x["expected"]=="ValueError" for x in probe["results"])==19 and
              not probe["failed"] and probe["adapter_sha256"]==digest(ROOT/"adapter.py"),"probe")
        check(day["passed"] and day["checks"]==1734968 and len(day["metrics"])==4,"day")
        check(flex["passed"] and flex["rows"]==273 and flex["crosschecks"]==14,"flex")
        for r in (day,flex):
            for entry,sha in r["export_sha256"].items():
                check(sha==digest(RUN/entry),entry)
        check(not day["field_accuracy_verified"] and not flex["dynamics_verified"],"scope")
    for sub,expected,ok in [("",69120,141),("refined",138240,118)]:
        folder=RUN/sub
        with (gzip.open(folder/"trace.csv.gz","rt",encoding="utf8") if sub else
              (folder/"trace.csv").open(encoding="utf8")) as f:
            check(sum(1 for _ in f)==expected+1,"step rows")
        check([len(entries(folder/n)) for n in ("windows.csv","hourly.csv","metrics.csv")]==[384,96,4],
              "roll-up size")
        flex=entries(folder/"flex.csv")
        keys={tuple(r[k] for k in ("strategy","mass_mode","direction","request","duration_min")) for r in flex}
        check(len(keys)==len(flex)==273 and sum(r["feasible"]=="true" for r in flex)==ok,"grid")
        for r in entries(folder/"conservation.csv"):
            check(abs(float(r["closure_kJ"]))<=float(r["heat_tol_kJ"]) and
                  abs(float(r["pair_res_kWh"]))<1e-6,"energy")
    checks=doc(REV/"independent_01.json")
    check(checks["passed"] and checks["audit_sha256"]==digest(ROOT/"independent.py") and
          sum(checks[k]["fields_compared"] for k in ("main","refined","stress"))==13675,"independent")
    check(doc(REV/"protection.json")["passed"] and doc(REV/"repeat.json")["passed"],"protection")
    check(doc(REV/"upstream.json")["upstream_local_sha256"]["it_day.csv"]==digest(ROOT/"data/it_day.csv"),
          "IT projection")
    check(doc(REV/"examples.json")["passed"] and doc(ROOT/"results/local_01/connection.json")["passed"],
          "integration")
    full=entries(ROOT/"results/faults_01/faults.csv")
    check(len(full)==29 and all(x["passed"]=="true" for x in full),"failure coverage")
    repeats=entries(ROOT/"results/replay_01/checked.csv")
    check(len(repeats)==7 and all(x["agreement"]=="true" and x["exit_code"]=="0" for x in repeats),
          "key replay")
    levels=entries(ROOT/"results/limit_01/diagnostic_15.csv")
    check(len(levels)==52 and all(r["first_limit"]=="ramp_cap_conflict" and float(r["duration_bound_s"])==0
        for r in levels if float(r["dt_s"])<=1.25 and r["strategy"] in ("B","C")), "sensitivity")
    check(len(entries(RUN/"grid_resolution.csv"))==273 and sum(x["changed"]=="true" for x in
          entries(RUN/"grid_resolution.csv"))==23,"changed decisions")
    check(all(abs(float(x["residual_kWh"]))<1e-6 for x in entries(ROOT/"results/effects_01/electric_effects.csv")),
          "effect decomposition")
    check(doc(REV/"acceptance.json")["field_accuracy_verified"] is False,"field accuracy scope")
    for k in ("batch_01","batch_02","check_run_01","check_run_02","tests_01","independent_01"):
        log=(REV/(k+".log")).read_text(encoding="utf-8-sig")
        check(log.splitlines()[-1].split()[0]=="exit=0","exit code "+k)
        if k=="tests_01": check("Ran 37 tests" in log and "\nOK\n" in log,"project tests")
    print("Receipts, step counts, failure tests and comparison boundaries OK")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare",type=Path)
    args=parser.parse_args()
    print("Manifest files verified:",manifest())
    print("Archived batch files:",run_files(RUN))
    core()
    if args.compare:
        print("New batch files identical:",run_files(args.compare.resolve()))
    print("No field validation or operational capacity certification.")
