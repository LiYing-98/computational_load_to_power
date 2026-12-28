"""T04. Recompute table diagnostics from the pinned subset; no network or nonstdlib imports."""
from __future__ import annotations
import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from decimal import Decimal, localcontext
from fractions import Fraction as Q
from pathlib import Path
from statistics import mean, median


def check(value, message):
    if not value:
        raise ValueError(message)


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def indexed(records, column):
    result = {r[column]: r for r in records}
    check(len(result) == len(records), "duplicate " + column)
    return result


def csv_bytes(records):
    f = io.StringIO(newline="")
    writer = csv.DictWriter(f, fieldnames=list(records[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    return f.getvalue().encode("utf-8-sig")


def show(x):
    if not isinstance(x, Q):
        return x
    with localcontext() as ctx:
        ctx.prec = 34
        return format(Decimal(x.numerator) / Decimal(x.denominator), ".15f").rstrip("0").rstrip(".")


def matches(x, old, field, tolerance=Q("1e-20")):
    check(abs(x - Q(old[field])) <= tolerance, (field, x, old[field]))


QUALITY = ("WT310E 交流 50/60 Hz 基本精度为读数的 0.1% 加量程的 0.05%。"
           "实际量程、全进线汇聚及共同有效段未证，缺复位与缺口原流。")
HD_ID = "https://www.researchgate.net/publication/339475144_Towards_Power_Efficiency_in_Deep_Learning_on_Data_Center_Hardware"
BZ_ID = "https://pmc.ncbi.nlm.nih.gov/articles/PMC10661046/pdf/"
VIN_ID = "https://comsis.org/pdf.php?id=17544#page=7"


def errata():
    return [
        dict(source="BZ", original_locator="原 reports/main.md §10 L214，误写表 14、15 各 206 Wh",
             primary_url=BZ_ID, primary_locator="Bouza 等 (2023) §5.6 表 15 左右两列，另核表 14",
             correction="两项均在表 15。保存一次与十次，分别为 850 s 与 827 s。表 14 改变批量。",
             numeric_impact="原底表与换算保留，电表等效 872.47、896.74 W。未得到同窗全卡量。",
             evidence_status="核实 PMC 论文 PDF 表 14、15，并比对原始摘录、折算表、资格表",
             doi="10.1088/2515-7620/acf81b"),
        dict(source="VIN", original_locator="原 results/labels.csv L48–54，quality 笼统称未提供仪表误差",
             primary_url=VIN_ID, primary_locator="Koszczał 等 (2025) §4 期刊 p.569，PDF pp.7、11–12 表 1–3",
             correction=QUALITY,
             numeric_impact="仅修订 7 项 quality，保留原表值、排除理由和资格标记。无法据此估算实际误差。",
             evidence_status="核实 ComSIS PDF，10 Hz 行另写 WT301E，按仪表介绍保留 WT310E",
             doi="10.2298/CSIS240722023K"),
        dict(source="HD", original_locator="原 reports/main.md §09 L199、§10 L207 与 audit/sources.csv HD，20 个单机点的独立性",
             primary_url=HD_ID, primary_locator="Hodak 等 (2019) §V.A 表 1、§V.C 表 3，另核表 4–7",
             correction="默认 UEFI 即 Efficiency-Favor Performance。两点同为 6.27/4.06 kWh，时长 282/283 min，不能确认是否同次运行。",
             numeric_impact="保留 20 个表格点。分别保留重合模式的一点，19 格均值 422.13–422.22 W，留一平均绝差 45.11–45.20 W。n_eval=0。",
             evidence_status="核实作者公开文稿，单机能量与时间逐项复算。未取得逐次运行档案。",
             doi="10.1109/BigData47090.2019.9005632"),
    ]


def bouza(base, labels):
    paper = indexed(rows(base / "audit/bouza.csv"), "key")
    old = indexed(rows(base / "results/bouza_diagnostic.csv"), "setting")
    check(len(paper) == len(old) == 11, "Bouza table count")
    # Direct readback of Tables 14 and 15. Table 14 varies batch size.
    check([Q(paper[f"gemini_B{b}"]["meter"]) for b in [32, 64, 128]] ==
          [391, Q("280.3"), 320], "Table 14")
    result = []
    for saves, mm, ss, gpu_wh in [(1, 14, 10, 134), (10, 13, 47, 133)]:
        key = f"gemini_save{saves}"
        r = paper[key]
        t = mm * 60 + ss
        check((r["table"], r["unit"], int(r["meter"]), int(r["clock_s"]),
               int(r["G_unspecified_mode"])) == ("15", "Wh", 206, t, gpu_wh), key)
        joule = Q(r["meter"]) * 3600
        gpu_j = Q(r["G_unspecified_mode"]) * 3600
        meter, gpu, gap = joule / t, gpu_j / t, (joule - gpu_j) / t
        for field, value in zip(("nominal_s", "wattmeter_J", "tool_gpu_J", "meter_equiv_W",
                                 "G_tool_equiv_W", "table_gap_W"), [t, joule, gpu_j, meter, gpu, gap]):
            matches(value, old[key], field)
        check(old[key]["locator"] == "Table 15" and not old[key]["physical_B_W"], key)
        for field, value in zip(("window_s", "paper_N_W", "paper_G_W", "paper_gap_W"),
                                [t, meter, gpu, gap]):
            matches(value, labels["BZ", key], field)
        result.append(dict(observation=key, table=15, checkpoints=saves, elapsed_s=t,
                           meter_Wh=r["meter"], tool_gpu_Wh=gpu_wh, meter_J=int(joule),
                           tool_gpu_J=int(gpu_j), meter_equiv_W=show(meter), tool_gpu_equiv_W=show(gpu),
                           arithmetic_gap_W=show(gap), physical_B_W="", original_fields_match="true"))
    return result


def vinnana(base, labels):
    data = [r for r in rows(base / "audit/measured_paper.csv") if r["family"] == "VIN"]
    check(len(indexed(data, "condition")) == 7, "VIN keys")
    sums = []
    for r in data:
        key = "vinnana_" + r["condition"]
        old = labels["VIN", key]
        pieces = [Q(v) for v in r["gpu_values_or_total"].split("|")]
        check(len(pieces) == (1 if r["condition"] == "idle" else 4), key)
        n, g, c = Q(r["source_N_W"]), sum(pieces), Q(r["source_C_W"])
        for field, value in zip(("paper_N_W", "paper_G_W", "paper_C_W", "paper_gap_W",
                                 "paper_R_arithmetic_W"), [n, g, c, n-g, n-g-c]):
            matches(value, old, field, Q(0))
        check(old["window_s"] == r["nominal_s"] and old["active"] == r["active_cards"]
              and old["installed"] == r["installed_cards"] == "4", key)
        sums.append(dict(observation=key, paper=r["report_locator"], repeats=r["repeats"],
                         active=r["active_cards"], installed=r["installed_cards"],
                         table_meter_W=show(n), table_gpu_total_W=show(g), table_cpu_W=show(c),
                         table_meter_minus_gpu_W=show(n-g), table_meter_minus_gpu_cpu_W=show(n-g-c),
                         changed_field="quality", eligible_label=old["eligible_label"]))
    return sums


def sr670(base, labels):
    paper = rows(base / "audit/sr670.csv")
    check(len(indexed(paper, "setting")) == 24, "HD energy cells")
    previous = indexed(rows(base / "results/external_intervals.csv"), "setting")
    gaps, minutes, trace = {}, {}, []
    for r in paper:
        k, t = r["setting"], int(r["minute"])
        gap = (Q(r["AC_kWh"]) - Q(r["G_kWh"])) * 60000 / t
        matches(gap, previous[k], "gap_W")
        include = r["nodes"] == "1" and not r["duplicate_of"]
        check((previous[k]["included"] == "true") == include, k)
        if include:
            matches(gap, labels["HD", k], "paper_gap_W")
            gaps[k], minutes[k] = gap, t
    check(len(gaps) == 20 and minutes["default"] == 282 and minutes["favor_performance"] == 283,
          "HD single-node cells")
    for k in ("default", "favor_performance"):
        check(gaps[k] * minutes[k] == Q("2.21") * 60000, k)
    stats = []
    for omit in ("none", "favor_performance", "default"):
        keys = [k for k in gaps if k != omit]
        values = [gaps[k] for k in keys]
        total_minutes = sum(minutes[k] for k in keys)
        weighted = sum(gaps[k] * minutes[k] for k in keys) / total_minutes
        errors = []
        for k in keys:
            estimate = mean(gaps[j] for j in keys if j != k)
            error = abs(gaps[k] - estimate)
            errors.append(error)
            trace.append(dict(omit=omit, held_out=k, minutes=minutes[k], gap_W=show(gaps[k]),
                              rest_mean_W=show(estimate), abs_difference_W=show(error)))
        n = len(keys)
        # Independent identity using full-set deviations, before any decimal display.
        check(mean(errors) == sum(abs(x-mean(values)) for x in values) / (n-1), omit)
        stats.append(dict(omit=omit, n_cells=n, mean_gap_W=show(mean(values)),
                          within_table_hold_one_abs_W=show(mean(errors)), n_eval=0,
                          total_table_minutes=total_minutes, median_gap_W=show(median(values)),
                          weighted_gap_W=show(weighted)))
    old = indexed(rows(base / "results/external_stats.csv"), "arm")["unique_single"]
    matches(Q(stats[0]["mean_gap_W"]), old, "mean_W", Q("1e-14"))
    previous_loo, = [r for r in rows(base / "results/external_sensitivity.csv")
                     if r["block"] == "other_settings" and r["rule"] == "mean"]
    matches(Q(stats[0]["within_table_hold_one_abs_W"]), previous_loo, "mean_abs_W", Q("1e-14"))
    return stats, trace


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", required=True, type=Path, help="pinned fixed/exp_2")
    ap.add_argument("--reference", required=True, type=Path, help="review/default_sensitivity.csv")
    ap.add_argument("--out", required=True, type=Path, help="new output directory")
    args = ap.parse_args()
    base = args.base.resolve()
    out = args.out.resolve()
    check(not out.exists() and not out.is_relative_to(base), "choose a fresh external output directory")
    source = rows(base / "results/labels.csv")
    labels = {(r["source_id"], r["observation"]): r for r in source}
    counts = Counter(r["source_id"] for r in source)
    check(len(source) == len(labels) == 112 and counts == dict(NR312=46, HD=22, VIN=7, BZ=11, KIM=10, S02=16),
          "label identity")
    check(all(r["eligible_label"] == "false" for r in source), "eligibility")
    check(csv_bytes(source) == (base / "results/labels.csv").read_bytes(), "source CSV formatting")
    amended = [dict(r, quality=QUALITY) if r["source_id"] == "VIN" else r.copy() for r in source]
    for a, b in zip(source, amended, strict=True):
        fields = {k for k in a if a[k] != b[k]}
        check(fields == ({"quality"} if a["source_id"] == "VIN" else set()), "change scope")
    bz = bouza(base, labels)
    vin = vinnana(base, labels)
    hd, trace = sr670(base, labels)
    # The review table is opened only after completing the exact rational recomputations.
    ref = indexed(rows(args.reference), "omit")
    check(set(ref) == {r["omit"] for r in hd}, "HD cases")
    deviations = []
    for r in hd:
        for field in r:
            if field == "omit":
                continue
            delta = abs(Q(r[field]) - Q(ref[r["omit"]][field]))
            check(delta <= (0 if field in {"n_cells", "total_table_minutes", "n_eval"} else Q("1e-10")),
                  (r["omit"], field))
            deviations.append(delta)
    output = {
        "results/labels.csv": csv_bytes(amended),
        "audit/errata.csv": csv_bytes(errata()),
        "results/hd_sensitivity.csv": csv_bytes(hd),
        "results/literature_hd_holdout.csv": csv_bytes(trace),
        "results/literature_bouza.csv": csv_bytes(bz),
        "results/literature_vin.csv": csv_bytes(vin),
    }
    inputs = ["audit/bouza.csv", "audit/measured_paper.csv", "audit/sr670.csv", "results/labels.csv",
              "results/bouza_diagnostic.csv", "results/external_intervals.csv", "results/external_stats.csv",
              "results/external_sensitivity.csv"]
    receipt = dict(
        status="PASS", scope="离线核算固定摘录、原表与修订差异。原文另行逐表核对，程序不联网。",
        source_counts=counts, eligible_label_true=0, changed_fields={"VIN.quality": 7},
        HD_energy_points=24, HD_single_node_retained=20, HD_leave_one_cells=len(trace),
        HD_review_numeric_fields=len(deviations), HD_review_max_abs_delta_W=show(max(deviations)),
        BZ_checkpoint_rows=len(bz), VIN_rows=len(vin), n_eval=0,
        pinned_input_sha256={p: sha((base / p).read_bytes()) for p in inputs},
        review_table_sha256=sha(args.reference.read_bytes()),
        generated_sha256={p: sha(data) for p, data in output.items()})
    output["tests/literature.json"] = (json.dumps(receipt, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    out.mkdir(parents=True)
    for path, data in output.items():
        dest = out / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as f:
            f.write(data)
    print("T04 literature checks passed", len(output), "files")


if __name__ == "__main__":
    main()
