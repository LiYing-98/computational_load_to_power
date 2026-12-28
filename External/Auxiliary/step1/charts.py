"""Render the two synthetic studies from the exported CSVs. Requires Pillow."""
import argparse
import csv
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

NAVY, GREEN, ORANGE = "#15334B", "#00766F", "#B74A21"
GREY, GRID = "#526B7D", "#D7E2E8"
LEFT, RIGHT, TOP, BOTTOM = 132, 1842, 178, 599


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, strict=True))


class Plot:
    def __init__(self, fonts, title, subtitle, unit):
        self.image = Image.new("RGB", (1920, 720), "white")
        self.draw = ImageDraw.Draw(self.image)
        self.fonts = fonts
        self.text(28, 45, title, 45, NAVY, True)
        self.text(29, 106, subtitle, 32, GREY)
        self.text(33, 161, unit, 29, GREY, anchor="mm")

    def text(self, x, y, s, size=32, color=GREY, bold=False, anchor="lm"):
        face = ImageFont.truetype(str(self.fonts[int(bold)]), size)
        self.draw.text((x, y), s, fill=color, font=face, anchor=anchor)

    def grid(self, ticks, scale):
        for tick in ticks:
            y = scale(tick)
            self.draw.line((LEFT, y, RIGHT, y), GRID if tick else GREY, 2 if tick else 3)
            self.text(LEFT-24, y, str(tick), anchor="rm")

    def save(self, path):
        with path.open("xb") as stream:
            self.image.save(stream, "PNG", dpi=(240, 240))


def draw_profile(rows, fonts):
    base = [r for r in rows if r["scenario"] == "base"]
    profile = [r for r in rows if r["scenario"] == "profile"]
    if len(profile) != 96 or [r["start"] for r in profile] != [r["start"] for r in base]:
        raise ValueError("Expected aligned 96-window base and profile series")
    values = [float(r["delta_kW"]) for r in profile]
    fixed = float(base[0]["other_aux_kW"])
    if any(int(r["duration_s"]) != 900 for r in profile) or max(map(abs, values)) > 6:
        raise ValueError("Unexpected time or power scale")
    plot = Plot(fonts, "分时与固定辅助用电的入口功率差",
                f"合成日    /    分时情景减固定均值情景    /    基准辅助末端功率 {fixed:.3f} kW", "kW")

    def x(i):
        return round(LEFT + (RIGHT-LEFT)*i/96)

    def y(value):
        return round((TOP+BOTTOM)/2 - (BOTTOM-TOP)*value/12)

    draw = plot.draw
    for i, value in enumerate(values):
        bounds = sorted([y(0), y(value)])
        draw.rectangle((x(i), bounds[0], x(i+1), bounds[1]),
                       fill="#FDEEE6" if value > 0 else "#E3F4F1")
    plot.grid(range(-6, 7, 2), y)
    changes = [i for i in range(1, 96) if abs(values[i]-values[i-1]) > 1e-7]
    ticks = sorted(changes + [i for i in range(0, 97, 16)
                               if all(abs(i-j) >= 8 for j in changes)])
    for i in ticks:
        draw.line((x(i), BOTTOM, x(i), BOTTOM+10), GREY, 2)
        plot.text(x(i), 641, f"{i//4:02}:{(i%4)*15:02}", 31,
                  NAVY if i in changes else GREY, i in changes, "mm")
    for i, value in enumerate(values):
        draw.line((x(i), y(value), x(i+1), y(value)), ORANGE if value > 0 else GREEN, 7)
        if i in changes:
            draw.line((x(i), y(values[i-1]), x(i), y(value)), NAVY, 5)
    edges = [0, *changes, 96]
    for lo, hi in zip(edges, edges[1:]):
        value = values[lo]
        cx, cy = x((lo+hi)/2), y(value/2)
        draw.rectangle((cx-111, cy-24, cx+111, cy+24),
                       fill="#FDEEE6" if value > 0 else "#E3F4F1")
        plot.text(cx, cy, f"{value:+.3f} kW", 37,
                  ORANGE if value > 0 else GREEN, True, "mm")
    plot.text(960, 695, "合成日时刻（UTC+08:00）    /    每窗 15 分钟", 31, anchor="mm")
    return plot


def draw_load(rows, fonts):
    if len(rows) != 5 or [float(r["load_fraction"]) for r in rows] != [0, .25, .5, .75, 1]:
        raise ValueError("Expected the five synthetic load levels")
    first = rows[0]
    terminal = float(first["other_aux_kW"])
    inlet = float(first["aux_inlet_kW"])
    plot = Plot(fonts, "不同 IT 负荷率下的辅助用电占比",
                "合成工况    /    两项均以同工况入口总功率为分母    /    柱顶标注含供配电损耗的入口贡献占比", "%")
    draw = plot.draw
    for x0, name, val, color in [(1010, "辅助末端", terminal, GREEN),
                                 (1440, "辅助入口贡献", inlet, ORANGE)]:
        draw.rectangle((x0, 31, x0+36, 64), fill=color)
        plot.text(x0+50, 46, f"{name} {val:.1f} kW", 32, color, True)

    def y(pct):
        return round(BOTTOM - (BOTTOM-TOP)*pct/5.4)

    plot.grid(range(6), y)
    for i, row in enumerate(rows):
        x = round(LEFT+(RIGHT-LEFT)*(i+.5)/len(rows))
        for key, shift, color in [("terminal_share", -84, GREEN), ("inlet_share", 9, ORANGE)]:
            value = float(row[key])*100
            if not 0 <= value <= 5:
                raise ValueError("Share outside chart scale")
            draw.rectangle((x+shift, y(value), x+shift+75, BOTTOM-2), fill=color)
        share = float(row["inlet_share"])*100
        draw.rectangle((x-26, y(share)-53, x+118, y(share)-10), fill="white")
        plot.text(x+46, y(share)-31, f"{share:.3f}%", 35, ORANGE, True, "mm")
        plot.text(x, 642, f"{float(row['load_fraction']):.0%}", 33, NAVY, True, "mm")
    plot.text(960, 695, "IT 负荷率    /    设计容量 950 kW，制冷电功率固定为 98 kW", 31, anchor="mm")
    return plot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--font", type=Path, default=Path("C:/Windows/Fonts/Deng.ttf"))
    parser.add_argument("--bold", type=Path, default=Path("C:/Windows/Fonts/Dengb.ttf"))
    args = parser.parse_args()
    fonts = (args.font, args.bold)
    profile = draw_profile(read(args.run/"windows.csv"), fonts)
    load = draw_load(read(args.run/"load.csv"), fonts)
    args.out.mkdir(parents=True, exist_ok=False)
    profile.save(args.out/"profile.png")
    load.save(args.out/"load.png")


if __name__ == "__main__":
    main()
