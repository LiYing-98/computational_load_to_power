"""Compare JSON exported from the local implementation against independent hand checks."""
from pathlib import Path
from argparse import ArgumentParser
import json
import math
import sys

def reference():
    return {
        "steady_DX":{"mode":"DX","Q_load_kW":517.035,"Q_act_kW":517.035,"COP":4,"P_cool_kW":129.25875},
        "steady_FC":{"mode":"FC","Q_load_kW":463.71,"Q_act_kW":463.71,"COP":51,"P_cool_kW":463.71/51},
        "idle_step":{"Q_load_kW":-21.03,"Q_req_kW":0,"Q_act_kW":0,"P_cool_kW":0,"T1_C":24-21.03*5/30150},
        "physical_slope":{"a_per_K":1.4698125},
        "selector_fixed":{"modes":["DX","FC","FC","DX","DX"]},
        "selector_capacity":{"modes":["DX","FC","FC","FC","DX"]},
        "no_fallback":{"Q_FC_max_kW":600,"complete":False,"P_cool_kW":None},
        "load_step":{"modes":["FC","FC","FC","DX","DX","FC"]},
        "single_valid":{"mode":"FC","protection":True}
    }

def errors(expected, actual, key="root"):
    if isinstance(expected,dict):
        if not isinstance(actual,dict):
            yield key+" must be an object"
            return
        for k,v in expected.items():
            if k not in actual:
                yield key+"."+k+" missing"
            else:
                yield from errors(v,actual[k],key+"."+k)
    elif isinstance(expected,list):
        if not isinstance(actual,list) or len(expected)!=len(actual):
            yield key+" unexpected list type or length"
            return
        for i,(expect,value) in enumerate(zip(expected,actual)):
            yield from errors(expect,value,key+"["+str(i)+"]")
    elif type(expected) in (int,float):
        if (type(actual) not in (int,float) or not math.isfinite(actual) or
            not math.isclose(actual,expected,rel_tol=1e-9,abs_tol=1e-6)):
            yield f"{key} expected {expected!r}, got {actual!r}"
    elif type(actual) != type(expected) or actual!=expected:
        yield f"{key} expected {expected!r}, got {actual!r}"

def main():
    ap=ArgumentParser(description=__doc__)
    ap.add_argument("actual",type=Path,help="actual JSON from independently executed local model")
    args=ap.parse_args()
    data=json.loads(args.actual.read_text(encoding="utf-8-sig"))
    errors_found=list(errors(reference(),data))
    for message in errors_found:
        print(message,file=sys.stderr)
    if errors_found:
        print(f"FAIL: {len(errors_found)} differences",file=sys.stderr)
        return 1
    print(f"PASS: {len(reference())} local probe groups only. No annual or physical validation implied.")
    return 0

if __name__=="__main__":
    sys.exit(main())
