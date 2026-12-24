"""Verify the published snapshot with Python 3.9+ and no external dependencies."""
import csv
import hashlib
import json
from pathlib import Path
from itertools import zip_longest

root = Path(__file__).resolve().parent

def check(test, message):
    if not test:
        raise ValueError(message)

def rows(path):
    with (root / path).open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)

def unique(path, key, count):
    entries = list(rows(path))
    keys = {r[key] for r in entries}
    check(len(entries) == len(keys) == count and "" not in keys, path)
    return entries

def verify():
    manifest = list(rows("PUBLIC_MANIFEST.csv"))
    files = {r["path"]: r for r in manifest}
    check(len(files) == len(manifest), "duplicate paths")
    original = {r['path']: r['sha256'] for r in rows("reproducibility/outputs.csv")}
    check(len(original) == 171, "source manifest")
    for path, r in files.items():
        check((root / path).resolve().is_relative_to(root), path)
        data = (root / path).read_bytes()
        check(hashlib.sha256(data).hexdigest() == r["sha256"] and len(data) == int(r["bytes"]), path)
        if path in original:
            check(r["local_sha256"] == original[path], path)
        if r["local_sha256"] and r["local_sha256"] != r["sha256"]:
            check(r["change"] in ("field_masking","reading_note"), path)
    check({p for p, r in files.items() if r["local_sha256"]} ==
          set(original) | {"reproducibility/outputs.csv", "reproducibility/tests.txt"}, "missing outputs")
    chunks = {}
    for r in rows("web/parts.csv"):
        chunks.setdefault(r["table"], []).append(r)
    for table, parts in chunks.items():
        count = 0
        def joined():
            nonlocal count
            for part in parts:
                start = count + 1
                for row in rows(part["file"]):
                    count += 1
                    yield row
                check(start == int(part["first"]) and count == int(part["last"]), part["file"])
        for whole, piece in zip_longest(rows(table), joined()):
            check(whole == piece, table + " split mismatch")
    runs = unique("data/runs.csv","run_id",375)
    ids = {r["run_id"] for r in runs}
    windows = unique("data/windows.csv","window_id",6081)
    contrasts = unique("results/contrasts.csv","contrast_id",1218)
    check({r['run_id'] for r in windows} <= ids, "run linkage")
    errors = [abs(float(r["mean_W"]) * float(r["valid_s"]) / 3600000 - float(r["energy_kWh"])) for r in windows]
    differences = [abs(float(r["p1_W"])-float(r["p0_W"])-float(r["delta_W"])) for r in contrasts]
    check(all(x < 1e-8 for x in errors), "energy consistency")
    check(all(x < 1e-6 for x in differences), "contrast consistency")
    for path in ("survey/runs.csv", "data/runs.csv"):
        masked = [r for r in rows(path) if r["source_id"] == "S05"]
        check(len(masked) == 8 and all(not r[k] for r in masked for k in ("original_job_id","wall_s","run_state")), path)
    for path in ("boards/windows.csv", "data/windows.csv"):
        masked = [r for r in rows(path) if r["family_id"] == "S15b"]
        check(len(masked) == 1012 and all(not r[k] for r in masked for k in
              ("start_mJ","end_mJ","temp_start_C","temp_end_C","start_processes","end_processes")), path)
    check(all(not r[k] for r in rows("survey/mit_clock.csv") for k in ("slurm_s","slurm_state","exit_code")), "Slurm")
    decisions = unique("audit/acceptance.csv","check_id",28)
    check({r["check_id"]:r["status"] for r in decisions if r["status"] != "PASS"} ==
          {"E01":"BLOCKED","E02":"BLOCKED"}, "acceptance")
    figures = unique("figures/index.csv", "figure_id", 8)
    check(all(r[k] in files for r in figures for k in ("file_path","vector")), "figures")
    print(json.dumps(dict(verified_files=len(files), source_outputs=173, partitioned_tables=len(chunks),
          parts=sum(map(len, chunks.values())), run_rows=len(ids), windows=len(errors), contrasts=len(differences),
          max_energy_error_kWh=max(errors), max_delta_error_W=max(differences),
          figures=len(figures), accepted=26, blocked=["E01","E02"]), indent=2))

if __name__ == "__main__":
    verify()
