"""One unnumbered input -> one projected answer. Optional stage-local call trace."""
from pathlib import Path
import os,sys,json,hashlib
from accounting import compute
from decimal import Decimal
def _dict(pairs):
    if len(pairs)!=len(dict(pairs)):raise ValueError('duplicate field')
    return dict(pairs)
def project(result):
    v=result['values']
    names={'capacity':['limit_R_W','max_hosts'],'budget':['allow_R_W','delta_kW','delta_kWh','within_budget']}
    return dict(scope=result['scope'],status=result['status'],values={k:v[k]for k in names.get(result['operation'],v)if k in v})
if __name__=='__main__':
    raw=sys.stdin.buffer.read()
    try:x=json.loads(raw,object_pairs_hook=_dict,parse_float=Decimal)
    except (ValueError,UnicodeError):x=None
    actual=compute(x)
    answer=project(actual)
    dest=os.environ.get('EX1_TRACE')
    if dest:
        p=Path(dest).resolve()
        if p.is_relative_to(Path(__file__).resolve().parents[1])and p.name=='qa_raw.jsonl':
            entry=dict(stdin_sha256=hashlib.sha256(raw).hexdigest(),input=json.loads(raw)if x is not None else None,full_response=actual,output=answer)
            with p.open('a',encoding='utf-8',newline='\n') as w:w.write(json.dumps(entry,ensure_ascii=False,allow_nan=False)+'\n')
    print(json.dumps(answer,ensure_ascii=True,allow_nan=False))
