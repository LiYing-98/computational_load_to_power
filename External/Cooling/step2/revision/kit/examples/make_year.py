"""Generate prescribed synthetic drivers only. Python 3.9+ standard library."""
from argparse import ArgumentParser
from datetime import datetime, timedelta
from pathlib import Path
import csv
import json
import math
from shutil import copyfile

def main():
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path, help="new, unused output folder")
    args = ap.parse_args()
    spec = Path(__file__).with_name("annual_case.json")
    cfg = json.loads(spec.read_text(encoding="utf-8"))
    start = datetime.fromisoformat(cfg["start"])
    stop = datetime.fromisoformat(cfg["end_exclusive"])
    if (stop - start) != timedelta(hours=8760):
        raise ValueError("Expected 8760 hours")
    out = args.output
    out.mkdir(exist_ok=False, parents=True)
    (out / "site").mkdir()
    copyfile(spec, out / "annual_case.json")
    site = dict(site_id=cfg["site_id"], timezone=cfg["timezone"], thermal_id=cfg["case_id"],
                it_heat_fraction=cfg["room"]["it_heat_fraction"], conditioned_zones=1,
                formal=False, weather_source=cfg["weather_source"])
    (out / "site/site.json").write_text(json.dumps(site, indent=2)+"\n", encoding="utf-8")
    values, temperatures = [], []
    with (out / "site/weather.csv").open("w", encoding="utf-8", newline="") as met, \
         (out / "it_hourly.csv").open("w", encoding="utf-8", newline="") as it:
        wm = csv.writer(met)
        wi = csv.writer(it)
        wm.writerow("start duration_s T_out_C solar_W_m2 source".split())
        wi.writerow("site_id start duration_s it_kW it_kWh boundary evidence".split())
        for i in range(8760):
            d, h = divmod(i, 24)
            stamp = (start + timedelta(hours=i)).isoformat()
            u = math.cos(math.tau*(h-15)/24)
            power = 450 + 50*u
            temp = 15 + 19*math.cos(math.tau*(d-200)/365) + 4*u
            solar = 600*max(0, math.sin(math.pi*(h-6)/12)) if 6<h<18 else 0.0
            solar, temp, power = [format(v, ".12f") for v in (solar, temp, power)]
            wm.writerow([stamp, 3600, temp, solar, cfg["weather_source"]])
            wi.writerow([cfg["site_id"], stamp, 3600, power, power, cfg["it_boundary"], cfg["evidence"]])
            values.append(float(power))
            temperatures.append(float(temp))
    if abs(math.fsum(values)-cfg["annual_it_kWh"]) > 1e-6:
        raise ValueError("Synthetic IT integral mismatch")
    summary = dict(input_only=True, formal=False, site_id=cfg["site_id"],
                   n_hours=len(values), IT_kWh=math.fsum(values),
                   outdoor_min_C=min(temperatures), outdoor_max_C=max(temperatures),
                   n_below_15_C=sum(t < 15 for t in temperatures),
                   n_above_45_C=sum(t > 45 for t in temperatures))
    data = json.dumps(summary, ensure_ascii=False, indent=2)
    (out / "input_summary.json").write_text(data+"\n", encoding="utf-8")
    print(data)

if __name__ == "__main__":
    main()
