"""公开复核入口。仅标准库，逐条复算历史请求，另从服务器功率曲线重建研究表。"""
import csv
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

from external import estimate, FIELDS

ROOT = Path(__file__).resolve().parent


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def table(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main():
    entries = (ROOT/"SHA256SUMS.txt").read_text(encoding="utf8").splitlines()
    for line in entries:
        sha, path = line.split("  ", 1)
        check(hashlib.sha256((ROOT/path).read_bytes()).hexdigest() == sha, path)
    print("SHA256 OK", len(entries), flush=True)
    subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"], cwd=ROOT, check=True)
    records = (ROOT/"audit/checks/actual.jsonl").read_text(encoding="utf8").splitlines()
    check(len(records) == 714, "unexpected audit size")
    for i, line in enumerate(records, 1):
        item = json.loads(line)
        current = estimate(item["window"], item["plan"])
        previous = item["actual"]
        check(not item["error"] and current["formal"] is False and
              current["status"] == previous["status"], f"row {i} status")
        for key in FIELDS:
            actual, old = current[key], previous[key]
            check((old is None and actual is None) or
                  (type(old) in (float, int) and type(actual) in (float, int) and
                   abs(old-actual) <= 1e-6), f"row {i} {key}")
    print("Replay OK", len(records), flush=True)
    with tempfile.TemporaryDirectory() as temp:
        target = Path(temp)/"recomputed"
        subprocess.run([sys.executable,"-B","study.py","--out",str(target)],cwd=ROOT,check=True)
        summaries = table(target/"scenarios.csv")
        reference = {r["case"]:r for r in table(ROOT/"audit/checks/daily.csv")}
        check(len(summaries)==len(reference)==7, "scenario count")
        for row in summaries:
            for k, refkey in (("it_day_kWh","day_it_kWh"),("mean_it_kW","mean_it_kW"),
                              ("peak_15min_it_kW","peak_15min_it_kW"),("valid_it_s","valid_it_seconds")):
                x, y = row[k], reference[row["case"]][refkey]
                check(x==y or (x and y and abs(float(x)-float(y))<=1e-6),row["case"]+" "+k)
        day = table(target/"v02_model_it.csv")
        check(len(day)==96 and all(row["shared_kW"] and row["it_kW"] for row in day), "exports")
        day_kwh = math.fsum(float(r["it_kWh"]) for r in day)
        check(abs(day_kwh-float(reference["demo"]["day_it_kWh"]))<=1e-6, "V0.2 IT energy")
        print("PASS: 7 scenarios, 96 V0.2 windows, IT kWh =",day_kwh)


if __name__=="__main__":
    main()
