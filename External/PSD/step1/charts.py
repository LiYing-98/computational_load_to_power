"""Plot both published figures from the accepted exports. Requires Pillow and CJK TTF."""
import argparse
import csv
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

INK, TEAL, RUST, GRID, SOFT = "#142F49", "#007871", "#B74A21", "#D8E3EB", "#526D7E"


def chart(path, fonts, title, lines, limits, annotation, ticks):
    canvas = Image.new("RGB", (1920, 736), "white")
    draw = ImageDraw.Draw(canvas)
    regular, bold = fonts
    left, right, top, bottom = 139, 1858, 165, 620

    def label(x, y, text, size=32, color=INK, strong=False, anchor="lm"):
        font = ImageFont.truetype(str(bold if strong else regular), size)
        draw.text((x, y), text, fill=color, font=font, anchor=anchor)

    def x(n):
        return round(left + (right-left)*n/96)

    def y(v):
        return round(bottom - (bottom-top)*(v-limits[0])/(limits[1]-limits[0]))

    label(25, 52, title, 44, strong=True)
    label(28, 122, "功率 / kW", 31, SOFT)
    for index, (name, color, _) in enumerate(lines):
        start = (885, 1395)[index]
        draw.line((start, 55, start+80, 55), color, 8)
        label(start+100, 53, name, 34, color, True)
    for val in ticks:
        draw.line((left, y(val), right, y(val)), GRID, 2)
        label(left-21, y(val), str(val), 31, SOFT, anchor="rm")
    for hour in range(0, 25, 3):
        at = x(4*hour)
        draw.line((at, top, at, bottom), "#E8EFF4", 2)
        label(at, bottom+39, f"{hour:02}:00", 32, SOFT, anchor="mm")
    label((left+right)/2, 706, "合成日时刻（UTC+08:00）   /   每窗 15 分钟", 30, SOFT, anchor="mm")
    for _, color, values in lines[::-1]:
        if len(values) != 96 or min(values) < limits[0] or max(values) > limits[1]:
            raise ValueError("series outside plot domain")
        points = []
        for j, value in enumerate(values):
            points.extend([(x(j), y(value)), (x(j+1), y(value))])
        draw.line(points, color, 6, joint="curve")
    data = lines[0][2]
    pos = data.index(max(data))
    cx, cy = x(pos+0.5), y(max(data))
    draw.ellipse((cx-11, cy-11, cx+11, cy+11), fill=RUST, outline="white", width=3)
    draw.line([(cx+8, cy-7), (cx+42, cy-45), (cx+80, cy-45)], RUST, 3)
    label(cx+98, cy-45, annotation, 33, RUST, True)
    with path.open("xb") as stream:
        canvas.save(stream, "PNG", dpi=(240, 240))


def render(run, balance, out, fonts):
    with (run / "day.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    audit = json.loads(balance.read_text(encoding="utf-8"))
    windows = audit["windows"]
    if not audit["ok"] or [d["start"] for d in windows] != [d["start"] for d in rows]:
        raise ValueError("unverified or unaligned inputs")
    out.mkdir(parents=True, exist_ok=False)
    power = [float(d["center_kW"]) for d in rows]
    net = [sum(float(d[k]) for k in ("it_kW", "cooling_kW", "other_aux_kW")) for d in rows]
    gap = [d["delta_kW"] for d in windows]
    cooling = [d["cooling_delta_kW"] for d in windows]

    def note(values):
        stamp = rows[values.index(max(values))]["start"][11:16]
        return f"{stamp}   {max(values):,.3f} kW"

    chart(out / "inlet.png", fonts, "入口功率与末端需求",
          [("供电入口", INK, power), ("三项末端合计", TEAL, net)],
          (400, 1400), note(power), range(400, 1401, 200))
    chart(out / "difference.png", fonts, "统一 95% 相对双支路的增量",
          [("入口增量合计", INK, gap), ("其中制冷贡献", TEAL, cooling)],
          (2, 7.5), note(gap), range(2, 8))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("run", "balance", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--font", type=Path, default=Path("C:/Windows/Fonts/Deng.ttf"))
    parser.add_argument("--bold", type=Path, default=Path("C:/Windows/Fonts/Dengb.ttf"))
    args = parser.parse_args()
    render(args.run, args.balance, args.out, (args.font, args.bold))
