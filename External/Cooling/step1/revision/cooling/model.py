"""One well-mixed thermal zone. Net sensible DX output, whole-system electric input."""
from math import fsum, isfinite
from typing import NamedTuple

from .inputs import micro, SECOND
from .physics import (_dispatch, _end, calibrate, capacity, conductances, limits, number,
                      only, plant, require, required)


def zone_shares(shares):
    require(isinstance(shares, dict) and shares, "declare the IT heat allocation")
    for name, share in shares.items():
        require(isinstance(name, str) and name.strip(), "blank zone id")
        number(share, name, low=0, high=1)
    total = fsum(shares.values())
    require(total <= 1 + 1e-12, "duplicate IT allocation across zones")
    return total


def geometry(r):
    l, b, h = (number(r.get(k), k, positive=True) for k in ("length_m", "width_m", "height_m"))
    area, wall, volume = l*b, 2*(l+b)*h, l*b*h
    default = dict(wall_exposed_m2=wall, roof_exposed_m2=area, air_volume_m3=volume)
    result = dict(floor_m2=area, wall_gross_m2=wall, geometric_m3=volume)
    for key, top in default.items():
        value = number(r.get(key, top), key, low=0, positive=key == "air_volume_m3", high=top)
        if abs(value - top) > 1e-9:
            note = r.get("geometry_note")
            require(isinstance(note, str) and note.strip(), f"explain {key} in geometry_note")
        result[key] = value
    return result


def _parts(m):
    only(m, {"mode", "k_C", "components"}, "mass")
    if m.get("components") is None:
        return None
    parts, seen = [], set()
    require(isinstance(m["components"], list), "components must be a list")
    for row in m["components"]:
        only(row, ("id", "mass_kg", "cp_kJ_kgK", "alpha"), "mass component")
        key = row.get("id")
        require(isinstance(key, str) and key.strip() and key not in seen, "missing or duplicate material")
        seen.add(key)
        parts.append(dict(m_kg=row.get("mass_kg"), cp=row.get("cp_kJ_kgK"), alpha=row.get("alpha")))
    return parts


class Forcing(NamedTuple):
    it_kW: float
    T_out_C: float
    solar_W_m2: float
    available_kW: float


class State(NamedTuple):
    T_C: float
    Q_prev_kW: float


class Output(NamedTuple):
    T0_C: float
    T1_C: float
    set_C: float
    C_kJ_K: float
    Q_it_kW: float
    Q_env_kW: float
    Q_solar_kW: float
    Q_air_kW: float
    Q_light_kW: float
    Q_other_kW: float
    Q_load_kW: float
    Q_req_kW: float
    Q_cool_kW: float
    cop: float
    P_cool_kW: float
    P_pair_kW: float
    cap_kW: object
    in_band: bool
    carnot: float
    Q_short_kW: float
    capacity_limited: bool
    ramp_limited: bool
    cap_active: bool
    cap_missed: bool
    forced_jump: bool
    end_in_domain: bool
    residual_kJ: float


class Model:
    """Compile validated static parameters once. Trajectories hold their own State."""
    def __init__(self, cfg):
        require(isinstance(cfg, dict), "provide an explicit configuration")
        required(cfg, ("room", "plant", "control", "mass"), "config")
        require(cfg.get("formal", False) is False, "planning scenario only")
        r, p, c, m = (cfg[k] for k in ("room", "plant", "control", "mass"))
        room_fields = ("length_m width_m height_m wall_U_W_m2K roof_U_W_m2K solar_area_m2 "
                       "solar_effective_fraction ach_per_h light_W_m2 other_sensible_kW "
                       "it_heat_fraction rho_kg_m3 cp_kJ_kgK").split()
        only(r, room_fields + ["wall_exposed_m2", "roof_exposed_m2", "air_volume_m3",
                                "geometry_note", "adjacent", "solar_in_boundary",
                                "zone_id", "zone_shares"], "room")
        required(r, room_fields, "room")
        self.geometry = g = geometry(r)
        self.fraction = number(r["it_heat_fraction"], "it_heat_fraction", low=0, high=1)
        if "zone_shares" in r or "zone_id" in r:
            zone_shares(r.get("zone_shares"))
            require(r["zone_shares"].get(r.get("zone_id")) == self.fraction, "zone fraction mismatch")
        rho, cp, v = r["rho_kg_m3"], r["cp_kJ_kgK"], g["air_volume_m3"]
        self.env, self.air = conductances(g["wall_exposed_m2"], g["roof_exposed_m2"],
                                         r["wall_U_W_m2K"], r["roof_U_W_m2K"],
                                         v, r["ach_per_h"], rho, cp)
        self.adjacent = []
        require(isinstance(r.get("adjacent", []), list), "adjacent surfaces must be a list")
        ids = set()
        for j in r.get("adjacent", []):
            only(j, ("id", "U_W_m2K", "area_m2", "T_C"), "adjacent")
            key = j.get("id")
            require(isinstance(key, str) and key.strip() and key not in ids, "duplicate adjacent surface")
            ids.add(key)
            u = number(j.get("U_W_m2K"), "adjacent U", low=0)
            a = number(j.get("area_m2"), "adjacent area", low=0)
            adj = number(j.get("T_C"), "adjacent T")
            require(adj > -273.15, "invalid adjacent temperature")
            self.adjacent.append((u * a / 1000, adj))
        self.solar = (number(r["solar_area_m2"], "solar_area", low=0)
                      * number(r["solar_effective_fraction"], "solar fraction", low=0, high=1) / 1000)
        applied = r.get("solar_in_boundary", False)
        require(type(applied) is bool and not (applied and self.solar), "solar gain counted twice")
        self.light = g["floor_m2"] * number(r["light_W_m2"], "light", low=0) / 1000
        self.other = number(r["other_sensible_kW"], "other heat", low=0)
        parts = _parts(m)
        self.C = capacity(m.get("mode"), v, rho, cp, m.get("k_C"), parts)["C_kJ_K"]
        self.mass_mode = m["mode"]
        plant_keys = ("kind n_enabled q_rated_per_unit_kW p_rated_per_unit_kW t_in_rated_C "
                      "t_out_rated_C evap_gap_K cond_gap_K room_domain_C outside_domain_C "
                      "available_cooling_kW auxiliary_included part_load_factor").split()
        only(p, plant_keys, "plant")
        required(p, plant_keys, "plant")
        require(p["kind"] == "equivalent_air_cooled_DX_net_sensible_inclusive"
                and p["auxiliary_included"] is True, "require whole-system power and net sensible cooling")
        n = p["n_enabled"]
        require(type(n) is int and n >= 0, "n_enabled must be nonnegative integer")
        self.curve = calibrate(p["t_in_rated_C"], p["t_out_rated_C"], p["evap_gap_K"], p["cond_gap_K"],
                               p["q_rated_per_unit_kW"], p["p_rated_per_unit_kW"],
                               p["room_domain_C"], p["outside_domain_C"], p["part_load_factor"])
        self.nameplate = number(n * p["q_rated_per_unit_kW"], "enabled capacity")
        self.available = number(p["available_cooling_kW"], "available_cooling_kW", low=0, high=self.nameplate)
        control_keys = ("initial_C normal_target_C scenario_band_C restore_tau_s ramp_kWth_s q_initial "
                        "dt_s refine_dt_s recovery_tol_K recovery_tol_kWe hold_s").split()
        only(c, control_keys, "control")
        required(c, control_keys, "control")
        self.band = limits(c["scenario_band_C"], "scenario_band_C")
        lo, hi = self.curve.room_domain
        require(lo <= self.band[0] < self.band[1] <= hi, "control band outside model domain")
        self.initial = number(c["initial_C"], "initial_C", low=lo, high=hi)
        self.target = number(c["normal_target_C"], "normal_target_C", low=lo, high=hi)
        self.tau = number(c["restore_tau_s"], "restore_tau_s", positive=True)
        self.ramp = c["ramp_kWth_s"]
        if self.ramp is not None:
            number(self.ramp, "ramp_kWth_s", low=0)
        self.prev = c["q_initial"]
        if self.prev != "balanced":
            number(self.prev, "q_initial", low=0, high=self.nameplate)
        self.dt = number(c["dt_s"], "dt_s", positive=True)
        self.refine_dt = number(c["refine_dt_s"], "refine_dt_s", positive=True)
        # Monotonic explicit feedback, also bound passive heat transfer in saturation.
        transfer = self.env + self.air + fsum(x[0] for x in self.adjacent)
        self.max_dt = min(30.0, self.tau, self.C/transfer if transfer else self.tau)
        for name in ("dt_s", "refine_dt_s"):
            micro(c[name], name, zero=False)
            require(c[name] <= self.max_dt,
                    f"{name}: use an internal step <= {self.max_dt:g} s; step() accepts longer windows")
        self.tol_T = number(c["recovery_tol_K"], "recovery_tol_K", low=0)
        self.tol_P = number(c["recovery_tol_kWe"], "recovery_tol_kWe", low=0)
        self.hold = number(c["hold_s"], "hold_s", positive=True)
        micro(self.hold, "hold_s", zero=False)

    def forcing(self, data):
        only(data, ("it_kW", "T_out_C", "solar_W_m2", "available_kW"), "forcing")
        return Forcing(number(data.get("it_kW"), "it_kW", low=0),
                       number(data.get("T_out_C"), "T_out_C"),
                       number(data.get("solar_W_m2"), "solar_W_m2", low=0),
                       number(data.get("available_kW", self.available), "available_kW",
                              low=0, high=self.nameplate))

    def flows(self, t, f):
        delta = f.T_out_C - t
        wall = self.env * delta
        for ua, adj in self.adjacent:
            wall += ua * (adj - t)
        it, sun, air = self.fraction * f.it_kW, self.solar * f.solar_W_m2, self.air * delta
        load = it + wall + sun + air + self.light + self.other
        require(isfinite(load), "nonfinite heat load")
        return it, wall, sun, air, self.light, self.other, load

    def initial_state(self, f):
        q = self.prev
        if q == "balanced":
            q = max(0, min(f.available_kW, self.flows(self.initial, f)[-1]))
        return State(self.initial, q)

    def tick(self, state, f, target, cap, h, *, ramp_seconds=None):
        """One explicit time step, called on validated inputs by step() and simulate()."""
        number(h, "internal dt_s", positive=True, high=self.max_dt)
        t, previous = state
        ideal, eff = self.curve.at(t, f.T_out_C)
        flows = self.flows(t, f)
        load = flows[-1]
        req = load + self.C * (t - target) / self.tau
        require(isfinite(req), "nonfinite thermal request")
        # A new action may spend only unused slew time from the original control step.
        if ramp_seconds is not None:
            number(ramp_seconds, "remaining ramp time", low=0, high=h)
        q, p, forced, ramp, cap_active = _dispatch(req, f.available_kW, eff, previous, self.ramp,
                                                       h if ramp_seconds is None else ramp_seconds, cap)
        end = _end(t, load, q, h, self.C)
        lo, hi = self.band
        in_band = lo <= t <= hi and lo <= end <= hi
        domain = self.curve.room_domain
        return Output(t, end, target, self.C, *flows, req, q, eff, p, f.it_kW + p, cap,
                      in_band, ideal, max(0, load - q), req > f.available_kW + 1e-9, ramp, cap_active,
                      cap is not None and p > cap + 1e-6, forced, domain[0] <= end <= domain[1],
                      self.C * (end - t) - (load - q) * h)


    def limit_held(self, held, state, f, cap, h, budget):
        """A pure cap clips a held decision. No new temperature sample for COP or load."""
        q, p, _, _, active = _dispatch(held.Q_cool_kW, f.available_kW, held.cop,
                                      state.Q_prev_kW, self.ramp, budget, cap)
        t = state.T_C
        end = _end(t, held.Q_load_kW, q, h, self.C)
        lo, hi = self.band
        low, high = self.curve.room_domain
        return held._replace(T0_C=t, T1_C=end, Q_cool_kW=q, P_cool_kW=p, P_pair_kW=f.it_kW+p,
                             Q_short_kW=max(0., held.Q_load_kW-q), cap_kW=cap, cap_active=active,
                             cap_missed=p>cap+1e-6, in_band=lo<=min(t,end) and max(t,end)<=hi,
                             end_in_domain=low<=end<=high,
                             residual_kJ=self.C*(end-t)-(held.Q_load_kW-q)*h)


def compile_model(config):
    return config if isinstance(config, Model) else Model(config)


def steady(inputs, config):
    """inputs = {it_kW, T_out_C, solar_W_m2, T_C[, available_kW]}."""
    model = compile_model(config)
    data = dict(inputs)
    t = number(data.pop("T_C", None), "T_C")
    f = model.forcing(data)
    ideal, eff = model.curve.at(t, f.T_out_C)
    flows = model.flows(t, f)
    load = flows[-1]
    q = plant(load, f.available_kW, eff)
    return dict(zip(Output._fields[4:11], flows), eta=model.curve.eta, carnot=ideal, cop=eff,
                required_kW=max(load, 0), available_kW=f.available_kW, Q_cool_kW=q["Qcool_kW"],
                unmet_kW=q["unmet_kW"], heating_need_kW=max(-load, 0), P_cool_kW=q["Pcool_kW"],
                maintainable=0 <= load <= f.available_kW, P_pair_kW=f.it_kW + q["Pcool_kW"],
                formal=False)


def step(state, inputs, action, dt_s, config):
    """Advance a constant-input window in protected substeps. Pass next_state, never a mean."""
    model = compile_model(config)
    f = model.forcing(inputs)
    only(action, ("set_C", "cap_kW"), "action")
    target = number(action.get("set_C", model.target), "set_C",
                    low=model.curve.room_domain[0], high=model.curve.room_domain[1])
    cap = action.get("cap_kW")
    if cap is not None:
        number(cap, "cap_kW", low=0)
    if state is None:
        st = model.initial_state(f)
    else:
        only(state, ("T_C", "Q_prev_kW"), "state")
        st = State(number(state.get("T_C"), "T_C"),
                   number(state.get("Q_prev_kW"), "Q_prev_kW", low=0, high=model.nameplate))
    horizon = micro(number(dt_s, "dt_s", positive=True), "dt_s", zero=False)
    interval = micro(model.dt, "internal dt_s", zero=False)
    elapsed, parts = 0, []
    first = dict(first_out_of_band_s=None, first_cap_miss_s=None, first_jump_s=None,
                 first_capacity_limit_s=None, first_ramp_limit_s=None, first_domain_exit_s=None)
    while elapsed < horizon:
        inc = min(horizon - elapsed, interval)
        row = model.tick(st, f, target, cap, inc / SECOND)
        parts.append((inc, row))
        for tag, flag in (("cap_miss", row.cap_missed), ("jump", row.forced_jump),
                          ("capacity_limit", row.capacity_limited), ("ramp_limit", row.ramp_limited)):
            key = "first_" + tag + "_s"
            if flag and first[key] is None:
                first[key] = elapsed/SECOND
        if not row.in_band and first["first_out_of_band_s"] is None:
            inside = model.band[0] <= row.T0_C <= model.band[1]
            first["first_out_of_band_s"] = (elapsed + (inc if inside else 0))/SECOND
        elapsed += inc
        st = State(row.T1_C, row.Q_cool_kW)
        if not row.end_in_domain:
            first["first_domain_exit_s"] = elapsed/SECOND
            break
    ok = row.end_in_domain and elapsed == horizon
    out = row._asdict()
    out["T0_C"] = parts[0][1].T0_C
    if len(parts) > 1:
        for k in (*Output._fields[4:13], "P_cool_kW", "P_pair_kW", "Q_short_kW", "cop", "carnot"):
            out[k] = fsum(getattr(x,k)*us for us,x in parts)/elapsed
        for k in ("capacity_limited", "ramp_limited", "cap_active", "cap_missed", "forced_jump"):
            out[k] = any(getattr(x,k) for _,x in parts)
        out["in_band"] = all(x.in_band for _,x in parts)
        out["residual_kJ"] = fsum(x.residual_kJ for _,x in parts)
    ec, ep = (out[k]*elapsed/(SECOND*3600) for k in ("P_cool_kW","P_pair_kW"))
    return dict(out, **first, next_state=st._asdict(), substeps=len(parts), valid_s=elapsed/SECOND,
                period_s=horizon/SECOND, complete=ok, status="ok" if ok else "invalid",
                reason="" if ok else "first end outside COP domain", formal=False,
                T_min_C=min(out["T0_C"], min(x.T1_C for _,x in parts)),
                T_max_C=max(out["T0_C"], max(x.T1_C for _,x in parts)),
                peak_step_cool_kW=max(x.P_cool_kW for _,x in parts),
                last_P_cool_kW=row.P_cool_kW, last_Q_cool_kW=row.Q_cool_kW,
                known_cool_kWh=ec, known_pair_kWh=ep, E_cool_kWh=ec if ok else None,
                E_pair_kWh=ep if ok else None, Q_removed_kWhth=out["Q_cool_kW"]*elapsed/(SECOND*3600))
