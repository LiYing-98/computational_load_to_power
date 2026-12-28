"""External_PSD_step1 API 验收，Python 3.10+ 标准库。只从指定目录加载正式模型。"""
import argparse
import hashlib
import importlib
import json
import math
import platform
import sys
from copy import deepcopy
from datetime import datetime, timedelta
from fractions import Fraction
from pathlib import Path

LOADS = ("it_kW", "cooling_kW", "other_aux_kW")
LOSSES = ("it_supply_loss_kW", "cooling_supply_loss_kW", "aux_supply_loss_kW")
BASE = (950, 180, 16)
ZERO = (0, 0, 0)
BAD = object()
VER = "1.0.0"
sys.dont_write_bytecode = True


def check(value, expected, path="output"):
    """输出可以有额外字段。None 与缺键不能混同，布尔值不能冒充数字。"""
    if isinstance(expected, dict):
        if not isinstance(value, dict):
            raise AssertionError(f"{path}: expected dict")
        for k, v in expected.items():
            if k not in value:
                raise AssertionError(f"{path}.{k}: missing")
            check(value[k], v, f"{path}.{k}")
        return
    if isinstance(expected, list):
        if not isinstance(value, list) or len(value) != len(expected):
            raise AssertionError(f"{path}: expected list length {len(expected)}")
        for i, v in enumerate(expected):
            check(value[i], v, f"{path}[{i}]")
        return
    if isinstance(expected, (int, float, Fraction)):
        if type(value) in (int, float) and math.isclose(
                value, float(expected), abs_tol=1e-8, rel_tol=1e-10):
            return
    elif value == expected and type(value) is type(expected):
        return
    raise AssertionError(f"{path}: expected {expected!r}, got {value!r}")


def reference(loads, eta_IT=0.95, eta_nonIT=0.98):
    """验收用有理数核算，先逐路求损耗，再加负荷还原入口。"""
    rates = (eta_IT, eta_nonIT, eta_nonIT)
    missing = [k for k, v in zip(LOADS, loads) if v is None]
    net = sum(Fraction(str(v)) for v in loads if v is not None)
    parts = {}
    for key, v, e in zip(LOSSES, loads, rates):
        q = Fraction(str(e))
        parts[key] = None if v is None else Fraction(str(v)) * (1 - q) / q
    loss = sum(v for v in parts.values() if v is not None)
    gross = net + loss
    return dict(parts, status="partial" if missing else "complete", missing_fields=missing,
                center_kW=None if missing else gross, supply_loss_kW=None if missing else loss,
                supply_efficiency=net / gross if gross and not missing else None,
                known_center_kW=None if len(missing) == 3 else gross,
                known_supply_loss_kW=None if len(missing) == 3 else loss)


def timeline(samples):
    t = datetime.fromisoformat("2026-01-01T23:55:00+08:00")
    rows = []
    for dt, loads in samples:
        rows.append(dict(zip(LOADS, loads), start=t.isoformat(), duration_s=dt))
        t += timedelta(seconds=dt)
    return rows


def schedule(rows, rates):
    expected = []
    gross = loss = covered = count = 0
    for r in rows:
        v = reference([r[k] for k in LOADS], **rates)
        dt = r["duration_s"]
        energy = dict(center_kWh=None, supply_loss_kWh=None)
        if not v["missing_fields"]:
            h = Fraction(dt, 3600)
            energy = dict(center_kWh=v["center_kW"] * h, supply_loss_kWh=v["supply_loss_kW"] * h)
            gross += energy["center_kWh"]
            loss += energy["supply_loss_kWh"]
            count += 1
            covered += dt
        expected.append({**r, **v, **energy})
    ok = count == len(rows)
    summary = dict(status="complete" if ok else "partial", row_count=len(rows),
                   complete_windows=count, duration_s=sum(r["duration_s"] for r in rows),
                   covered_duration_s=covered, center_kWh=gross if ok else None,
                   supply_loss_kWh=loss if ok else None,
                   supply_efficiency=(gross - loss) / gross if ok and gross else None,
                   complete_center_kWh=gross if count else None,
                   complete_supply_loss_kWh=loss if count else None)
    return {"rows": expected, "summary": summary}


def cases():
    for label, loads, rates in [
        ("baseline", BASE, {}), ("zero", ZERO, {}), ("it", (95, 0, 0), {}),
        ("cooling", (0, 98, 0), {}), ("aux", (0, 0, 49), {}),
        ("unit", BASE, {"eta_IT": 1, "eta_nonIT": 1}),
        ("it_rate", BASE, {"eta_IT": 0.91}), ("other_rate", BASE, {"eta_nonIT": 1}),
        ("custom", (239.01, 38.7, 1.735), {"eta_IT": 0.975, "eta_nonIT": 0.89}),
        ("repeat_default", BASE, {})]:
        yield "point", label, loads, rates, reference(loads, **rates)
    for mask in range(1, 8):
        loads = tuple(None if mask & (1 << i) else v for i, v in enumerate(BASE))
        yield "point", f"missing_{mask}", loads, {}, reference(loads)
    yield "point", "known_zero", (0, None, 0), {}, reference((0, None, 0))

    mixed = [(300, BASE), (600, (190, 0, 0)), (75, (0, 49, 49)), (1, ZERO)]
    for label, samples, rates in [
        ("cross_day", mixed, {}), ("rates", mixed, {"eta_IT": 1, "eta_nonIT": 0.915}),
        ("one", [(900, BASE)], {}), ("split", [(120, BASE), (780, BASE)], {}),
        ("all_zero", [(900, ZERO)], {}),
        ("gap_row", [(10, BASE), (20, (950, None, 16)), (30, (0, 98, 0))], {}),
        ("only_partial", [(900, (None, None, None)), (30, (0, 0, None))], {}),
        ("zero_cover_load", [(300, ZERO), (300, (0, None, 0))], {})]:
        rows = timeline(samples)
        yield "series", label, (rows,), rates, schedule(rows, rates)

    nonnum = [True, False, "0.95", float("inf"), -float("inf"), float("nan")]
    for i, k in enumerate(LOADS):
        for j, x in enumerate(nonnum + [-0.01]):
            yield "point", f"{k}_{j}", BASE[:i] + (x,) + BASE[i+1:], {}, BAD
    for k in ("eta_IT", "eta_nonIT"):
        for j, x in enumerate(nonnum + [None, -1, 0, 1.01, 95]):
            yield "point", f"{k}_{j}", ZERO, {k: x}, BAD
    a, b = timeline(mixed[:2])
    for k in ("eta_IT", "eta_nonIT"):
        yield "series", k, ([a, b],), {k: 0}, BAD
    for k in a:
        yield "series", f"missing_{k}", ([{u: v for u, v in a.items() if u != k}],), {}, BAD
    for j, x in enumerate([0, -1, True, 1.25, "300", None]):
        yield "series", f"duration_{j}", ([dict(a, duration_s=x)],), {}, BAD
    for label, rows in [
        ("empty", []), ("duplicate", [a, a]), ("reversed", [b, a]),
        ("overlap", [dict(a, duration_s=301), b]), ("gap", [dict(a, duration_s=299), b]),
        ("naive", [dict(a, start="2026-01-01T23:55:00")]),
        ("date", [dict(a, start="2026-02-30T23:55:00+08:00")]),
        ("extra", [dict(a, center_kW=1200)]), ("negative", [a, dict(b, it_kW=-1)]),
        ("text", [dict(a, other_aux_kW="")]), ("boolean", [dict(a, cooling_kW=True)])]:
        yield "series", label, (rows,), {}, BAD


def test(fn, values, rates, expected):
    args = deepcopy(values)
    before = repr(args)
    try:
        try:
            result = fn(*args, **rates)
        except (ValueError, TypeError):
            if expected is BAD:
                return
            raise
        if expected is BAD:
            raise AssertionError("invalid input accepted")
        check(result, expected)
    finally:
        if repr(args) != before:
            raise AssertionError("input mutated")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(step, report):
    root = step.resolve(strict=True)
    targets = {root / "psd.py", root / "psd" / "__init__.py"}
    sys.path.insert(0, str(root))
    model = importlib.import_module("psd")
    entry = Path(model.__file__).resolve()
    if entry not in targets:
        raise RuntimeError(f"unexpected import: {entry}")
    sources = {p.relative_to(root).as_posix(): sha(p) for p in sorted(root.rglob("*.py"))
               if p.is_file() and not any(part.startswith(".") for part in p.relative_to(root).parts)}
    report.update(entry=entry.relative_to(root).as_posix(), source_sha256=sources,
                  model_version=str(getattr(model, "__version__", "unspecified")))
    baseline = reference(BASE)
    if baseline["center_kW"] != 1200 or baseline["supply_loss_kW"] != 54:
        raise RuntimeError("unexpected baseline")
    for method, label, args, rates, expected in cases():
        key = method + ("_reject" if expected is BAD else "_valid")
        group = report["groups"].setdefault(key, {"total": 0, "passed": 0, "failed": 0})
        group["total"] += 1
        report["total"] += 1
        try:
            test(getattr(model, method), args, rates, expected)
        except Exception as exc:
            group["failed"] += 1
            report["failed"] += 1
            report["failures"].append(dict(group=key, case=label, detail=repr(exc)))
        else:
            group["passed"] += 1
            report["passed"] += 1
    if not report["total"] or len(report["groups"]) != 4:
        raise RuntimeError("empty or incomplete acceptance suite")
    report["ok"] = report["passed"] == report["total"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--step", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    opts = parser.parse_args()
    receipt = dict(checker_version=VER, checker_sha256=sha(Path(__file__)),
                   python=platform.python_version(), ok=False, total=0, passed=0,
                   failed=0, failures=[], groups={}, freeze_authorized=False,
                   field_accuracy_verified=False)
    opts.out.parent.mkdir(parents=True, exist_ok=True)
    with opts.out.open("x", encoding="utf-8") as fp:
        try:
            run(opts.step, receipt)
        except (Exception, SystemExit) as exc:
            receipt.update(ok=False, error=repr(exc))
        json.dump(receipt, fp, ensure_ascii=False, indent=2)
        fp.write("\n")
    print(f"{receipt['passed']}/{receipt['total']} — {opts.out}")
    return 0 if receipt["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
