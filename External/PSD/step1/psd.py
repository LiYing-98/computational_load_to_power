"""Two-path AC supply, device terminals to upstream active power. Python 3.10+."""
import math
import re
from datetime import datetime, timedelta, timezone

__version__ = "1.0.0"
_LOADS = ("it_kW", "cooling_kW", "other_aux_kW")
_LOSSES = ("it_supply_loss_kW", "cooling_supply_loss_kW", "aux_supply_loss_kW")
_KEYS = {"start", "duration_s", *_LOADS}
_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                   r"(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])")


def _number(name, x):
    if type(x) not in (int, float):
        raise TypeError(f"{name}: expected int or float, excluding bool")
    try:
        if math.isfinite(x) and x >= 0:
            return x
    except OverflowError:
        pass
    raise ValueError(f"{name}: expected finite non-negative value within float range")


def _rate(name, x):
    if not 0 < _number(name, x) <= 1:
        raise ValueError(f"{name}: require 0 < efficiency <= 1")
    return x


def _total(name, terms):
    try:
        return _number(name, math.fsum(terms))
    except OverflowError as exc:
        raise ValueError(f"{name}: sum exceeds float range") from exc


def point(it_kW, cooling_kW, other_aux_kW, *, eta_IT=0.95, eta_nonIT=0.98) -> dict:
    """Return inlet and included losses (kW). None marks an unknown terminal."""
    u = _rate("eta_IT", eta_IT)
    v = _rate("eta_nonIT", eta_nonIT)
    missing, net, inlet, parts = [], [], [], {}
    loads = (it_kW, cooling_kW, other_aux_kW)
    for name, key, value, rate in zip(_LOADS, _LOSSES, loads, (u, v, v)):
        if value is None:
            missing.append(name)
            parts[key] = None
            continue
        demand = _number(name, value)
        gross = _number(name + " / efficiency", demand / rate)
        net.append(demand)
        inlet.append(gross)
        parts[key] = gross * (1 - rate)
    known = _total("known_center_kW", inlet) if net else None
    loss = _total("known_supply_loss_kW", (x for x in parts.values() if x is not None)) if net else None
    return dict(parts, status="partial" if missing else "complete", missing_fields=missing,
                known_center_kW=known, known_supply_loss_kW=loss,
                center_kW=None if missing else known,
                supply_loss_kW=None if missing else loss,
                supply_efficiency=math.fsum(net) / known if not missing and known else None)


def _window(row, previous_end):
    if not isinstance(row, dict):
        raise TypeError("row: expected a dict")
    if row.keys() != _KEYS:
        raise ValueError(f"fields missing={_KEYS - row.keys()}, extra={row.keys() - _KEYS}")
    seconds, stamp = row["duration_s"], row["start"]
    if type(seconds) is not int or seconds <= 0:
        raise ValueError("duration_s: expected positive integer seconds")
    if not isinstance(stamp, str) or not _TIME.fullmatch(stamp):
        raise ValueError("start: require ISO second precision and UTC offset")
    try:
        start = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(timezone.utc)
        end = start + timedelta(seconds=seconds)
    except (ValueError, OverflowError) as exc:
        raise ValueError("start or duration_s: invalid date or window outside datetime range") from exc
    if previous_end is not None and start != previous_end:
        raise ValueError("start: non-contiguous timeline, expected " + previous_end.isoformat())
    return end


def series(rows, *, eta_IT=0.95, eta_nonIT=0.98) -> dict:
    """Integrate contiguous window averages. Coverage counts complete windows only."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("rows: expected a non-empty list")
    output, delivered = [], []
    end = None
    covered = elapsed = 0
    for i, row in enumerate(rows):
        try:
            end = _window(row, end)
            p = point(*(row[k] for k in _LOADS), eta_IT=eta_IT, eta_nonIT=eta_nonIT)
            seconds = row["duration_s"]
            elapsed += seconds
            energy = loss = None
            if p["status"] == "complete":
                covered += seconds
                hours = seconds / 3600
                energy = _number("center_kWh", p["center_kW"] * hours)
                loss = _number("supply_loss_kWh", p["supply_loss_kW"] * hours)
                delivered.append(math.fsum(row[k] for k in _LOADS) * hours)
            output.append(dict(row, **p, center_kWh=energy, supply_loss_kWh=loss))
        except (TypeError, ValueError) as exc:
            raise type(exc)(f"rows[{i}].{exc}") from exc

    def subtotal(field):
        return _total(field, (w[field] for w in output if w[field] is not None)) if delivered else None

    gross = subtotal("center_kWh")
    losses = subtotal("supply_loss_kWh")
    full = covered == elapsed
    summary = dict(status="complete" if full else "partial", row_count=len(rows),
                   complete_windows=len(delivered), duration_s=elapsed, covered_duration_s=covered,
                   complete_center_kWh=gross, complete_supply_loss_kWh=losses,
                   center_kWh=gross if full else None, supply_loss_kWh=losses if full else None,
                   supply_efficiency=math.fsum(delivered) / gross if full and gross else None)
    return {"rows": output, "summary": summary}
