"""Offline review of the public Node/step1 results. Standard library only."""
from pathlib import Path
import csv
import hashlib
import json
import math
import re
from collections import defaultdict
from statistics import mean, median, stdev

ROOT = Path(__file__).resolve().parents[1]


def check(test, label):
    if not test:
        raise ValueError(label)


def close(a, b, tol=1e-6):
    check(math.isclose(float(a), float(b), rel_tol=0, abs_tol=tol), (a, b))


def rows(name):
    with (ROOT / name).open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def index(table, key):
    d = {r[key]: r for r in table}
    check(len(d) == len(table), ("duplicate", key))
    return d


def group(table, *keys):
    g = defaultdict(list)
    for r in table:
        g[tuple(r[k] for k in keys)].append(r)
    return g


def contents():
    manifest = "reproducibility/public_manifest.json"
    files = json.loads((ROOT / manifest).read_bytes())["files"]
    for name, digest in files.items():
        p = (ROOT / name).resolve()
        check(p.is_relative_to(ROOT) and p.is_file(), name)
        check(hashlib.sha256(p.read_bytes()).hexdigest() == digest, name)
        if p.suffix == ".md":
            for target in re.findall(r'\]\(([^)]+)\)', p.read_text("utf-8-sig")):
                if target.startswith(("https://", "http://", "#", "mailto:")):
                    continue
                link = (p.parent / target.split("#")[0]).resolve().relative_to(ROOT).as_posix()
                check(link in files or link == manifest, (name, target))
    return len(files)


def literature():
    data = rows("analysis_literature.csv")
    ids = index(data, "summary_id")
    check(len(ids) == 10 and {r["source_id"] for r in data} == {"S02"}, "S02")
    for r in data:
        check(r["grade_G"] == r["grade_GC"] == "reported", r["summary_id"])
        rg = float(r["N_W"]) - float(r["G_W"])
        rgc = rg - float(r["C_W"])
        close(rg, r["R_G_W"])
        close(rgc, r["R_GC_W"])
        close(rgc - float(r["D_W"]), r["other_calc_W"])
        close(float(r["other_calc_W"]) - float(r["other_reported_W"]), r["closure_gap_W"])
    close(max(abs(float(r["closure_gap_W"])) for r in data), 1)
    groups = group(data, "model")
    expected = {"Qwen3.8-27B": (1317.8, 603.6, 248.2), "gpt-oss-20b": (921.2, 550, 236.4)}
    for model, target in expected.items():
        g = groups[model,]
        check(sorted(int(r["req_s"]) for r in g) == [1, 2, 4, 8, 16], model)
        for col, ref in zip(["N_W", "R_G_W", "R_GC_W"], target):
            close(mean(float(r[col]) for r in g), ref)
    pairs = rows("04_dynamics/matched_changes.csv")
    check(len(pairs) == 16 and len(group(pairs, "from_id", "to_id")) == 14, "S02 pairs")
    for row in pairs:
        a, b = ids[row["from_id"]], ids[row["to_id"]]
        check(a["deployment"] == b["deployment"], "deployment")
        for k in ("N_W", "G_W", "C_W", "D_W", "R_G_W", "R_GC_W", "other_calc_W"):
            close(float(b[k]) - float(a[k]), row["delta_" + k])
    return len(data)


def node():
    windows = index(rows("analysis_windows.csv"), "run_id")
    data = rows("analysis_node_1s.csv")
    traces = group(data, "run_id")
    meta = index(rows("04_dynamics/supplement/mlperf_source_rows.csv"), "run_id")
    check(meta["N02_03"]["duplicate_of"] == "N02_01", "duplicate attribution")
    check(meta["N02_03"]["trace_sha256"] == meta["N02_01"]["trace_sha256"], "trace hash")
    check(set(meta) - {"N02_03"} == set(windows), "trace IDs")
    scale = rows("04_dynamics/temporal_metrics.csv")
    secs = index([r for r in scale if int(r["scale_s"]) == 1], "run_id")
    matched = index(rows("04_dynamics/supplement/matched_native_minute.csv"), "run_id")
    check(len(scale) == 49 and len(windows) == len(traces) == 7 and len(data) == 16581, "N02")
    close(sum(float(r["duration_s"]) for r in windows.values()), 16588.715, 1e-5)
    for key, w in windows.items():
        check(w["grade_N"] == "verified" and w["grade_G"] == w["grade_GC"] == "blocked", key)
        check(not w["R_G_W"] and not w["R_GC_W"], key)
        t = sorted(traces[key,], key=lambda r: float(r["elapsed_s"]))
        power = [float(r["N_W"]) for r in t]
        for i, r in enumerate(t):
            close(float(r["elapsed_s"]) - float(t[0]["elapsed_s"]), i)
        s = secs[key]
        close(s["n_complete"], len(power))
        close(s["complete_mean_W"], mean(power))
        close(s["sd_W"], stdev(power))
        close(w["N_W"], s["all_valid_mean_W"])
        close(w["N_W"], float(s["actual_energy_J"]) / float(w["duration_s"]))
        minutes = group(t, "minute_id")
        full = [[float(r["N_W"]) for r in v] for v in minutes.values() if len(v) == 60]
        fine = [v for block in full for v in block]
        coarse = [mean(block) for block in full]
        m = matched[key]
        close(len(full), m["n_full_minutes"])
        close(len(fine), m["common_s"])
        close(mean(fine), m["mean_W"])
        close(mean(coarse), m["mean_W"])
        if len(full) >= 10:
            close(stdev(fine), m["sd_1s_W"])
            close(stdev(coarse), m["sd_60s_W"])
        else:
            check(not m["sd_1s_W"] and not m["sd_60s_W"], key)
    return len(data)


def dram():
    data = rows("analysis_dram.csv")
    check(len(index(data, "run_id")) == 274, "S03 runs")
    cells = group(data, "scan_group_id", "max_num_seqs")
    levels = rows("03_characteristics/dram_levels.csv")
    refs = index(rows("03_characteristics/dram_by_scan.csv"), "scan_group_id")
    check(len(cells) == len(levels) == 271 and len(refs) == 36, "S03 cells")
    by_scan = defaultdict(list)
    for r in levels:
        key = r["scan_group_id"]
        cell = cells[key, r["max_num_seqs"]]
        close(len(cell), r["n_runs"])
        v = mean(float(x["D_proxy_W"]) for x in cell)
        close(v, r["D_W"])
        by_scan[key].append(v)
    check(set(by_scan) == set(refs), "scan keys")
    ranges = []
    for key, values in by_scan.items():
        span = max(values) - min(values)
        close(span, refs[key]["range_W"])
        if refs[key]["scan_tier"] == "primary":
            ranges.append(span)
    check(len(ranges) == 31 and sum(r["scan_tier"] == "primary" for r in data) == 260, "primary runs")
    check(sum(r["scan_tier"] == "primary" for r in levels) == 257, "primary cells")
    close(median(ranges), 1.519325515610987)
    close(max(ranges), 4.867684897673984)
    return len(data)


def scenarios():
    cases = rows("05_reference/aggregation_checks.csv")
    for r in cases:
        node_w = sum(float(r[c]) for c in ("G_W", "C_W", "R_GC_W"))
        close(node_w, r["node_W"])
        if r["case"] == "B2":
            close(node_w + float(r["outside_W"]), r["total_W"])
            check(r["scope"] == "hypothetical", r["scenario"])
    check({r["scenario"]: float(r["total_W"]) for r in cases if r["case"] == "B2"}
          == {"concentrated": 5200, "spread": 5500}, "B2")
    return len(cases)


if __name__ == "__main__":
    print(json.dumps(dict(hashed_files=contents(), S02=literature(), N02_complete_seconds=node(),
                          S03=dram(), examples=scenarios(), review="PASS")))
