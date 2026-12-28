"""Normal-operation terminal auxiliary demand. Standalone Python 3.10+."""
from datetime import datetime, timedelta, timezone
from fractions import Fraction
import math
import re

__version__ = "1.0.0"
_STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                    r"(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])")


def _check(name, x):
    if x is None:
        return
    if type(x) not in (int, float):
        raise TypeError(f"{name}: require built-in int or float, excluding bool")
    try:
        if not math.isfinite(x) or x < 0:
            raise ValueError(f"{name}: require a finite nonnegative number")
    except OverflowError as exc:
        raise ValueError(f"{name}: outside finite float range") from exc
    if name == "area_m2" and x == 0:
        raise ValueError("area_m2: commissioned area must be positive")


def _convert(name, x):
    # Apply scale factors before converting to float to avoid intermediate overflow.
    try:
        y = float(x)
    except OverflowError as exc:
        raise ValueError(f"{name}: result outside finite float range") from exc
    if not math.isfinite(y) or (y == 0 and x != 0):
        raise ValueError(f"{name}: result cannot be represented")
    return y


def point(*, fixed_kW=None, area_m2=None, q_W_m2=None) -> dict:
    """Return one constant AC load in kW. Never supply an implicit area factor."""
    _check("fixed_kW", fixed_kW)
    _check("area_m2", area_m2)
    _check("q_W_m2", q_W_m2)
    if fixed_kW is not None:
        return dict(mode="fixed", status="complete", other_aux_kW=fixed_kW)
    if area_m2 is not None and q_W_m2 is not None:
        gross_w = Fraction(str(area_m2)) * Fraction(str(q_W_m2))
        power = _convert("area_m2 * q_W_m2 / 1000", gross_w / 1000)
        return dict(mode="area", status="complete", other_aux_kW=power)
    gaps = [name for name, v in (("area_m2", area_m2), ("q_W_m2", q_W_m2)) if v is None]
    return dict(mode="unknown", status="partial", other_aux_kW=None,
                missing_for_area=gaps, alternative="fixed_kW")


def _end(row, j, previous_end):
    label = f"windows[{j}]"
    if not isinstance(row, dict) or row.keys() != {"start", "duration_s"}:
        raise ValueError(f"{label}: expected exactly start and duration_s")
    start, seconds = row["start"], row["duration_s"]
    if type(seconds) is not int or seconds <= 0:
        raise ValueError(f"{label}.duration_s: expected positive integer seconds")
    if not isinstance(start, str) or not _STAMP.fullmatch(start):
        raise ValueError(f"{label}.start: require full seconds and Z or signed HH:MM")
    try:
        t = datetime.fromisoformat(start.replace("Z", "+00:00")).astimezone(timezone.utc)
        end = t + timedelta(seconds=seconds)
    except (ValueError, OverflowError) as exc:
        raise ValueError(f"{label}.start or duration_s: invalid date or range") from exc
    if previous_end is not None and t != previous_end:
        raise ValueError(f"{label}.start: discontinuity, expected {previous_end.isoformat()}")
    return end


def series(windows, *, fixed_kW=None, area_m2=None, q_W_m2=None) -> dict:
    """Use one point over contiguous windows. Integrate average power over real seconds."""
    config = dict(fixed_kW=fixed_kW, area_m2=area_m2, q_W_m2=q_W_m2)
    p = point(**config)
    if not isinstance(windows, list) or not windows:
        raise ValueError("windows: require a nonempty list")
    power = p["other_aux_kW"]
    per_second = None if power is None else Fraction(str(power)) / 3600

    def energy(duration):
        return None if per_second is None else _convert("other_aux_kWh", per_second * duration)

    rows, end, elapsed = [], None, 0
    for j, row in enumerate(windows):
        end = _end(row, j, end)
        seconds = row["duration_s"]
        elapsed += seconds
        rows.append(dict(row, mode=p["mode"], status=p["status"], other_aux_kW=power,
                         other_aux_kWh=energy(seconds)))
    return dict(rows=rows, summary=dict(p, duration_s=elapsed, other_aux_kWh=energy(elapsed)))
