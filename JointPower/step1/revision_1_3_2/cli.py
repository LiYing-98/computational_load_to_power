"""Run from repository root with -m JointPower.step1.revision_1_3_2.cli."""
from .src.schema import read,save,need,N
from .src.backend import validate_config,resolve_models,predict_snapshot,simulate_period,resume_simulation,facility
import argparse,json,math
from pathlib import Path
from decimal import Decimal

def load_case(path):
    def obj(pairs):
        need(len(pairs)==len(dict(pairs)),'duplicate JSON key')
        return dict(pairs)
    def fix(x,k=''):
        if isinstance(x,list): return [fix(v) for v in x]
        if isinstance(x,dict): return {a:fix(v,a) for a,v in x.items()}
        if isinstance(x,Decimal):
            need(x.is_finite() and math.isfinite(float(x)),'non-finite JSON number')
            return str(x) if k in ('rho_exec','rho_online_exec','rho_batch_exec') else float(x)
        return x
    return fix(json.loads(Path(path).read_text('utf-8-sig'),parse_constant=Decimal,parse_float=Decimal,object_pairs_hook=obj))
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('command',choices=['validate','resolve','snapshot','simulate','resume'])
    parser.add_argument('case',type=Path)
    parser.add_argument('--checkpoint',type=Path)
    parser.add_argument('--initial',action='store_true',help='snapshot only, explicitly use site.initial')
    parser.add_argument('--out',type=Path)
    a=parser.parse_args()
    data=load_case(a.case)
    c,s=data.get('config'),data.get('schedule')
    if a.command=='validate': result=validate_config(c,s)
    elif a.command=='resolve' and c is None:
        from .src.gpu import resolve
        result=resolve(data)
    elif a.command=='resolve': result=resolve_models(c,s)
    elif a.command=='snapshot':
        th=facility.initial(c['site'],s['start']) if a.initial else None
        result=predict_snapshot(data,c,th)
    elif a.command=='simulate':
        need(not a.checkpoint,'use resume for an existing checkpoint')
        result=simulate_period(**data)
    else:
        need(a.checkpoint,'checkpoint file required')
        result=resume_simulation(read(a.checkpoint),**data)
    if a.out:
        need(a.out.resolve().is_relative_to(N) and not a.out.exists(),'choose new output inside revision_1_3_2')
        save(a.out,result)
    else: print(json.dumps(result,ensure_ascii=False,allow_nan=False))
if __name__=='__main__': main()


