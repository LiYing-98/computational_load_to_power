"""Stateless component dispatch to the offline DX model."""
from cooling.physics import advance, aggregate, capacity, cop, heat, plant

COMPONENTS = {f.__name__: f for f in (cop, heat, capacity, advance, plant, aggregate)}


def probe(kind, inputs):
    if kind not in COMPONENTS:
        raise ValueError("unknown component")
    return COMPONENTS[kind](**inputs)
