"""Selective independent reruns for Phase 0. Outputs stay separate from the original verdict."""
import sys,os,argparse,traceback
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matrix_annual as annual
import matrix_neg as neg
from matrix_annual import read,rows,write,now,need,close,sig,sha,put,REV,FIX
def individual(lab,kit,out,plan):
    available=annual.trusted(lab,kit)
    sys.path.insert(0,str(lab))
    from JointPower.step1.revision_1_3_2.src import backend as jp,gpu
    from JointPower.step2.revision_1_1_1.src import profiles
    need(Path(gpu.__file__).resolve().is_relative_to(lab),'wrong module origin')
    cases=[]
    for req in plan:
        k=req['test_id'];l,b,t=req['L'],req['B'],req['rho_text'];z=float(t)
        r=dict(req,started_utc=now(),execution='live',status='FAIL',backend='JP1.3.2 + S8R2.1 + raw_ratio_v2',
            cmd='matrix_retry.py --lab LAB --kit KIT --out NEW --ids '+k,python=sys.version.split()[0],input_sha256=sha(lab/FIX),evidence='receipts/'+k+'.json')
        try:
            base=read(lab/FIX)
            c,s=base['config'],base['schedule']
            dep=c['deployments']['G'];dep.update(L=l,B=b)
            q=jp.resolve_models(c,s)['G']
            physical=s['loads'][0]['instances']['i1']
            limits=[jp.limit(c['hosts'][h],i) for h,i in physical]
            dep=gpu.enrich(dep,c,s)
            call=lambda z:gpu.predict(dep,z,physical=(physical,limits))
            if req['case_type']=='out_of_range':
                try:call(z)
                except ValueError as e:
                    need(str(e)=='rho_request outside [0,1]',str(e))
                    r.update(status='PASS',rejected=True,reason=str(e))
                    put(out/r['evidence'],dict(input=req,actual=str(e)))
                else:raise AssertionError('illegal ratio accepted')
            else:
                if l not in available or b not in available:
                    r.update(status='BLOCKED',missing=','.join(v for v in (l,b) if v not in available))
                    raise RuntimeError('missing or untrusted weight')
                need(q['weights_ready'] and q['readiness']['instance_metering_ready'],'preflight')
                xl=gpu._validate(q['values'],l);xb=gpu._validate(q['values'],b)
                ratio=profiles.checked(dict(rho_exec=t,rho_online_exec=t,rho_batch_exec='0',unit='fraction'),'shared')
                x=call(ratio)
                batch=gpu.raw.predict_many(b,[z],xb)[0]
                put(out/r['evidence'],dict(input=req,input_L=xl,input_B=xb,actual=x,raw_batch=batch))
                history=[u for u in rows(lab/REV/'audit/choices/pairs.csv') if (u['L'],u['B'],u['rho_text'])==(l,b,t)]
                need(len(history)==1,'baseline identity')
                old=history[0]
                need(not x['cache_hit'] and x['prediction_available'] and x['reference_input_sha256']==sig(xl) and x['ratio_input_sha256']==sig([z,xb]),'prediction inputs')
                need(x['fit_id']==old['fit_id']==req['expected_fit_id'] and x['candidate_id']==batch['candidate_id']==old['model']==req['expected_candidate_id'],'model identity')
                need(x['ref_sha256']==available[l]['SHA256'] and x['sha256']==batch['sha256']==available[b]['SHA256'],'artifact identity')
                need(x['endpoint_override']==(old['endpoint']=='True')==(t=='1'),'strict endpoint')
                close(batch['k'],x['k_raw'],True);close(x['k_used'],1. if t=='1' else batch['k'],True)
                close(x['ref_W'],4*x['native']);close(x['ref_W']*x['k_raw'],x['model_W']);close(x['ref_W']*x['k_used'],x['precap_W'])
                close(x['used_W'],sum(min(m['limit_W'],x['precap_W']/4) for m in x['card_meter']))
                for key in ('ref_W','k_raw','k_used','precap_W','used_W'):
                    r['abs_error_'+key]=close(x[key],float(old[key]),key.startswith('k_'));r[key]=x[key]
                r.update(status='PASS',fit_id=x['fit_id'],candidate_id=x['candidate_id'],reference_sha256=x['ref_sha256'],ratio_sha256=x['sha256'],endpoint=x['endpoint_override'])
        except Exception as e:
            if isinstance(e,(ModuleNotFoundError,FileNotFoundError)):r['status']='BLOCKED'
            r['error']=str(e).replace(str(lab),'LAB').replace(str(out),'OUT')[:230]
            (out/(k+'.log')).write_text(traceback.format_exc(),encoding='utf8')
        if not (out/r['evidence']).exists():put(out/r['evidence'],r)
        r.update(ended_utc=now(),exit_code=int(r['status']!='PASS'),receipt_sha256=sha(out/r['evidence']))
        cases.append(r);print(k,r['status'],flush=True)
    write(out/'model_points.csv',cases)
    return cases
def main():
    args=argparse.ArgumentParser()
    for k in ('lab','kit','out'):args.add_argument('--'+k,type=Path,required=True)
    g=args.add_mutually_exclusive_group(required=True)
    g.add_argument('--ids',help='IDs from model_points.csv, annual_pairs.csv, negatives.csv, comma-separated')
    g.add_argument('--failed-only',type=Path,metavar='OLD_REVIEW')
    g.add_argument('--all-points',action='store_true')
    a=args.parse_args()
    lab,kit,out=a.lab.resolve(),a.kit.resolve(),a.out.resolve()
    need(not (lab/'.git').exists() and not out.is_relative_to(lab),'LAB must be an independent copy')
    out.mkdir(exist_ok=False,parents=True)
    os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',MPLCONFIGDIR=str(out/'mpl'))
    points=rows(kit/'plan/model_cases.csv')
    old=a.failed_only
    indexes=dict(model_points=[r['test_id'] for r in points],annual_pairs=[r['test_id'] for r in rows(kit/'plan/annual_pairs.csv')],negatives=['N_'+k for k in neg.cases])
    if old:
        selection=set()
        for file in indexes:
            f=old/(file+'.csv')
            if not f.is_file():continue
            selection.update(x['test_id'] for x in rows(f) if x['status']!='PASS')
        need(any((old/(k+'.csv')).is_file() for k in indexes),'no previous review')
    elif a.all_points:selection=set(indexes['model_points'])
    else:selection=set(a.ids.split(','))
    need(not (selection-set().union(*indexes.values())),'unknown matrix IDs')
    result=[]
    for block,names in indexes.items():
        run=[k for k in names if k in selection]
        if not run:continue
        if block=='model_points':
            result.extend(individual(lab,kit,out,[p for p in points if p['test_id'] in run]))
        elif block=='annual_pairs':
            result.extend(annual.run(lab,out/'annual',kit,only=run,kind='live'))
        else:
            neg.run(lab,out/'negative',kit,only=','.join(k[2:] for k in run))
            result.extend(rows(out/'negative/negatives.csv'))
    need(len(result)==len(selection),'execution count')
    summary=dict(selected=sorted(selection),counts=dict(Counter(r['status'] for r in result)),tests=[{k:r[k] for k in ('test_id','status')} for r in result])
    put(out/'retry_summary.json',summary);print(summary)
    return int(any(r['status']!='PASS' for r in result))
if __name__=='__main__':sys.exit(main())

