"""Read-only compatibility check with the user's actual pinned PSD v1.0.0."""
import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from accept_api import check

PIN = "bfe3e64e5833a9c90783874596d4767e73d826dbd16f98941f5d5bdf44a223d9"


def module(path, name, raw):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    exec(compile(raw, str(path), "exec"), mod.__dict__)
    return mod


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def verify(step, psd_file, report):
    aux_file = (step / "auxiliary.py").resolve()
    report.update(psd_path=str(psd_file), model_path=str(aux_file), status="unverified")
    upstream = psd_file.read_bytes()
    raw = aux_file.read_bytes()
    report.update(model_sha256=sha(raw), psd_sha256=sha(upstream))
    if sha(upstream.replace(b"\r\n", b"\n")) != PIN:
        raise ValueError("unverified PSD source; expected frozen v1.0.0. Do not edit the frozen directory.")
    report["status"] = "failed"
    psd = module(psd_file, "psd", upstream)
    model = module(aux_file, "auxiliary", raw)
    check(psd.__version__, "1.0.0")
    cases = [
        ("area", {"area_m2": 2000, "q_W_m2": 2.45}, 4.9),
        ("fixed_wins", {"fixed_kW": 4.9, "area_m2": 1500, "q_W_m2": 2}, 4.9),
        ("zero", {"fixed_kW": 0, "area_m2": 2000, "q_W_m2": 2.45}, 0),
        ("unknown", {"area_m2": 2000}, None)]
    windows = [dict(start="2026-01-01T00:00:00+08:00", duration_s=900),
               dict(start="2026-01-01T00:15:00+08:00", duration_s=300)]
    report["checks"] = []
    for name, params, b in cases:
        point = model.point(**params)
        check(point["other_aux_kW"], b)
        p = psd.point(950, 98, point["other_aux_kW"])
        status = "complete" if b is not None else "partial"
        expected = None if b is None else (1105 if b else 1100)
        loss = None if b is None else (52.1 if b else 52)
        check(p, dict(status=status, center_kW=expected, supply_loss_kW=loss))
        a = model.series(windows, **params)["rows"]
        check([r["other_aux_kW"] for r in a], [b, b])
        rows = [dict(start=r["start"], duration_s=r["duration_s"], it_kW=950, cooling_kW=98,
                     other_aux_kW=r["other_aux_kW"]) for r in a]
        z = psd.series(rows)
        check(z["summary"], dict(status=status, duration_s=1200,
                                 center_kWh=None if b is None else expected/3,
                                 supply_loss_kWh=None if b is None else loss/3))
        for j, w in enumerate(windows):
            check(z["rows"][j], dict(w, center_kW=expected, supply_loss_kW=loss, status=status))
        report["checks"].append(dict(name=name, other_aux_kW=b, center_kW=p["center_kW"],
                                     supply_loss_kW=p["supply_loss_kW"], summary=z["summary"]))
    if psd_file.read_bytes() != upstream or aux_file.read_bytes() != raw:
        raise RuntimeError("source changed during interface check")
    report.update(ok=True, status="verified")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in ("step", "psd", "out"):
        parser.add_argument("--"+opt, type=Path, required=True)
    args = parser.parse_args()
    result = {"ok": False, "status": "unverified"}
    path = args.psd.resolve()
    if args.out.resolve().is_relative_to(path.parent):
        parser.error("keep outputs outside frozen PSD")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as h:
        try:
            verify(args.step, path, result)
        except (Exception, SystemExit) as exc:
            result["error"] = f"{type(exc).__name__}: {exc}"
        json.dump(result, h, indent=2, ensure_ascii=False, allow_nan=False)
        h.write("\n")
    print(result["status"], result.get("error", ""))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

