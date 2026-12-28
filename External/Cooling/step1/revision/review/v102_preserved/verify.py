"""Read-only offline verification. No numerical solver, upstream model or kit required."""
import argparse
import csv
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(f):
    result = hashlib.sha256()
    with f.open("rb") as stream:
        while block:=stream.read(1024*1024):
            result.update(block)
    return result.hexdigest()


def doc(f):
    return json.loads(f.read_text(encoding="utf-8-sig"))


def verify_manifest():
    seen = set()
    for line in (ROOT/"review/SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        sha,name = line.split("  ",1)
        p = (ROOT/name).resolve()
        require(ROOT in p.parents and name not in seen and p.is_file() and digest(p)==sha,
                "missing, unsafe, duplicate or altered file: "+name)
        seen.add(name)
    require({"README.md","report.md","API.md","study.py","independent.py","cooling/engine.py",
             "review/README.md","review/acceptance.json","results/run_01/completed.json",
             "results/run_02/completed.json"}<=seen,"incomplete revision manifest")
    print("Delivery manifest:",len(seen),"files verified")


def export_hashes(directory):
    m = doc(directory/"completed.json")
    actual = {p.relative_to(directory).as_posix():digest(p) for p in directory.rglob("*")
              if p.is_file() and p.name!="completed.json"}
    require(actual==m["sha256"],"unlisted or changed exports")
    require(m["version"]=="1.0.1" and m["formal"] is False and m["field_accuracy_verified"] is False,
            "check version and scope")
    for name,sha in m["inputs_sha256"].items():
        p = (ROOT/name).resolve()
        require(ROOT in p.parents and p.is_file() and digest(p)==sha,"changed input "+name)
    actual["completed.json"]=digest(directory/"completed.json")
    return actual


def counts(folder):
    for name,n in [("trace.csv",69120),("windows.csv",384),("hourly.csv",96),("metrics.csv",4),
                   ("refined/trace.csv.gz",138240),("flex.csv",273),("refined/flex.csv",273),
                   ("response.csv",8),("scenarios.csv",13),("fixed/continuity.csv",12),
                   ("fixed/balances.csv",1452),("shifted/balances.csv",1573)]:
        fn=gzip.open if name.endswith(".gz") else open
        with fn(folder/name,"rt",encoding="utf-8-sig",newline="") as f:
            require(sum(1 for _ in f)==n+1,"row count "+name)
    for name,target in [("flex.csv",(141,105,27)),("refined/flex.csv",(118,147,8))]:
        with (folder/name).open(encoding="utf-8",newline="") as f:
            rows=list(csv.DictReader(f))
        keys={(x["strategy"],x["mass_mode"],float(x["request"]),float(x["duration_min"])) for x in rows}
        require(len(keys)==273 and all(x["complete"]=="true" for x in rows),"coverage")
        require(all((x["qualified_min_kW"]!="")==(x["feasible"]=="true") for x in rows),
                "ineligible amount")
        require(Counter(x["reason"] or "ok" for x in rows)==dict(zip(
                ("ok","ramp_cap_conflict","temperature_band"),target)),"reason counts")


def receipts(number, files):
    review=ROOT/"review"
    after=review/("after_"+number)
    record=doc(after/"summary.json")
    require(record["revision_checks_passed"] is True and record["export_hashes"]==files
            and not record["original_changed"] and not record["model_changed_during_test"],
            "automated checks or binding to exports")
    require(all(v["passed"] for v in record["runs"].values()),"component check")
    for path,sha in doc(after/"model_files.json").items():
        p=(ROOT/path).resolve()
        require(ROOT in p.parents and digest(p)==sha,"source differs from acceptance: "+path)
    a=doc(review/("independent_"+number+".json"))
    require(a["passed"] and a["manifest"]["complete_manifest_sha256"]==files["completed.json"]
            and a["audit_sha256"]==digest(ROOT/"independent.py")
            and a["manifest"]["audit_module_sha256"]==digest(ROOT/"recompute.py"),"independent coverage")
    link=doc(review/("link_"+number)/"connection.json")
    require(link["passed"] and [link["sources"][k]["calculated_windows"] for k in
            ("demo","v02_model_it","v02_gap_it")]==[96,96,40],"IT coverage")
    print("Batch",number,len(files),"files, automated and independent receipts consistent")


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--exports",type=Path,help="check an individual freshly generated folder")
    cli.add_argument("--compare",type=Path,help="compare a second folder to --exports")
    a=cli.parse_args()
    if a.exports:
        counts(a.exports)
        primary=export_hashes(a.exports)
        if a.compare:
            require(primary==export_hashes(a.compare),"batch mismatch")
        print("Local exports verified",len(primary))
        return
    require(not a.compare,"specify --exports")
    verify_manifest()
    previous=None
    for num in ["01","02"]:
        folder=ROOT/"results"/("run_"+num)
        counts(folder)
        files=export_hashes(folder)
        receipts(num,files)
        require(previous is None or previous==files,"different replications")
        previous=files
    print("Consistency checks passed. Research review pending. No field validation.")


if __name__=="__main__":
    main()
