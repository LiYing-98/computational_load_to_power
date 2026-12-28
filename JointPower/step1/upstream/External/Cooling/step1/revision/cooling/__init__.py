"""External Cooling Step 1. Planning scenarios, not field controls."""
from .model import Model, steady, step, zone_shares
from .physics import advance, aggregate, capacity, cop, heat, plant
from .inputs import align, declared_total, load_csv, load_json
from .engine import Policy, simulate, paired, prepare, integrate, summarize, windows, observations
from .flex import evaluate_flex, replay, envelope, metrics, candidate

__version__ = "1.0.2"

from .continuous import fixed_pair, fixed_run, response_metrics
