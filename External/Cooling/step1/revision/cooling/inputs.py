"""Checked one-way interface from the site IT export to aligned thermal forcing."""
import csv
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path

from .physics import number, require

SECOND = 1_000_000
TOL = Fraction(1, SECOND)
IT_KEYS = ("site series slot start duration_s spatial_level boundary server_kW shared_kW it_kW "
           "it_kWh shared_status combined_it_status external_formal").split()
WEATHER_KEYS = "site series start duration_s T_out_C solar_W_m2 evidence".split()


def unique(items):
    obj = {}
    for k, v in items:
        require(k not in obj, f"duplicate JSON key {k}")
        obj[k] = v
    return obj


def load_json(path):
    with Path(path).open(encoding="utf-8-sig") as stream:
        return json.load(stream, object_pairs_hook=unique, parse_constant=reject_constant)


def reject_constant(token):
    raise ValueError("invalid JSON number " + token)


def load_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        cols = reader.fieldnames or []
        require(cols and all(cols) and len(cols) == len(set(cols)), "missing or duplicate CSV headers")
        lines = []
        for i, row in enumerate(reader, 2):
            require(None not in row and None not in row.values(), f"malformed CSV row {i}")
            lines.append(row)
        return lines


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def text(v, k):
    require(isinstance(v, str) and v.strip(), f"{k}: missing label")
    return v.strip()


def empty(v):
    return v is None or isinstance(v, str) and not v.strip()


def exact(v, key):
    """Check raw decimal before any float conversion, notably at the ±1e-6 boundary."""
    require(type(v) in (int, float, str), f"{key}: missing or invalid number")
    s = str(v).strip()
    require("_" not in s and 0 < len(s) <= 128, f"{key}: invalid length or format")
    try:
        a = Decimal(s)
    except InvalidOperation:
        raise ValueError(f"{key}: invalid decimal") from None
    require(a.is_finite() and -307 <= a.adjusted() <= 307, f"{key}: not finite or not representable")
    return Fraction(a) if a else Fraction(0)


def micro(value, key="seconds", *, zero=True):
    v = exact(value, key) * SECOND
    require(v.denominator == 1 and (v >= 0 if zero else v > 0),
            f"{key}: require nonnegative seconds to microsecond precision")
    return int(v)


def stamp(value):
    s = text(value, "start")
    dt = datetime.fromisoformat(s[:-1] + "+00:00" if s.endswith("Z") else s)
    require("T" in s and dt.utcoffset() is not None, "start needs UTC offset and local time")
    return dt


def elapsed(t, origin):
    diff = t.astimezone(timezone.utc) - origin.astimezone(timezone.utc)
    return (diff.days * 86400 + diff.seconds) * SECOND + diff.microseconds


def _clock(rows, site, series, origin, duration, keys, label):
    out = []
    for i, row in enumerate(rows):
        require(isinstance(row, dict) and set(keys) <= row.keys(), f"{label} row {i}: missing field")
        require(row["site"] == site and row["series"] == series, f"{label} mixed site or series")
        left = elapsed(stamp(row["start"]), origin)
        right = left + micro(row["duration_s"], "duration_s", zero=False)
        require(0 <= left < right <= duration, f"{label} outside declared period")
        out.append((left, right, row))
    out.sort(key=lambda x: x[0])
    for a, b in zip(out, out[1:]):
        require(a[1] <= b[0], f"{label} duplicate or overlapping windows")
    return out


class Missing(ValueError):
    """Missing data must not be promoted to a complete heat or electricity estimate."""


def _it(row):
    require(row["spatial_level"] == "site" and row["boundary"] == "AC_input", "IT boundary")
    require(row.get("scope_id", row["site"]) == row["site"], "site scope mismatch")
    require(row.get("scope", "服务器集群功率") == "服务器集群功率", "unsupported source scope")
    for k in ("cooling_kW", "P_cool_kW", "P_pair_kW", "center_kW", "it_W", "shared_W", "server_W"):
        require(empty(row.get(k)), f"prior downstream value or conflicting units: {k}")
    require(row["external_formal"] is False or row["external_formal"] == "false",
            "require planning source external_formal=false")
    combined = row["combined_it_status"]
    shared_status = row["shared_status"]
    for status in (combined, shared_status):
        require(status in ("scenario", "not_connected", "partial", "rejected"),
                "unknown upstream status")
        require(status != "rejected", "rejected upstream window")
    require(row.get("external_status", combined) == combined, "contradictory upstream statuses")
    if not empty(row["server_kW"]):
        for k, allowed in (("status", ("scenario", "upstream")), ("server_status", ("scenario",))):
            if k in row:
                require(text(row[k], k).casefold() in allowed, f"{k} conflicts with server reading")
    seconds = exact(row["duration_s"], "duration_s")
    powers = {}
    for key in ("server", "shared", "it"):
        kw = key + "_kW"
        ek = key + "_kWh"
        p = None if empty(row[kw]) else exact(row[kw], kw)
        if p is not None:
            require(p >= 0, f"negative {kw}")
        powers[key] = p
        if not empty(row.get(ek)):
            energy = exact(row[ek], ek)
            require(energy >= 0, f"negative {ek}")
            if p is not None:
                require(abs(p * seconds / 3600 - energy) <= TOL, f"{ek} inconsistent with power")
    require((powers["shared"] is not None) == (shared_status == "scenario"),
            "shared status contradicts shared power")
    if combined != "scenario":
        require(powers["it"] is None and empty(row["it_kWh"]), "incomplete status with IT value")
        raise Missing("incomplete IT: " + combined)
    require(shared_status == "scenario", "combined IT requires complete shared IT")
    if any(p is None for p in powers.values()) or empty(row["it_kWh"]):
        raise Missing("missing IT reading or energy")
    require(abs(powers["server"] + powers["shared"] - powers["it"]) <= TOL, "IT component mismatch")
    if "time_coverage" in row:
        require(exact(row["time_coverage"], "time_coverage") == 1, "partial time coverage")
    require(row.get("scope_coverage", "complete") == "complete", "partial scope coverage")
    return float(powers["it"])


@dataclass(frozen=True)
class Segment:
    start_us: int
    end_us: int
    slot: int
    it: float
    outdoor: float
    solar: float
    available: object
    combined: str
    shared: str
    formal: object


@dataclass(frozen=True)
class Series:
    site: str
    series: str
    origin: datetime
    period_us: int
    spans: tuple
    status: str
    reason: str
    evidence: str
    source: str

    @property
    def end_us(self):
        return self.spans[-1].end_us if self.spans else 0

    def timestamp(self, us):
        return (self.origin + timedelta(microseconds=us)).isoformat()


def align(it_rows, weather_rows, *, site, series, start, duration_s, evidence):
    """Intersect two time axes. Stop at the first gap, even if data later resume."""
    site, series = text(site, "site"), text(series, "series")
    evidence = text(evidence, "weather evidence")
    origin = stamp(start)
    total = micro(duration_s, "period_s", zero=False)
    it = _clock(it_rows, site, series, origin, total, IT_KEYS, "IT")
    weather = _clock(weather_rows, site, series, origin, total, WEATHER_KEYS, "weather")
    variable = any("available_kW" in row for _, _, row in weather)
    slots = [micro(x[2]["slot"], "slot") for x in it]
    require(all(x % SECOND == 0 for x in slots) and len(slots) == len(set(slots)),
            "duplicate or fractional slot")
    i = j = now = 0
    blocks = []
    status, reason = "ok", ""
    while now < total:
        try:
            if i == len(it) or it[i][0] > now:
                raise Missing("missing IT interval")
            if j == len(weather) or weather[j][0] > now:
                raise Missing("missing weather interval")
            _, t1, x = it[i]
            _, w1, y = weather[j]
            power = _it(x)
            require(y["evidence"] == evidence, "weather evidence mismatch")
            if empty(y["T_out_C"]) or empty(y["solar_W_m2"]):
                raise Missing("missing weather values")
            out = float(exact(y["T_out_C"], "T_out_C"))
            sun = float(exact(y["solar_W_m2"], "solar_W_m2"))
            require(sun >= 0, "negative solar irradiance")
            avail = None
            if variable:
                if empty(y.get("available_kW")):
                    raise Missing("missing available_kW in enabled column")
                avail = float(exact(y["available_kW"], "available_kW"))
                require(avail >= 0, "negative available_kW")
        except ValueError as exc:
            status = "incomplete" if isinstance(exc, Missing) else "invalid"
            reason = f"{exc} at t={now/SECOND:g}s"
            break
        end = min(t1, w1)
        blocks.append(Segment(now, end, slots[i] // SECOND, power, out, sun, avail,
                              x["combined_it_status"], x["shared_status"], False))
        now = end
        i += end == t1
        j += end == w1
    return Series(site, series, origin, total, tuple(blocks), status, reason, evidence, "External_IT")


def declared_total(rows, *, site, series, start, duration_s, boundary, complete, evidence):
    """Explicit synthetic total-only channel. Never auto-detected from an IT export."""
    require(complete is True and boundary == "site_IT_AC_input", "explicit total scope and completeness")
    require(evidence == "synthetic_scenario", "total-only input for synthetic tests")
    total = micro(duration_s, "duration_s", zero=False)
    rows = tuple(rows)
    require(all(isinstance(r, dict) for r in rows), "expected total data rows")
    variable = any("available_kW" in r for r in rows)
    now, spans = 0, []
    for i, r in enumerate(rows):
        require(set(r) <= {"start_s", "duration_s", "it_kW", "T_out_C", "solar_W_m2",
                            "evidence", "available_kW"}, "unexpected total-only field")
        require(r.get("evidence") == evidence, "total-only evidence mismatch")
        left = micro(r.get("start_s"), "start_s")
        end = left + micro(r.get("duration_s"), "duration_s", zero=False)
        require(left == now and end <= total, "gap, duplicate or overlap in declared total")
        it, out, sun = [float(exact(r.get(k), k)) for k in ("it_kW", "T_out_C", "solar_W_m2")]
        avail = None
        if variable:
            where = f"available_kW at t={now/SECOND:g}s"
            avail = float(exact(r.get("available_kW"), where))
            require(avail >= 0, "negative " + where)
        require(it >= 0 and sun >= 0, "negative total-only input")
        spans.append(Segment(left, end, i, it, out, sun, avail, "declared_total", "", False))
        now = end
    require(now == total, "incomplete declared total")
    return Series(text(site, "site"), text(series, "series"), stamp(start), total, tuple(spans),
                  "ok", "", evidence, "declared_total")
