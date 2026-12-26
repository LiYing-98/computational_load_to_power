"""Aggregate-only API when a startup deficit is known but its duration is missing."""
from math import isfinite
def correct_once(*,body_W,loss_Wh,window_s,covered_s,contains_whole_start,already_applied=False):
    """One domain only. Returns (average W, kWh) or rejects unsupported allocation.
    Caller must independently establish containment. Never creates event timings.
    """
    if not all(isfinite(x) for x in (body_W,loss_Wh,window_s,covered_s)) or min(body_W,loss_Wh)<0 or window_s<=0:
        raise ValueError("invalid measurement or energy")
    if already_applied or contains_whole_start is not True:
        raise ValueError("requires exactly one fully contained startup")
    if abs(covered_s-window_s)>1e-8:
        raise ValueError("incomplete observation")
    joules=body_W*window_s-3600*loss_Wh
    if joules<0:
        raise ValueError("negative aggregate energy")
    return joules/window_s,joules/3600000
