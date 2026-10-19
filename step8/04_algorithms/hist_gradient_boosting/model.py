"""Delegates to the shared fold-local pipeline; no local data copy."""
from step8.scripts.engine import build_pipeline

def build_model(parameters, level_spec, controls=None):
    return build_pipeline('HistGradientBoosting', parameters, level_spec, controls)
