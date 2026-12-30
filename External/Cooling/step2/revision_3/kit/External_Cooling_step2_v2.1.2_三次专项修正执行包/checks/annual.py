"""Read-only v2.1.1 legacy-field regression check. No production imports."""
import csv, math, json, itertools, sys
from pathlib import Path
def read(p):return json.loads(p.read_text(encoding="utf-8-sig"))
def must(ok,msg):
    if not ok:raise ValueError(msg)
def diff(x,y,n):
    with x.open(encoding='utf-8-sig',newline='') as a,y.open(encoding='utf-8-sig',newline='') as b:
        r,t=csv.DictReader(a),csv.DictReader(b)
        keys=r.fieldnames
        must(keys and t.fieldnames and len(set(t.fieldnames))==len(t.fieldnames) and set(keys)<=set(t.fieldnames),'missing / duplicate columns')
        must({'E_cool_kWh','switches','complete','valid_s'}<=set(keys),'wrong source columns')
        count=0;maximum=0.;i=0
        for i,(u,v) in enumerate(itertools.zip_longest(r,t),1):
            must(u and v and None not in u and None not in v and None not in u.values() and None not in v.values(),f'record {i} missing or malformed')
            for k in keys:
                p,q=u[k],v[k]
                if p==q and p.lower() not in ('inf','-inf','nan','infinity','-infinity','+inf','+infinity','+nan','-nan'):continue
                ok=False
                try:
                    g,h=float(p),float(q)
                    if math.isfinite(g) and math.isfinite(h):
                        ok=g==h if k in ('switches','protections','fc_lock_sets','fc_lock_clears','fc_limited_entries','fc_limited_takeovers') else math.isclose(g,h,abs_tol=1e-6,rel_tol=1e-9)
                        maximum=max(maximum,abs(g-h))
                        count+=1
                except ValueError:pass
                if not ok:raise ValueError(f'first difference row {i} {k}: {p!r} vs {q!r}')
        must(i==n,'unexpected row count')
        return dict(rows=i,legacy_columns=len(keys),numeric_text_differences=count,max_abs=maximum)
def audit(old,new,version='cooling21/2.1.2'):
    old,new=Path(old).resolve(),Path(new).resolve()
    must(old!=new,'identical annual paths')
    out={}
    for g in ('B','C'):
        for s in ('fixed','capacity'):
            key=g+'/'+s
            u,v=old/key,new/key
            for name,n in [('quarter',35040),('hourly',8760),('monthly',12)]:
                rel=key+'/'+name+'.csv'
                must(not (old/rel).samefile(new/rel),'reused baseline '+rel)
                out[rel]=diff(old/rel,new/rel,n)
            before,after=read(u/'summary.json'),read(v/'summary.json')
            must(after['version']==version and after['formal'] is False and after['strategy']==s and after['complete'] is True
                 and after['hours']==8760 and after['quarters']==35040 and after['valid_s']==31536000,'run identity or coverage '+key)
            for f in ['E_cool_kWh','IT_kWh','Q_cool_kWh','switches','out_band_s','unmet_s','DX_s','FC_s']:
                must(math.isclose(after[f],before[f],rel_tol=1e-9,abs_tol=1e-6),key+' '+f)
            for route,n in (('daily',364),('monthly',11)):
                z=read(new/g/'restarts'/s/route/'comparison.json')
                must(z['ok'] is True and z['matched']==35040 and z['failed']==0 and z['restarts']==n
                     and z['full_output_including_substeps_and_state'] is True,key+' restart '+route)
    return dict(tables=len(out),rows=sum(x['rows'] for x in out.values()),details=out,ok=True)
if __name__=='__main__':
    print(json.dumps(audit(*sys.argv[1:3]),indent=2))
