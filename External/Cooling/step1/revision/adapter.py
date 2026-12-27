"""Stateless component dispatch to the offline DX model."""
from pathlib import Path
import cooling

if Path(cooling.__file__).resolve().parent != Path(__file__).resolve().parent/"cooling":
    raise ImportError("isolate the revision root; another cooling package has been loaded")
from cooling.physics import advance, aggregate, capacity, cop, heat, plant

COMPONENTS = {f.__name__: f for f in (cop, heat, capacity, advance, plant, aggregate)}


def probe(kind, inputs):
    if kind not in COMPONENTS:
        raise ValueError("unknown component")
    return COMPONENTS[kind](**inputs)
