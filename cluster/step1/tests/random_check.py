"""Generated cross-check of grouped accounting vs physical enumeration.

All watts and inventory choices are scenario inputs, except released L1 predictions.
The independent route does not call the solver, use its calls or trust its sums.
"""
import argparse
import csv
import json
import math
import random
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

from src.engine import Grid, solve
from src.io1 import write

ROOT = Path(__file__).resolve().parents[1]
GRID = ROOT / "examples/upstream/profile_grid.csv"
SEED = 62101
SAMPLES = 256
TOL = 1e-6
PATHS = ("template", "explicit", "per_host_pool", "per_package_pool",
         "direct_pool", "direct", "mixed")
CARD_STATES = ("run", "bare", "resident", "inactive")
COUNTS = ("hosts", "packages", "cards", "instances", *(s + "_cards" for s in CARD_STATES))


def decimal(x):
    return Decimal(str(x))


def read_released():
    supported = {}
    with GRID.open(encoding="utf-8-sig", newline="") as src:
        for row in csv.DictReader(src):
            if row["level"] != "L1" or not row["k"]:
                continue
            if row["support_status"] not in ("observed_neighbourhood", "defined_reference_anchor"):
                raise ValueError("inconsistent support")
            key = (row["ref_id"], float(row["rho"]))
            supported[key] = (row["gpu_model"], int(row["gpu_count"]),
                              Decimal(row["reference_W"]) * Decimal(row["k"]))
    return supported


def make_case(index, rng, released):
    q = dict(case_id=f"simulation_{index}", source="scenario", mode="grid_snapshot",
             boundary="AC_input", duration_s=rng.choice((.1, 30, 61.25, 300, 900, 3600)),
             shared_W=rng.choice((None, 0, rng.randrange(1, 400000) / 10)), groups=[])
    # A distinct synthetic per-package plan precedes the whole-host C value.
    plan = {}
    cards = list({v[0] for v in released.values()})
    for i in range(rng.randint(2, 6)):
        label = "g" + str(i)
        slots = rng.choice((1, 2, 4, 5, 6, 8, 10, 12))
        sockets = rng.choice((1, 2, 4))
        hardware = f"synthetic_{slots}_{sockets}"
        cpu = [rng.randrange(0, 21000) / 100 for _ in range(sockets)]
        residual = rng.randrange(0, 54000) / 100
        plan[label] = (cpu, residual)
        g = dict(id=label, n=rng.randint(1, 10), hardware=hardware,
                 gpu_model=rng.choice(sorted(cards)), slots=slots, sockets=sockets,
                 gpu=[], ng=dict(route="split", C_W=math.fsum(cpu), R_W=residual))
        remaining = list(range(slots))
        rng.shuffle(remaining)
        state = rng.choice(("bare", "resident", "running", "running", "running"))
        if state == "running":
            while remaining:
                fits = [key for key, (model, count, _) in released.items()
                        if model == g["gpu_model"] and count <= len(remaining)]
                if not fits or (g["gpu"] and rng.random() < .35):
                    break
                ref, rho = rng.choice(fits)
                count = released[ref, rho][1]
                ids, remaining = remaining[:count], remaining[count:]
                g["gpu"].append(dict(kind="run", ref_id=ref, rho=rho, ids=ids,
                                     service=rng.choice(("a", "b", "c"))))
        while remaining:
            count = rng.randint(1, len(remaining))
            ids, remaining = remaining[:count], remaining[count:]
            kind = state if state != "running" else rng.choice(("resident", "inactive"))
            g["gpu"].append(dict(kind=kind, ids=ids, per_card_W=rng.randrange(0, 27000) / 100))
        rng.shuffle(g["gpu"])
        q["groups"].append(g)
    rng.shuffle(q["groups"])
    return q, plan


def enumerate_hosts(q, plan, released):
    """Count physical slots by host ID. Credit an instance only to its first seen slot."""
    d = {k: 0 for k in COUNTS}
    watts = {k: Decimal(0) for k in (*CARD_STATES, "C", "R")}
    for g in q["groups"]:
        cpu, r = plan[g["id"]]
        for h in range(g["n"]):
            d["hosts"] += 1
            for package in cpu:
                d["packages"] += 1
                watts["C"] += decimal(package)
            watts["R"] += decimal(r)
            seen = set()
            for slot in range(g["slots"]):
                # One unique block must contain this host's physical card.
                (block,) = [b for b in g["gpu"] if slot in b["ids"]]
                key = block["kind"]
                d["cards"] += 1
                d[key + "_cards"] += 1
                if key == "run":
                    identity = (g["id"], h, frozenset(block["ids"]))
                    if identity not in seen:
                        model, n, w = released[block["ref_id"], block["rho"]]
                        if n != len(block["ids"]) or model != g["gpu_model"]:
                            raise ValueError("unexpected generated deployment")
                        watts["run"] += w
                        d["instances"] += 1
                        seen.add(identity)
                else:
                    watts[key] += decimal(block["per_card_W"])
    d.update({k + "_W": v for k, v in watts.items()})
    d["idle_W"] = watts["bare"] + watts["resident"] + watts["inactive"]
    d["G_W"] = watts["run"] + d["idle_W"]
    d["B_W"] = watts["C"] + watts["R"]
    d["server_kW"] = (d["G_W"] + d["B_W"]) / 1000
    d["server_kWh"] = d["server_kW"] * decimal(q["duration_s"]) / 3600
    if q["shared_W"] is None:
        d.update(shared_kW=None, it_kW=None, it_kWh=None)
    else:
        d["shared_kW"] = decimal(q["shared_W"]) / 1000
        d["it_kW"] = d["server_kW"] + d["shared_kW"]
        d["it_kWh"] = d["it_kW"] * decimal(q["duration_s"]) / 3600
    return d


def request_from(q, plan, path):
    x = deepcopy(q)
    x["case_id"] += "_" + path
    if path == "explicit":
        x["groups"] = []
        for group in q["groups"]:
            for h in range(group["n"]):
                g = deepcopy(group)
                del g["n"]
                g["id"] += f"_{h}"
                g["host_ids"] = [g["id"]]
                g["gpu"].reverse()
                for row in g["gpu"]:
                    row["ids"].reverse()
                x["groups"].insert(0, g)
    elif path in ("direct", "mixed"):
        for j, g in enumerate(x["groups"]):
            if path == "direct" or j % 2 == 0:
                ng = g["ng"]
                g["ng"] = dict(route="direct", B_W=ng["C_W"] + ng["R_W"])
    elif path.endswith("_pool"):
        package = path == "per_package_pool"
        cpu, residual, direct = [], [], []
        for g in x["groups"]:
            del g["ng"]
            label, n = g["id"], g["n"]
            per_socket, r = plan[label]
            if package:
                for j, w in enumerate(per_socket):
                    cpu.append(dict(label=f"{label}_pkg{j}", n=n, W=w))
            else:
                cpu.append(dict(label=label, n=n, W=sum(per_socket)))
            residual.append(dict(label=label, n=n, W=r))
            direct.append(dict(label=label, n=n, W=sum([r] + per_socket)))
        if path == "direct_pool":
            x["pool"] = dict(unit="host", direct=direct)
        else:
            x["pool"] = dict(unit="package" if package else "host", cpu=cpu, residual=residual)
    return x


def evaluate():
    released, grid, rng = read_released(), Grid(GRID), random.Random(SEED)
    outcome = dict(seed=SEED, samples=SAMPLES, grid_sha256=grid.digest,
                   tolerance_original_unit=TOL, enumeration="per host, package, local card and instance; Decimal",
                   comparisons=0, windows=0, status="PASS", first_counterexample=None,
                   paths={p: {"cases": 0, "max_abs_difference": 0} for p in PATHS},
                   max_by_field={}, max_abs_difference=0)
    counts = {k: 0 for k in COUNTS}
    for index in range(SAMPLES):
        q, plan = make_case(index, rng, released)
        target = enumerate_hosts(q, plan, released)
        for k in counts:
            counts[k] += target[k]
        for path in PATHS:
            req = request_from(q, plan, path)
            out = solve(req, grid)
            visible = dict(target, status="scenario", formal=False, case_id=req["case_id"])
            if path in ("direct", "mixed", "direct_pool"):
                visible.update(C_W=None, R_W=None)
            record = outcome["paths"][path]
            record["cases"] += 1
            outcome["windows"] += 1
            for key, value in visible.items():
                actual = out.get(key)
                if isinstance(value, Decimal):
                    ok = type(actual) in (int, float) and math.isfinite(actual)
                    if ok:
                        err = float(abs(value - decimal(actual)))
                        outcome["max_by_field"][key] = max(outcome["max_by_field"].get(key, 0), err)
                        for result in (record, outcome):
                            result["max_abs_difference"] = max(result["max_abs_difference"], err)
                        ok = err <= TOL
                else:
                    ok = key in out and type(actual) is type(value) and actual == value
                outcome["comparisons"] += 1
                if not ok:
                    outcome["status"] = "FAIL"
                    if outcome["first_counterexample"] is None:
                        outcome["first_counterexample"] = dict(index=index, path=path,
                            request=req, plan=plan, field=key, expected=str(value), actual=actual,
                            reason=out.get("reason"))
    outcome["inventory_once_per_generated_case"] = counts
    return outcome


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    path = args.out.resolve()
    if not path.is_relative_to(ROOT) or path.suffix != ".json":
        raise ValueError("output must be a new .json under cluster/step1")
    result = evaluate()
    write(path, result, exclusive=True)
    print(json.dumps({k: v for k, v in result.items() if k != "first_counterexample"}))
    return int(result["status"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
