"""Two additional necessary relations on supplied standard inputs; no inferred replacements."""
from fractions import Fraction
from math import isclose, isfinite, ulp

from step8.revision.validation import TOKENS, check, validate as original_validate
from step8.scripts.features import PHYSICS_COLUMNS

# NumPy's linear quantiles in step3/scripts/build_effective_workload.py
QUANTILES = (Fraction(1,2), Fraction(9,10), Fraction(19,20))


def endpoint_quantiles(row):
    """At exact maximum population variance every observation is an endpoint.

    With a fraction a at lo and N observations, linear interpolation at rank
    p*(N-1) has upper endpoint weight clip((p-a)*N+1-p, 0, 1).
    N must be a positive multiple of the reduced denominator of a. The
    per-multiple increment is either zero or at least 1/p.denominator in
    absolute value, so after 20 multiples all three quantiles are constant.
    This includes N=2, where P90 and P95 need not equal the upper endpoint.
    """
    lo, hi, mu, std = (Fraction(float(row[TOKENS+k])) for k in ('min','max','mean','std'))
    # Exact test on the supplied numbers. Approximate saturation cannot
    # establish endpoint support, even when the variance gap is very small.
    if lo == hi or std*std != (hi-mu)*(mu-lo):
        return
    lower = (hi-mu)/(hi-lo)
    actual = [float(row[TOKENS+k]) for k in ('p50','p90','p95')]
    for multiple in range(1, max(p.denominator for p in QUANTILES)+1):
        n = multiple * lower.denominator
        expected = [float(lo + (hi-lo)*min(1, max(0, (p-lower)*n + 1-p))) for p in QUANTILES]
        if all(isclose(x,y,rel_tol=1e-10,abs_tol=1e-12) for x,y in zip(actual,expected,strict=True)):
            return
    raise ValueError('linear quantiles contradict exact endpoint-only population variance')


def expert_product(row):
    """Recover only the integer product, not its individually unobserved factors."""
    moe = float(row['x_model_moe_layer_count'])
    if not moe:
        return  # The frozen validator already checks a purely dense MLP.
    gate = 3 if row['x_model_mlp_structure'] == 'gated' else 2
    unit = 2 * gate * float(row['x_model_hidden_size'])
    dense = unit * float(row['x_model_dense_layer_count']) * float(row['x_model_intermediate_size'])
    mlp = float(row[PHYSICS_COLUMNS[2]]) / float(row[TOKENS+'mean'])
    scale = unit * moe
    product = (mlp-dense)/scale
    check(isfinite(product), 'nonfinite routed expert product')
    # Allow floating round-off of the dense subtraction and request-to-token
    # conversion. Do not let tolerance grow to a whole expert unit.
    tolerance = min(.125, 16*(ulp(mlp)+ulp(dense))/scale + 8*ulp(product))
    check(round(product) >= 1 and abs(product-round(product)) <= tolerance,
          'routed expert width times active count must be a positive integer after subtracting dense FLOP')


def validate(frame, spec):
    original_validate(frame, spec)
    if TOKENS+'std' not in spec['columns']:
        return
    for row in frame[spec['columns']].to_dict('records'):
        endpoint_quantiles(row)
        if PHYSICS_COLUMNS[2] in row:
            expert_product(row)
