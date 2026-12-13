"""Recreate CPU_step1 charts from the audited proxy cohort. No model fitting.

Run with --development after the measurement gate for exploratory charts.
Run without arguments only after the candidate lock and final scoring.
"""
from __future__ import annotations

import argparse
import json
import os
from itertools import combinations
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / "01_data"
FIG = BASE / "figures"
ASSOC = BASE / "03_cpu_gpu_association"
EVAL = BASE / "05_evaluation"
LOCK = BASE / "04_mapping_modeling/candidate_lock.json"
os.environ["MPLCONFIGDIR"] = str(FIG / ".mplcache")

import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap, PowerNorm
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator, ScalarFormatter

INK, GREY, GRID = "#142E46", "#4B6171", "#DCE5E9"
TEAL, BLUE, ORANGE, PLUM = "#007C78", "#225D9B", "#BD551E", "#7E479D"
COLORS = [BLUE, TEAL, ORANGE, PLUM, "#9B372D", "#697B20"]
SPLITS = {"development": "Development 外折", "confirmatory": "历史 Confirmatory"}
METHODS = {"M0": "固定基载", "M1": "比例", "M2": "仿射", "M3": "单折点",
           "M4a": "按卡数基载", "M4b": "按卡数截距 + 共享斜率"}
PROXY = "proxy_only"
XGPU = "实测 GPU 总功率（W）"
YPROXY = "代理功率（W）"
DIM = {"num_gpus": "GPU 卡数", "model_id": "模型", "task": "推理任务",
       "architecture": "架构", "max_num_seqs": "并发上限 C"}
KEYS = ["run_id", "paper_row_id", "model_id", "scan_group_id", "split", "task",
        "architecture", "weight_precision", "gpu_model", "num_gpus", "max_num_seqs",
        "num_request_repeats", "comparison_quality"]
POWER = ["P_GPU_W", "P_proxy_W", "proxy_to_gpu", "proxy_share"]


def configure():
    installed = set(font_manager.get_font_names())
    font = next((f for f in ("Microsoft YaHei", "Noto Sans CJK SC", "Source Han Sans SC",
                             "SimHei", "PingFang SC") if f in installed), None)
    if font is None:
        raise RuntimeError("Install a Chinese font before rendering (e.g. Microsoft YaHei).")
    mpl.rcParams.update({
        "font.family": [font, "DejaVu Sans"], "font.size": 10, "font.weight": "normal",
        "axes.titleweight": "bold", "axes.titlesize": 11, "axes.titlepad": 10,
        "axes.labelsize": 10, "axes.labelpad": 6, "axes.labelcolor": INK,
        "axes.edgecolor": GRID, "axes.linewidth": .8, "axes.axisbelow": True,
        "axes.spines.top": False, "axes.spines.right": False, "axes.unicode_minus": False,
        "xtick.color": GREY, "ytick.color": GREY, "ytick.labelsize": 9, "xtick.labelsize": 9,
        "xtick.major.size": 0, "ytick.major.size": 0, "xtick.major.pad": 5,
        "ytick.major.pad": 5, "text.color": INK, "grid.color": GRID, "grid.linewidth": .6,
        "figure.facecolor": "white", "figure.dpi": 105, "savefig.dpi": 205,
        "svg.fonttype": "path", "svg.hashsalt": "CPU_step1.proxy_only",
    })


def put(table, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(path, encoding="utf-8-sig", index=False, lineterminator="\n", na_rep="NA")


def short(label, width=31):
    name = str(label).split("/")[-1]
    return name if len(name) <= width else name[:width // 2] + "…" + name[-(width // 2 - 1):]


def sublabel(key, val):
    if key == "num_gpus":
        return f"{int(val)} 卡"
    if key == "max_num_seqs":
        return f"C = {int(val)}"
    if key == "model_id":
        return short(val)
    return str(val).replace("_", " ")


def extent(arr, pad=.08):
    a = np.asanyarray(arr, dtype=float)
    lo, hi = np.nanmin(a), np.nanmax(a)
    d = (hi - lo) * pad if hi > lo else max(abs(lo) * .03, 1.)
    return lo - d, hi + d


def style(ax, grid="both", ticks=5):
    ax.grid(True, axis=grid)
    ax.xaxis.set_major_locator(MaxNLocator(ticks))
    ax.yaxis.set_major_locator(MaxNLocator(ticks))
    ax.yaxis.set_major_formatter(ScalarFormatter(useOffset=False))
    ax.xaxis.set_major_formatter(ScalarFormatter(useOffset=False))


def count(df):
    return f"{df.run_id.nunique()} 次运行  ·  {df.model_id.nunique()} 个模型"


def legend(fig, handles, size=9):
    fig.legend(handles=handles, loc="lower right", ncols=len(handles), frameon=False,
               fontsize=size, handlelength=1.3, handletextpad=.4, columnspacing=1.2,
               bbox_to_anchor=(.971, 1 - 1.00 / fig.get_figheight()), borderaxespad=0)


def dot(color, text, marker="o"):
    return Line2D([], [], ls="", marker=marker, color=color, markeredgewidth=.5,
                  markersize=6.5, label=text)


class Plates:
    """The primary source per plate is always keyed by run_id, even for aggregates."""

    def __init__(self, master, dev):
        self.dev = dev
        self.root = FIG / "development" if dev else FIG
        self.scope = "H100 稳定配对 · Development" if dev else "H100 稳定配对 · 锁定后全样本"
        self.master = master
        self.main = master.loc[master.eligible_proxy].copy().sort_values("run_id")
        if self.main.empty or not self.main.is_stable.all():
            raise ValueError("No stable eligible proxy cohort")
        self.cards = dict(zip(sorted(self.main.num_gpus.unique()), COLORS, strict=False))
        self.entries = []
        put(master[["run_id", "run_key", "paper_row_id", "model_id", "scan_group_id", "split"]],
            self.root / "source/run_identity.csv")

    def page(self, name, df, title, foot, width=12.0, height=6.0, scope=None,
             left=.93, bottom=.99, right=.41, top=1.46, status=PROXY):
        assert df.run_id.notna().all()
        fig = plt.figure(figsize=(width, height))
        scope = scope or self.scope
        fig.subplots_adjust(left=left / width, right=1 - right / width,
                            bottom=bottom / height, top=1 - top / height)
        fig.text(.035, 1 - .17 / height, f"CPU_step1     /     {name.split('_')[0].upper()}     /     {status}",
                 size=9.5, color=TEAL, weight="bold", va="top")
        fig.text(.035, 1 - .405 / height, title, size=17, weight="bold", va="top")
        fig.text(.035, 1 - .79 / height, f"{scope}  ·  {count(df)}", size=9.8, color=GREY, va="top")
        fig.text(.035, .155 / height, foot, va="bottom", size=9.1, color=GREY)
        fig.add_artist(Line2D([.035, .967], [.405 / height] * 2, lw=.8, color=GRID,
                              transform=fig.transFigure))
        fig.info = (name, df, title, scope, status, foot)
        return fig

    def save(self, fig, columns, *, extra=""):
        name, df, title, scope, status, foot = fig.info
        stem = self.root / name
        stem.parent.mkdir(parents=True, exist_ok=True)
        src = self.root / "source" / (name + ".csv")
        cols = list(dict.fromkeys([k for k in KEYS if k in df] + list(columns)))
        frame = df[cols].copy()
        frame["measurement_status"] = status
        put(frame, src)
        # Check visible text at the rendering stage. Flag clipped or overlapping labels for review.
        fig.canvas.draw()
        boxes = []
        # A locator can create ticks outside its view limits. Such ticks are not painted.
        hidden = set()
        for axes in fig.axes:
            for axis in (axes.xaxis, axes.yaxis):
                lo, hi = sorted(axis.get_view_interval())
                for tick in axis.get_major_ticks():
                    if not lo - 1e-7 <= tick.get_loc() <= hi + 1e-7:
                        hidden.update((tick.label1, tick.label2))
        for obj in fig.findobj(mpl.text.Text):
            if obj in hidden or not obj.get_visible() or not obj.get_text().strip():
                continue
            box = obj.get_window_extent()
            if not (box.width and box.height):
                continue
            if box.xmin < 0 or box.ymin < 0 or box.xmax > fig.bbox.width or box.ymax > fig.bbox.height:
                print("outside frame:", name, obj.get_text(), flush=True)
            boxes.append((box, obj.get_text()))
        for (a, label), (b, other) in combinations(boxes, 2):
            if min(a.xmax, b.xmax) - max(a.xmin, b.xmin) > 1 and min(a.ymax, b.ymax) - max(a.ymin, b.ymin) > 1:
                print("check overlap:", name, label, other, flush=True)
        for suffix in (".png", ".svg"):
            meta = {"Title": title, "Description": f"{scope} | {status} | {foot}"}
            if suffix == ".svg":
                meta["Date"] = None
            fig.savefig(stem.with_suffix(suffix), metadata=meta)
        plt.close(fig)
        self.entries.append(dict(
            figure=name, title=title, scope=scope, label_status=status,
            n_runs=df.run_id.nunique(), n_models=df.model_id.nunique(),
            n_scan_groups=df.scan_group_id.nunique(), run_id_field="run_id",
            run_identity="source/run_identity.csv", source=src.relative_to(self.root).as_posix(),
            branch="measurement_audit" if name[:2] in ("01", "02") else "P",
            summary_source=extra, script=("../../" if self.dev else "../") + "scripts/figures.py",
            png=f"{name}.png", svg=f"{name}.svg", note=foot,
        ))

    def index(self):
        put(pd.DataFrame(self.entries), self.root / "figure_index.csv")
        text = ["# CPU_step1 图件", "",
                "图中代理量为 zone 0 与 zone 2 在同一窗口内的功率之和（proxy_only），物理域身份未确认。"
                "测量诊断图单列各区。比例和映射误差贡献均不代表整机指标。",
                "", "[图件索引](figure_index.csv) · [运行身份](source/run_identity.csv) · "
                "图件源表以 run_id 对应主表。运行数按唯一 run_id 计，模型数按不同 model_id 计。"
                 "模型数不代表独立硬件数或模型家族数。", "",
                "在 CPU_step1 下使用 python -B scripts/figures.py" + (" --development" if self.dev else "")
                + " 可从对应阶段机器表生成图件。阈值、相对贡献与 CV 在绘图时由小数转换成百分比。", ""]
        if not self.dev:
            text += ["[锁定前 Development 探索图](development/README.md) · "
                     "[代表案例选择](source/scan_selection.csv) · [各批扫描组索引](source/scan_atlas.csv)", "",
                     "代表图在主要组中按代理 CV 最小、Pearson r 正值最大、绝对 r 最小、开发模型等权 MAE 最低候选的最大绝对误差依次选组。"
                     "每一步剔除已选组，缺失的统计量不参与该步，并列时按 scan_group_id 升序。"
                     "这是锁定后选取的描述性示例，未用于建模或选模。G 编号按原始组 ID 升序，可用图册索引反查。", "",
                     "各扫描组按原始 C 展示实测点，连线只连接同 C 中位数。扫描图仅比较相同组内的变化。"
                     "未通过主要和探索层资格的组仅展示原始测量点，未给出组内斜率或相关系数。", "",
                     "候选对照使用相同可评分运行，包含标记的训练范围外点。历史留出已被查看。", ""]
        text += ["| 图件 | 运行 / 模型 | 文件 | 数据 |", "|---|---:|---|---|"]
        for e in self.entries:
            extra = f" · [汇总]({e['summary_source']})" if e["summary_source"] else ""
            text.append(f"| {e['figure'].split('_')[0]}  {e['title']} | {e['n_runs']} / {e['n_models']} "
                        f"| [PNG]({e['png']}) · [SVG]({e['svg']}) | [运行]({e['source']}){extra} |")
        (self.root / "README.md").write_text("\n".join(text) + "\n", encoding="utf-8")
        print(f"{len(self.entries)} figures with PNG, SVG and source data in {self.root}", flush=True)

    def card_legend(self, fig, df):
        legend(fig, [dot(c, sublabel("num_gpus", n)) for n, c in self.cards.items()
                     if n in df.num_gpus.values])

    def points(self, ax, df, x="P_GPU_W", y="P_proxy_W", size=23):
        for n, vals in df.groupby("num_gpus"):
            ax.scatter(vals[x], vals[y], s=size, color=self.cards[n], alpha=.78,
                       linewidths=.4, edgecolors="white", zorder=3)

    def distribution(self):
        d = self.main
        fig = self.page("03_distribution", d, "稳态窗口内的代理功率与相对贡献",
                        "每次运行等权。阶梯线为经验累积分布，虚线标出中位数。两项比例均含代理量，不能解释为整机功率占比。",
                        height=5.55, left=.95, right=.45)
        axes = fig.subplots(1, 3, sharey=True, gridspec_kw={"wspace": .14})
        for ax, (col, label, scale), color in zip(axes, METRICS, [TEAL, BLUE, PLUM]):
            x = np.sort(d[col].dropna().values * scale)
            y = 100 * np.arange(1, len(x) + 1) / len(x)
            med = np.median(x)
            style(ax, "y")
            ax.step(x, y, where="post", lw=2, c=color)
            ax.axvline(med, color=color, ls=(0, (3, 3)), lw=1)
            ax.scatter(med, 50, s=41, color=color, edgecolor="white", zorder=3)
            unit = " W" if scale == 1 else "%"
            ax.set_title(f"中位数   {med:.1f}{unit}", color=color, loc="left")
            ax.set(xlabel=label, ylim=(-2, 102), yticks=[0, 25, 50, 75, 100])
        axes[0].set_ylabel("累计运行比例（%）")
        self.save(fig, POWER)

    def grouped(self, name, key):
        d = self.main.copy()
        groups = list(d.groupby(key, observed=True, dropna=False, sort=True))
        labels = [f"{sublabel(key, k)}    ({len(g)})" for k, g in groups]
        lpad = 3.53 if key == "model_id" else max(1.55, .085 * max(map(len, labels)) + .55)
        h = max(5., 2.25 + .43 * len(groups))
        fig = self.page(name, d, f"按{DIM[key]}观察代理功率与相对贡献",
                        "括号内为运行数。圆点为全部实测运行，纵向轻微错开。粗线为四分位距，竖线为中位数。比例只涉及代理量与 GPU。",
                        width=10.2 + lpad, height=h, left=lpad, bottom=.90)
        axes = fig.subplots(1, 3, sharey=True, gridspec_kw={"wspace": .13})
        rng = np.random.default_rng(20261213)
        offsets = [rng.uniform(-.24, .24, len(g)) if len(g) > 1 else [0] for _, g in groups]
        for j, (ax, (key_col, label, scale), color) in enumerate(zip(axes, METRICS, [TEAL, BLUE, PLUM])):
            style(ax, "x")
            for i, (_, g) in enumerate(groups):
                if i % 2 == 0:
                    ax.axhspan(i - .49, i + .49, color="#F3F7F9", zorder=-2)
                x = g[key_col].to_numpy() * scale
                ax.scatter(x, np.add(i, offsets[i]), s=14, color=color, alpha=.52, linewidths=0)
                lo, med, hi = np.nanpercentile(x, [25, 50, 75])
                ax.hlines(i, lo, hi, lw=3.5, color=INK, zorder=3)
                ax.vlines(med, i - .16, i + .16, lw=1.8, color=INK, zorder=4)
            ax.set(ylim=(len(groups) - .5, -.5), yticks=range(len(groups)), yticklabels=labels)
            ax.tick_params(labelleft=j == 0)
            ax.set_title(label, color=color)
        self.save(fig, POWER)

    def measured(self):
        d = self.main
        n = len(self.cards)
        cols, rows = min(2, n), int(np.ceil(n / 2))
        fig = self.page("09_measured", d, "实测 GPU 总功率与代理功率的关系",
                        "左图为全部运行，右侧按 GPU 卡数分面。各图使用相同坐标范围，每点代表一次运行。总体相关不能替代同配置内证据。",
                        width=12.6, height=4.28 + 1.45 * rows, left=.96, bottom=1.16)
        self.card_legend(fig, d)
        layout = fig.add_gridspec(rows, 2 + cols, wspace=.33, hspace=.52)
        xlim, ylim = extent(d.P_GPU_W), extent(d.P_proxy_W)
        ax = fig.add_subplot(layout[:, :2])
        style(ax)
        self.points(ax, d, size=31)
        ax.set(xlabel=XGPU, ylabel=YPROXY, xlim=xlim, ylim=ylim)
        ax.set_title("全部运行", loc="left")
        for j, (n, g) in enumerate(d.groupby("num_gpus")):
            r, c = divmod(j, cols)
            ax = fig.add_subplot(layout[r, 2 + c])
            style(ax, ticks=4)
            self.points(ax, g, size=20)
            ax.set(xlim=xlim, ylim=ylim)
            ax.set_title(f"{int(n)} 卡   ·   {len(g)} 次 / {g.model_id.nunique()} 模型", loc="left", fontsize=10)
            if r == rows - 1:
                ax.set_xlabel("GPU（W）")
            ax.tick_params(labelsize=8)
        self.save(fig, POWER)

    def exploratory(self):
        self.distribution()
        self.grouped("04_by_gpu", "num_gpus")
        self.measured()



METRICS = [
    ("P_proxy_W", YPROXY, 1),
    ("proxy_to_gpu", "代理 / GPU（%）", 100),
    ("proxy_share", "代理 /（代理 + GPU）（%）", 100),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--development", action="store_true", help="Read only eligible development rows")
    dev = ap.parse_args().development
    gate = json.loads((DATA / "measurement_gate.json").read_text(encoding="utf-8-sig"))
    if gate.get("proxy_status") != PROXY or gate.get('branch') != 'P':
        raise ValueError("No proxy gate")
    if not dev and not (LOCK.is_file() and (EVAL / "scored_predictions.parquet").is_file()):
        raise FileNotFoundError("The post-lock plates need a frozen candidate lock and scores.")
    filters = [("split", "==", "development"), ("eligible_proxy", "==", True)] if dev else None
    master = pd.read_parquet(DATA / "paired_run_master.parquet", filters=filters)
    assert master.run_id.is_unique and master.run_key.is_unique
    if dev:
        assert master.split.eq("development").all() and master.eligible_proxy.all()
    eligible = set(master.loc[master.eligible_proxy, 'run_id'])
    allowed = set(gate['eligible_run_ids'])
    assert (eligible <= allowed if dev else eligible == allowed)
    configure()
    if dev:
        plates = Plates(master, True)
        plates.exploratory()
    else:
        plates = Complete(master, False)
        plates.render()
    plates.index()


class Complete(Plates):
    def coverage(self):
        d = self.master.copy()
        zones = [f"steady_zone{j}_W" for j in range(3)]
        d["zone_record"] = d[zones].notna().all(axis=1)
        d["stable_with_record"] = d.is_stable & d.zone_record
        if "eligible_verified" not in d:
            # Only a proxy-only gate has a structurally empty V branch.
            gate = json.loads((DATA / "measurement_gate.json").read_text(encoding="utf-8-sig"))
            if str(gate["verified_cpu_status"]).lower() in {"verified", "supported"}:
                raise ValueError("Verified branch requires a separate cohort")
            d["eligible_verified"] = False
        d["all_runs"] = True
        fields = ["all_runs", "zone_record", "stable_with_record", "eligible_proxy", "eligible_verified"]
        titles = ["文本推理运行", "有三区记录", "其中官方稳定", "P 分支合规", "V 分支合规"]
        fig = self.page("01_coverage", d, "从文本推理运行到可配对样本",
                        "P 和 V 为并列分支。记录覆盖不代表通过物理身份核验。GPU 型号与采集批次混杂，不能用型号解释缺失。",
                        scope="全部文本任务 · 两种硬件批次", left=1.72, height=5.38, bottom=.92,
                        status="计量审计   /   P = proxy_only")
        axes = fig.subplots(1, 2, gridspec_kw={"width_ratios": [1.38, 1], "wspace": .46})
        ax = axes[0]
        vals = [d[col].sum() for col in fields]
        style(ax, "x")
        ax.barh(np.arange(len(fields)), vals, height=.48, color=[BLUE, BLUE, BLUE, TEAL, GREY])
        for i, (n, key) in enumerate(zip(vals, fields)):
            ax.text(n + max(vals) * .026, i, f"{int(n)}", va="center", weight="bold", color=INK)
        ax.set(yticks=range(len(fields)), yticklabels=titles, ylim=(len(fields) - .5, -.5),
               xlim=(0, max(vals) * 1.14), xlabel="运行数")
        ax.set_title("运行资格", loc="left")
        ax = axes[1]
        entries = []
        for name, g in sorted(d.groupby("gpu_model"), key=lambda kv: -kv[1].zone_record.sum()):
            device = "H100" if "H100" in str(name) else ("B200" if "B200" in str(name) else name)
            for stable in [True, False]:
                sub = g.loc[g.is_stable == stable]
                entries.append((f"{device}  {'稳定' if stable else '非稳定'}", sub.zone_record.sum(), len(sub)))
        style(ax, "x", 4)
        for i, (lab, present, total) in enumerate(entries):
            ax.barh(i, present, color=TEAL, height=.43)
            ax.barh(i, total - present, color="#CBD6DC", left=present, height=.43)
            ax.text(total + 5, i, f"{present}/{total}", va="center", color=INK, fontsize=9)
        ax.set(yticks=range(len(entries)), yticklabels=[v[0] for v in entries],
               ylim=(len(entries) - .5, -.5), xlabel="运行数", xlim=(0, max(v[2] for v in entries) * 1.35))
        ax.set_title("有记录 / 全部运行", loc="left")
        legend(fig, [dot(TEAL, "有三区记录", "s"), dot("#CBD6DC", "缺记录", "s")])
        self.save(fig, ["is_stable", *fields])
        z = d.loc[d.zone_record]
        fig = self.page("02_zones", z, "三个顶层测量区的窗口平均功率",
                        "各图横轴独立，功率量级不能证明物理身份。zone 1 未加入代理量。非稳定运行只展示窗口平均值，未进入主分析。",
                        scope="H100 有记录 · 含非稳定运行", height=5.42, left=.96,
                        status="物理身份未确认   /   仅作测量诊断")
        axes = fig.subplots(1, 3, sharey=True, gridspec_kw={"wspace": .18})
        for i, (ax, col) in enumerate(zip(axes, zones)):
            style(ax, "y", ticks=4)
            for stable, color in [(True, TEAL), (False, ORANGE)]:
                x = np.sort(z.loc[z.is_stable == stable, col].dropna())
                ax.step(x, np.arange(1, len(x) + 1) / len(x) * 100, where="post", lw=1.9, color=color)
            ax.set_title(f"zone {i}    ·    中位数 {z[col].median():,.1f} W", loc="left")
            ax.set(xlabel=f"zone {i}（W）", yticks=[0, 25, 50, 75, 100], ylim=(-2, 102))
        axes[0].set_ylabel("组内累计运行比例（%）")
        legend(fig, [dot(TEAL, f"官方稳定  {z.is_stable.sum()}"), dot(ORANGE, f"非稳定  {(~z.is_stable).sum()}")])
        self.save(fig, ["is_stable", *zones])

    def facets(self, name, key):
        d = self.main
        groups = list(d.groupby(key, observed=True, dropna=False))
        cols = min(4 if len(groups) >= 8 else 3, len(groups))
        rows = int(np.ceil(len(groups) / cols))
        fig = self.page(name, d, f"按{DIM[key]}比较代理功率与实测 GPU 总功率",
                        "每个点为一次运行。各面板使用相同坐标范围，括号为运行数。相同型号 GPU 不保证 CPU 平台或采集环境完全相同。",
                        left=1.02, right=.42, height=max(5.6, 2.05 + 2.52 * rows),
                        width=13.0, bottom=1.20)
        self.card_legend(fig, d)
        axes = fig.subplots(rows, cols, squeeze=False, sharex=True, sharey=True,
                            gridspec_kw={"hspace": .42, "wspace": .12})
        for ax, (k, g) in zip(axes.flat, groups):
            style(ax, ticks=4)
            self.points(ax, g, size=27)
            ax.set_title(f"{sublabel(key, k)}   ({len(g)})", fontsize=9, loc="left")
            ax.set(xlim=extent(d.P_GPU_W), ylim=extent(d.P_proxy_W))
            ax.tick_params(labelsize=8)
        for i, ax in enumerate(axes.flat):
            if i >= len(groups):
                ax.set_visible(False)
            elif i >= len(groups) - cols:
                ax.tick_params(labelbottom=True)
        fig.supxlabel(XGPU, fontsize=10.5, y=.53 / fig.get_figheight())
        fig.supylabel(YPROXY, fontsize=10.5, x=.029)
        self.save(fig, POWER)

    def ratio_scatter(self):
        d = self.main.copy()
        fig = self.page("09e_ratios", d, "实测 GPU 总功率与两项相对贡献指标",
                        "两个指标的分母都包含 GPU 功率。随分母变化的比值关系不能单独证明物理机制或固定比例映射。",
                        height=5.93, top=1.28, left=1.03)
        self.card_legend(fig, d)
        for ax, (key, label, scale) in zip(fig.subplots(1, 2, gridspec_kw={"wspace": .25}), METRICS[1:]):
            style(ax)
            self.points(ax, d.assign(pct=d[key] * scale), "P_GPU_W", "pct", 24)
            ax.set(xlabel=XGPU, ylabel=label)
        self.save(fig, POWER)

    def within(self):
        p = self.main.merge(self.stats[["scan_group_id", "tier"]], on="scan_group_id", validate="m:1")
        p = p.loc[p.tier == "primary"].copy()
        for name, col in [("gpu", "P_GPU_W"), ("proxy", "P_proxy_W")]:
            p[name + "_mean_W"] = p.groupby("scan_group_id")[col].transform("mean")
            p[name + "_delta_W"] = p[col] - p[name + "_mean_W"]
        means = p.drop_duplicates("scan_group_id")
        ng = p.num_gpus.nunique()
        fig = self.page("10_within_between", p, "部署之间的均值与同一部署内的功率变化",
                        "仅主要扫描组。按组内运行均值中心化，保留重复 C。上排坐标口径不同，下排按卡数分面并共用中心化范围。组均值仅作描述。",
                        width=13, height=8.17, bottom=1.13, left=1.15,
                        scope=f"H100 主要扫描组 · {len(means)} 组")
        self.card_legend(fig, p)
        g = fig.add_gridspec(2, 1, height_ratios=[1.4, 1], hspace=.61)
        upper = g[0].subgridspec(1, 2, wspace=.26)
        lower = g[1].subgridspec(1, ng, wspace=.30)
        ax = fig.add_subplot(upper[0])
        style(ax)
        self.points(ax, means, "gpu_mean_W", "proxy_mean_W", 48)
        ax.set_title("组间   /   每点为一个扫描组", loc="left")
        ax.set(xlabel="组均 GPU 总功率（W）", ylabel="组均代理功率（W）")
        xd, yd = extent(p.gpu_delta_W), extent(p.proxy_delta_W)
        for i, (n, d) in enumerate([(None, p), *p.groupby("num_gpus")]):
            ax = fig.add_subplot(upper[1] if i == 0 else lower[i - 1])
            style(ax, ticks=5 if i == 0 else 4)
            ax.axhline(0, color="#90A5B0", ls="--", lw=.9)
            ax.axvline(0, color="#90A5B0", ls="--", lw=.9)
            self.points(ax, d, "gpu_delta_W", "proxy_delta_W", 19)
            ax.set(xlim=xd, ylim=yd)
            ax.set_title("组内   /   每点为一次运行" if i == 0 else
                         f"{int(n)} 卡   ·   {d.scan_group_id.nunique()} 组 / {len(d)} 次", loc="left", fontsize=10)
            ax.set_xlabel("GPU 总功率偏差（W）")
            if i <= 1:
                ax.set_ylabel("代理功率偏差（W）")
        self.save(fig, [*POWER, "tier", "gpu_mean_W", "proxy_mean_W", "gpu_delta_W", "proxy_delta_W"])

    def scan_stats(self):
        s = self.stats.loc[self.stats.tier.isin(["primary", "exploratory"])]
        d = self.main.merge(s[["scan_group_id", "tier", "slope", "pearson", "proxy_cv", "gpu_cv"]],
                            on="scan_group_id", validate="m:1")
        fig = self.page("11_scan_statistics", d, "扫描组内的关联强度与跨运行变异",
                        "每点代表一个扫描组，括号为该指标可辨识组数。斜率为代理功率相对 GPU 总功率的组内斜率。CV 描述跨运行差异。",
                        scope=f"H100 主要与探索组 · {len(s)} 组", height=6.63, left=1.53)
        axes = fig.subplots(2, 2, gridspec_kw={"wspace": .34, "hspace": .72})
        rng = np.random.default_rng(20261213)
        metrics = [("slope", "斜率（W / W）", 1), ("pearson", "Pearson 相关系数", 1),
                   ("proxy_cv", "代理功率 CV（%）", 100), ("gpu_cv", "GPU 总功率 CV（%）", 100)]
        for ax, (key, label, scale) in zip(axes.flat, metrics):
            style(ax, "x")
            if key in {"slope", "pearson"}:
                ax.axvline(0, color="#8498A3", lw=1, ls="--")
            labels = []
            for j, (tier, alias, c) in enumerate([("primary", "主要", TEAL), ("exploratory", "探索", BLUE)]):
                x = s.loc[s.tier == tier, key].dropna().values * scale
                labels.append(f"{alias}  ({len(x)})")
                ax.scatter(x, j + rng.uniform(-.17, .17, len(x)), color=c, alpha=.77, s=30, lw=.35, ec="white")
            ax.set(yticks=[0, 1], yticklabels=labels, ylim=(1.45, -.45))
            ax.set_title(label, loc="left")
            if key == "pearson":
                ax.set(xlim=(-1.05, 1.05), xticks=[-1, -.5, 0, .5, 1])
        self.save(fig, [*POWER, "tier", "slope", "pearson", "proxy_cv", "gpu_cv"])


    def scan_page(self, name, title, selected, scored):
        group_ids = selected.scan_group_id.to_list()
        d = self.main.merge(selected[["scan_group_id", "atlas_id", "tier", "case", "pearson", "proxy_cv"]],
                            on="scan_group_id", validate="m:1")
        d = d.merge(scored[["run_id", "candidate", "error_W", "support_status"]], on="run_id", validate="1:1")
        seq = "max_num_seqs"
        d = d.sort_values(["atlas_id", seq, "num_request_repeats", "run_id"])
        n = len(selected)
        w = 1.55 + 3.12 * n
        fig = self.page(name, d, title,
                        "横轴 C 取对数刻度。实心点为实测运行，空心点标示重复 C。线连接同 C 中位数。各列量程独立，底行为同次运行配对点。",
                        width=max(w, 11.6), height=12.10, left=1.23, right=.43, top=2.25, bottom=1.20,
                        scope=f"H100 稳定配对 · {n} 个扫描组")
        grid = fig.subplots(5, n, squeeze=False, gridspec_kw={"wspace": .40, "hspace": .55})
        cols = [METRICS[0], ("P_GPU_W", "GPU 总功率（W）", 1), *METRICS[1:]]
        for j, group_id in enumerate(group_ids):
            sub = d.loc[d.scan_group_id == group_id]
            item = selected.iloc[j]
            r = "NA" if pd.isna(item.pearson) else f"{item.pearson:+.2f}"
            top = grid[0, j]
            x = sub[seq]
            assert (x > 0).all()
            top.text(.5, 1.60, f"{item.atlas_id}   {item.case}", transform=top.transAxes, ha="center",
                     fontsize=10, weight="bold", color=INK)
            top.text(.5, 1.40, short(item.model_id, 28), transform=top.transAxes,
                     ha="center", color=GREY, fontsize=8.7)
            task = str(item.task).replace("_", " ")
            top.text(.5, 1.22, f"{task}   ·   {int(item.num_gpus)} 卡   ·   {len(sub)} 次", ha="center",
                     fontsize=8.5, color=GREY, transform=top.transAxes)
            phase = "开发" if item.split == "development" else "历史留出"
            top.text(.5, 1.055, f"{phase}  ·  r = {r}  ·  {sub.num_request_repeats.nunique()} 种重复策略",
                     ha="center", color=GREY, fontsize=8.3, transform=top.transAxes)
            tick = np.unique(x)
            # Use up to five observed ticks with enough visual separation, preserving both endpoints.
            if len(tick) > 1:
                step = (np.log2(tick[-1]) - np.log2(tick[0])) / 4.9
                chosen = [tick[0]]
                for v in tick[1:-1]:
                    if min(np.log2(v / chosen[-1]), np.log2(tick[-1] / v)) >= step:
                        chosen.append(v)
                tick = [*chosen, tick[-1]]
            dup = x.duplicated(keep=False)
            for i, ((key, ylabel, mult), color) in enumerate(zip(cols, [TEAL, BLUE, PLUM, ORANGE])):
                ax = grid[i, j]
                style(ax, "y", 3)
                ax.set_xscale("log", base=2)
                med = sub.groupby(seq, sort=True)[key].median() * mult
                ax.plot(med.index, med, lw=1.15, color=color)
                ax.scatter(x[~dup], mult * sub.loc[~dup, key], s=26, color=color, zorder=3, lw=.4, ec="white")
                ax.scatter(x[dup], mult * sub.loc[dup, key], s=31, fc="white", zorder=3, lw=1.2, ec=color)
                ax.set_xticks(tick, labels=[str(int(v)) for v in tick])
                ax.minorticks_off()
                ax.set_ylim(extent(mult * sub[key], .13))
                ax.tick_params(labelsize=8)
                if i == 3:
                    ax.set_xlabel("并发上限 C", size=9, labelpad=2)
                if j == 0:
                    ax.set_ylabel(ylabel, color=color, fontsize=9.5)
            ax = grid[4, j]
            style(ax, ticks=3)
            self.points(ax, sub, size=33)
            ax.tick_params(labelsize=8)
            ax.set_xlabel(XGPU, size=9)
            ax.set(xlim=extent(sub.P_GPU_W, .13), ylim=extent(sub.P_proxy_W, .13))
            if j == 0:
                ax.set_ylabel(YPROXY, fontsize=9.5)
        self.save(fig, [*POWER, "atlas_id", "tier", "case", "pearson", "proxy_cv",
                        "candidate", "error_W", "support_status"], extra="source/scan_atlas.csv")

    def scans(self):
        scored = self.scored.loc[self.scored.candidate == self.lowest]
        peak = scored.groupby("scan_group_id").abs_error_W.max().rename("max_abs_error_W")
        table = self.stats.sort_values("scan_group_id").reset_index(drop=True).join(peak, on="scan_group_id")
        table["atlas_id"] = [f"G{i + 1:02d}" for i in range(len(table))]
        table["page"] = [f"12p{i // 4 + 1:02d}_scans" for i in range(len(table))]
        table["case"] = table.tier.map({"primary": "主要", "exploratory": "探索", "single_point": "单点",
                                      "two_points": "两点", "insufficient_gpu_range": "GPU 变化窄"}).fillna("其他")
        table["candidate"] = self.lowest
        table["label_status"] = PROXY
        put(table, self.root / "source/scan_atlas.csv")
        avail = table.loc[table.tier == "primary"].copy()
        avail["abs_r"] = avail.pearson.abs()
        select = []
        # Descriptive examples only. Apply in this order without replacement.
        for metric, ascending, reason in [
            ("proxy_cv", True, "代理 CV 最小"), ("pearson", False, "正相关最强"),
            ("abs_r", True, "相关绝对值最小"), ("max_abs_error_W", False, f"余组 {self.lowest} 绝对误差最大"),
        ]:
            options = avail.loc[avail[metric].notna()]
            if metric == "pearson":
                options = options.loc[options.pearson > 0]
            if not options.empty:
                chosen = options.sort_values([metric, "scan_group_id"], ascending=[ascending, True]).head(1)
                select.append(chosen.assign(case=reason, criterion=metric, rank_order=len(select) + 1))
                avail = avail.drop(chosen.index)
        selected = pd.concat(select, ignore_index=True)
        put(selected, self.root / "source/scan_selection.csv")
        self.scan_page("12_scan_examples", "同一部署改变并发上限的实测响应", selected, scored)
        for page, group in table.groupby("page", sort=True):
            desc = f"{group.atlas_id.iloc[0]} 至 {group.atlas_id.iloc[-1]}"
            self.scan_page(page, f"并发扫描图册   /   {desc}", group, scored)


    def comparison(self):
        d = self.scored
        fig = self.page("13_model_comparison", d, "六种条件估计方法的代理功率误差",
                        "横轴采用对数刻度。每个候选均使用相同可评分运行，含训练范围外点。右列与圆点、菱形颜色对应。留出成绩未用于重选。",
                        width=13.7, height=6.52, top=1.83, left=2.64, right=1.73, bottom=1.15,
                        scope="H100 稳定配对 · 实测 GPU 条件下评价")
        legend(fig, [dot(BLUE, "模型等权"), dot(ORANGE, "运行等权", "D")])
        axes = fig.subplots(1, 2, sharey=True, gridspec_kw={"wspace": .58})
        m = self.metrics
        lo, hi = m.mae_W.min() * .8, m.mae_W.max() * 1.19
        assert lo > 0
        ticks = [i * 10. ** j for j in range(-3, 5) for i in [1, 2, 3, 5, 7] if lo <= i * 10. ** j <= hi]
        for ax, (split, label) in zip(axes, SPLITS.items()):
            s = d.loc[d.split == split]
            sub = m.loc[m.split == split]
            assert sub.coverage.nunique() == 1 and sub.in_range_coverage.nunique() == 1
            v = sub.pivot(index="candidate", columns="weighting", values="mae_W").loc[list(METHODS)]
            x1, x2 = v.model.to_numpy(), v.run.to_numpy()
            ax.set_xscale("log")
            ax.grid(axis="x")
            ax.minorticks_off()
            for i in range(len(METHODS)):
                if i % 2 == 0:
                    ax.axhspan(i - .49, i + .49, color="#F1F6F7", zorder=-2)
                ax.plot([x1[i], x2[i]], [i - .095, i + .095], color="#8BA0A7", lw=1.0)
                for x, y, col, marker, pos in [(x1[i], i - .095, BLUE, "o", 1.17), (x2[i], i + .095, ORANGE, "D", 1.37)]:
                    ax.scatter(x, y, color=col, marker=marker, s=41, lw=.45, ec="white", zorder=3)
                    ax.text(pos, i, f"{x:.2f}", ha="right", va="center", transform=ax.get_yaxis_transform(),
                            color=col, size=9.6, weight="bold")
            ax.set_xticks(ticks, labels=[f"{x:g}" for x in ticks])
            ax.set(yticks=np.arange(len(METHODS)), yticklabels=[f"{k}    {v}" for k, v in METHODS.items()],
                   xlim=(lo, hi), ylim=(len(METHODS) - .5, -.5), xlabel="代理功率 MAE（W）")
            ax.text(0, 1.116, f"{label}    ·    {count(s)}", transform=ax.transAxes, weight="bold", fontsize=10.6)
            ax.text(0, 1.043, f"可评分 {sub.coverage.iloc[0]:.1%}    ·    训练范围内 {sub.in_range_coverage.iloc[0]:.1%}",
                    transform=ax.transAxes, color=GREY, fontsize=9.3)
        put(m, self.root / "source/mae_summary.csv")
        self.save(fig, PRED, extra="source/mae_summary.csv")

    def delta(self):
        d = self.scored.loc[self.scored.common_scored]
        t = pd.read_csv(EVAL / "error_contribution_thresholds.csv")
        fig = self.page("14_delta", d, "代理合计误差贡献不超过给定阈值的比例",
                        "δ = |代理估计值 − 代理实测值| /（代理实测值 + 实测 GPU 总功率）。研究敏感性阈值不代表整机验收标准。颜色越深，阈值覆盖率越高。",
                        width=13, height=5.42, top=1.86, left=1.04, bottom=.77,
                        scope="H100 共同评分运行 · 含训练范围外点")
        axes = fig.subplots(1, 4, gridspec_kw={"wspace": .33})
        for ax, (split, weighting) in zip(axes, [(split, w) for split in SPLITS for w in ["model", "run"]]):
            z = t.loc[(t.split == split) & (t.weighting == weighting)]
            matrix = z.pivot(index="candidate", columns="threshold", values="fraction").loc[list(METHODS)]
            weight = "模型等权" if weighting == "model" else "运行等权"
            ax.set_title(f"{weight}   ·   δ 阈值", fontsize=10, loc="left")
            if weighting == "model":
                ax.text(0, 1.164, f"{SPLITS[split]}   ·   {count(d.loc[d.split == split])}", transform=ax.transAxes,
                        weight="bold", size=11)
            self.heat(ax, matrix.values * 100, list(METHODS), [f"{c:.0%}" for c in matrix.columns],
                      100, power=1, pct=True)
        put(t, self.root / "source/delta_summary.csv")
        self.save(fig, PRED, extra="source/delta_summary.csv")

    @staticmethod
    def heat(ax, values, ylabels, xlabels, vmax, power=.5, pct=False):
        cmap = LinearSegmentedColormap.from_list("across", ["#F0F7F8", "#B1DCD9", "#438F94", "#12466A"])
        norm = PowerNorm(gamma=power, vmin=0, vmax=vmax)
        ax.imshow(values, aspect="auto", norm=norm, cmap=cmap)
        ax.set(xticks=range(len(xlabels)), xticklabels=xlabels, yticks=range(len(ylabels)), yticklabels=ylabels)
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.set_xticks(np.arange(-.5, len(xlabels)), minor=True)
        ax.set_yticks(np.arange(-.5, len(ylabels)), minor=True)
        ax.grid(which="minor", color="white", linewidth=2)
        ax.tick_params(which="minor", bottom=False, left=False)
        for (i, j), val in np.ndenumerate(values):
            label = "NA" if not np.isfinite(val) else (f"{val:.1f}%" if pct else f"{val:.1f}")
            ax.text(j, i, label, va="center", ha="center", fontsize=8.6 if pct else 9.6,
                    color="white" if np.isfinite(val) and norm(val) > .62 else "#092239")

    def error_slices(self, key, name):
        d = self.scored.loc[self.scored.common_scored]
        groups = ["split", key] if key == "model_id" else ["split", key, "task"]
        err = d.groupby([*groups, "candidate"], observed=True, dropna=False).abs_error_W.mean().unstack()
        nums = d.drop_duplicates("run_id").groupby(groups, observed=True, dropna=False).run_id.size()
        blocks = [err.loc[s, list(METHODS)] for s in SPLITS]
        n = len(err)
        left = 4.67 if key == "model_id" else 3.56
        fig = self.page(name, d, f"按{DIM[key]}" + ("与任务" if key == "num_gpus" else "") + "比较代理功率 MAE（W）",
                        "括号内为运行数。各单元格为该组运行等权 MAE，深色表示误差较高，色阶按平方根缩放。小样本仅供诊断。",
                        scope="H100 共同评分运行 · 含训练范围外点", top=1.47, height=3.05 + n * .345,
                        width=left + 8.60, left=left, right=.54, bottom=.89)
        layout = fig.add_gridspec(2, 1, height_ratios=[len(x) for x in blocks],
                                  hspace=1.90 / n * 2)
        for i, (split, block) in enumerate(zip(SPLITS, blocks)):
            sub = d.loc[d.split == split]
            ax = fig.add_subplot(layout[i])
            if key == "model_id":
                labels = [f"{short(k, 40)}   ({nums.loc[(split, k)]})" for k in block.index]
            else:
                labels = [f"{int(k)} 卡    {task}   ({nums.loc[(split, k, task)]})" for k, task in block.index]
            self.heat(ax, block.to_numpy(), labels, list(METHODS), err.max().max())
            ax.set_title(f"{SPLITS[split]}   ·   {count(sub)}", fontsize=10.1, loc="left", pad=6)
        summary = f"source/{name}_mae.csv"
        put(err.join(nums.rename("n_runs")).reset_index().assign(label_status=PROXY), self.root / summary)
        self.save(fig, PRED, extra=summary)

    def actual(self, split, compact=False):
        d = self.scored.loc[self.scored.common_scored & (self.scored.split == split)]
        methods = [c for c in METHODS if not compact or c != "M1"]
        d = d.loc[d.candidate.isin(methods)]
        name = ("17" if split == "development" else "18") + ("b" if compact else "")
        companion = "" if compact else f"五种方法的局部详图见 {name}b。"
        fig = self.page(f"{name}_actual_vs_predicted_{split}", d,
                        f"代理功率实测值与估计值   /   {SPLITS[split]}" + ("   ·   除 M1 外的五种方法" if compact else ""),
                        "虚线为 y = x，叉号为训练范围外点。坐标等比例，保留全部可评分点。" + companion + "实测 GPU 条件下的评价，非端到端预测。",
                        scope="H100 稳定配对 · 相同可评分运行", width=12.45, height=9.65,
                        left=1.19, right=.54, bottom=1.20, top=1.50)
        self.card_legend(fig, d)
        axes = fig.subplots(2, 3, gridspec_kw={"wspace": .22, "hspace": .34})
        # Same candidate set, same axes across the two evaluation splits.
        both = self.scored.loc[self.scored.common_scored & self.scored.candidate.isin(methods)]
        limits = extent(both[["P_proxy_W", "prediction_W"]].values)
        for ax, method in zip(axes.flat, methods):
            z = d.loc[d.candidate == method]
            style(ax, ticks=4)
            ax.plot(limits, limits, color=GREY, lw=1.2, ls=(0, (4, 3)))
            self.score_points(ax, z, "P_proxy_W", "prediction_W")
            ax.set(xlim=limits, ylim=limits, aspect="equal")
            ax.set_title(f"{method}   {METHODS[method]}", loc="left", fontsize=10.5)
        if compact:
            ax = axes.flat[-1]
            ax.set_axis_off()
            ax.text(.10, .74, "读图说明", transform=ax.transAxes, size=11, weight="bold")
            ax.text(.10, .65, "M1 估计值跨度较大，\n完整范围见六候选图。\n\n本图仅调整所列候选，\n保留其全部可评分运行。", va="top",
                    transform=ax.transAxes, color=GREY, size=10, linespacing=1.6)
        fig.supxlabel("实测代理功率（W）", fontsize=10.5, y=.56 / fig.get_figheight())
        fig.supylabel("估计代理功率（W）", fontsize=10.5, x=.029)
        self.save(fig, PRED)

    def score_points(self, ax, d, x, y):
        for (n, in_range), z in d.groupby(["num_gpus", "common_in_range"]):
            ax.scatter(z[x], z[y], s=22 if in_range else 37, marker="o" if in_range else "x",
                       alpha=.69 if in_range else .91, lw=.4 if in_range else 1.5,
                       ec="white" if in_range else None, color=self.cards[n], zorder=3 if in_range else 4)


    def residuals(self):
        d = self.scored.loc[self.scored.common_scored & (self.scored.candidate == self.lowest)]
        fig = self.page("19_residuals", d, f"{self.lowest} 的代理功率残差与实测功率",
                        "残差 = 代理估计值 − 代理实测值。正值为高估。叉号为训练范围外点。仅展示开发阶段模型等权 MAE 最低候选。",
                        width=12.7, height=8.12, left=1.12, bottom=1.14,
                        scope="H100 稳定配对 · 相同可评分运行")
        self.card_legend(fig, d)
        axes = fig.subplots(2, 2, gridspec_kw={"hspace": .55, "wspace": .23})
        for i, (split, alias) in enumerate(SPLITS.items()):
            p = d.loc[d.split == split]
            for j, (col, label) in enumerate([("P_GPU_W", XGPU), ("P_proxy_W", "实测代理功率（W）")]):
                ax = axes[i, j]
                style(ax)
                ax.axhline(0, color=GREY, lw=1, ls="--")
                self.score_points(ax, p, col, "error_W")
                ax.set(xlim=extent(d[col]), ylim=extent(d.error_W), xlabel=label)
                if not j:
                    ax.set_ylabel("代理功率残差（W）")
                ax.set_title(f"{alias}   ·   {count(p)}", loc="left", fontsize=10.5)
        self.save(fig, PRED)

    def failures(self):
        all_data = self.scored.loc[self.scored.common_scored & (self.scored.candidate == self.lowest)]
        d = all_data.sort_values(["abs_error_W", "run_id"], ascending=[False, True]).groupby("split").head(5)
        fig = self.page("20_failures", d, f"{self.lowest} 的大误差运行",
                        "各取绝对误差最大的五次运行。左侧为 run_id 前八位、任务、卡数和并发上限，右侧为估计值减实测值。所有案例保留在评价中。",
                        width=12.4, height=7.71, left=4.12, right=1.43, bottom=1.11,
                        scope="H100 稳定配对 · 两个评价集分别排序")
        legend(fig, [dot(TEAL, "实测代理功率"), dot(ORANGE, "估计代理功率", "D")])
        limits = extent(d[["P_proxy_W", "prediction_W"]].values)
        for ax, (split, alias) in zip(fig.subplots(2, 1, gridspec_kw={"hspace": .45}), SPLITS.items()):
            s = d.loc[d.split == split]
            style(ax, grid="x")
            labels = []
            for i, t in enumerate(s.itertuples(index=False)):
                labels.append(f"{t.run_id[:8]}    {t.task}    {int(t.num_gpus)} 卡    C={int(t.max_num_seqs)}")
                ax.hlines(i, t.P_proxy_W, t.prediction_W, color="#91AAB5", lw=2)
                ax.scatter(t.P_proxy_W, i, color=TEAL, s=55, zorder=3)
                ax.scatter(t.prediction_W, i, color=ORANGE, marker="D", s=44, zorder=3)
                ax.text(1.03, i, f"{t.error_W:+.1f} W", transform=ax.get_yaxis_transform(),
                        fontsize=10, color=INK, va="center")
            ax.set(yticks=range(len(s)), yticklabels=labels, xlim=limits, ylim=(len(s) - .5, -.5))
            ax.set_title(f"{alias}   ·   {s.model_id.nunique()} 个模型", loc="left", fontsize=10.5)
        ax.set_xlabel("代理功率（W）")
        self.save(fig, PRED)

    def render(self):
        self.scored = pd.read_parquet(EVAL / "scored_predictions.parquet")
        self.lowest = json.loads(LOCK.read_text(encoding="utf-8-sig"))["lowest_oof"]
        self.metrics = pd.read_csv(EVAL / "metrics.csv")
        self.stats = pd.read_csv(ASSOC / "per_scan_group_association.csv").merge(
            pd.read_csv(BASE / "02_cpu_contribution/scan_group_variation.csv")[
                ["scan_group_id", "proxy_cv", "gpu_cv"]], on="scan_group_id", validate="1:1")
        assert set(self.main.scan_group_id) == set(self.stats.scan_group_id)
        assert self.lowest in METHODS and self.scored.label_status.eq(PROXY).all()
        assert set(self.scored.candidate) == set(METHODS)
        assert set(self.main.run_id) == set(self.scored.run_id)
        assert not self.scored.duplicated(["run_id", "candidate"]).any()
        assert self.scored.groupby("run_id").size().eq(len(METHODS)).all()
        self.coverage()
        self.distribution()
        for key, name in [("num_gpus", "04_by_gpu"), ("model_id", "05_by_model"), ("task", "06_by_task"),
                          ("architecture", "07_by_architecture"), ("max_num_seqs", "08_by_concurrency")]:
            self.grouped(name, key)
        self.measured()
        for key, name in [("model_id", "09b_by_model"), ("task", "09c_by_task"), ("architecture", "09d_by_architecture")]:
            self.facets(name, key)
        self.ratio_scatter()
        self.within()
        self.scan_stats()
        self.scans()
        self.comparison()
        self.delta()
        self.error_slices("model_id", "15_by_model_errors")
        self.error_slices("num_gpus", "16_by_gpu_errors")
        spread = self.scored.groupby("candidate").prediction_W.agg(["min", "max"])
        zoom = spread.loc["M1", "max"] - spread.loc["M1", "min"] > 3 * np.ptp(self.main.P_proxy_W)
        for split in SPLITS:
            self.actual(split)
            if zoom:
                self.actual(split, compact=True)
        self.residuals()
        self.failures()


PRED = [*POWER, "candidate", "fold", "prediction_W", "error_W", "abs_error_W", "delta",
        "support_status", "common_in_range", "common_scored"]


if __name__ == "__main__":
    main()
