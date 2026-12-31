"""Synthetic calendar adapter. Electrical and thermal solvers are unchanged JP-1.3.2 functions."""
from __future__ import annotations

import csv
from datetime import timedelta
from hashlib import sha256
import io
from math import isfinite
from pathlib import Path

from JointPower.step1.revision_1_3_2.src import facility as _f

NEW = Path(__file__).resolve().parents[1]
SOURCE = NEW.parents[1] / "External/Cooling/step2/data/year_2026_01/site/weather.csv"
SHA256 = "0556cecfc7454778cdb0cb54d9fbaaf55ec59bc54c0578fdac5ac73014169c00"
initial, point, validate = _f.initial, _f.point, _f.validate
HOUR = timedelta(hours=1)


def site(code_or_path):
    """Read a complete user JSON file or one of the four editable design templates."""
    path = (NEW / "configs" / f"site_{code_or_path}.json" if code_or_path in ("A","B","C","D")
            else Path(code_or_path))
    obj = _f.external.read_json(path)
    validate(obj,obj["spec"]["start"])
    if any(not obj[k].strip() or obj[k].casefold().startswith(("pending", "unspecified"))
           for k in ("site_id","facility_id","thermal_id","layout_version")):
        raise ValueError("unresolved site, facility, layout or thermal identifier")
    return obj


def _source(file):
    data = Path(file).read_bytes()
    if sha256(data).hexdigest() != SHA256:
        raise ValueError("weather source SHA-256 differs from pinned synthetic calendar")
    source = csv.DictReader(io.StringIO(data.decode("utf-8-sig"),newline=""))
    if source.fieldnames != ["start","duration_s","T_out_C","solar_W_m2","source"]:
        raise ValueError("weather fields or units")
    dt = _f._clock("2026-01-01T00:00:00+08:00")
    rows = {}
    for i,row in enumerate(source,2):
        if (row["start"] != dt.isoformat() or row["duration_s"]!="3600" or
                row["source"]!="synthetic_hourly_hold" or None in row):
            raise ValueError(f"weather row {i}: clock, source or columns")
        temp,solar = float(row["T_out_C"]),float(row["solar_W_m2"])
        if not (isfinite(temp) and isfinite(solar) and temp > -273.15 and solar >= 0):
            raise ValueError(f"weather row {i}: temperature or radiation")
        rows[dt.month,dt.day,dt.hour] = (i,row["start"],temp,solar)
        dt += HOUR
    if dt.isoformat() != "2027-01-01T00:00:00+08:00":
        raise ValueError("incomplete or extra weather rows")
    return rows


def mapping(site, start, end, *, leap="mean"):
    """Source line numbers count the header as line 1. No gap filling outside Feb 29."""
    if leap not in ("mean","feb28"):
        raise ValueError("invalid leap rule")
    a,b = _f._clock(start),_f._clock(end)
    if a>=b or site["timezone"]!="+08:00":
        raise ValueError("weather period or timezone")
    rows = _source(SOURCE)
    result = []
    while a<b:
        h = a.replace(minute=0,second=0)
        u = min(h+HOUR,b)
        rule,src2 = "month_day_hour",None
        if (h.month,h.day)==(2,29):
            src = rows[2,28,h.hour]
            if leap=="mean":
                src2 = rows[3,1,h.hour]
                rule = "mean_feb28_mar01"
            else:
                rule = "feb28"
        else:
            src = rows[h.month,h.day,h.hour]
        result.append(dict(start=a.isoformat(),end=u.isoformat(),duration_s=int((u-a).total_seconds()),
            site_id=site["site_id"],facility_id=site["facility_id"],layout_version=site["layout_version"],
            timezone=site["timezone"],source="synthetic_hourly_hold",
            T_out_C=(src[2]+src2[2])/2 if src2 else src[2],
            solar_W_m2=(src[3]+src2[3])/2 if src2 else src[3],
            rule=rule,source_line=src[0],source_start=src[1],
            source_line2=src2[0] if src2 else None,source_start2=src2[1] if src2 else None,
            source_sha256=SHA256))
        a = u
    return result


def weather(site, start, end, *, leap="mean"):
    """Step1 native, half-open +08:00 windows; preserve all non-weather provenance separately."""
    omit = {"rule","source_line","source_start","source_line2","source_start2","source_sha256"}
    return [{k:v for k,v in row.items() if k not in omit}
            for row in mapping(site,start,end,leap=leap)]


def bind(site, origin):
    """Return a private per-run point callable. Cache two immutable reads only.

    Reuse the actual JP point / estimate / _calculate code objects, with local
    namespaces. Neither module variables nor Python's import state are patched.
    The per-run site includes the plan, branch efficiencies and thermal config;
    a changed site or start requires a fresh binding and a legitimate restart.
    """
    from copy import deepcopy
    from types import FunctionType, SimpleNamespace

    def local(fn, **bindings):
        view = FunctionType(fn.__code__, dict(fn.__globals__, **bindings), fn.__name__,
                            fn.__defaults__, fn.__closure__)
        view.__kwdefaults__ = fn.__kwdefaults__
        return view

    def check_sources():
        for rel, expected in _f.ENTRIES.items():
            if sha256((_f.ROOT/rel).read_bytes()).hexdigest() != expected:
                raise ValueError("plant dependency changed: "+rel)

    check_sources()
    key = _f.settings.digest(site)
    config = validate(site,origin)
    catalog = _f.external._catalog()
    check_sources()
    counts = dict(bound_points=0,config_reads=1,catalog_reads=1,config_hits=0,catalog_hits=0,
                  unavailable_state_fallbacks=0)

    def validated(obj, at):
        if at != origin:
            raise ValueError("plant origin mismatch")
        counts["config_hits"] += 1
        return config

    def lookup():
        counts["catalog_hits"] += 1
        return catalog

    calc = local(_f.external._calculate, _catalog=lookup)
    estimate = local(_f.external.estimate, _calculate=calc)
    execute = local(point, validate=validated, external=SimpleNamespace(estimate=estimate))

    def bound(site, start, dt_s, server_kW, weather, action, state):
        if _f.settings.digest(site) != key:
            raise ValueError("plant site or planning assumptions changed")
        if state is None:
            counts["unavailable_state_fallbacks"] += 1
            return point(site,start,dt_s,server_kW,weather,action,state)
        out = execute(site,start,dt_s,server_kW,weather,action,state)
        # A caller may edit the returned diagnostics without affecting a later interval.
        out["thermal"]["diagnostics"] = deepcopy(out["thermal"]["diagnostics"])
        counts["bound_points"] += 1
        return out

    bound.counts = counts
    bound.check_sources = check_sources
    bound.original_code = (execute.__code__ is point.__code__ and
                           estimate.__code__ is _f.external.estimate.__code__ and
                           calc.__code__ is _f.external._calculate.__code__)
    return bound
