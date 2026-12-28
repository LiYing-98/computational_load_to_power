"""Supplementary Decimal audit of the three synthetic studies, using CSVs only."""
import argparse
import csv
import json
from decimal import Decimal as D, localcontext
from pathlib import Path


ABS, REL = D("1e-8"), D("1e-10")
U, V = D("0.95"), D("0.98")


def read(path, count):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        rows = list(reader)
        fields = reader.fieldnames or []
    if (len(rows) != count or len(set(fields)) != len(fields)
            or any(None in row or None in row.values() for row in rows)):
        raise ValueError(f"Bad table shape: {path.name}")
    return rows


def audit(data, run):
    day = read(data / "day.csv", 96)
    cases = read(data / "cases.csv", 6)
    windows = read(run / "windows.csv", len(day) * len(cases))
    summaries = read(run / "summary.csv", len(cases))
    base = next(row for row in summaries if row["scenario"] == "base")
    hours = [D(row["duration_s"]) / 3600 for row in day]
    profile = [D(row["profile_only_kW"]) for row in day]
    profile_energy = sum(b * h for b, h in zip(profile, hours))
    mean = profile_energy / sum(hours)
    base_peak = max(D(row["it_kW"]) * V + (D(row["cooling_kW"]) + mean) * U
                    for row in day) / (U * V)
    failures, maxima, scenarios, loads = [], {}, {}, []
    comparisons = 0

    def check(metric, where, actual, expected):
        nonlocal comparisons
        comparisons += 1
        actual, expected = D(actual), D(expected)
        if not actual.is_finite() or not expected.is_finite():
            raise ValueError(f"Non-finite {metric} at {where}")
        diff = actual - expected
        if metric not in maxima or abs(diff) > maxima[metric]["max_abs"]:
            maxima[metric] = dict(max_abs=abs(diff), signed=diff, first=where)
        if abs(diff) > max(ABS, REL * max(abs(actual), abs(expected))):
            failures.append(dict(metric=metric, at=where, actual=actual, expected=expected))

    check("profile_kWh", "day", profile_energy, 296)
    for k, (case, summary) in enumerate(zip(cases, summaries)):
        name = case["scenario"]
        if summary["scenario"] != name:
            raise ValueError(f"Wrong summary order at {name}")
        rows = windows[k * len(day):(k + 1) * len(day)]
        terminal = aux = inlet = loss = D(0)
        scores, changes, ratios = [], [], []
        for j, (raw, row, h) in enumerate(zip(day, rows, hours)):
            stamp = raw["start"]
            pos = f"{name}/{stamp}"
            if (row["scenario"], row["start"], row["duration_s"]) != (name, stamp, raw["duration_s"]):
                raise ValueError(f"Window identity mismatch at {pos}")
            i, c = D(raw["it_kW"]), D(raw["cooling_kW"])
            b = profile[j] if name == "profile" else D(case["scale"]) * mean
            p, l = D(row["center_kW"]), D(row["supply_loss_kW"])
            ref = i / U + (c + mean) / V
            delta = (b - mean) / V
            changes.append(delta)
            ratios.append(delta / ref)
            # A common positive factor U*V preserves the peak order without division.
            scores.append(i * V + (c + b) * U)
            check("terminal_aux_kW", pos, row["other_aux_kW"], b)
            check("inlet_kW", pos, p, i / U + (c + b) / V)
            check("power_balance_kW", pos, p, i + c + b + l)
            check("aux_integral_kWh", pos, row["other_aux_kWh"], b * h)
            check("inlet_integral_kWh", pos, row["center_kWh"], p * h)
            check("energy_balance_kWh", pos, row["center_kWh"], (i + c + b + l) * h)
            check("direct_effect_kW", pos, p - ref, delta)
            check("delta_kW", pos, row["delta_kW"], delta)
            check("relative_delta", pos, row["relative_delta"], delta / ref)
            terminal += (i + c + b) * h
            aux += D(row["other_aux_kWh"])
            inlet += D(row["center_kWh"])
            loss += l * h

        peak = max(scores) / (U * V)
        start = day[scores.index(max(scores))]["start"]
        if summary["peak_start"] != start:
            failures.append(dict(metric="peak_start", at=name, expected=start, actual=summary["peak_start"]))
        change = D(0) if name == "profile" else (D(case["scale"]) - 1) * profile_energy / V
        check("day_energy_balance_kWh", name, inlet, terminal + loss)
        check("day_direct_effect_kWh", name, inlet - D(base["center_kWh"]), change)
        for field, value in dict(other_aux_kWh=aux, center_kWh=inlet, supply_loss_kWh=loss,
                                 peak_kW=peak, max_abs_delta_kW=max(map(abs, changes)),
                                 max_abs_relative_delta=max(map(abs, ratios)), delta_kWh=change,
                                 relative_delta=change / D(base["center_kWh"])).items():
            check("summary_" + field, name, summary[field], value)
        scenarios[name] = dict(peak_start=start, peak_kW=peak, delta_kWh=change,
                               peak_difference_kW=peak - base_peak,
                               max_abs_delta_kW=max(map(abs, changes)),
                               max_abs_relative_delta=max(map(abs, ratios)))
        if name == "profile":
            for field in ("other_aux_kWh", "center_kWh", "supply_loss_kWh"):
                check("matched_" + field, "profile-base", summary[field], base[field])
            if not min(changes) < 0 < max(changes):
                failures.append("Expected within-day differences in both directions")

    for raw, output in zip(read(data / "load.csv", 5), read(run / "load.csv", 5)):
        fraction = D(raw["load_fraction"])
        i, c = fraction * D(raw["it_design_kW"]), D(raw["cooling_kW"])
        b = D(raw["area_m2"]) * D(raw["q_W_m2"]) / 1000
        p = i / U + (c + b) / V
        contribution = p - (i / U + c / V)
        values = dict(load_fraction=fraction, it_kW=i, cooling_kW=c, other_aux_kW=b,
                      center_kW=p, supply_loss_kW=p - i - c - b, aux_inlet_kW=contribution,
                      terminal_share=b / p, inlet_share=contribution / p)
        for field, value in values.items():
            check("load_" + field, raw["load_fraction"], output[field], value)
        loads.append(values)

    # Independent hand anchors for I=950, C=98. Actual API calls are in check_psd.py.
    manual = dict(area=dict(area_m2=2000, q_W_m2=2.45, other_aux_kW=4.9, duration_s=900,
                            other_aux_kWh=1.225, center_kW=1105, supply_loss_kW=52.1),
                  zero=dict(other_aux_kW=0, center_kW=1100, supply_loss_kW=52),
                  unknown=dict(other_aux_kW=None, center_kW=None, supply_loss_kW=None,
                               known_center_kW=1100, known_supply_loss_kW=52))
    check("anchor_kWh", "area", loads[-1]["other_aux_kW"] / 4, "1.225")
    check("anchor_kW", "area", loads[-1]["center_kW"], 1105)
    check("anchor_loss_kW", "area", loads[-1]["supply_loss_kW"], "52.1")
    return dict(ok=not failures, failures=failures, comparisons=comparisons,
                abs_tol=ABS, rel_tol=REL, maxima=maxima, fixed_mean_kW=mean,
                scenarios=scenarios, loads=loads, hand_reference=manual)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("--data", "--run", "--out"):
        parser.add_argument(flag, type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8", newline="\n") as stream:
        try:
            with localcontext() as context:
                context.prec = 50
                result = audit(args.data, args.run)
                text = json.dumps(result, default=float, allow_nan=False, indent=2)
        except (ArithmeticError, OSError, ValueError, csv.Error, KeyError, StopIteration) as exc:
            result = dict(ok=False, failures=[f"{type(exc).__name__}: {exc}"])
            text = json.dumps(result, indent=2)
        stream.write(text + "\n")
    print("ok =", result["ok"], "numeric checks =", result.get("comparisons", 0))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
