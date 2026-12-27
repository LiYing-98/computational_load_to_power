"""只读服务器站点 CSV，另存机外及 IT 结果。Python 3.9+，仅标准库。"""
import argparse
import csv
import json
import math
from collections import Counter
from datetime import datetime
from pathlib import Path

from external import FIELDS, VERSION, estimate, interval, read_json, require

HERE = Path(__file__).resolve().parent
META = ("external_status", "shared_status", "combined_it_status", "external_reason",
        "external_formal", "external_method", "external_sources", "external_trace")
RESERVED = FIELDS + META + ("shared_W", "it_W", "server_W", "known_network_only_W",
                            "cooling_kW", "supply_loss_kW", "other_aux_kW", "center_kW")


def _number(value, integer=False):
    if value is None or not value.strip():
        return None
    try:
        return int(value) if integer else float(value)
    except ValueError:
        return value  # 交单窗接口拒绝非数值，不把错误改成未知。


def read_site(path, site=None, series=None):
    """适配执行包、cluster 站点/分区表及预测程序的站点导出。"""
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames or []
        require(header and all(header) and len(header) == len(set(header)), "CSV 表头为空或重复")
        require({"slot", "start", "duration_s", "boundary", "server_kW"} <= set(header),
                "缺时标、边界或 server_kW 列")
        rows = []
        for line, raw in enumerate(reader, 2):
            require(None not in raw and None not in raw.values(), f"第 {line} 行列数不符")
            if raw.get("spatial_level") == "rack_group":
                continue
            if "spatial_level" not in raw:
                require(raw.get("scope") == "服务器集群功率", "缺站点级声明")
                raw["spatial_level"] = "site"
            require(raw["spatial_level"] == "site", f"第 {line} 行非站点")
            if "site" in raw and "scope_id" in raw:
                require(raw["site"] == raw["scope_id"], "站点字段矛盾")
            raw.setdefault("site", raw.get("scope_id", site))
            raw.setdefault("series", series)
            require(all(raw[k] and raw[k].strip() for k in ("site", "series")),
                    "未标明站点或情景，请指定 --site、--series")
            if (site and raw["site"] != site) or (series and raw["series"] != series):
                continue
            require(not any(raw.get(k, "").strip() for k in RESERVED),
                    f"第 {line} 行已有下游值或单位冲突，请选择原始服务器导出")
            require(raw.get("scope", "服务器集群功率") == "服务器集群功率" and
                    raw["boundary"] == "AC_input", f"第 {line} 行计量边界错误")
            w = {k:raw[k] for k in ("start", "spatial_level", "boundary", "site", "series")}
            for k in ("slot", "duration_s", "hosts", "server_kW", "server_kWh", "ref_kW"):
                w[k] = _number(raw.get(k), k in ("slot", "hosts"))
            for k in ("status", "server_status", "scope_coverage", "timezone", "scope_id"):
                if k in raw:
                    w[k] = raw[k]
            if "time_coverage" in raw:
                w["time_coverage"] = _number(raw["time_coverage"])
            require(type(w["slot"]) is int and w["slot"] >= 0, f"第 {line} 行 slot 无效")
            rows.append((w, raw))
    require(rows, "没有选中的站点记录")
    return sorted(rows, key=lambda x:x[0]["slot"])


def _timeline(rows, start, seconds):
    first = rows[0][0]["start"]
    if start is None:
        local = datetime.fromisoformat(first.replace("Z", "+00:00"))
        start = local.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    left, right = interval(dict(start=start, duration_s=seconds))
    prev, last_slot = left, None
    gaps, starts = [], []
    for w, raw in rows:
        t, u = interval(w)
        require(left <= t and u <= right, "窗口超出声明周期，请核对 --start 和 --seconds")
        require(t >= prev and w["slot"] != last_slot, "时窗重叠、逆序或 slot 重复")
        if last_slot is not None:
            require(t > prev or w["slot"] == last_slot + 1, "连续时段 slot 跳号")
        if t > prev:
            gaps.append(((prev-left).total_seconds(), (t-prev).total_seconds()))
        starts.append(t)
        last_slot, prev = w["slot"], u
    if prev < right:
        gaps.append(((prev-left).total_seconds(), (right-prev).total_seconds()))
    return starts, dict(period_start=start, period_s=seconds, missing_s=math.fsum(d for _,d in gaps),
                        gaps=[dict(offset_s=x, duration_s=d) for x,d in gaps])


def _plans(starts, plan, changes):
    switches = {}
    require(isinstance(changes, (list, tuple)), "切换文件须为数组")
    for change in changes:
        require(isinstance(change, dict) and set(change) == {"start", "plan"}, "切换需 start 和 plan")
        t, _ = interval(dict(start=change["start"], duration_s=1))
        require(t in starts and t not in switches, "切换须唯一且位于现有窗口起点")
        switches[t] = change["plan"]
    for t in starts:
        plan = switches.get(t, plan)
        yield plan


def _summary(key, records, timeline):
    valid = [(w, power[key]) for w, power in records if power[key] is not None]
    seconds = math.fsum(w["duration_s"] for w, _ in valid)
    complete = len(valid) == len(records) and not timeline["missing_s"]
    energy = math.fsum(w["duration_s"] * p / 3600 for w, p in valid) if valid else None
    peak = max(p for _, p in valid) if complete else None
    return dict(valid_s=seconds, known_kWh=energy, complete=complete,
                period_kWh=energy if complete else None,
                mean_kW=energy * 3600 / timeline["period_s"] if complete else None,
                peak_window_kW=peak, peak_starts=[w["start"] for w,p in valid if p == peak]
                if complete else None)


def calculate(rows, plan, *, changes=(), start=None, seconds=86400):
    require(len({(w["site"], w["series"]) for w, _ in rows}) == 1,
            "需要唯一站点和情景，请明确选择 --site 和 --series")
    starts, timeline = _timeline(rows, start, seconds)
    results, records = [], []
    for (w, raw), current in zip(rows, _plans(starts, plan, changes)):
        r = estimate(w, current, _csv_row=raw)
        trace = r["trace"]
        status = r["status"]
        row = {**raw, **{k:r[k] for k in FIELDS}}
        row.update(external_status=status, external_reason=r["reason"], external_formal="false",
                   shared_status="scenario" if r["shared_kW"] is not None else status,
                   combined_it_status=status, external_method=trace.get("method", ""),
                   external_sources=" | ".join(trace.get("sources", [])),
                   external_trace=json.dumps(trace, ensure_ascii=False, allow_nan=False,
                                             separators=(",", ":")))
        results.append(row)
        server = w["server_kW"]
        if status == "rejected" and estimate(w, {}, _csv_row=raw)["status"] == "rejected":
            server = None
        records.append((w, dict(server=server, shared=r["shared_kW"], it=r["it_kW"])))
    summary = dict(version=VERSION, formal=False, site=rows[0][0]["site"], series=rows[0][0]["series"],
                   windows=len(rows), window_lengths_s=sorted({w["duration_s"] for w,_ in rows}),
                   counts=dict(Counter(row["external_status"] for row in results)), **timeline)
    for key in ("server", "shared", "it"):
        summary[key] = _summary(key, records, timeline)
    return results, summary


def run(source, output, plan, *, site=None, series=None, changes=(), start=None, seconds=86400):
    """Create a new CSV plus a .summary.json sidecar, never replace previous results."""
    output = Path(output)
    meta = output.with_suffix(".summary.json")
    require(output.suffix.lower() == ".csv", "输出文件名须以 .csv 结束")
    require(not output.exists() and not meta.exists(), "输出或汇总已存在，请指定新文件名")
    results, summary = calculate(read_site(source, site, series), plan, changes=changes,
                                 start=start, seconds=seconds)
    payload = json.dumps(summary, ensure_ascii=False, allow_nan=False, indent=2)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    with meta.open("x", encoding="utf8") as f:
        f.write(payload + "\n")
    return summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--input", type=Path, default=HERE/"data/server_day.csv")
    cli.add_argument("--out", required=True, type=Path)
    pick = cli.add_mutually_exclusive_group()
    pick.add_argument("--example", help="examples/plans.json 中的方案键，如 demo 或 mixed")
    pick.add_argument("--profile", help="明确选择数量模板，如 demo32")
    pick.add_argument("--plan", type=Path, help="自定义方案 JSON")
    cli.add_argument("--changes", type=Path, help="带时区的整份方案切换数组")
    cli.add_argument("--site")
    cli.add_argument("--series")
    cli.add_argument("--start", help="默认从首行当地零点开始")
    cli.add_argument("--seconds", type=float, default=86400)
    args = cli.parse_args()
    try:
        plan = {}
        if args.example:
            plan = read_json(HERE/"examples/plans.json")[args.example]
        elif args.profile:
            plan = {"profile":args.profile}
        elif args.plan:
            plan = read_json(args.plan)
        s = run(args.input, args.out, plan, site=args.site, series=args.series,
                changes=read_json(args.changes) if args.changes else (),
                start=args.start, seconds=args.seconds)
        print(json.dumps(dict(output=str(args.out), counts=s["counts"], missing_s=s["missing_s"],
                              it=s["it"]), ensure_ascii=False))
        return 1 if s["counts"].get("rejected") else 0
    except (ValueError, KeyError, OSError, OverflowError, csv.Error) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
