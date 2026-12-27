"""Offline revision. Call with a JSON path or - for stdin. One object out, no state changes."""
import json,sys,subprocess
from decimal import Decimal
from pathlib import Path
from accounting import compute,metered,plain,need
from planning import calculate
from history import describe
def loads(raw):
    def unique(seq):
        need(len(dict(seq))==len(seq),'duplicate JSON field')
        return dict(seq)
    def decimal(s):
        n=Decimal(s)
        need(n.is_finite(),'non-finite input')
        need(len(n.as_tuple().digits)<=180 and abs(n.as_tuple().exponent)<=240,'unsupported input precision')
        return n
    return json.loads(raw,object_pairs_hook=unique,parse_float=decimal,parse_constant=decimal)
def dispatch(q):
    if type(q)==dict and 'op'in q:
        result=metered(q) if q['op']=='meter_check'else compute(q)
    else:result=calculate(q)
    return plain(describe(q,result))
def cli(file):
    try:
        raw=sys.stdin.buffer.read()if file=='-'else Path(file).read_bytes()
        print(json.dumps(dispatch(loads(raw)),ensure_ascii=True,allow_nan=False,indent=2));return 0
    except (ValueError,TypeError,ArithmeticError,KeyError,IndexError,RecursionError)as exc:
        print(json.dumps(dict(status='reject',approved=False,reasons=[str(exc)]),ensure_ascii=True));return 0
    except (OSError,subprocess.SubprocessError)as exc:
        print(json.dumps(dict(status='input_or_runtime_error',approved=False,error=type(exc).__name__)));return 2
if __name__=='__main__':
    if len(sys.argv)!=2:
        print(json.dumps(dict(status='input_or_runtime_error',approved=False,error='one JSON path or - required')));sys.exit(2)
    sys.exit(cli(sys.argv[1]))
