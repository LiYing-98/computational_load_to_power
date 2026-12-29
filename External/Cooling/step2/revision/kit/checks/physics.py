"""Read-only FC acceptance harness. No imports from the model under test."""
import argparse
import json
import math
import sys
from copy import deepcopy
from pathlib import Path

SCHEMA = "cooling-fc-device/1"
REL, ABS = 1e-9, 1e-8


def cases():
    common = dict(epsilon_net=0.70, rho_kg_m3=1.2, cp_J_kgK=1005.0,
                  Vmax_m3_s=90.0, dp_eq_Pa=480.0, eta_eq=0.60,
                  T_in_C=24.0, T_out_C=16.0, shared_kWth=800.0,
                  fc_limit_kWth=800.0, available_kWth=800.0, Q_act_kWth=400.0)
    changes = {
        "base": {},
        "effectiveness": dict(epsilon_net=0.56),
        "density": dict(rho_kg_m3=1.10),
        "specific_heat": dict(cp_J_kgK=1015.0),
        "flow": dict(Vmax_m3_s=72.0),
        "pressure": dict(dp_eq_Pa=600.0),
        "efficiency": dict(eta_eq=0.48),
        "same_delta": dict(T_in_C=25.0, T_out_C=17.0),
        "lower_delta": dict(T_out_C=18.0),
        "part_load": dict(Q_act_kWth=120.0),
        "full_flow": dict(Q_act_kWth=607.824),
        "cold_limit": dict(T_out_C=-10.0, Q_act_kWth=800.0),
        "shared_only": dict(shared_kWth=460.0),
        "fc_only": dict(fc_limit_kWth=460.0),
        "available_only": dict(available_kWth=460.0),
        "no_load": dict(Q_act_kWth=0.0),
        "off": dict(available_kWth=0.0, Q_act_kWth=0.0),
    }
    rows = [dict(common, id=k, **v) for k, v in changes.items()]
    alternate = dict(common, id="equivalent_units")
    alternate["cp_kJ_kgK"] = alternate.pop("cp_J_kgK") / 1000
    alternate["Vmax_m3_h"] = alternate.pop("Vmax_m3_s") * 3600
    rows.append(alternate)
    return rows


def reference(x):
    # Compute the actual air flow first, then the electrical work, then the COP.
    cp = x["cp_J_kgK"] if "cp_J_kgK" in x else x["cp_kJ_kgK"] * 1000
    vmax = x["Vmax_m3_s"] if "Vmax_m3_s" in x else x["Vmax_m3_h"] / 3600
    delta = x["T_in_C"] - x["T_out_C"]
    q_per_m3 = x["rho_kg_m3"] * cp * x["epsilon_net"] * delta
    q_full = vmax * q_per_m3
    p_full = vmax * x["dp_eq_Pa"] / x["eta_eq"]
    limit = min(q_full / 1000, x["shared_kWth"], x["available_kWth"], x["fc_limit_kWth"])
    actual_W = 1000 * x["Q_act_kWth"]
    if actual_W > limit * 1000 + 1e-7:
        raise ValueError("fixture exceeds available capacity")
    flow = actual_W / q_per_m3
    electric_W = flow * x["dp_eq_Pa"] / x["eta_eq"]
    return dict(K_kW_K=q_full / 1000 / delta, a_per_K=q_full / p_full / delta,
                Q_FC_max_kWth=limit, COP=actual_W / electric_W if electric_W else None,
                P_FC_kWe=electric_W / 1000)


def validate(obj):
    if not isinstance(obj, dict) or obj.get("schema") != SCHEMA:
        raise ValueError("schema mismatch")
    name = obj.get("implementation")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("implementation must name the tested version and functions")
    rows = obj.get("results")
    if not isinstance(rows, list):
        raise ValueError("results must be an array")
    mapped = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or row["id"] in mapped:
            raise ValueError("missing or duplicate result id")
        mapped[row["id"]] = row
    wanted = {c["id"]: reference(c) for c in cases()}
    if mapped.keys() != wanted.keys():
        raise ValueError("missing or unexpected ids: " + str(sorted(set(mapped) ^ set(wanted))))
    max_abs = {}
    errors = []
    for name, ref in wanted.items():
        for key, target in ref.items():
            row = mapped[name]
            got = row.get(key)
            if key not in row:
                errors.append(f"{name}.{key} missing")
            elif target is None:
                if got is not None:
                    errors.append(f"{name}.{key} must be null")
            elif type(got) not in (float, int) or not math.isfinite(got):
                errors.append(f"{name}.{key} not a finite number")
            elif not math.isclose(got, target, rel_tol=REL, abs_tol=ABS):
                errors.append(f"{name}.{key} got {got}, expected {target}")
            else:
                max_abs[key] = max(max_abs.get(key, 0), abs(got - target))
    if errors:
        raise ValueError(" | ".join(errors))
    return dict(ok=True, cases=len(rows), implementation=obj["implementation"], max_abs=max_abs)


def selftest():
    sample = dict(schema=SCHEMA, implementation="selftest only",
                  results=[dict(id=c["id"], **reference(c)) for c in cases()])
    validate(sample)
    for key, expected in dict(K_kW_K=75.978, a_per_K=1.05525, Q_FC_max_kWth=607.824,
                              COP=8.442, P_FC_kWe=47.38213693437575).items():
        if not math.isclose(sample["results"][0][key], expected, rel_tol=1e-12):
            raise RuntimeError("base fixture mismatch: " + key)
    failures = [
        ("base", "K_kW_K", 75), ("base", "a_per_K", 1.5),
        ("flow", "a_per_K", 0.8442), ("pressure", "K_kW_K", 94.9725),
        ("equivalent_units", "K_kW_K", 0.075978), ("cold_limit", "Q_FC_max_kWth", 2583.252),
        ("no_load", "COP", 0), ("off", "P_FC_kWe", False), ("part_load", "P_FC_kWe", math.nan),
    ]
    for case, key, wrong in failures:
        mutant = deepcopy(sample)
        next(r for r in mutant["results"] if r["id"] == case)[key] = wrong
        try:
            validate(mutant)
        except ValueError:
            continue
        raise RuntimeError("failed to reject " + case + "." + key)
    return dict(ok=True, scope="checker only, no model executed", cases=len(cases()),
                rejected_mutants=len(failures))


def unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate field: " + key)
        obj[key] = value
    return obj


def reject(token):
    raise ValueError("invalid JSON constant: " + token)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="cmd", required=True)
    cmds.add_parser("selftest")
    cmds.add_parser("generate")
    cmds.add_parser("check").add_argument("result_file", type=Path)
    args = parser.parse_args()
    try:
        if args.cmd == "generate":
            output = dict(schema=SCHEMA, cases=cases())
        elif args.cmd == "selftest":
            output = selftest()
        else:
            data = json.loads(args.result_file.read_text(encoding="utf-8-sig"),
                              object_pairs_hook=unique, parse_constant=reject)
            output = validate(data)
    except (OSError, ValueError, OverflowError, TypeError) as exc:
        print(json.dumps(dict(ok=False, error=str(exc))), file=sys.stderr)
        return 1
    print(json.dumps(output, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
