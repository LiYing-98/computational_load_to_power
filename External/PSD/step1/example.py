"""Synthetic terminal inputs in kW, same site and window, no external losses."""
import json

import psd


def examples():
    base = dict(it_kW=950, cooling_kW=180, other_aux_kW=16)
    rows = [dict(base, start="2026-01-01T14:00:00+08:00", duration_s=900),
            dict(base, start="2026-01-01T14:15:00+08:00", duration_s=300, other_aux_kW=None)]
    return {"single_point": psd.point(**base),
            "override": psd.point(**base, eta_IT=0.97, eta_nonIT=0.99),
            "windows": psd.series(rows)}


if __name__ == "__main__":
    print(json.dumps(examples(), indent=2, allow_nan=False))
