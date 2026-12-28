"""Independent batch driver. No reads from previous runs or external models."""
import argparse
import csv
from fractions import Fraction
import math
from pathlib import Path

import auxiliary

DAY = "start duration_s it_kW cooling_kW profile_only_kW".split()
CONFIG = "load_fraction it_design_kW cooling_kW area_m2 q_W_m2".split()
WINDOWS = ("scenario start duration_s it_kW cooling_kW other_aux_kW other_aux_kWh "
           "center_kW supply_loss_kW center_kWh delta_kW relative_delta").split()
SUMMARY = ("scenario other_aux_kWh center_kWh supply_loss_kWh peak_kW peak_start "
           "max_abs_delta_kW max_abs_relative_delta delta_kWh relative_delta").split()
LOAD = ("load_fraction it_kW cooling_kW other_aux_kW center_kW supply_loss_kW "
        "aux_inlet_kW terminal_share inlet_share").split()
IT, NON = Fraction("0.95"), Fraction("0.98")


def read(path, header):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        if next(reader, None) != header:
            raise ValueError(f"{path.name}: expected {header}")
        return [dict(zip(header, row, strict=True)) for row in reader]


def number(s):
    x = float(s)
    if not math.isfinite(x) or x < 0:
        raise ValueError(f"invalid nonnegative number {s!r}")
    return x


def ratio(a, b):
    return a / b if b else None


def inlet(i, c, b):
    # Exact decimal ranking prevents a later mathematically equal peak winning by 1 ulp.
    return Fraction(str(i)) / IT + (Fraction(str(c)) + Fraction(str(b))) / NON


def earliest_peak(rows):
    return max(rows, key=lambda x: inlet(x["it_kW"], x["cooling_kW"], x["other_aux_kW"]))


def scenario_rows(name, day, power):
    result = []
    for raw, aux in zip(day, power, strict=True):
        i, c, b = raw["it_kW"], raw["cooling_kW"], aux["other_aux_kW"]
        p = inlet(i, c, b)
        loss = p - sum(Fraction(str(x)) for x in (i, c, b))
        sec = raw["duration_s"]
        result.append(dict(scenario=name, start=raw["start"], duration_s=sec, it_kW=i,
                           cooling_kW=c, other_aux_kW=b, other_aux_kWh=aux["other_aux_kWh"],
                           center_kW=float(p), supply_loss_kW=float(loss), center_kWh=float(p*sec/3600)))
    return result


def summarize(name, rows, base):
    for row, ref in zip(rows, base, strict=True):
        if (row["start"], row["duration_s"]) != (ref["start"], ref["duration_s"]):
            raise ValueError("unaligned baseline")
        change = row["center_kW"] - ref["center_kW"]
        row.update(delta_kW=change, relative_delta=ratio(change, ref["center_kW"]))
    peak = earliest_peak(rows)
    energy = math.fsum(w["center_kWh"] for w in rows)
    base_energy = math.fsum(w["center_kWh"] for w in base)
    diff = energy - base_energy
    relative = [abs(w["relative_delta"]) for w in rows if w["relative_delta"] is not None]
    return dict(scenario=name, other_aux_kWh=math.fsum(w["other_aux_kWh"] for w in rows),
                center_kWh=energy, supply_loss_kWh=math.fsum(
                    w["supply_loss_kW"] * w["duration_s"] / 3600 for w in rows),
                peak_kW=peak["center_kW"], peak_start=peak["start"],
                max_abs_delta_kW=max(abs(w["delta_kW"]) for w in rows),
                max_abs_relative_delta=max(relative, default=None),
                delta_kWh=diff, relative_delta=ratio(diff, base_energy))


def daily(data):
    day = read(data / "day.csv", DAY)
    cases = read(data / "cases.csv", ["scenario", "scale"])
    windows, profile = [], []
    for row in day:
        seconds = int(row["duration_s"])
        for k in DAY[2:]:
            row[k] = number(row[k])
        row["duration_s"] = seconds
        windows.append(dict(start=row["start"], duration_s=seconds))
        b = row["profile_only_kW"]
        profile.append(dict(other_aux_kW=b, other_aux_kWh=b * seconds / 3600))
    if not windows or any(w["duration_s"] <= 0 for w in windows):
        raise ValueError("invalid day windows")
    mean = math.fsum(w["other_aux_kWh"] for w in profile) * 3600 / sum(w["duration_s"] for w in windows)
    batches = {}
    for case in cases:
        name, scale = case["scenario"], case["scale"]
        if not name or name in batches or (name == "profile") != (scale == ""):
            raise ValueError("invalid scenario configuration")
        if name == "profile":
            power = profile
        else:
            power = auxiliary.series(windows, fixed_kW=mean * number(scale))["rows"]
        batches[name] = scenario_rows(name, day, power)
    if "base" not in batches or "profile" not in batches:
        raise ValueError("missing base or profile")
    totals = [summarize(k, values, batches["base"]) for k, values in batches.items()]
    return [w for rows in batches.values() for w in rows], totals


def loading(data):
    rows = []
    for row in read(data / "load.csv", CONFIG):
        rate, design, c, area, q = (number(row[k]) for k in CONFIG)
        i = design * rate
        b = auxiliary.point(area_m2=area, q_W_m2=q)["other_aux_kW"]
        p = inlet(i, c, b)
        contribution = p - inlet(i, c, 0)
        loss = p - sum(Fraction(str(x)) for x in (i, c, b))
        rows.append(dict(load_fraction=rate, it_kW=i, cooling_kW=c, other_aux_kW=b,
                         center_kW=float(p), supply_loss_kW=float(loss), aux_inlet_kW=float(contribution),
                         terminal_share=ratio(b, float(p)), inlet_share=ratio(float(contribution), float(p))))
    return rows


def study(data, out):
    if out.exists():
        raise FileExistsError(out)
    rows, totals = daily(data)
    loads = loading(data)
    out.mkdir(parents=True, exist_ok=False)
    for name, header, records in [("windows", WINDOWS, rows), ("summary", SUMMARY, totals),
                                   ("load", LOAD, loads)]:
        with (out / f"{name}.csv").open("x", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=header, lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)
        print(name, len(records))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    study(args.data, args.out)
