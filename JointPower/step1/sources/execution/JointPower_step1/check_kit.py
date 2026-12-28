#!/usr/bin/env python3
"""Read-only JointPower input checks. Optional receipts must be new and outside this kit."""
import argparse
import csv
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re
import sys

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
MANIFEST = "SHA256SUMS.txt"
DAY = 86400
START = datetime.fromisoformat("2026-01-01T00:00:00+08:00")
HOSTS = tuple(f"T{i:02}" for i in range(1, 9))
FILES = ("demand.csv", "weather.csv", "train_base.json", "train_shift.json",
         "train_r200.json", "train_states.csv")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_manifest():
    manifest = ROOT / MANIFEST
    require(not manifest.is_symlink() and manifest.is_file(), "missing or unsafe manifest")
    seen = set()
    for n, line in enumerate(manifest.read_text(encoding="utf-8-sig").splitlines(), 1):
        where = f"{MANIFEST}:{n}"
        match = re.fullmatch(r"([0-9A-Fa-f]{64})  (.+)", line)
        require(match, f"{where}: expected SHA-256, two spaces, relative path")
        expected, name = match.groups()
        require(not re.search(r'[\\:\x00-\x1f]', name), f"{where}: unsafe path")
        target = ROOT
        for part in name.split("/"):
            require(part not in ("", ".", "..") and not part.endswith((" ", "."))
                    and not PureWindowsPath(part).is_reserved(), f"{where}: unsafe path")
            target = target / part
            require(not target.is_symlink(), f"{where}: symlink")
        require(target.resolve().is_relative_to(ROOT) and target.is_file(),
                f"{where}: missing or unsafe file {name}")
        require(not target.samefile(manifest) and name not in seen, f"{where}: self or duplicate")
        seen.add(name)
        digest = hashlib.sha256()
        with target.open("rb") as src:
            for chunk in iter(lambda: src.read(1024 * 1024), b""):
                digest.update(chunk)
        require(digest.hexdigest() == expected.lower(), f"SHA-256 mismatch: {name}")
    for name in ["check_kit.py", *("data/" + x for x in FILES)]:
        require(name in seen, f"not listed: {name}")
    return {"listed_files_verified": len(seen), "unlisted_files": "ignored"}


def rows(name, fields):
    with (DATA / name).open(encoding="utf-8-sig", newline="") as src:
        reader = csv.reader(src, strict=True)
        header = fields.split(",")
        require(next(reader, None) == header, f"{name}: invalid header")
        for row in reader:
            require(len(row) == len(header), f"{name}:{reader.line_num}: invalid width")
            yield row


def check_series():
    demand = list(rows("demand.csv", "slot,start,duration_s,A,B,C,D"))
    weather = list(rows("weather.csv", "site,series,start,duration_s,T_out_C,solar_W_m2,evidence"))
    require(len(demand) == len(weather) == 96, "require 96 demand and weather windows")
    temps, sun = [], []
    for i, (d, w) in enumerate(zip(demand, weather)):
        clock = [(START + timedelta(seconds=900 * i)).isoformat(), "900"]
        require(d[:3] == [str(i), *clock], f"demand clock at slot {i}")
        require(w[:4] == ["planning_site", "day", *clock] and w[6] == "synthetic_scenario",
                f"weather clock or metadata at slot {i}")
        for service, val in zip("ABCD", d[3:]):
            grid = {0.25, 0.5, 0.75, 1.0}
            if service in "CD":
                grid.update({0.1, 0.9})
            require(float(val) in grid, f"demand {service} at slot {i}")
        temp, solar = map(float, w[4:6])
        require(26 <= temp <= 36 and all(15 <= temp + k <= 45 for k in (-3, 3)),
                f"weather temperature at slot {i}")
        require(0 <= solar <= 700, f"weather solar at slot {i}")
        temps.append(temp)
        sun.append(solar)
    require((min(temps), max(temps)) == (26, 36), "unexpected temperature extrema")
    return {"start": START.isoformat(), "windows": 96, "duration_s": 900, "services": list("ABCD"),
            "temperature_C": [min(temps), max(temps)], "offsets_checked_C": [-3, 0, 3],
            "outside_domain_C": [15, 45], "solar_W_m2": [min(sun), max(sun)]}


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON key: {key}")
        result[key] = value
    return result


def invalid_number(token):
    raise ValueError(f"non-finite number: {token}")


def fields_equal(obj, expected, where):
    for key, value in expected.items():
        actual = obj.get(key)
        require(actual == value and type(actual) is type(value), f"{where}: invalid {key}")


def check_training(label):
    name = f"train_{label}.json"
    obj = json.loads((DATA / name).read_text(encoding="utf-8-sig"),
                     object_pairs_hook=unique_object, parse_constant=invalid_number)
    fields_equal(obj, dict(op="series", platform="Kestrel_EPYC9554x2_H100x4",
                           midnight_date="2026-01-01", utc_offset_min=480,
                           start_s=0, end_s=DAY), name)
    require(sorted(obj["inventory"]) == list(HOSTS), f"{name}: inventory")
    offset = 36000 if label == "shift" else 0
    rp = 200 if label == "r200" else 0
    starts = {"S1": 28800, "L1": 32400, "S2": 43200 - offset, "L2": 45900 - offset}
    require(sorted(j["job"] for j in obj["jobs"]) == sorted(starts), f"{name}: job list")
    expected = {}
    for job in obj["jobs"]:
        key = job["job"]
        start = starts[key]
        sd = key.startswith("S")
        fields_equal(job, dict(configuration="SD-04" if sd else "LoRA-04",
                               start_s=start, end_s=start + 7200), f"{name}/{key}")
        scenario = job["scenario"]
        require(scenario["model"] == "M0" and type(scenario["Rp_W"]) in (int, float)
                and scenario["Rp_W"] == rp, f"{name}/{key}: M0 Rp_W")
        for host in (HOSTS[:4] if sd else HOSTS[4:]):
            expected[key, host] = (start, start + 7200)
    by_host = {h: [] for h in HOSTS}
    events = {}
    for d in obj["deployments"]:
        key, host = d["job"], d["host"]
        where = f"{name}/{key}/{host}"
        require((key, host) in expected, f"{where}: unexpected or duplicate deployment")
        a, b = expected.pop((key, host))
        fields_equal(d, dict(start_s=a, end_s=b, state="active", exclusive=True), where)
        require(all(type(i) is int for i in d["active"]) and sorted(d["active"]) == list(range(4)),
                f"{where}: require slots 0-3")
        by_host[host].append((a, b, key))
        events[a] = events.get(a, 0) + 1
        events[b] = events.get(b, 0) - 1
    require(not expected, f"{name}: missing deployments {sorted(expected)}")
    for h, spans in by_host.items():
        spans.sort()
        require(all(x[1] <= y[0] for x, y in zip(spans, spans[1:])), f"{name}/{h}: overlap")
    running = peak = active_s = previous = 0
    for t, delta in sorted(events.items()):
        active_s += (t - previous) * running
        running += delta
        peak = max(peak, running)
        previous = t
    require((running, peak, active_s) == (0, 8, 32 * 3600), f"{name}: inventory accounting")
    return by_host, {"jobs": 4, "hosts": 8, "exclusive_slots_per_host": 4,
                     "start_s_by_job": starts, "active_host_hours": active_s // 3600,
                     "peak_active_hosts": peak, "model": "M0", "Rp_W": rp}


def check_states(schedules):
    groups = {(label, h): [] for label in ("base", "shift") for h in HOSTS}
    for label, h, sa, sb, state, job in rows("train_states.csv", "schedule,host,start_s,end_s,state,job"):
        where = f"train_states.csv/{label}/{h}/{sa}"
        require((label, h) in groups and sa.isascii() and sa.isdigit() and sb.isascii() and sb.isdigit(),
                f"{where}: schedule, host or time")
        a, b = int(sa), int(sb)
        require(0 <= a < b <= DAY, f"{where}: invalid interval")
        require((state == "active" and job != "") or (state == "off" and job == ""),
                f"{where}: state or job")
        groups[label, h].append((a, b, job))
    for (label, h), entries in groups.items():
        prev = 0
        active = []
        for a, b, job in sorted(entries):
            require(a == prev, f"train_states.csv/{label}/{h}: gap or overlap at {prev}")
            if job:
                if active and active[-1][1:] == (a, job):
                    active[-1] = (active[-1][0], b, job)
                else:
                    active.append((a, b, job))
            prev = b
        require(prev == DAY and active == schedules[label][h],
                f"train_states.csv/{label}/{h}: incomplete day or mismatched job")
    return {"schedules": ["base", "shift"], "host_days_checked": len(groups),
            "seconds_per_host_day": DAY, "states": ["active", "off"], "intervals": "[start,end)"}


def check():
    result = {"scope": "manifest integrity and scenario inputs only; no model or accuracy checks",
              "manifest": verify_manifest(), "aligned_inputs": check_series(), "training": {}}
    schedules = {}
    for label in ("base", "shift", "r200"):
        schedules[label], result["training"][label] = check_training(label)
    require(schedules["base"] == schedules["r200"], "r200 schedule differs from base")
    result["training_states"] = check_states(schedules)
    return {"ok": True, **result}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def main():
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--out", type=Path, help="New UTF-8 receipt outside the kit")
        out = parser.parse_args().out
        if out is not None:
            require(not out.resolve().is_relative_to(ROOT), "receipt must be outside the kit")
        result = check()
        line = json.dumps(result, allow_nan=False, sort_keys=True)
        if out is not None:
            with out.open("x", encoding="utf-8", newline="\n") as receipt:
                receipt.write(line + "\n")
    except Exception as error:
        print(json.dumps({"ok": False, "error": f"{type(error).__name__}: {error}"}))
        return 1
    print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
