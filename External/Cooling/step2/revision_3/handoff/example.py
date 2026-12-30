"""Runnable v2.1.2 example. Run from revision_3 with a new output directory."""
import argparse
from datetime import timedelta
from pathlib import Path
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import cooling21 as model
from settings21 import Config, VERSION


def electrical_port(result):
    """Single representative non-IT power for one *complete* interval."""
    if not result["complete"] or result["valid_s"] != result["duration_s"]:
        return None
    p = result["P_cool_kW"]
    if p != result["cooling_kW"] or result["E_cool_kWh"] != result["cooling_kWh"]:
        raise ValueError("alias mismatch")
    if not math.isclose(p * result["duration_s"] / 3600, result["E_cool_kWh"],
                        rel_tol=1e-9, abs_tol=1e-6):
        raise ValueError("power integral")
    return p


def example(out):
    if VERSION != "cooling21/2.1.2" or Path(model.__file__).resolve().parent != ROOT / "src":
        raise RuntimeError("load only the candidate source")
    out.mkdir(parents=True, exist_ok=False)

    def save(name, obj):
        with (out / name).open("x", encoding="utf8", newline="\n") as f:
            json.dump(obj, f, allow_nan=False, ensure_ascii=False, indent=2)
            f.write("\n")

    spec = json.loads((ROOT / "configs/C_winter.json").read_text("utf-8-sig"))
    # Synthetic exercise. Equipment is explicitly DX-only for this one replay.
    spec["fc"]["enabled"] = False
    spec["start"] = "2026-01-31T23:59:53+08:00"
    spec["end_exclusive"] = "2026-02-01T00:15:00+08:00"
    c = Config(spec, "fixed")
    save("spec.json", spec)

    def drive(offset, length, it=500, outside=-5):
        return dict(start=(c.t0 + timedelta(seconds=offset)).isoformat(),
                    duration_s=length, site_id=c.site, boundary="site_IT_AC_input",
                    it_kW=it, T_out_C=outside, solar_W_m2=0, source="synthetic")

    start = drive(0, 7)
    y = model.step(None, start, {}, 7, c)
    save("at_midnight.json", y["next_state"])
    checkpoint = json.loads((out / "at_midnight.json").read_text("utf8"))
    records = [(drive(7, 10, 610), {"control_mode": "B", "cap_kW": 28}),
               (drive(17, 883, 610), {}),
               (drive(900, 3, outside=None), {}), (drive(903, 4), {})]
    save("drivers.json", [(start, {})] + records)
    replies = [y, *model.simulate(records, c, checkpoint)]
    if replies != list(model.simulate([(start, {})] + records, c)):
        raise RuntimeError("restart mismatch")
    if [v["reason"] for v in replies[-2:]] != ["missing_input", "no_restart_state"]:
        raise RuntimeError("lost state")
    if not math.isclose(y["P_cool_kW"], 469.635/16.5, abs_tol=1e-6):
        raise RuntimeError("winter input ignored")
    if not replies[1]["capped_s"]:
        raise RuntimeError("expected a binding action")
    windows = []
    for row in replies:
        s = row["next_state"]
        windows.append(dict(start=row["start"], seconds=row["duration_s"],
                            valid_s=row["valid_s"], reason=row["reason"],
                            known_cool_kWh=row["known_cool_kWh"],
                            E_cool_kWh=row["E_cool_kWh"],
                            psd_cooling_kW=electrical_port(row),
                            checksum=s["checksum"] if s else None))
    save("last_valid_state.json", replies[2]["next_state"])
    save("port.json", dict(version=VERSION, uid=c.uid, formal=False, windows=windows,
                           known_cool_kWh=math.fsum(x["known_cool_kWh"] for x in windows),
                           E_cool_kWh=None))
    print(VERSION, "complete prefix (s)", sum(x["valid_s"] for x in windows),
          "first cooling (kW)", windows[0]["psd_cooling_kW"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    example(parser.parse_args().out)
