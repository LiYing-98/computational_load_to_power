"""Offline checks of the public Training/step4 derived tables, Python 3.9+.

These checks do not require private measurement files. They test released
rows and numerical claims, not external accuracy or the raw acquisition.
"""
import csv
import json
import math
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean


def require(ok, context):
    if not ok:
        raise ValueError("Step4 check failed: " + str(context))


def near(value, expected, label, tolerance=0.00501):
    require(abs(value - expected) <= tolerance, (label, value, expected))


def weighted(points):
    return math.fsum(w * abs(pred - obs) for w, obs, pred in points) / math.fsum(w for w, _, _ in points)


def check(root):
    """Check the supplied local directory, with no network or subprocesses."""
    def rows(file):
        with (Path(root) / "results" / (file + ".csv")).open(
                encoding="utf-8-sig", newline="") as fp:
            yield from csv.DictReader(fp)

    jobs = {r["run_id"]: r for r in rows("jobs")}
    active = {k: r for k, r in jobs.items() if r["quality"] != "PASS_LIMITED"}
    counts = Counter(r["task"] for r in active.values())
    require(len(jobs) == 297 and counts == {"LoRA": 21, "SD": 25, "full": 34,
                                          "lora": 41, "qlora": 47}, "job counts")
    sd = {k for k, r in active.items() if r["task"] == "SD"}
    x04 = {k for k, r in active.items() if r["source"] == "X04"}
    require(len(x04) == 122 and all(active[k]["domain"] == "export4" for k in x04), "X04")
    out = {"main_jobs": len(active), "limited_records": len(jobs) - len(active)}

    # Old prior protocol keeps only targets with same-business references.
    # File availability is unknown, so the cutoff checks only earlier endings.
    prior = {r["run_id"]: r for r in rows("fit/historical_prior")}
    require(set(prior) == set(active) - x04, "prior target list")
    eligible = {k for k, r in prior.items() if int(r["count"]) > 0}
    for k in eligible:
        d = prior[k]["donors"].split("|")
        require(len(set(d)) == int(prior[k]["count"]) and k not in d, ("donors", k))
        for j in d:
            require(active[j]["end_local"] and active[j]["end_local"] < active[k]["start_local"]
                    and active[j]["task"] == active[k]["task"]
                    and active[j]["active_cards"] == active[k]["active_cards"], ("prior", k, j))
    require(all(prior["N107429" + str(n)]["donors"] == "N10742992"
                for n in range(93, 97)), "shared 32-card history")
    pw = defaultdict(dict)
    for r in rows("fit/prior_windows"):
        k, m, start = r["run_id"], r["method"], float(r["start_s"])
        sec, obs, pred = map(float, (r["valid_s"], r["observed_W"], r["generated_W"]))
        nodes = int(r["n_nodes"])
        require(k in eligible and m in ("C0", "C1", "C2") and start not in pw[k, m]
                and float(r["end_s"]) - start == 900 and 855 - 1e-6 <= sec <= 900 + 1e-6
                and nodes * 4 == int(active[k]["active_cards"]), ("prior window", k, start))
        near(pred * nodes * sec / 3600000, float(r["generated_group_kWh"]), k, 1e-7)
        pw[k, m][start] = sec, obs, pred
    for task, count, expected, improved in [
            ("LoRA", 36, [232.89, 201.79, 36.49], 11),
            ("SD", 82, [178.69, 158.38, 192.55], 3)]:
        ids = sorted(k for k in eligible if active[k]["task"] == task)
        require(len(ids) == 11 and sum(len(pw[k, "C0"]) for k in ids) == count, task)
        errors = []
        for k in ids:
            refs = [{s: v[:2] for s, v in pw[k, m].items()} for m in ("C0", "C1", "C2")]
            require(refs[0] and refs[0] == refs[1] == refs[2], ("prior common support", k))
            errors.append([weighted(pw[k, m].values()) for m in ("C0", "C1", "C2")])
        avgs = [mean(col) for col in zip(*errors)]
        for val, ref in zip(avgs, expected):
            near(val, ref, task)
        require(sum(c1 > c2 + 1e-5 for _, c1, c2 in errors) == improved, task)
        out["prior_" + task] = dict(jobs=len(ids), quarters=count, improved=improved,
                                    C0_C1_C2_MAE_W4=[round(v, 2) for v in avgs])

    # Separate the effect of keeping stages from changing the historical donor.
    for scope, expected, wins in [("transfer", (122.99, 93.54), 19),
                                  ("prior_transfer", (151.61, 136.00), 6)]:
        target = sd if scope == "transfer" else sd & eligible
        grouped = defaultdict(dict)
        for r in rows(scope + "/scores"):
            if r["scale_s"] == "900" and r["business"] == "SD" and r["method"] in ("matched", "blocks"):
                k, method = r["run_id"], r["method"]
                require(k != r["donor"] and method not in grouped[k], ("representative", k))
                grouped[k][method] = r
        require(set(grouped) == target, scope)
        vals = []
        for k in sorted(target):
            a, b = grouped[k]["matched"], grouped[k]["blocks"]
            require(all(a[f] == b[f] for f in ("donor", "n", "valid_s", "card_h")),
                    ("matched support", k))
            vals.append((float(a["offset0_mae_W"]), float(b["offset0_mae_W"])))
        avgs = [mean(col) for col in zip(*vals)]
        for v, ref in zip(avgs, expected):
            near(v, ref, scope)
        require(sum(a > b + 1e-5 for a, b in vals) == wins, scope)
        out[scope + "_SD"] = dict(jobs=len(target), wins=wins,
                                  matched_blocks_MAE_W4=[round(v, 2) for v in avgs])

    # Derive the interval from endpoints; do not count the valley itself in H.
    pairs = set()
    band = card64 = 0
    for r in rows("mechanism/adjacent"):
        k = r["run_id"]
        a, b, c = map(float, (r["start_s"], r["end_low_s"], r["next_s"]))
        require(k in sd and a < b < c and c - a <= 60.000001 and (k, a, c) not in pairs, k)
        pairs.add((k, a, c))
        near(c - b, float(r["H_s"]), k, 1e-6)
        near(c - a, float(r["T_s"]), k, 1e-6)
        band += 11 <= c - b <= 12
        card64 += int(active[k]["active_cards"]) == 64
    require((len(pairs), band, card64) == (9577, 9458, 16), "SD adjacent pairs")
    out["SD_pairs"] = dict(total=len(pairs), gap_11_12_s=band, cards64=card64)

    # Map compressed duplicate predictions back to the canonical quarter key.
    quarters = defaultdict(dict)
    for r in rows("windows"):
        k = r["target_key"]
        if k in x04 and r["scale_s"] == "900" and r["eligible"] == "1" and "primary" in r["slice"].split("|"):
            key = (k, r["prediction_id"])
            left = float(r["start_s"])
            require(left not in quarters[key] and float(r["end_s"]) - left == 900
                    and float(r["min_minute_s"]) >= 57 - 1e-6 and r["domain"] == "export4", key)
            quarters[key][left] = float(r["valid_s"]), float(r["actual_W"]), float(r["predicted_W"])
    tiers = {"B0": 145.27, "B1": 129.81, "B2": 103.37, "B3": 79.74}
    errors = defaultdict(dict)
    common = {}
    for r in rows("predictions"):
        k, tier = r["target_key"], r["tier"]
        if k in x04 and tier in tiers and r["protocol"] == "same" and r["requested_method"] == "F":
            w = quarters[k, r["windows_key"]]
            require(w and k not in errors[tier], (tier, k))
            support = {a: d[:2] for a, d in w.items()}
            require(common.setdefault(k, support) == support, ("X04 common support", k))
            errors[tier][k] = weighted(w.values())
    require(sum(map(len, common.values())) == 848, "X04 quarter count")
    for tier, ref in tiers.items():
        require(set(errors[tier]) == x04, tier)
        near(mean(errors[tier].values()), ref, tier)
    out["X04_F"] = dict(jobs=len(common), quarters=848,
                        MAE_W4={b: round(mean(errors[b].values()), 2) for b in tiers})

    # The annual figures are conditional known components; never fill missing energy with zero.
    for tier, mwh in (("B0", 4392.854), ("B1", 4539.770)):
        totals = []
        for size in (900, 3600):
            clock = datetime.fromisoformat("2027-01-01T00:00:00+08:00")
            sums = Counter()
            for idx, r in enumerate(rows(f"plan/{tier}_365d_{size}")):
                t = clock + timedelta(seconds=idx * size)
                require(r["local_start"] == t.isoformat() and float(r["start_s"]) == idx * size
                        and float(r["end_s"]) == (idx + 1) * size and not r["total_kWh"]
                        and not r["mean_W"], ("calendar", idx))
                n = 900 if 8 <= t.hour < 20 else 896
                for field, value in (("installed_card_h", 1000), ("running_card_h", n),
                                     ("active_unknown_h", n - 896 if tier == "B1" else 0),
                                     ("other_unknown_h", 1000 - n)):
                    near(float(r[field]), value * size / 3600, field, 1e-7)
                    sums[field] += float(r[field])
                sums["windows"] += 1
                sums["known_kWh"] += float(r["known_kWh"])
            require(sums["windows"] * size == 365 * 86400 and sums["running_card_h"] == 7866480
                    and sums["other_unknown_h"] == 893520, tier)
            near(sums["known_kWh"] / 1000, mwh, tier, 0.000501)
            totals.append(sums)
        near(totals[0]["known_kWh"], totals[1]["known_kWh"], tier, 1e-5)
        out[tier + "_year"] = dict(quarters=totals[0]["windows"], hours=totals[1]["windows"],
                                   running_card_h=totals[0]["running_card_h"],
                                   active_unknown_h=totals[0]["active_unknown_h"],
                                   known_MWh=round(totals[0]["known_kWh"] / 1000, 3))
    return {"status": "PASS", **out}


if __name__ == "__main__":
    print(json.dumps(check(Path(__file__).resolve().parent), indent=2))
