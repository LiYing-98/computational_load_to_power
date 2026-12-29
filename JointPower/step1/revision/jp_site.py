"""R1b single-zone facility chain. Each call advances one real, unbroken forcing interval."""
from __future__ import annotations

from datetime import datetime, timedelta
from functools import lru_cache
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import sys

REV = Path(__file__).resolve().parent
DX = "External/Cooling/step1/revision"
DAY_CONFIG = DX + "/examples/day.json"
ENTRY = dict(shared="External/IT/step1/external.py", cooling=DX + "/cooling/__init__.py",
             aux="External/Auxiliary/step1/auxiliary.py", psd="External/PSD/step1/psd.py")
VERSIONS = dict(shared="1.0.1", cooling="1.0.2", aux="1.0.0", psd="1.0.0")
TZ = timedelta(hours=8)


def _need(ok, msg):
    if not ok:
        raise ValueError(msg)


def _clock(x):
    value = datetime.fromisoformat(x)
    _need(value.isoformat(timespec="seconds") == x and value.utcoffset() == TZ,
          f"expected whole seconds and UTC+08:00, got {x!r}")
    return value


def _num(v, name):
    _need(type(v) in (float, int) and math.isfinite(v) and v >= 0, f"invalid {name}")
    return v


def _readout(x, field):
    if x is None or not x.strip():
        return None
    v = float(x)
    _need(math.isfinite(v), f"invalid {field}")
    return v


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@lru_cache(maxsize=8)
def _modules(root):
    result = {}
    # Unique package names keep the revision model's relative imports separate from other stages.
    for k, src in ENTRY.items():
        name = "_jp_r1b_" + k + "_" + hashlib.sha256(str(root).encode()).hexdigest()[:16]
        spec = importlib.util.spec_from_file_location(name, root / src)
        m = importlib.util.module_from_spec(spec)
        sys.modules[name] = m
        spec.loader.exec_module(m)
        _need(getattr(m, "__version__", getattr(m, "VERSION", "")) == VERSIONS[k],
              f"unexpected facility version {src}")
        result[k] = m
    return result


class Site:
    """Preserve real weather gaps, the previous net cooling rate and the first failed interval."""
    def __init__(self, biz, catalog, site, weather, root=None):
        self.root = Path(root or os.environ.get("JOINTPOWER_ROOT", REV.parents[2])).resolve()
        self.m = m = biz["manifest"]
        self.site = site
        self.issues = []
        self.raw = []
        self.hosts = len(biz["hosts"])
        _need(self.hosts and len({x["host_id"] for x in biz["hosts"]}) == self.hosts,
              "missing or duplicate physical inventory")
        self.begin = _clock(m["start"])
        self.cursor = self.begin
        self.finish = _clock(m["end"])
        _need(self.begin < self.finish <= self.begin.replace(hour=0, minute=0, second=0) + timedelta(days=1),
              "R1b requires a single calendar day")
        for k in ("site_id", "facility_id", "layout_version"):
            _need(site.get(k) == m[k] and m[k], f"site configuration conflict: {k}")
        _need(site["thermal_id"] == "DX_DAY_V1" and site["thermal_config"] == DAY_CONFIG and
              site["control_mode"] == "A" and site["formal"] is False and site["evidence"] and
              site["shared_profile"] == "demo32" and type(site["conditioned_zones"]) is int and
              site["conditioned_zones"] == 1 and _num(site["it_heat_fraction"], "it_heat_fraction") == 1,
              "R1b supports demo32 and one DX_DAY_V1 zone, mode A, all IT heat")
        for row in biz["hosts"]:
            _need(row.get("cooling") == "air",
                  f"site={m['site_id']} host={row['host_id']} cooling={row.get('cooling')} incompatible with DX_DAY_V1")
        self.cfg = cfg = json.loads((self.root / DAY_CONFIG).read_text("utf-8-sig"))
        _need(cfg["id"] == site["thermal_id"] and cfg["plant"]["auxiliary_included"] is True and
              cfg["room"]["it_heat_fraction"] == site["it_heat_fraction"], "thermal configuration mismatch")
        for k in ("eta_IT", "eta_nonIT"):
            _need(0 < _num(site[k], k) <= 1, f"efficiency {k}")
        if site["aux_kW"] is not None:
            _num(site["aux_kW"], "aux_kW")
        if site["aux_kW"] != 4:
            self.issues.append(dict(severity="warning", code="AUX_HEAT_FIXED",
                                    scope=m["site_id"], reason="DX template retains 3 + 1 kW indoor gains"))
        self.state = dict(site["initial"])
        _need(set(self.state) == {"T_C", "Q_prev_kW"}, "initial requires T_C and Q_prev_kW")
        a, b = cfg["plant"]["room_domain_C"]
        _need(a <= _num(self.state["T_C"], "T_C") <= b and
              _num(self.state["Q_prev_kW"], "Q_prev_kW") <= cfg["plant"]["available_cooling_kW"],
              "initial thermal state outside model domain")
        self.initial = self.state.copy()
        self.failure = None
        self.weather = []
        self.edges = {self.begin, self.finish}
        for w in weather:
            _need(set(w) == {"start", "duration_s", "T_out_C", "solar_W_m2", "source"},
                  "weather.csv requires start,duration_s,T_out_C,solar_W_m2,source")
            t = _clock(w["start"])
            _need(isinstance(w["duration_s"], str) and w["duration_s"].isdigit() and int(w["duration_s"]) > 0,
                  "invalid weather duration_s")
            u = t + timedelta(seconds=int(w["duration_s"]))
            _need(self.begin <= t < u <= self.finish and w["source"].strip(), "weather scope/source")
            temp = _readout(w["T_out_C"], "T_out_C")
            solar = _readout(w["solar_W_m2"], "solar_W_m2")
            _need(solar is None or solar >= 0, "negative solar_W_m2")
            self.weather.append((t, u, temp, solar, w["source"]))
            self.edges.update((t, u))
        self.weather.sort(key=lambda x: x[0])
        _need(all(x[1] <= y[0] for x, y in zip(self.weather, self.weather[1:])), "weather overlap")
        self.api = _modules(self.root)
        self.model = self.api["cooling"].Model(cfg)
        self.aux = self.api["aux"].point(fixed_kW=site["aux_kW"])
        files = [self.root / p for p in ENTRY.values()]
        files += sorted((self.root / DX / "cooling").glob("*.py"))
        files += [self.root / DAY_CONFIG, self.root / "External/IT/step1/data/catalog.csv",
                  self.root / "External/IT/step1/data/profile.json"]
        self.metadata = dict(versions=VERSIONS, paths=ENTRY, initial=self.initial, auxiliary=self.aux,
                             sources={p.relative_to(self.root).as_posix():_sha(p) for p in files})

    def step(self, start, end, server_kw):
        _need(self.cursor == start and start < end <= self.finish and start.utcoffset() == end.utcoffset() == TZ
              and not start.microsecond and not end.microsecond, "facility segment time discontinuity")
        _need(not any(start < t < end for t in self.edges), "split at weather boundaries before site.step")
        if server_kw is not None:
            _num(server_kw, "server_kW")
        dt = int((end - start).total_seconds())
        s = self.site
        problem = []
        def issue(code, reason, severity="warning"):
            problem.append(dict(severity=severity, code=code, scope=self.m["site_id"],
                                start=start.isoformat(), end=end.isoformat(), duration_s=dt, reason=reason))
        window = dict(site=self.m["site_id"], series=self.m["scenario_id"], start=start.isoformat(),
                      duration_s=dt, hosts=self.hosts, server_kW=server_kw, boundary="AC_input",
                      scope_id=self.m["site_id"], spatial_level="site", slot=len(self.raw))
        plan = dict(profile=s["shared_profile"])
        ext = self.api["shared"].estimate(window, plan)
        _need(ext["status"] in ("scenario", "partial") and ext["formal"] is False, ext["reason"])
        if ext["status"] == "partial":
            issue("INCOMPLETE_IT", ext["reason"])
        met = next((r for r in self.weather if r[0] <= start < r[1]), None)
        temp, sun, source = met[2:] if met else (None, None, "")
        env = dict(it_kW=ext["it_kW"], T_out_C=temp, solar_W_m2=sun)
        state_in = self.state
        low, high = self.cfg["plant"]["outside_domain_C"]
        cause = ""
        if temp is None or sun is None:
            cause = "WEATHER_MISSING"
        elif not low <= temp <= high:
            cause = "WEATHER_DOMAIN"
        if cause:
            issue(cause, f"T_out_C={temp} solar_W_m2={sun} source={source}")
        if ext["it_kW"] is None and not cause:
            cause = "IT_MISSING"
        thermal = None
        if self.failure:
            cause = "THERMAL_STATE_UNKNOWN"
            issue(cause, "first interruption " + self.failure)
        elif not cause:
            thermal = self.api["cooling"].step(state_in, env, {}, dt, self.model)
            if not thermal["complete"]:
                cause = "THERMAL_STOP"
                issue(cause, thermal["reason"])
                problem[-1].update(valid_s=thermal["valid_s"], missing_s=dt-thermal["valid_s"],
                                   stop=(start+timedelta(seconds=thermal["valid_s"])).isoformat())
            elif not thermal["in_band"]:
                issue("OUT_OF_BAND", "calculated but temperature outside operational band")
        if cause:
            stop = start + timedelta(seconds=thermal["valid_s"] if thermal else 0)
            self.failure = self.failure or f"{stop.isoformat()} {cause}"
            self.state = None
        else:
            self.state = thermal["next_state"]
        cool = thermal["P_cool_kW"] if self.state else None
        supply = dict(it_kW=ext["it_kW"], cooling_kW=cool, other_aux_kW=self.aux["other_aux_kW"],
                      eta_IT=s["eta_IT"], eta_nonIT=s["eta_nonIT"])
        ps = self.api["psd"].point(**supply)
        # Never treat PSD's incomplete-branch subtotal as a complete meter reading.
        # The cooling solver reports energy up to the first invalid thermal endpoint.
        # IT, auxiliary and both path efficiencies are constant over this physical segment.
        prefix = prefix_input = None
        covered = ps
        valid = dt
        if thermal and not thermal["complete"] and thermal["valid_s"] > 0:
            valid = thermal["valid_s"]
            _need(0 < valid <= dt, "unexpected thermal coverage")
            known_cool = thermal["known_cool_kWh"] * 3600 / valid
            prefix_input = dict(supply, cooling_kW=known_cool)
            prefix = self.api["psd"].point(**prefix_input)
            covered = prefix
        known = {}
        for key in ("center", "supply_loss"):
            value = covered[key+"_kW"]
            known[key+"_valid_s"] = valid if value is not None else 0
            known["known_"+key+"_kWh"] = value*valid/3600 if value is not None else None
        if supply["other_aux_kW"] is None:
            issue("AUX_UNKNOWN", "other_aux_kW unavailable")
        if ps["center_kW"] is not None:
            _need(abs(ps["center_kW"] - ps["supply_loss_kW"] -
                      math.fsum(supply[k] for k in ("it_kW","cooling_kW","other_aux_kW"))) < 1e-7,
                  "supply reconciliation failed")
        status = cause or ("within_domain" if thermal["in_band"] else "out_of_band")
        rows = dict(shared_kW=ext["shared_kW"], it_kW=ext["it_kW"], cooling_kW=cool,
                    other_aux_kW=self.aux["other_aux_kW"], supply_loss_kW=ps["supply_loss_kW"],
                    center_kW=ps["center_kW"], T_start_C=state_in["T_C"] if state_in else None,
                    T_end_C=self.state["T_C"] if self.state else None,
                    Q_prev_start_kWth=state_in["Q_prev_kW"] if state_in else None,
                    Q_prev_end_kWth=self.state["Q_prev_kW"] if self.state else None,
                    temperature_in_band=thermal["in_band"] if self.state else
                        (False if thermal and not thermal["in_band"] else None),
                    thermal_status=status, T_out_C=temp, solar_W_m2=sun, weather_source=source,
                    cooling_valid_s=thermal["valid_s"] if thermal else 0,
                    known_cooling_kWh=thermal["known_cool_kWh"] if thermal else None, **known)
        for field in ("T_min_C","T_max_C","cop","ramp_limited","capacity_limited","forced_jump"):
            rows[field] = thermal[field] if self.state else None
        for field in ("Q_load","Q_short","Q_cool"):
            rows[field + "_kWth"] = thermal[field + "_kW"] if self.state else None
        self.raw.append(dict(start=start.isoformat(), end=end.isoformat(), external_input=window, plan=plan,
                             external=ext, state_in=state_in, weather_source=source, env=env,
                             control={}, cooling=thermal, thermal_status=status, auxiliary=self.aux,
                             psd_input=supply, psd=ps, psd_prefix_input=prefix_input,
                             psd_prefix=prefix, coverage=known))
        self.cursor = end
        return rows, problem
