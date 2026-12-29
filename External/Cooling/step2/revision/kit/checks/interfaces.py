"""Check a JSON export of real calls. See interfaces.md. No simulator imports."""
import json,math,sys
from pathlib import Path
from copy import deepcopy
F={"P_cool_kW":0.0,"Q_cool_kW":0.0,"T1_C":24.08574378109453}
A={"T0_C":24.25,"P_cool_kW":43.132638800407726,"T1_C":24.30683893034826}
expected={
    "normal":{"P_cool_kW":129.25875,"T1_C":24},
    "step_off":F,"weather_off":F,"action_off":F,"both_off":F,"state_explicit":A,"site_seed":A,
    "thermal_conflict":None,"control900":None,"refine900":None,
    "window900":{"P_cool_kW":140.01881683490743,"T1_C":24.009524911335127},
    "second":{"hour_s":1682.456138757666,"direct_s":1682.456138757666,
              "quarter_s":782.4561387576658,"year_relative_s":1682.456138757666},
    "third":{"hour_s":2334.0953454068203,"direct_s":2334.0953454068203,
             "quarter_s":534.0953454068201},
    "zero":{"hour_s":0.},"none":{"hour_s":None},
    "missing":{"complete":False,"P_cool_kW":None,"E_cool_kWh":None,"valid_s":0.},
}
def ensure(ok,k):
    if not ok: raise ValueError(k)
def check(data):
    ensure(isinstance(data,dict) and set(data)==set(expected),"IDs")
    for k,ref in expected.items():
        r=data[k]
        ensure(isinstance(r,dict),k)
        if ref is None or k=="site_seed" and r.get("rejected") is True:
            ensure(r.get("rejected") is True and isinstance(r.get("reason"),str)
                   and r["reason"].strip() and not any(i in r for i in ["P_cool_kW","T1_C"]),k)
            continue
        ensure("rejected" not in r or r["rejected"] is False,k)
        for field,e in ref.items():
            v=r[field]
            if e is None or isinstance(e,bool): ensure(v is e,k+" "+field)
            else: ensure(type(v) in (float,int) and math.isfinite(v) and
                         abs(v-e)<=1e-6,k+" "+field)
    return len(data)
def selftest():
    d={k:(deepcopy(v) if v else dict(rejected=True,reason="negative control")) for k,v in expected.items()}
    n=check(d)
    for id,field,bad in [('weather_off','P_cool_kW',129.25875),('second','hour_s',782.4561387577),
                         ('third','hour_s',534.0953454),('control900','rejected',False),
                         ('missing','E_cool_kWh',0.),('zero','hour_s',None),('site_seed','T0_C',24)]:
        x=deepcopy(d);x[id][field]=bad
        try:check(x)
        except ValueError:continue
        raise ValueError('fault not caught: '+id)
    return n
if __name__=="__main__":
    if sys.argv[1:]==["selftest"]: print(json.dumps(dict(selftest=selftest(),faults=7)))
    elif len(sys.argv)==3 and sys.argv[1]=="check":
        d=json.loads(Path(sys.argv[2]).read_text(encoding="utf-8-sig"))
        print(json.dumps(dict(interface_records_matched=check(d))))
    else: raise SystemExit('interfaces.py selftest | check <actual.json>')
