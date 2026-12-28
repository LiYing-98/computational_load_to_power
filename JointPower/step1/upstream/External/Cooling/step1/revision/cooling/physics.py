"""Air-cooled DX, SI units with kW, kJ, kg, s and deg C. No I/O or hidden curve fits."""
from math import fsum, isfinite
from typing import NamedTuple


def require(ok, why):
    if not ok:
        raise ValueError(why)


def number(value, name, *, positive=False, low=None, high=None):
    try:
        valid = type(value) in (float, int) and isfinite(value)
    except OverflowError:
        valid = False
    require(valid, f"{name}: expected a finite number")
    if positive:
        require(value > 0, f"{name}: must be positive")
    if low is not None:
        require(value >= low, f"{name}: below {low}")
    if high is not None:
        require(value <= high, f"{name}: above {high}")
    return value


def limits(pair, name):
    require(isinstance(pair, (list, tuple)) and len(pair) == 2, f"{name}: two limits required")
    lo, hi = (number(v, name) for v in pair)
    require(-273.15 < lo < hi, f"{name}: invalid temperature range")
    return lo, hi


def only(mapping, allowed, label):
    require(isinstance(mapping, dict), f"{label}: expected object")
    for key in mapping:
        require(key in allowed, f"{label}: unknown field {key}")


def required(mapping, names, label):
    for k in names:
        require(k in mapping, f"{label}: missing {k}")


def _ideal(room, outside, evap_gap, cond_gap, inside_domain, outside_domain):
    require(inside_domain[0] <= room <= inside_domain[1], "indoor temperature outside COP domain")
    require(outside_domain[0] <= outside <= outside_domain[1], "outdoor temperature outside COP domain")
    te, tc = room - evap_gap, outside + cond_gap
    require(te > -273.15 and tc > -273.15, "nonpositive absolute cycle temperature")
    require(tc > te, "nonpositive temperature lift")
    ideal = (273.15 + te) / (tc - te)
    require(isfinite(ideal) and ideal > 0, "invalid reversible COP")
    return ideal


class Cycle(NamedTuple):
    eta: float
    dTe: float
    dTc: float
    room_domain: tuple
    outside_domain: tuple
    plf: float

    def at(self, room, outside):
        ideal = _ideal(room, outside, self.dTe, self.dTc, self.room_domain, self.outside_domain)
        actual = self.eta * ideal * self.plf
        require(0 < actual <= ideal, "COP exceeds reversible limit")
        return ideal, actual


def calibrate(Tin_r_C, Tout_r_C, dTe_K, dTc_K, Qr_kW, Pr_kW,
              room_domain_C=(20, 30), outside_domain_C=(15, 45), part_load_factor=1.0):
    indoor = limits(room_domain_C, "room_domain_C")
    outdoor = limits(outside_domain_C, "outside_domain_C")
    for k, v in (("Qr_kW", Qr_kW), ("Pr_kW", Pr_kW), ("dTe_K", dTe_K), ("dTc_K", dTc_K)):
        number(v, k, positive=True)
    number(Tin_r_C, "Tin_r_C")
    number(Tout_r_C, "Tout_r_C")
    number(part_load_factor, "part_load_factor", positive=True)
    require(part_load_factor == 1.0, "Step 1 has no validated part-load curve, use factor 1")
    ideal = _ideal(Tin_r_C, Tout_r_C, dTe_K, dTc_K, indoor, outdoor)
    eta = (Qr_kW / Pr_kW) / ideal
    require(0 < eta <= 1, "rated efficiency outside (0, 1]")
    return Cycle(eta, dTe_K, dTc_K, indoor, outdoor, part_load_factor)


def cop(Tin_C, Tout_C, **rating):
    curve = calibrate(**rating)
    ideal, actual = curve.at(number(Tin_C, "Tin_C"), number(Tout_C, "Tout_C"))
    return dict(eta=curve.eta, carnot=ideal, cop=actual)


def conductances(A_wall_m2, A_roof_m2, U_wall, U_roof, V_m3, ach_h, rho, cp):
    for k, value in (("V_m3", V_m3), ("rho", rho), ("cp", cp)):
        number(value, k, positive=True)
    for k, value in (("U_wall", U_wall), ("U_roof", U_roof), ("A_wall_m2", A_wall_m2),
                     ("A_roof_m2", A_roof_m2), ("ach_h", ach_h)):
        number(value, k, low=0)
    env = (A_wall_m2 * U_wall + A_roof_m2 * U_roof) / 1000
    air = rho * cp * ach_h * V_m3 / 3600
    return number(env, "UA"), number(air, "fresh air conductance")


def heat(Tin_C, Tout_C, **data):
    env, air = conductances(**data)
    delta = number(Tout_C, "Tout_C") - number(Tin_C, "Tin_C")
    return dict(Qenv_kW=env * delta, Qfresh_kW=air * delta)


def capacity(mode, V_m3, rho, cp, kC=None, parts=None):
    """Mutually exclusive effective capacitance models."""
    for k, value in (("V_m3", V_m3), ("rho", rho), ("cp", cp)):
        number(value, k, positive=True)
    air = rho * V_m3 * cp
    if mode == "C0":
        require(kC is None and parts is None, "C0 excludes multiplier and solids")
        total = air
    elif mode == "C1":
        require(parts is None, "C1 excludes solids")
        total = air * number(kC, "kC", low=1)
    elif mode == "C2":
        require(kC is None and isinstance(parts, list) and parts, "C2 requires only solid parts")
        contributions = []
        for p in parts:
            only(p, ("m_kg", "cp", "alpha"), "solid")
            contributions.append(number(p.get("m_kg"), "mass_kg", low=0)
                                 * number(p.get("cp"), "material cp", positive=True)
                                 * number(p.get("alpha"), "alpha", low=0, high=1))
        total = air + fsum(contributions)
    else:
        raise ValueError("unregistered mass mode")
    return dict(C_kJ_K=number(total, "C_kJ_K", positive=True))


def _end(t, load, cool, h, mass):
    final = t + (load - cool) * h / mass
    require(isfinite(final), "invalid thermal state")
    return final


def advance(Tin_C, Tmin_C, Tmax_C, C_kJ_K, Qload_kW, Qcool_kW, dt_s):
    lo, hi = limits((Tmin_C, Tmax_C), "band")
    t = _end(number(Tin_C, "Tin_C"), number(Qload_kW, "Qload_kW"),
             number(Qcool_kW, "Qcool_kW", low=0), number(dt_s, "dt_s", positive=True),
             number(C_kJ_K, "C_kJ_K", positive=True))
    return dict(Tnext_C=t, violated=not lo <= t <= hi)


def _dispatch(req, available, performance, previous, ramp, h, cap):
    """Return actual heat removal and power. Capacity outranks ramp, then power cap."""
    if ramp is None:
        lower, upper = 0.0, available
    else:
        lower = max(0.0, previous - ramp * h)
        upper = min(available, previous + ramp * h)
    forced = lower > upper
    if forced:
        lower = upper = available
    physical = max(lower, min(upper, req))
    q = physical if cap is None else max(lower, min(cap * performance, physical))
    p = q / performance
    require(isfinite(q) and isfinite(p), "nonfinite cooling output")
    return q, p, forced, abs(physical - min(available, max(0, req))) > 1e-9, q < physical - 1e-9


def plant(Qreq_kW, Qavail_kW, cop):
    q, p, *_ = _dispatch(number(Qreq_kW, "Qreq_kW"), number(Qavail_kW, "Qavail_kW", low=0),
                         number(cop, "cop", positive=True), 0, None, 1, None)
    return dict(Qcool_kW=q, Pcool_kW=p, unmet_kW=max(0.0, Qreq_kW - q))


def aggregate(rows):
    energy, times = [], []
    for row in rows:
        require(isinstance(row, (list, tuple)) and len(row) == 2, "need power and duration")
        p, dt = number(row[0], "power", low=0), number(row[1], "duration", positive=True)
        times.append(dt)
        energy.append(number(p * dt, "integrated energy"))
    require(bool(times), "no windows")
    integral = fsum(energy)
    return dict(mean_kW=integral / fsum(times), energy_kWh=integral / 3600)
