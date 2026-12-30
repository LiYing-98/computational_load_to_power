"""Check the isolated L4 reconstructed exports. Run after prediction in a separate process.

Usage: python -I -S -B compare_L4_physics.py actual.csv
Provide paper_row_id + all seven canonical columns. Reject omissions, duplicates,
non-finite values, surplus fields or rows. This is numerical evidence only.
"""
import sys,math,json,csv
from pathlib import Path

def table(p):
    with p.open(encoding="utf-8-sig",newline="") as h:
        rows=csv.DictReader(h)
        cols=rows.fieldnames or []
        if len(cols)!=8 or len(set(cols))!=8 or "paper_row_id" not in cols:raise ValueError("expected key plus seven columns")
        result={}
        for z in rows:
            key=z.get("paper_row_id")
            if not key or key in result or None in z:raise ValueError("missing / duplicate key, or extra data")
            v={k:float(s) for k,s in z.items() if k!="paper_row_id"}
            if not all(math.isfinite(x) for x in v.values()):raise ValueError("nonfinite value")
            result[key]=v
    return set(cols),result

def check(path):
    hdr,expected=table(Path(__file__).with_name("L4_physics_expected.csv"))
    cols,actual=table(path)
    if hdr!=cols or len(expected)!=34:raise ValueError("column set or fixed count")
    missing=sorted(set(expected)-set(actual));extra=sorted(set(actual)-set(expected))
    count=compared=0;sample=[];max_rel={k:0.0 for k in sorted(hdr-{"paper_row_id"})}
    for i in sorted(set(expected)&set(actual)):
        for k,a in expected[i].items():
            b=actual[i][k]
            compared+=1
            max_rel[k]=max(max_rel[k],abs(a-b)/max(abs(a),abs(b),1e-12))
            if not math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-12):
                count+=1
                if len(sample)<5:sample.append(dict(row=i,key=k,expected=a,actual=b))
    return {"pass":not(missing or extra or count),"actual_rows":len(actual),"compared_cells":compared,"missing_rows":missing,"extra_rows":extra,"different_cells":count,"max_symmetric_relative_difference":max_rel,"examples":sample}

if __name__=="__main__":
    try:
        if len(sys.argv)!=2:raise ValueError("provide actual.csv")
        v=check(Path(sys.argv[1]))
    except (OSError,csv.Error,ValueError,TypeError) as exc:
        v={"pass":False,"error":str(exc)}
    print(json.dumps(v,indent=2,allow_nan=False))
    sys.exit(0 if v['pass'] else 1)
