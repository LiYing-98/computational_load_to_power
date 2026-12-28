"""Independent rational reconstruction for the PSD Step 1 synthetic day.

Use the supplied check_study.py separately for partial.json and repeatability.
Only the input and exported CSV files are read here. All comparisons use the
exact decimal strings, with conversion to float only for JSON presentation.
"""

import argparse
import csv
import json
from decimal import Decimal
from fractions import Fraction as Q
from pathlib import Path


LOADS = ("it_kW", "cooling_kW", "other_aux_kW")
LOSSES = ("it_supply_loss_kW", "cooling_supply_loss_kW", "aux_supply_loss_kW")
ABS, REL = Q("1e-8"), Q("1e-10")


def number(text):
    return Q(Decimal(text))


def table(path, size):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        rows = list(reader)
        fields = reader.fieldnames or []
    if (len(rows) != size or len(set(fields)) != len(fields)
            or any(None in row or None in row.values() for row in rows)):
        raise ValueError(f"Invalid dimensions or duplicate header in {path.name}")
    return rows


def scenarios(path):
    rows = table(path, 10)
    result = {r["scenario"]: r for r in rows}
    if len(result) != len(rows):
        raise ValueError(f"Repeated scenario in {path.name}")
    return result


class Checks:
    """Store largest absolute residual, breaking ties by first occurrence."""

    def __init__(self):
        self.maxima = {}
        self.count = 0
        self.failures = []

    def compare(self, name, location, actual, expected):
        self.count += 1
        delta = actual - expected
        threshold = max(ABS, REL * max(abs(actual), abs(expected)))
        if name not in self.maxima or abs(delta) > self.maxima[name]["max_abs"]:
            self.maxima[name] = dict(max_abs=abs(delta), signed=delta, first=location)
        if abs(delta) > threshold:
            self.failures.append(dict(name=name, at=location, actual=actual,
                                      expected=expected, tolerance=threshold))


def audit(data, run):
    original = table(data / "day.csv", 96)
    exported = table(run / "day.csv", 96)
    config = scenarios(data / "scenarios.csv")
    observed = scenarios(run / "sensitivity.csv")
    rates = {name: (number(row["eta_IT"]), number(row["eta_nonIT"]))
             for name, row in config.items()}
    if (rates.keys() != observed.keys() or rates["base"] != (Q("0.95"), Q("0.98"))
            or rates["uniform95"] != (Q("0.95"), Q("0.95"))):
        raise ValueError("Scenario names or reference efficiencies differ")

    checks = Checks()
    compare = checks.compare
    u, v = rates["base"]
    gain = 1 / u - 1 / v
    times = [r["start"] for r in original]
    loads = [tuple(number(r[k]) for k in LOADS) for r in original]
    hours = [Q(int(r["duration_s"]), 3600) for r in original]
    if len(set(times)) != 96 or set(hours) != {Q(1, 4)}:
        raise ValueError("Expected 96 distinct 15-minute windows")

    def integrate(powers):
        return sum(p * h for p, h in zip(powers, hours, strict=True))

    energy = tuple(integrate(values) for values in zip(*loads))
    if energy != (Q("16553.75"), Q("3257.0475"), Q(296)):
        raise ValueError("End-use energies differ from the task specification")
    terminal = sum(energy)
    inlet = [x / eta for x, eta in zip(energy, (u, v, v))]
    loss = [p - x for p, x in zip(inlet, energy)]
    base = [i / u + (c + a) / v for i, c, a in loads]
    uniform = [sum(x) / u for x in loads]

    windows = []
    for n, (raw, row, x, h) in enumerate(zip(original, exported, loads, hours)):
        t = times[n]
        if (t != row["start"] or row["duration_s"] != raw["duration_s"]
                or row["status"] != "complete" or tuple(number(row[k]) for k in LOADS) != x):
            raise ValueError(f"Input or status mismatch at {t}")
        p, l = number(row["center_kW"]), number(row["supply_loss_kW"])
        ep, el = number(row["center_kWh"]), number(row["supply_loss_kWh"])
        components = [number(row[k]) for k in LOSSES]
        for k, value, load, eta in zip(LOSSES, components, x, (u, v, v)):
            compare(k, t, value, load * (1 - eta) / eta)
        compare("center_vs_paths_kW", t, p, base[n])
        compare("power_balance_kW", t, p, sum(x) + l)
        compare("loss_balance_kW", t, l, sum(components))
        compare("loss_vs_reference_kW", t, l, base[n] - sum(x))
        compare("efficiency", t, number(row["supply_efficiency"]), sum(x) / base[n])
        compare("center_integral_kWh", t, ep, p * h)
        compare("loss_integral_kWh", t, el, l * h)
        compare("energy_balance_kWh", t, ep, sum(x) * h + el)
        compare("loss_balance_kWh", t, el, sum(components) * h)
        _, c, a = x
        compare("uniform_delta_kW", t, uniform[n] - p, (c + a) * gain)
        windows.append(dict(start=t, base_kW=base[n], uniform95_kW=uniform[n],
                            delta_kW=uniform[n] - base[n], cooling_delta_kW=c * gain,
                            aux_delta_kW=a * gain, nonIT_share=(c + a) / sum(x),
                            power_residual_kW=p - sum(x) - l,
                            loss_residual_kW=l - sum(components),
                            energy_residual_kWh=ep - sum(x) * h - el))

    total_p = sum(number(row["center_kWh"]) for row in exported)
    total_l = sum(number(row["supply_loss_kWh"]) for row in exported)
    component_e = [integrate(number(row[k]) for row in exported) for k in LOSSES]
    for k, actual, expected in zip(LOSSES, component_e, loss):
        compare("day_" + k + "h", "day.csv", actual, expected)
    compare("day_center_vs_paths_kWh", "day.csv", total_p, sum(inlet))
    compare("day_loss_vs_paths_kWh", "day.csv", total_l, sum(loss))
    compare("day_energy_balance_kWh", "day.csv", total_p, terminal + total_l)
    compare("day_loss_balance_kWh", "day.csv", total_l, sum(component_e))
    compare("day_center_vs_summary_kWh", "base", total_p, number(observed["base"]["center_kWh"]))
    compare("day_loss_vs_summary_kWh", "base", total_l, number(observed["base"]["supply_loss_kWh"]))

    summary = {}
    for name, (eta_i, eta_n) in rates.items():
        row = observed[name]
        powers = [i / eta_i + (c + a) / eta_n for i, c, a in loads]
        differences = [abs(p - ref) for p, ref in zip(powers, base)]
        peak = powers.index(max(powers))
        pos = differences.index(max(differences))
        if row["peak_start"] != times[peak]:
            raise ValueError(f"Peak window mismatch for {name}")
        daily = energy[0] / eta_i + (energy[1] + energy[2]) / eta_n
        change = daily - sum(inlet)
        ref = dict(eta_IT=eta_i, eta_nonIT=eta_n, center_kWh=daily,
                   supply_loss_kWh=daily - terminal, supply_efficiency=terminal / daily,
                   peak_kW=powers[peak], max_abs_delta_kW=differences[pos],
                   delta_kWh=change, relative_delta=change / sum(inlet))
        for k, expected in ref.items():
            compare("scenario_" + k, name, number(row[k]), expected)
        compare("scenario_energy_balance_kWh", name, number(row["center_kWh"]),
                terminal + number(row["supply_loss_kWh"]))
        compare("scenario_integral_kWh", name, integrate(powers), daily)
        i, c, a = loads[peak]
        summary[name] = dict(ref, peak_start=times[peak], max_abs_delta_start=times[pos],
                             peak_it_inlet_kW=i / eta_i, peak_nonIT_inlet_kW=(c + a) / eta_n,
                             peak_loss_kW=powers[peak] - i - c - a)

    compare("uniform_delta_kWh", "uniform95", number(observed["uniform95"]["delta_kWh"]),
            (energy[1] + energy[2]) * gain)
    day = dict(terminal_kWh=terminal, center_kWh=sum(inlet), supply_loss_kWh=sum(loss),
               supply_efficiency=terminal / sum(inlet), nonIT_share=sum(energy[1:]) / terminal,
               nonIT_inlet_kWh=sum(inlet[1:]), uniform_cooling_delta_kWh=energy[1] * gain,
               uniform_aux_delta_kWh=energy[2] * gain,
               by_load={k: dict(terminal_kWh=x, inlet_kWh=p, loss_kWh=l)
                        for k, x, p, l in zip(("IT", "cooling", "aux"), energy, inlet, loss)})
    return dict(ok=not checks.failures, comparison_count=checks.count,
                abs_tol=ABS, rel_tol=REL, failures=checks.failures, maxima=checks.maxima,
                day=day, scenarios=summary, windows=windows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("--data", "--run", "--out"):
        parser.add_argument(flag, type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8", newline="\n") as stream:
        try:
            result = audit(args.data, args.run)
            text = json.dumps(result, indent=2, default=float, allow_nan=False)
        except (OSError, csv.Error, ArithmeticError, KeyError, TypeError, ValueError) as exc:
            result = dict(ok=False, error=f"{type(exc).__name__}: {exc}")
            text = json.dumps(result, indent=2)
        stream.write(text + "\n")
    print(json.dumps({"ok": result["ok"], "checks": result.get("comparison_count", 0)}))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
