"""Compute one independent batch from the three input CSVs. No upstream imports."""
import argparse
import csv
import json
import math
import re
from pathlib import Path

import psd

LOADS = ("it_kW", "cooling_kW", "other_aux_kW")
COLUMNS = ("start", "duration_s", *LOADS)
DAY = (*COLUMNS, "center_kW", "supply_loss_kW", "center_kWh", "supply_loss_kWh",
       "status", "supply_efficiency", "it_supply_loss_kW", "cooling_supply_loss_kW",
       "aux_supply_loss_kW")
PARAMS = ("scenario", "eta_IT", "eta_nonIT")
GRID = (*PARAMS, "center_kWh", "supply_loss_kWh", "supply_efficiency",
        "peak_kW", "peak_start", "max_abs_delta_kW", "delta_kWh", "relative_delta")


def records(path, columns):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != list(columns):
            raise ValueError(f"{path.name}: expected columns {columns}")
        for i, row in enumerate(reader, 2):
            if len(row) != len(columns):
                raise ValueError(f"{path.name} line {i}: wrong number of columns")
            yield dict(zip(columns, row))


def numeric(text, key):
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?", text):
        raise ValueError(f"{key}: invalid numeric cell {text!r}")
    x = float(text)
    if not math.isfinite(x):
        raise ValueError(f"{key}: non-finite value")
    return x


def read_windows(path):
    windows = []
    for row in records(path, COLUMNS):
        if not re.fullmatch("[0-9]+", row["duration_s"]):
            raise ValueError("duration_s: expected integer seconds")
        row["duration_s"] = int(row["duration_s"])
        for k in LOADS:
            row[k] = None if row[k] == "" else numeric(row[k], k)
        windows.append(row)
    return windows


def read_configs(path):
    configs = {}
    for row in records(path, PARAMS):
        name = row["scenario"]
        if not name.strip() or name in configs:
            raise ValueError(f"missing or duplicate scenario {name!r}")
        configs[name] = {k: numeric(row[k], k) for k in PARAMS[1:]}
    if "base" not in configs:
        raise ValueError("missing base scenario")
    return configs


def compare(name, config, run, baseline):
    rows = run["rows"]
    peak = max(rows, key=lambda row: row["center_kW"])
    diffs = [abs(a["center_kW"] - b["center_kW"])
             for a, b in zip(rows, baseline["rows"], strict=True)]
    base_energy = baseline["summary"]["center_kWh"]
    delta = run["summary"]["center_kWh"] - base_energy
    return dict(run["summary"], **config, scenario=name, peak_kW=peak["center_kW"],
                peak_start=peak["start"], max_abs_delta_kW=max(diffs),
                delta_kWh=delta, relative_delta=delta/base_energy if base_energy else None)


def export(path, columns, rows):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, columns, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def study(data, out):
    loads = read_windows(data / "day.csv")
    configs = read_configs(data / "scenarios.csv")
    base = psd.series(loads, **configs["base"])
    if base["summary"]["status"] != "complete":
        raise ValueError("day.csv: incomplete loads cannot be used for daily comparisons")
    grid = []
    for name, params in configs.items():
        run = base if name == "base" else psd.series(loads, **params)
        grid.append(compare(name, params, run, base))
    partial = psd.series(read_windows(data / "partial.csv"))
    out.mkdir(parents=True, exist_ok=False)
    export(out / "day.csv", DAY, base["rows"])
    export(out / "sensitivity.csv", GRID, grid)
    with (out / "partial.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(partial, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")
    print(json.dumps({"version": psd.__version__, "scenarios": len(grid),
                      "base": base["summary"], "partial": partial["summary"]}, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    options = parser.parse_args()
    study(options.data, options.out)
