"""Cooling Step2 • validation and calibration. No access to the Step1 package."""
from datetime import datetime, timedelta
from hashlib import sha256
import json
import math

VERSION = "cooling2/2.0.0"
MODES = ("DX", "FC")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def num(x, lo=-math.inf, hi=math.inf):
    require(type(x) in (float, int) and math.isfinite(x) and lo <= x <= hi, f"invalid number {x!r}")
    return x


def pos(x):
    require(num(x) > 0, "expected positive")
    return x


def micros(seconds):
    us = round(pos(seconds) * 1e6)
    require(us > 0 and abs(us/1e6-seconds) < 1e-12, "duration must be in whole microseconds")
    return us


def inside(x, limits):
    return limits[0] <= x <= limits[1]


def bounds(values, region=(-273.149999, math.inf)):
    a, b = values
    require(num(a) < num(b) and inside(a, region) and inside(b, region), "invalid or expanded domain")
    return a, b


def stamp(value, offset):
    t = datetime.fromisoformat(value)
    require(t.tzinfo is not None and t.isoformat().endswith(offset) and len(offset) == 6,
            "UTC offset conflict")
    return t


def digest(item):
    return sha256(json.dumps(item, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()).hexdigest()


def physical_slope(epsilon_eff, rho_kg_m3, cp_J_kgK, dp_Pa, eta):
    require(pos(epsilon_eff) <= 1 and pos(eta) <= 1 and pos(cp_J_kgK) > 100, "check units J/kg/K")
    return epsilon_eff*pos(rho_kg_m3)*cp_J_kgK/(pos(dp_Pa)/eta)


class Config:
    """Static per-run constants. Only point data or explicit scenario overrides set K and a."""
    def __init__(self, cfg, strategy=None):
        self.strategy = strategy or cfg.get("strategy", "fixed")
        require(self.strategy in ("fixed", "capacity") and cfg.get("formal") is False, "scenario only")
        self.site = cfg["site_id"]
        require(isinstance(self.site, str) and self.site.strip() and
                cfg["it_boundary"] == "site_IT_AC_input", "require site AC")
        self.offset = cfg["timezone"]
        self.t0 = stamp(cfg["start"], self.offset)
        self.uid = digest([VERSION, self.strategy, cfg])
        self._building(cfg["room"], cfg["mass"])
        self._plant(cfg["dx"], cfg["fc"], cfg["shared_capacity_kWth"])
        self.pref = cfg.get("initial_preference", "DX")
        require(self.pref in MODES, "unknown initial preference")
        f, a = cfg["strategies"]["fixed"], cfg["strategies"]["capacity"]
        self.center = num(f["center_C"])
        self.h, self.H = num(f["half_band_K"], 0), num(a["entry_margin_K"], 0)
        c = cfg["control"]
        self.control_us = micros(c["dt_s"])
        self.ramp = num(c["ramp_kWth_s"], 0)
        self.tau = pos(c["restore_tau_s"])
        self.band = bounds(c["scenario_band_C"], self.indoor)
        self.target = num(c["normal_target_C"], *self.indoor)
        self.initial = num(c["initial_C"], *self.indoor)
        self.q0 = c["q_initial"]
        if self.q0 != "balanced":
            num(self.q0, 0, self.shared)

    def _building(self, r, m):
        l, b, h = (pos(r[x]) for x in ("length_m", "width_m", "height_m"))
        A = l*b
        V = num(r.get("air_volume_m3", A*h), 0, A*h)
        rho, cp = pos(r["rho_kg_m3"]), pos(r["cp_kJ_kgK"])
        require(cp == 1.005, "specific heat must be in kJ/kg/K")
        wall = num(r.get("wall_exposed_m2", 2*(l+b)*h), 0, 2*(l+b)*h)
        roof = num(r.get("roof_exposed_m2", A), 0, A)
        self.Genv = (wall*num(r["wall_U_W_m2K"], 0)+roof*num(r["roof_U_W_m2K"], 0))/1000
        self.Gair = rho*cp*pos(V)*num(r["ach_per_h"], 0)/3600
        self.adjacent = {}
        for j in r.get("adjacent", []):
            require(j["id"] and j["id"] not in self.adjacent, "duplicate surface")
            self.adjacent[j["id"]] = (num(j["U_W_m2K"], 0)*num(j["area_m2"], 0)/1000,
                                       num(j["T_C"], -273.149999))
        self.solar = num(r["solar_area_m2"], 0)*num(r["solar_effective_fraction"], 0, 1)/1000
        require(not (r.get("solar_in_boundary") and self.solar), "duplicate solar")
        self.light, self.other = num(r["light_W_m2"], 0)*A/1000, num(r["other_sensible_kW"], 0)
        self.fraction = num(r["it_heat_fraction"], 0, 1)
        if "zone_shares" in r:
            require(sum(num(x, 0, 1) for x in r["zone_shares"].values()) <= 1 and
                    r["zone_shares"][r["zone_id"]] == self.fraction, "invalid heat allocation")
        air = rho*V*cp
        parts = m.get("components")
        if m["mode"] == "C2":
            require(parts and m.get("k_C") is None, "C2 needs components alone")
            require(len({i["id"] for i in parts if i["id"]}) == len(parts), "duplicate mass")
            self.C = air + sum(num(i["mass_kg"],0)*pos(i["cp_kJ_kgK"])*num(i["alpha"], 0, 1)
                               for i in parts)
        else:
            require(not parts and m["mode"] in ("C0", "C1"), "invalid thermal mass")
            if m["mode"] == "C0":
                require(m.get("k_C") is None, "C0 air only")
                self.C = air
            else:
                self.C = air*num(m["k_C"], 1)

    def _plant(self, d, f, shared):
        self.shared = num(shared, 0)
        self.indoor = bounds(d["room_domain_C"], (20, 30))
        self.outdoor = bounds(d["outside_domain_C"], (15, 45))
        require(d["kind"] == "equivalent_air_cooled_DX_net_sensible_inclusive"
                and d["auxiliary_included"] is True and num(d["part_load_factor"]) == 1,
                "DX requires net sensible heat, system electricity and PLF=1")
        self.de, self.dc = pos(d["evap_gap_K"]), pos(d["cond_gap_K"])
        self.eta = pos(d["q_rated_per_unit_kW"])/pos(d["p_rated_per_unit_kW"])/self.ideal(
            num(d["t_in_rated_C"], *self.indoor), num(d["t_out_rated_C"], *self.outdoor))
        require(0 < self.eta <= 1, "invalid DX rating")
        n = d["n_enabled"]
        require(type(n) is int and n >= 0, "invalid unit count")
        self.dx = num(d["available_cooling_kW"], 0, n*d["q_rated_per_unit_kW"])
        require(type(f["enabled"]) is bool, "invalid FC enable")
        self.enabled = f["enabled"]
        self.K = self.a = self.fc = 0
        if not self.enabled:
            return
        require(f["kind"] == "equivalent_dry_indirect_air_net_sensible", "dry indirect only")
        self.fin, self.fout = bounds(f["room_domain_C"], (20, 30)), bounds(f["outside_domain_C"])
        self.fc = pos(f["Q_limit_kWth"])
        p = f["design_point_unclipped"]
        dt = num(p["T_in_C"], *self.fin)-num(p["T_out_C"], *self.fout)
        q = pos(p["Q_net_kWth"])
        require(p["full_airflow"] is True and q < self.fc, "need unconstrained full-flow design point")
        self.K = pos(f.get("K_scenario", q/pos(dt)))
        self.a = pos(f.get("a_scenario", q/pos(p["P_total_kWe"])/dt))

    def ideal(self, ti, to):
        te, tc = ti-self.de, to+self.dc
        require(tc > te > -273.15, "invalid DX temperature lift")
        return (273.15+te)/(tc-te)
