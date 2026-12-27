"""Read-only API probe. Use a dedicated interpreter to prevent stale module imports."""
from pathlib import Path
import hashlib
import json
import os
import sys

base = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(base/'src'))
import common
import planner

assert __debug__ and not os.getenv('STEP5_OUT')
assert common.S == base
paths = {'planner': Path(planner.__file__), 'common': Path(common.__file__),
         'candidates': getattr(planner, 'PARAMETERS', common.O/'registry/candidates.csv')}
for name, path in paths.items():
    assert path.resolve() == base/('registry/candidates.csv' if name == 'candidates' else 'src/'+name+'.py')

def evaluate(q):
    before = common.stamp(q)
    result = planner.call(q)
    exc = None
    try:
        if 'plan' in q:
            direct = planner.plan_cpu(q['plan'], fixture_parameters=q.get('fixture_parameters'))
            assert common.stamp(result) == common.stamp(direct)
        else:
            direct = planner.packing(q['packing'])
            assert result['status'] == 'allocation_required' and common.stamp(direct) == common.stamp(result['cases'])
    except (TypeError, ValueError, OverflowError) as error:
        exc = dict(type=type(error).__name__, message=str(error))
        assert result == dict(status='reject', error=str(error))
    assert common.stamp(q) == before
    return dict(response=result, direct='plan_cpu' if 'plan' in q else 'packing', exception=exc)

out = [evaluate(q) for q in json.load(sys.stdin)]
print(json.dumps(dict(paths={k:dict(path=str(v),sha256=hashlib.sha256(v.read_bytes()).hexdigest())
                             for k,v in paths.items()}, results=out), allow_nan=False))
