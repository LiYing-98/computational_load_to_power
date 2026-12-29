"""Reproduce the three planning curves and their numeric checks, without fitting."""
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "figures"
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "Node/step6/src"))
import anchor6
# anchor6 has a historical matplotlib default. Keep all new caches in the revision.
os.environ["MPLCONFIGDIR"] = str(HERE / ".runtime/mpl")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import PercentFormatter, MaxNLocator
import numpy as np
import pandas as pd
import planning

INK, BLUE, RED, GRAY = "#142E49", "#095FA4", "#C5481C", "#536A80"
BAND, GREEN = "#FFE2A1", "#008372"
GAP_PROBES = {"P0010": .473, "P0123": .573, "P0506": .521}


def compute(ref, check):
    model = planning.load_model()
    from ratio_methods import predict, RHO
    design = anchor6.design("L1")[0].loc[ref]
    frozen = anchor6.frozen("L1").loc[ref]
    assert design.run_key == frozen.run_key
    features = anchor6.spec(design)
    reference = float(frozen.y_pred_total)
    bounds = planning.get_bounds(features)
    low, high = bounds["rho_min"], bounds["rho_max"]
    domain = model["domain"]
    support = domain.ranges[tuple(features[name] for name in domain.keys)]
    assert (low, high) == (support[0], support[-1])
    # The old +/- 0.05 neighbourhood is drawn for context only.
    gaps = [(float(a + .05), float(b - .05)) for a, b in zip(support, support[1:]) if b - a > .10]
    last = float(np.nextafter(1., 0.))
    probes = [low, check, high, .99, .999, .9999, last, 1.]
    rho = np.unique(np.r_[np.linspace(low, 1., 1201), probes, np.ravel(gaps)])
    results = planning.predict_many(rho.tolist(), features)
    assert all(r["prediction_available"] and r["predicted_power_W"] is None for r in results)
    direct = rho <= high
    frame = pd.DataFrame({RHO: rho[:-1], **features})
    # Raw tree at 100% is intentionally absent. The reference point is defined independently.
    original = np.r_[predict(model, frame[model["spec"]["columns"]]), np.nan]
    revised = np.array([r["predicted_power_ratio"] for r in results])
    methods = np.array([r["prediction_method"] for r in results])
    old_status = [r["original_support_status"] for r in results]
    assert old_status[:-1] == list(domain.assess(frame))
    assert old_status[np.searchsorted(rho, check)] == "sparse_rho_neighbourhood"
    assert np.all(methods[direct] == "direct")
    assert np.all(methods[(rho > high) & (rho < 1)] == "high_endpoint_interpolation")
    assert methods[-1] == "reference_anchor" and revised[-1] == 1.
    np.testing.assert_allclose(original[direct], revised[direct], rtol=0., atol=2e-14)
    end = float(original[np.searchsorted(rho, high)])
    t = (rho[~direct] - high) / (1 - high)
    np.testing.assert_allclose(revised[~direct], (1 - t) * end + t, rtol=0., atol=2e-14)
    assert np.all(revised > 0) and np.all(np.isfinite(revised))
    table = pd.DataFrame(dict(ref_id=ref, rho=rho, k_raw_tree=original, k_planning=revised,
                              prediction_method=methods, original_support_status=old_status,
                              step8_L1_reference_W=reference, planning_group_W=reference * revised))

    # Read the measured anchor after all predictions; it serves only to check the distinction.
    anchors = pd.read_parquet(HERE.parent / "01_data/reference_anchors.parquet",
                              columns=["ref_paper_row_id", "ref_run_key", "P_ref_total_W"])
    row = anchors.set_index("ref_paper_row_id").loc[ref]
    assert row.ref_run_key == frozen.run_key
    measured = float(row.P_ref_total_W)
    summary = dict(model=frozen.diag_model_id, features=features,
                   step8_L1_reference_W=reference, measured_reference_W_audit_only=measured,
                   rho_min=low, rho_max=high, k_end=end, gap_display_limits=gaps,
                   raw_tree_k_just_below_1=float(original[-2]), raw_tree_jump_to_reference_pp=float((1-original[-2])*100))
    points = {}
    for name, x in zip(("rho_min", "internal_gap", "rho_max", "99%", "99.9%", "99.99%", "1_minus_ulp", "reference"), probes):
        record = table.loc[table.rho == x].iloc[0].to_dict()
        if x == 1.:
            record["k_raw_tree"] = None
        points[name] = record
    summary["points"] = points
    if ref == "P0010":
        assert len(gaps) == 2 and abs(points["internal_gap"]["k_planning"] - .924636) < 1e-6
        assert abs(points["internal_gap"]["planning_group_W"] - 3027.36) < .01
        assert abs(reference - 3274.12) < .005 and end < 1
    else:
        assert end > 1 and np.all(np.diff(revised[~direct]) <= 0.)
        if ref == "P0123":
            assert abs(end - 1.112492) < 1e-6 and abs(reference - 635.1856) < .0001
            assert abs(measured - 779.0159) < .0001
            assert abs(end * reference - 706.64) < .01 and abs(points["99%"]["planning_group_W"] - 649.60) < .01
        if ref == "P0506":
            assert original[-2] > 1.18 and abs(revised[-2] - 1.) < 1e-14
    return table, summary


def draw(ref, data, summary):
    features = summary["features"]
    cards, cap = int(features["x_hardware_num_gpus"]), int(features["x_deployment_max_num_seqs"])
    model = summary["model"].split("/")[-1]
    low, high, end = (summary[k] for k in ("rho_min", "rho_max", "k_end"))
    check = summary["points"]["internal_gap"]
    pre, tail = data[data.rho <= high], data[data.rho >= high]
    fig = plt.figure(figsize=(13.3, 6.65), facecolor="white")
    fig.text(.048, .923, f"{ref}    {model}", fontsize=19, color=INK, weight="bold")
    fig.text(.96, .925, f"{cards} × B200     /     C = {cap}     /     参考预测 {summary['step8_L1_reference_W']:,.2f} W",
             fontsize=12, ha="right", color=INK)
    legend = [Line2D([], [], color=BLUE, lw=2.6, label="直接预测（与原树重合）"),
              Patch(fc=BAND, label="原内部空档"),
              Line2D([], [], color=GRAY, lw=1.8, ls="--", label="原树继续预测"),
              Line2D([], [], color=RED, lw=2.4, label="末段线性衔接"),
              Line2D([], [], color=GREEN, marker="o", linestyle="", ms=7, label="100% 参考点")]
    fig.legend(handles=legend, ncol=5, frameon=False, loc="upper center", bbox_to_anchor=(.5, .883),
               fontsize=11, labelcolor=INK, columnspacing=2.25)
    full, zoom = fig.add_axes([.081, .258, .528, .455]), fig.add_axes([.689, .258, .269, .455])
    full.set_title(f"全区间    最低有效需求 {low:.4%}", loc="left", pad=14, fontsize=12, color=INK, weight="bold")
    zoom.set_title(f"末段放大    ρ$_{{max}}$ = {high:.4%}", loc="left", pad=14, fontsize=12, color=INK, weight="bold")
    full.set_ylabel("GPU 相对功率  k", fontsize=11, labelpad=10, color=INK)
    for a, b in summary["gap_display_limits"]:
        full.axvspan(a, b, color=BAND, lw=0, zorder=0)
    full.step(pre.rho, pre.k_planning, where="post", color=BLUE, lw=2, zorder=4)
    full.axvline(high, ls=(0, (2, 2)), color=RED, lw=1.15)
    full.text(high - .011, .032, "ρ$_{max}$", transform=full.get_xaxis_transform(), color=RED, ha="right", fontsize=11)
    full.set_xlim(low, 1.)
    full.set_xticks(np.arange(.1 if low < .09 else .2, 1.01, .1))
    full.xaxis.set_major_formatter(PercentFormatter(xmax=1, decimals=0))
    zoom.set_xlim(high, 1.)
    zoom.set_xticks(np.linspace(high, 1., 4))
    zoom.xaxis.set_major_formatter(PercentFormatter(xmax=1, decimals=1))
    x, y = check["rho"], check["k_planning"]
    full.scatter(x, y, s=47, fc=BLUE, ec="white", zorder=6)
    full.annotate(f"{x:.1%}   k = {y:.4f}", (x, y), xytext=(-19, 45), textcoords="offset points",
                  ha="center", color=BLUE, fontsize=10.5, weight="bold",
                  bbox=dict(fc="white", ec="none", alpha=.92, pad=1.5),
                  arrowprops=dict(arrowstyle="-", color=BLUE, lw=.95))
    for ax, section in [(full, data), (zoom, tail)]:
        ax.spines[["right", "top"]].set_visible(False)
        ax.spines[["bottom", "left"]].set_color("#B7C7D8")
        ax.tick_params(axis="both", colors=GRAY, labelsize=10, length=0, pad=7)
        ax.set_xlabel("需求比例  ρ", labelpad=9, fontsize=11, color=INK)
        ax.grid(axis="y", lw=.7, color="#DEE6ED", zorder=-1)
        ax.axhline(1., color=GREEN, alpha=.50, lw=.85, zorder=1)
        lo = min(section.k_planning.min(), section.k_raw_tree.min())
        hi = max(section.k_planning.max(), section.k_raw_tree.max())
        ax.set_ylim(lo - .115*(hi-lo), hi + .13*(hi-lo))
        ax.yaxis.set_major_locator(MaxNLocator(6, steps=[1, 2, 2.5, 4, 5, 10]))
        ax.step(tail.rho, tail.k_raw_tree, where="post", color=GRAY, lw=1.6, ls=(0, (4, 2.4)), zorder=3)
        ax.plot(tail.rho, tail.k_planning, color=RED, lw=2.3, zorder=5)
        ax.scatter([high, 1.], [end, 1.], facecolors=[RED, GREEN], ec="white", s=64, zorder=6, clip_on=False)
    fig.text(.081, .085, f"空档内直接计算     {x:.1%} 需求对应 {check['planning_group_W']:,.2f} W",
             color=BLUE, weight="bold", fontsize=11)
    fig.text(.689, .085, f"末段相对功率     {end:.6f}  →  1.000000", color=RED, weight="bold", fontsize=11)
    fig.text(.081, .035, "功率按 Step8 L1 冻结参考预测 × k 计算，单位为单实例全卡组 W。末段为工程估算，固定部署改变外部到达率尚未实测验证。",
             fontsize=9.5, color=GRAY)
    fig.savefig(OUT / f"{ref}.png", dpi=160)
    plt.close(fig)


def main():
    OUT.mkdir(exist_ok=True)
    plt.rcParams.update({"font.family": ["Microsoft YaHei", "DejaVu Sans"], "axes.unicode_minus": False})
    results = {}
    for ref, check in GAP_PROBES.items():
        data, summary = compute(ref, check)
        data.to_csv(OUT / f"{ref}.csv", index=False, lineterminator="\n")
        draw(ref, data, summary)
        results[ref] = summary
        print(ref, len(data), "probes, k_end =", summary["k_end"])
    (OUT / "summary.json").write_text(json.dumps(results, ensure_ascii=False, allow_nan=False,
                                                 indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
