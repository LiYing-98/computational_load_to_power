"""Usage: python -B prototype/run.py path/to/request.json (or - for stdin)."""
from accounting import compute,metered,plain,Invalid,need
from planning import calculate
from pathlib import Path
import json,sys,subprocess,math
def loads(data):
    def obj(pairs):
        need(len(dict(pairs))==len(pairs),'duplicate JSON field')
        return dict(pairs)
    def finite(x):
        y=float(x)
        need(math.isfinite(y),'non-finite input')
        return y
    return json.loads(data,object_pairs_hook=obj,parse_constant=finite,parse_float=finite)
def dispatch(x):
    if type(x)==dict and 'op'in x:
        return metered(x) if x['op']=='meter_check' else compute(x)
    return plain(calculate(x))
def cli(file):
    try:
        raw=sys.stdin.buffer.read() if file=='-'else Path(file).read_bytes()
        result=dispatch(loads(raw))
        print(json.dumps(result,ensure_ascii=True,indent=2,allow_nan=False))
        return 0
    except (ValueError,TypeError,ArithmeticError,KeyError,IndexError,RecursionError)as exc:
        print(json.dumps(dict(status='reject',approved=False,reasons=[str(exc)]),ensure_ascii=True));return 0
    except (OSError,subprocess.SubprocessError)as exc:
        print(json.dumps(dict(status='input_or_runtime_error',approved=False,error=type(exc).__name__)));return 2
if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit(__doc__)
    sys.exit(cli(sys.argv[1]))
