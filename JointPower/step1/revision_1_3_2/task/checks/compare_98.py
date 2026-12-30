"""Read-only 98-case comparison for JP132. Use the host detail export for --actual.
No business code imports. --self-test confirms the old core count, never certifies a new run.
"""
import argparse, json, math, sys
from collections import Counter
from pathlib import Path

EXPECTED=dict(cases=98,complete=88,partial=10,segments=1445,hour=407,quarter=1397,
              values=182234,hosts=8184,inference=13479,training=57,inference_slots=21750)
THERMAL='complete thermal_complete valid_s center_valid_s reason T0_C T1_C mode_end DX_s FC_s switches unmet_s out_band_s'.split()
RATIOS='coverage pue load_factor rho k k_raw k_used rho_request weight cpu_ratio gpu_ratio'.split()
def require(ok,where):
    if not ok:raise ValueError(where)
def obj(pairs):
    d=dict(pairs)
    require(len(d)==len(pairs),'duplicate json key')
    return d
def finite(s):
    n=float(s)
    require(math.isfinite(n),'non-finite')
    return n
def read(p):
    return json.loads(p.read_bytes(),object_pairs_hook=obj,parse_float=finite,parse_constant=finite)
def index(rows,keys):
    require(type(rows)==list,'array required')
    d={tuple(r[k] for k in keys):r for r in rows}
    require(len(d)==len(rows),'duplicate entity/time')
    return d
def plus(xs):
    v=list(xs)
    return None if None in v else math.fsum(v)
def kw(w):return None if w is None else w/1000
def core(g):
    return {k:g[k] for k in ('start','end','duration_s','power_kW')}|{'facility':{k:g['facility'][k] for k in THERMAL}}
def compare(old,new,dry):
    counts=Counter();maxima=Counter()
    def check(v,w,path,group='values'):
        if type(v)==dict:
            require(type(w)==dict and v.keys()<=w.keys(),path+' keys')
            for k,x in v.items():check(x,w[k],path+'/'+k,group)
        elif type(v)==list:
            require(type(w)==list and len(v)==len(w),path+' size')
            for i,(x,y) in enumerate(zip(v,w)):check(x,y,path+'/'+str(i),group)
        else:
            counts[group]+=1
            k=path.rsplit('/',1)[-1]
            if type(v) in (int,float):
                require(type(w) in (int,float) and math.isfinite(w),path+' type')
                ratio=k in RATIOS
                exact=k in ('N','slot','switches','cap_missed_segments','duration_s','age_s','installed','instances','known_instances','objects','active_slots','conflicts') or (ratio and (v in (0,1) or w in (0,1)))
                good=(v==w) if exact else math.isclose(v,w,abs_tol=1e-10 if ratio else 1e-6,rel_tol=1e-10 if ratio else 1e-9)
                maxima[group]=max(maxima[group],abs(w-v))
            else:good=type(w)==type(v) and v==w
            require(good,f'{path} expected {v!r} got {w!r}')
    def extra(a,b,path):check(a,b,path,'additional_checks')
    def detail(a,b,path):
        for group,ids,fields in [('hosts',['host_id'],'state path installed C_W R_W B_W bare_W active_W AC_W whole_W'),
                ('inference',['group','instance_id'],'L B fit_id target candidate_id ref_W k_raw k_used rho endpoint_override model_W precap_W used_W capped ref_sha256 sha256'),
                ('training',['job_id'],'template route N gpu_policy cpu_policy job_gpu_W age_s actual_start actual_end weight lower_cards upper_cards')]:
            x=index(a[group],ids);y=index(b[group],ids)
            require(x.keys()==y.keys(),path+' '+group+' IDs')
            counts[group]+=len(x)
            for i,r in x.items():
                z=y[i];tag=path+'/'+group+str(i)
                for f in fields.split():
                    if f in r:
                        require(f in z,tag+' missing '+f)
                        extra(r[f],z[f],tag+'/'+f)
                if group=='inference':
                    slots={tuple(t):q for t,q in zip(r['slots'],r['limits'],strict=True)}
                    require(len(slots)==len(r['slots']),tag+' duplicate old slot')
                    counts['inference_slots']+=len(slots)
                    if dry:continue
                    cards=index(z['card_meter'],['host_id','slot'])
                    require(cards.keys()==slots.keys(),tag+' slots')
                    pre=r.get('precap_W');avg=None if pre is None else pre/len(cards)
                    for slot,(lim,src) in slots.items():
                        w=None if avg is None or lim is None else min(avg,lim)
                        extra(dict(precap_W=avg,used_W=w,limit_W=lim,limit_source=src,capped=None if w is None else w<avg),cards[slot],tag+str(slot))
        if dry:return
        hosts=a['hosts']
        def split(k):
            return kw(plus(r.get(k) for r in hosts if r['path'] not in ('whole','direct')))
        p=b['power_kW']; orig=a['power_kW']
        extra(dict(cpu_split=split('C_W'),residual_split=split('R_W'),
            gpu_total=plus(orig[k] for k in ('train_gpu','infer_gpu','bare'))),p,path+'/components')
        computed=plus(p[k] for k in ('gpu_total','cpu_split','residual_split','direct','whole'))
        extra(computed,p['server'],path+'/server')
    have=lambda root:{p.name for p in root.iterdir() if p.is_dir()}
    cases=have(old)
    require(len(cases)==98 and have(new)==cases,'need the exact same 98 case directories')
    for name in sorted(cases):
        counts['cases']+=1
        for file in ['summary','quarter','hour','segments','training_stats']:
            rel=name+'/'+file+'.json'
            a,b=old/rel,new/rel
            require(dry or not a.samefile(b),rel+' old output reused')
            x,y=read(a),read(b)
            if file=='summary':
                counts['partial' if x['center_kWh'] is None else 'complete']+=1
                for row in (x,y):
                    for key in ('peak_hour_at','peak_quarter_at'):
                        if type(row.get(key))==list:row[key].sort()
                check(x,y,rel)
            elif file=='training_stats':
                extra({k:x[k] for k in ('total','methods','tags')},y,rel)
            else:
                key=['start','end']
                m,n=index(x,key),index(y,key)
                require(m.keys()==n.keys() and list(m)==sorted(m) and list(n)==sorted(n),rel+' intervals or order')
                counts[file]+=len(m)
                for t,r in m.items():
                    path=rel+'/'+t[0];z=n[t]
                    if file=='segments':
                        check(core(r),core(z),path)
                        detail(r,z,path)
                    else:check(r,z,path)
    for k,v in EXPECTED.items():require(counts[k]==v,f'{k} count {counts[k]} instead of {v}')
    return dict(counts=counts,max_abs_delta=maxima)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--actual',type=Path)
    g.add_argument('--self-test',action='store_true')
    a=p.parse_args(); old=(a.repo/'JointPower/step1/revision_1_3_1/results').resolve()
    target=old if a.self_test else a.actual.resolve()
    rec=dict(mode='self-test' if a.self_test else 'regression',pass_check=False)
    try:
        require(a.self_test or old!=target,'same directory')
        rec.update(compare(old,target,a.self_test),pass_check=True)
    except Exception as e:rec.update(error=str(e)[:450])
    a.out.parent.mkdir(exist_ok=True,parents=True)
    with a.out.open('x',encoding='utf8') as f:json.dump(rec,f,indent=2,ensure_ascii=False,allow_nan=False)
    print(json.dumps(rec,ensure_ascii=False))
    return int(not rec['pass_check'])
if __name__=='__main__':sys.exit(main())

