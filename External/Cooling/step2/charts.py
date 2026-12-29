"""Draw the four prescribed synthetic-year figures. Requires Pillow and a CJK font."""

import argparse
import csv
import gzip
import json
import math
import os
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


KINDS = ("fixed", "capacity")
NAMES = {"fixed": "固定温度策略", "capacity": "能力策略"}
INK, GREY, GRID = "#132C41", "#476277", "#DCE5EB"
BLUE, RED = "#2456AA", "#C64922"
DX, FC = "#6C5BA5", "#087E76"
WEATHER, HIGH, LOW = "#192E40", "#B45717", "#1269AC"
S = 2
W = 1920


@lru_cache(None)
def font(size, bold=False):
    file = "msyhbd.ttc" if bold else "msyh.ttc"
    candidates = (Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / file,
                  Path("/System/Library/Fonts/PingFang.ttc"),
                  Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"))
    for f in candidates:
        if f.exists():
            return ImageFont.truetype(str(f), round(S * size))
    raise RuntimeError("Install Microsoft YaHei, PingFang or Noto Sans CJK to draw Chinese labels")


def xy(x, y):
    return (round(S * x), round(S * y))


class Figure:
    def __init__(self, height, number, title, subtitle):
        self.h = height
        self.im = Image.new("RGB", (S * W, S * height), "white")
        self.draw = ImageDraw.Draw(self.im)
        self.text(70, 59, title, 39, bold=True)
        self.text(W - 70, 59, f"制冷系统   /   合成年   /   {number:02d}", 23, GREY, "rm")
        self.text(70, 119, subtitle, 25, GREY)
        self.line([(70, 159), (W - 70, 159)], GRID, 2)

    def text(self, x, y, value, size=23, colour=INK, anchor="lm", bold=False):
        self.draw.text(xy(x, y), str(value), font=font(size, bold), fill=colour, anchor=anchor)

    def rect(self, x, y, right, bottom, colour):
        self.draw.rectangle([xy(x, y), xy(right, bottom)], fill=colour)

    def line(self, points, colour, width=2, dashed=False):
        if not dashed:
            self.draw.line([xy(*p) for p in points], fill=colour, width=round(width * S), joint="curve")
            return
        phase = 0.0
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            length = math.hypot(x1 - x0, y1 - y0)
            u = 0.0
            while u < length:
                step = min(length - u, (12 if phase < 12 else 21) - phase)
                if phase < 12:
                    segment = [(x0 + q / length * (x1 - x0), y0 + q / length * (y1 - y0))
                               for q in (u, u + step)]
                    self.line(segment, colour, width)
                u += step
                phase = (phase + step) % 21

    def dot(self, x, y, radius, colour):
        self.draw.ellipse([xy(x - radius, y - radius), xy(x + radius, y + radius)], fill=colour)

    def legend(self, x, y, colour, name, dashed=False, block=False):
        if block:
            self.rect(x, y - 10, x + 36, y + 10, colour)
        else:
            self.line([(x, y), (x + 57, y)], colour, 5, dashed)
        self.text(x + (50 if block else 72), y, name, 23)

    def save(self, out, filename, footnote):
        self.line([(70, self.h - 86), (W - 70, self.h - 86)], GRID)
        self.text(70, self.h - 44, footnote, 22, GREY)
        self.im.resize((W, self.h), Image.Resampling.LANCZOS).save(out / filename, dpi=(150, 150))


class Plot:
    def __init__(self, fig, left, top, right, bottom, low, high, xmax=24):
        self.fig, self.left, self.top = fig, left, top
        self.right, self.bottom = right, bottom
        self.low, self.high, self.xmax = low, high, xmax

    def x(self, t):
        return self.left + t * (self.right - self.left) / self.xmax

    def y(self, v):
        return self.bottom - (v - self.low) * (self.bottom - self.top) / (self.high - self.low)

    def grid(self, yticks, xticks=range(0, 25, 6)):
        for y in yticks:
            self.fig.line([(self.left, self.y(y)), (self.right, self.y(y))], GRID, 1.5)
            self.fig.text(self.left - 14, self.y(y), y, 21, GREY, "rm")
        for x in xticks:
            self.fig.line([(self.x(x), self.top), (self.x(x), self.bottom)], GRID, 1)
            self.fig.text(self.x(x), self.bottom + 27, x, 21, GREY, "mm")
        self.fig.line([(self.left, self.top), (self.left, self.bottom), (self.right, self.bottom)], GREY, 1.5)

    def steps(self, spans, colour, width=4, dashed=False):
        points = [(self.x(x), self.y(value)) for start, end, value in spans for x in (start, end)]
        self.fig.line(points, colour, width, dashed)


def read_csv(path, count):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != count:
        raise ValueError(f"Incomplete synthetic year in {path}")
    return rows


def values(rows, key):
    return [float(r[key]) for r in rows]


def total(rows, key):
    return math.fsum(values(rows, key))


def date(epoch, index):
    return (epoch + timedelta(days=index)).date().isoformat()


def select_days(q):
    temps, diff, switch = [], [], []
    for d in range(365):
        a, b = (q[k][96 * d:96 * d + 96] for k in KINDS)
        temps.append(total(a, "T_out_C") / 96)
        if any(float(r["FC_s"]) not in (0, 900) for r in a + b):
            raise ValueError("Day ranking assumes single-mode quarters in the prescribed year")
        diff.append(sum(900 for x, y in zip(a, b) if float(x["FC_s"]) != float(y["FC_s"])))
        switch.append(total(a, "switches") + total(b, "switches"))
    transition = max(range(365), key=lambda i: (diff[i], switch[i], -i))
    if not diff[transition]:
        raise ValueError("No contrasting day")
    return [temps.index(min(temps)), transition, temps.index(max(temps))], diff[transition]


def typical(out, days, q, cfg, epoch):
    samples = [{k: q[k][d * 96:d * 96 + 96] for k in KINDS} for d in days]
    target = cfg["control"]["normal_target_C"]
    lo, hi = cfg["control"]["scenario_band_C"]
    upper = max(max(values(group[k], "P_cool_kW")) for group in samples for k in KINDS)
    ymax = math.ceil(upper / 25) * 25
    fig = Figure(1180, 1, "三类典型日的制冷电功率与室温",
                 f"2026 年合成情景    /    目标室温 {target} ℃    /    控制周期 5 s    /    按北京时间绘制刻钟平均功率和窗末室温")
    fig.legend(72, 207, BLUE, "固定温度策略")
    fig.legend(390, 207, RED, "能力策略", dashed=True)
    fig.legend(690, 207, "#DFF3EC", f"正常温带 {lo} 至 {hi} ℃", block=True)
    fig.text(W - 70, 207, "两条线重合时，蓝色实线与红色虚线交替可见", 22, GREY, "rm")
    for i, (d, sample) in enumerate(zip(days, samples)):
        x = 124 + 596 * i
        label = ("冬季低温日", "过渡日", "夏季高温日")[i]
        fig.text(x, 282, f"{label}    {date(epoch, d)}", 28, bold=True)
        mean = total(sample["fixed"], "T_out_C") / 96
        fig.text(x, 334, f"室外日均 {mean:.2f} ℃", 23, GREY)
        fig.text(x, 396, "制冷电功率  /  kW", 22)
        power = Plot(fig, x, 440, x + 500, 656, 0, ymax)
        power.grid(range(0, ymax + 1, 25))
        fig.text(x, 750, "室温  /  ℃", 22)
        room = Plot(fig, x, 790, x + 500, 949, lo - 1, hi + 1)
        fig.rect(x, room.y(hi), x + 500, room.y(lo), "#DFF3EC")
        room.grid([lo, target, hi])
        for k, colour, dashed in zip(KINDS, (BLUE, RED), (False, True)):
            for plot, key in ((power, "P_cool_kW"), (room, "T1_C")):
                plot.steps([(j / 4, (j + 1) / 4, v) for j, v in enumerate(values(sample[k], key))],
                           colour, 4 if dashed else 5, dashed)
        a, b = (total(sample[k], "E_cool_kWh") for k in KINDS)
        fig.text(x, 1040, f"日电量   固定 {a:,.1f}   能力 {b:,.1f} kWh", 22)
    fig.save(out, "typical_days.png",
             "横轴为小时。冬夏取日均室外温度最低、最高日，过渡日取两种策略工况不一致时间最长的一天。室温重合来自平衡初值与充足出力。")


def read_day(path, day):
    start = day * 86400
    spans = []
    with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            t = int(row["start_s"]) - start
            if t >= 86400:
                break
            if t >= 0:
                end = t + int(row["repeat"]) * 5
                spans.append((t / 3600, end / 3600, row))
    if not spans or spans[0][0] != 0 or spans[-1][1] != 24:
        raise ValueError("Incomplete transition-day segments")
    return spans


def switching(out, day, diff, q, cfg, epoch, results, K):
    fixed = cfg["strategies"]["fixed"]
    center, h = fixed["center_C"], fixed["half_band_K"]
    H = cfg["strategies"]["capacity"]["entry_margin_K"]
    spans = {k: read_day(results / k / "segments.csv.gz", day) for k in KINDS}
    tstar = [(x, y, float(r["T0_C"]) - float(r["Q_req_kW"]) / K) for x, y, r in spans["capacity"]]
    temp = values(q["fixed"][day * 96:day * 96 + 96], "T_out_C")
    weather = [(i / 4, (i + 1) / 4, t) for i, t in enumerate(temp)]
    temperatures = temp + [center + h, center - h] + [v - a for _, _, v in tstar for a in (0, H)]
    bottom = 2 * math.floor((min(temperatures) - .5) / 2)
    top = 2 * math.ceil((max(temperatures) + .5) / 2)
    fig = Figure(1320, 2, f"滞回阈值与冷源接替    {date(epoch, day)}",
                 f"合成过渡日    /    两策略工况不一致 {diff / 3600:g} h    /    K = {K:g} kW/K    /    每个控制步由室温与请求冷量计算临界温度")
    fig.legend(72, 205, WEATHER, "室外干球温度")
    fig.legend(412, 205, LOW, "从 DX 进入 FC 的温度阈值", True)
    fig.legend(927, 205, HIGH, "固定策略退出阈值或能力策略临界温度", True)
    for k, y in zip(KINDS, (312, 688)):
        if k == "fixed":
            high, low = [(0, 24, center + h)], [(0, 24, center - h)]
            text = f"固定温度策略    /    中心 {center} ℃，单侧裕度 {h} K，进入不高于 {center-h} ℃，退出不低于 {center+h} ℃"
        else:
            high, low = tstar, [(a, b, v - H) for a, b, v in tstar]
            text = f"能力策略    /    临界温度 = 室温 − 请求冷量 / K，进入裕度 {H} K，能力恰好满足时可保持 FC"
        fig.text(72, y - 49, text, 24, bold=True)
        plot = Plot(fig, 158, y, 1810, y + 227, bottom, top)
        fig.text(68, y, "℃", 22, GREY)
        plot.grid(range(bottom, top + 1, 2), range(0, 25, 2))
        plot.steps(high, HIGH, 4, True)
        plot.steps(low, LOW, 4, True)
        plot.steps(weather, WEATHER, 4)
    fig.legend(168, 1014, DX, "机械制冷 DX", block=True)
    fig.legend(480, 1014, FC, "自然冷却 FC", block=True)
    fig.text(1810, 1014, "北京时间  /  小时", 22, GREY, "rm")
    for k, y, label in zip(KINDS, (1062, 1123), ("固定", "能力")):
        fig.text(136, y + 21, label, 23, INK, "rm", True)
        for x0, x1, row in spans[k]:
            fig.rect(plot.x(x0), y, plot.x(x1), y + 42, DX if row["mode"] == "DX" else FC)
        for x0, _, row in spans[k]:
            if int(row["protection"]):
                fig.dot(plot.x(x0), y + 21, 9, "#FFCF61")
        for hour in range(0, 25, 2):
            fig.line([(plot.x(hour), y), (plot.x(hour), y + 42)], "white", 1)
            if k == "capacity":
                fig.text(plot.x(hour), y + 68, hour, 21, GREY, "mm")
    fig.save(out, "switching.png",
             "温度条件需与可用冷量、设备适用域共同核对。色带按实际子段绘制，黄色圆点标记保护接替。临界温度由控制步请求计算。")


def monthly(out, hours):
    groups = {k: [[row for row in hours[k] if int(row["start"][5:7]) == m] for m in range(1, 13)]
              for k in KINDS}
    top = max(total(rows, "E_cool_kWh") / 1000 for k in KINDS for rows in groups[k])
    ymax = math.ceil(top / 10) * 10
    a, b = (total(hours[k], "E_cool_kWh") / 1000 for k in KINDS)
    fig = Figure(1100, 3, "两种切换策略的分月制冷电量",
                 f"2026 年合成情景    /    年制冷电量    固定温度策略 {a:,.3f} MWh    能力策略 {b:,.3f} MWh    /    同一组 8760 小时输入")
    fig.legend(72, 214, DX, "机械制冷 DX", block=True)
    fig.legend(400, 214, FC, "自然冷却 FC", block=True)
    fig.text(1810, 214, "每月左柱为固定温度策略，右柱为能力策略", 24, GREY, "rm")
    fig.text(72, 282, "电量  /  MWh", 23)
    plot = Plot(fig, 166, 327, 1810, 730, 0, ymax, 12)
    plot.grid(range(0, ymax + 1, 10), [])
    for i in range(12):
        cx = plot.x(i + .5)
        for k, offset in zip(KINDS, (-25, 25)):
            rows = groups[k][i]
            dx, fc = (total(rows, key) / 1000 for key in ("E_DX_kWh", "E_FC_kWh"))
            left = cx + offset - 21
            if dx > 0:
                fig.rect(left, plot.y(dx), left + 42, plot.y(0), DX)
            if fc > 0:
                fig.rect(left, plot.y(dx + fc), left + 42, plot.y(dx), FC)
        fig.text(cx, 771, f"{i+1} 月", 22, INK, "mm", True)
    fig.text(70, 843, "自然冷却时长  /  h", 23, bold=True)
    for y, k, label in ((901, "fixed", "固定"), (958, "capacity", "能力")):
        fig.rect(68, y - 25, 1844, y + 25, "#EDF6F8" if k == "fixed" else "#F6F8FA")
        fig.text(86, y, label, 22, bold=True)
        for i, rows in enumerate(groups[k]):
            fig.text(plot.x(i + .5), y, f'{total(rows, "FC_s") / 3600:g}', 22, INK, "mm")
    fig.save(out, "monthly.png",
             "按每小时分模式电量求和。自然冷却时长按实际运行秒数累计，不能直接按时长比例分摊电量。图中只计制冷设备用电。")


def efficiency(out, hours, slope):
    series, meta = {}, {}
    for k in KINDS:
        rows = [r for r in hours[k] if float(r["duration_s"]) == 3600 and float(r["FC_s"]) == 3600
                and float(r["valid_s"]) == 3600 and float(r["E_FC_kWh"]) > 0]
        points = [(float(r["T0_C"]) - float(r["T_out_C"]), float(r["Q_cool_kWh"]) / float(r["E_FC_kWh"]))
                  for r in rows]
        if not points:
            raise ValueError(f"No FC-only hours for {k}")
        series[k] = points
        x, y = zip(*points)
        meta[k] = dict(hours=len(rows), delta_K=[min(x), max(x)], COP=[min(y), max(y)],
                       ratio_of_sums=total(rows, "Q_cool_kWh") / total(rows, "E_FC_kWh"))
    xmin = min(min(p)[0] for p in series.values())
    xmax = max(max(p)[0] for p in series.values())
    xlim = math.ceil(xmax / 5) * 5
    ylim = math.ceil(max(max(v for _, v in p) for p in series.values()) / 10) * 10
    fig = Figure(1060, 4, "自然冷却系统效率与室内外温差",
                 f"2026 年合成情景    /    整小时仅运行 FC 且电量为正    /    效率斜率 a = {slope:g} /K    /    小时 COP 由移热量与电量之比计算")
    fig.text(73, 225, "小时 COP", 24, bold=True)
    plot = Plot(fig, 132, 277, 1155, 841, 0, ylim, xlim)
    plot.grid(range(0, ylim + 1, 10), range(0, xlim + 1, 5))
    fig.text(644, 927, "步初室温 − 室外干球温度  /  K", 24, INK, "mm")
    for k, radius, colour in zip(KINDS, (5, 2.6), (BLUE, RED)):
        for delta, cop in series[k]:
            fig.dot(plot.x(delta), plot.y(cop), radius, colour)
    fig.line([(plot.x(x), plot.y(x * slope)) for x in (xmin, xmax)], "#FFFFFF", 1.5, True)
    fig.text(1230, 225, "按策略统计整窗样本", 26, bold=True)
    for k, y, colour in zip(KINDS, (313, 590), (BLUE, RED)):
        m = meta[k]
        fig.dot(1242, y, 8, colour)
        fig.text(1270, y, f"{NAMES[k]}     {m['hours']:,} 小时", 25, colour, bold=True)
        a, b = m["delta_K"]
        c, d = m["COP"]
        fig.text(1270, y + 57, f"温差范围    {a:.2f} 至 {b:.2f} K", 24)
        fig.text(1270, y + 109, f"COP 范围    {c:.2f} 至 {d:.2f}", 24)
        fig.text(1270, y + 161, f"累计移热量 / 累计电量    {m['ratio_of_sums']:.2f}", 24)
    fig.text(1230, 873, f"白色虚线为情景假设 COP = {slope:g} × 温差", 22, GREY)
    fig.text(1230, 918, "相同温差处两策略的点可重合。", 22, GREY)
    fig.save(out, "fc_efficiency.png",
             "样本来自同一模型，图中直线检验设定关系。低温下未计最小风量、基础耗电及防冻约束，高 COP 需独立设备工况验证。")
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path("results"))
    parser.add_argument("--out", type=Path, default=Path("figures"))
    parser.add_argument("--data", type=Path, default=Path(__file__).resolve().parent / "data/year_2026_01")
    args = parser.parse_args()
    cfg = json.loads((args.data / "annual_case.json").read_text(encoding="utf-8-sig"))
    epoch = datetime.fromisoformat(cfg["start"])
    point = cfg["fc"]["design_point_unclipped"]
    K = point["Q_net_kWth"] / (point["T_in_C"] - point["T_out_C"])
    slope = K / point["P_total_kWe"]
    h = {k: read_csv(args.results / k / "hourly.csv", 8760) for k in KINDS}
    q = {k: read_csv(args.results / k / "quarter.csv", 35040) for k in KINDS}
    for series, step in ((h, 3600), (q, 900)):
        for i, (a, b) in enumerate(zip(series["fixed"], series["capacity"])):
            if a["start"] != b["start"] or a["start"] != (epoch + timedelta(seconds=i * step)).isoformat():
                raise ValueError(f"Misaligned windows at {a['start']}")
    days, diff = select_days(q)
    args.out.mkdir(parents=True, exist_ok=True)
    typical(args.out, days, q, cfg, epoch)
    switching(args.out, days[1], diff, q, cfg, epoch, args.results, K)
    monthly(args.out, h)
    stats = efficiency(args.out, h, slope)
    meta = dict(case_id=cfg["case_id"], winter=date(epoch, days[0]), transition=date(epoch, days[1]),
                summer=date(epoch, days[2]), disagreement_s=diff, K_kW_K=K, a_per_K=slope,
                fc_hourly=stats, timezone=cfg["timezone"])
    (args.out / "chart_inputs.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False))


if __name__ == "__main__":
    main()
