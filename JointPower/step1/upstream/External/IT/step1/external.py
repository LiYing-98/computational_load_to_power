"""Station AC, single window. Public interface: estimate(window, plan) -> JSON-safe dict."""
import csv
import json
import math
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path

VERSION = "1.0.1"
ENERGY_TOL_KWH = Fraction("0.000001")
SERVER_STATES = {"status": ("scenario", "upstream"), "server_status": ("scenario",)}
DATA = Path(__file__).resolve().parent / "data"
GROUPS = ("network", "storage", "rack_it")
FIELDS = tuple(k + "_kW" for k in GROUPS) + (
    "known_shared_kW", "shared_kW", "it_kW", "shared_kWh", "it_kWh")
ROW_KEYS = {"id", "count", "device", "unit_W", "optics_excluded", "extra_optics_W"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique_object(pairs):
    obj = {}
    for k, v in pairs:
        require(k not in obj, f"JSON 重复键 {k}")
        obj[k] = v
    return obj


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)


def _keys(obj, allowed, label):
    require(isinstance(obj, dict), f"{label} 应为对象")
    for key in obj:
        require(key in allowed, f"{label} 未定义字段或单位 {key}")


def _text(value, label):
    require(isinstance(value, str) and value.strip(), f"{label} 需非空字符串")
    return value.strip()


def _num(value, label, integer=False):
    require(type(value) in (int, float) and math.isfinite(value) and value >= 0,
            f"{label} 需非负有限数值")
    if integer:
        require(type(value) is int, f"{label} 需整数")
    return value


def interval(w):
    """Return half-open bounds in UTC. ISO offsets distinguish repeated local times."""
    start = _text(w.get("start"), "start")
    t = datetime.fromisoformat(start[:-1] + "+00:00" if start.endswith("Z") else start)
    require(t.tzinfo is not None and "T" in start, "start 需 ISO 日期时间及 UTC 偏移")
    t = t.astimezone(timezone.utc)
    seconds = _num(w.get("duration_s"), "duration_s")
    end = t + timedelta(seconds=seconds)
    require(end > t and (end - t).total_seconds() == seconds, "时长须为正，精确至微秒")
    return t, end


def _exact_reading(w, key, csv_row):
    """对账用原始十进制值。CSV 先经常规类型校验，避免 float 舍掉容差外的尾数。"""
    value = w[key]
    if csv_row is None or key not in csv_row:
        return Fraction(str(value))
    text = str(csv_row[key]).strip()
    try:
        number = Decimal(text)
    except InvalidOperation:
        raise ValueError(f"{key} 不是有效十进制数") from None
    require("_" not in text and number.is_finite() and number >= 0 and
            float(number) == value and (value != 0 or number == 0),
            f"{key} 原始数值非法或超出可表示范围")
    return Fraction(number) if number else Fraction(0)


def _validate_window(w, csv_row):
    require(isinstance(w, dict), "window 应为对象")
    for key in ("site", "series"):
        _text(w.get(key), key)
    require(w.get("scope_id", w["site"]) == w["site"], "scope_id 与站点矛盾")
    _num(w.get("slot"), "slot", True)
    interval(w)
    if w.get("timezone"):
        dt = datetime.fromisoformat(w["start"].strip().replace("Z", "+00:00"))
        zone = _text(w["timezone"], "timezone")
        require(zone in {dt.strftime("%z"), dt.isoformat()[-6:]} or
                (zone == "Z" and dt.utcoffset() == timedelta(0)), "时区与时间戳冲突")
    require(w.get("spatial_level") == "site" and w.get("boundary") == "AC_input",
            "只接受站点级服务器交流输入")
    if "scope" in w:
        require(w["scope"] == "服务器集群功率", "scope 与服务器输入不符")
    for key in FIELDS + ("shared_W", "it_W", "server_W", "known_network_only_W"):
        require(w.get(key) is None, f"上游 {key} 已给值或单位冲突，勿重复计算")
    if w.get("hosts") is not None:
        _num(w["hosts"], "hosts", True)
    for key in ("server_kW", "server_kWh", "ref_kW"):
        if w.get(key) is not None:
            _num(w[key], key)
    energy = None if w.get("server_kWh") is None else _exact_reading(w, "server_kWh", csv_row)
    if w.get("server_kW") is not None:
        for key, allowed in SERVER_STATES.items():
            if key in w:
                require(_text(w[key], key).casefold() in allowed,
                        f"{key} 与有值的 server_kW 冲突或状态未登记")
        require(w.get("scope_coverage", "complete") == "complete" and
                _num(w.get("time_coverage", 1), "time_coverage") == 1,
                "服务器读数与上游覆盖声明冲突")
        if energy is not None:
            power = _exact_reading(w, "server_kW", csv_row)
            seconds = _exact_reading(w, "duration_s", csv_row)
            require(abs(energy - power * seconds / 3600) <= ENERGY_TOL_KWH,
                    "server_kWh 与 server_kW 按 duration_s 积分的偏差超过 0.000001 kWh")


def _catalog():
    rows = {}
    with (DATA / "catalog.csv").open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        require(reader.fieldnames and len(reader.fieldnames) == len(set(reader.fieldnames)),
                "设备表表头缺失或重复")
        for row in reader:
            key = _text(row["device"], "device")
            require(key not in rows and row["group"] in GROUPS, f"设备表键重复或类别无效 {key}")
            require(None not in row, f"设备表分列错误 {key}")
            _text(row["source_id"], "source_id")
            row["unit_W"] = _num(float(row["unit_W"]), key) if row["unit_W"] else None
            rows[key] = row
    return rows


def _profile(name, hosts, trace):
    _text(name, "profile")
    options = [DATA / "profile.json", *sorted((DATA / "profiles").glob("*.json"))]
    matches = [p for p in map(read_json, options) if p["id"] == name]
    require(len(matches) == 1, f"模板不存在或重名 {name}")
    p = matches[0]
    size = _num(p["hosts_per_block"], "hosts_per_block", True)
    require(size and p["rounding"] == "ceil_site_once", "模板分组规则不合法")
    groups = p["groups_per_block"]
    _keys(groups, GROUPS, name)
    blocks = (hosts + size - 1) // size if hosts else None
    trace["profile"] = dict(id=name, basis=p["basis"], hosts=hosts,
                            hosts_per_block=size, blocks=blocks)
    trace["sources"].append(f"{name} | {hosts} 台，{size} 台/组，站点向上取整 {blocks} 组")
    items = {}
    for g, lines in groups.items():
        require(isinstance(lines, list) and lines, f"{name}/{g} 模板行缺失")
        items[g] = []
        for i, row in enumerate(lines):
            _keys(row, {"device", "count"}, name)
            n = _num(row["count"], "每组数量", True)
            items[g].append(dict(id=f"@{name}/{g}/{i}", device=row["device"],
                                 count=n * blocks if blocks else None))
    return items


def _item(row, group, ids, lookup, trace, gaps, generated):
    _keys(row, ROW_KEYS, group)
    tag = _text(row.get("id"), "物理组 id")
    require(tag not in ids, f"重复物理组 {tag}")
    ids.add(tag)
    n = row.get("count")
    if n is not None:
        _num(n, f"{tag}.count", True)
    require(not ("unit_W" in row and "device" in row), f"{tag} 型号与单台瓦数互斥")
    excluded = row.get("optics_excluded")
    extra = row.get("extra_optics_W") if excluded is True else 0
    if "extra_optics_W" in row or "optics_excluded" in row:
        require(group == "network" and "device" not in row and
                type(excluded) is bool, f"{tag} 光模块边界不合法")
        if "extra_optics_W" in row:
            require(excluded is True, f"{tag} 未声明排除光模块")
            if extra is not None:
                _num(extra, f"{tag}.extra_optics_W")
    unit, device, source = row.get("unit_W"), row.get("device"), "用户清单"
    if "device" in row:
        if device is not None:
            _text(device, f"{tag}.device")
        rec = lookup.get(device)
        if rec is not None:
            require(rec["group"] == group, f"{tag} 型号 {device} 类别冲突")
            unit, source = rec["unit_W"], rec["source_id"]
        else:
            source = f"未登记型号 {device}"
    if unit is not None:
        _num(unit, f"{tag}.unit_W")
    if n is None:
        gaps.append(f"{tag} 模板缺少正装机台数" if generated else f"{tag} 缺投运数量")
    if unit is None:
        gaps.append(f"{tag} {source} 缺单台瓦数")
    missing_optics = extra is None and n is not None and n > 0
    if missing_optics:
        gaps.append(f"{tag} 机身不含光模块，缺每台 extra_optics_W")
    # 分开返回可计入小计的已知功率和整组功率，未知增量不能补为零。
    known = None
    if n is not None and unit is not None:
        known = _num(n * (unit if extra is None else unit + extra) / 1000, tag)
    power = None if missing_optics else known
    addition = "光模块未知" if extra is None else extra
    trace["sources"].append(f"{group}/{tag} | {source} | {device or '自填'} | "
                            f"{n} × ({unit} + {addition}) W")
    item = dict(group=group, id=tag, count=n, device=device, unit_W=unit,
                extra_optics_W=extra, kW=power, source=source, template=generated)
    if excluded is not None:
        item["optics_excluded"] = excluded
    if missing_optics:
        item["known_kW"] = known
    trace["items"].append(item)
    return known, power


def _calculate(w, plan, csv_row):
    _validate_window(w, csv_row)
    _keys(plan, {"total_kW", "groups", "profile"}, "plan")
    out = dict.fromkeys(FIELDS)
    trace = dict(method="none", sources=[], items=[], version=VERSION)
    gaps = []
    if not plan:
        return dict(out, status="not_connected", reason="未指定机外方案", trace=trace, formal=False)
    if "total_kW" in plan:
        require(len(plan) == 1, "全部机外合计与模板、分项互斥")
        shared = _num(plan["total_kW"], "total_kW")
        trace.update(method="total", sources=[f"用户全部机外合计 {shared} kW"])
        out["known_shared_kW"] = shared
    else:
        overrides = plan.get("groups", {})
        _keys(overrides, GROUPS, "groups")
        profile = _profile(plan["profile"], w.get("hosts"), trace) if "profile" in plan else {}
        trace["method"] = ("mixed" if overrides else "profile") if profile else "groups"
        ids, known, catalog = set(), [], None
        for group in GROUPS:
            generated = group not in overrides and group in profile
            spec = overrides.get(group, profile.get(group))
            if spec is None:
                gaps.append(f"{group} 未知")
                continue
            if isinstance(spec, list):
                require(spec, f"{group} 设备清单不能为空，确认无设备请填 0")
                if catalog is None and any(isinstance(r, dict) and "device" in r for r in spec):
                    catalog = _catalog()
                items = [_item(r, group, ids, catalog, trace, gaps, generated) for r in spec]
                known.extend(subtotal for subtotal, _ in items if subtotal is not None)
                values = [power for _, power in items]
                if None in values:
                    continue
                value = math.fsum(values)
            else:
                value = _num(spec, group)
                known.append(value)
                trace["sources"].append(f"{group} | 用户类别合计 {value} kW")
            out[group + "_kW"] = value
        out["known_shared_kW"] = math.fsum(known) if known else None
        shared = out["known_shared_kW"] if not gaps else None
    server = w.get("server_kW")
    if server is None:
        gaps.append("缺服务器交流输入 server_kW")
    if shared is not None:
        out["shared_kW"] = shared
        if server is not None:
            out["it_kW"] = _num(server + shared, "it_kW")
        for name in ("shared", "it"):
            p = out[name + "_kW"]
            if p is not None:
                out[name + "_kWh"] = _num(p * w["duration_s"] / 3600, name + "_kWh")
    return dict(out, status="partial" if gaps else "scenario", reason="；".join(gaps),
                trace=trace, formal=False)


def estimate(window, plan, *, _csv_row=None):
    """单个站点、一个时间窗。无方案传 {}。每次读取所选参数，避免跨项目缓存。"""
    try:
        return _calculate(window, plan, _csv_row)
    except (ValueError, TypeError, KeyError, OverflowError, OSError, csv.Error) as exc:
        return dict(dict.fromkeys(FIELDS), formal=False, status="rejected",
                    reason=str(exc) or type(exc).__name__, trace={})


if __name__ == "__main__":
    example = read_json(DATA.parent / "examples/single.json")
    print(json.dumps(estimate(**example), ensure_ascii=False, indent=2, allow_nan=False))
