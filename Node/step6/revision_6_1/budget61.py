"""Reconstruct S02 v2 error budgets from window means, independently of the published fits.
All arithmetic until export uses fractions. Never loads estimators or modifies source tables.
"""
from pathlib import Path
from fractions import Fraction as Q
from itertools import product, pairwise
from statistics import median, mean
import hashlib, csv, math

V = Path(__file__).resolve().parent
R = V.parent
S = R.parent / 'step5'
SHA60 = '97f513e05b0a472b990560408894d6b2159ef4fcfa2fa51fe47c006b1d2f8088'
ALPHAS = (Q(0), Q(3,100), Q(5,100), Q(10,100))
A, TAU = ALPHAS[1:3]
DEPLOY = ('BWQ', 'BWG')
MODELS = [m+'_'+g for g in ('mean','median','linear','log') for m in ('B','CR')] + ['Clog_Rmean','Cmean_Rlog']
FLAGS = dict(info_mode='X', formal=False, observed_event=False, independently_validated=False)


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def inputs():
    def read(path, expected):
        require(hashlib.sha256(path.read_bytes()).hexdigest() == expected, ('input digest',path.name))
        with path.open(encoding='utf-8-sig',newline='') as fh:
            return list(csv.DictReader(fh))
    old = {r['path']:r['sha256'] for r in read(V/'manifest60.csv', SHA60)}
    src = {r['path']:r['sha256'] for r in read(R/'audit/sources.csv',old['audit/sources.csv'])}
    for k in ('evidence/bw_windows.csv','evidence/bw_pairs.csv','revision/blackwell/folds.csv'):
        yield read(S/k, src['Node/step5/'+k])
    for k in ('fixed_B','bw_holdouts','bw_stress','bw_summary'):
        key = 'results/'+k+'.csv'
        yield read(R/key,old[key])


def index(rows, fields, length):
    output = {}
    for r in rows:
        key = tuple(Q(r[k]) if k in ('alpha','tau') else r[k] for k in fields.split())
        require(key not in output, ('duplicate key',key))
        output[key] = r
    require(len(output)==length, (fields,'unexpected keys',len(output)))
    return output


def compare(old, key, values):
    row = old.pop(key)
    for k,val in values.items():
        v = row[k]
        if isinstance(val,Q):
            ok = v and math.isclose(float(val),float(v),rel_tol=1e-10,abs_tol=1e-6)
        else:
            ok = v==('' if val is None else str(val))
        require(ok, ('source disagreement',key,k,v,val))


def unpack(records, pairs):
    windows = {}
    for r in records:
        w = r['window_id']
        require((r['host_id'],r['boundary'],r['source_id'],r['state'],r['G_scope'],r['installed_gpus'])
                ==('BW','BMC_IPMI','S02','S2','实装双卡原报，含闲卡','2'), w)
        require(r['eligible_B']==r['eligible_R']=='False' and r['deployment_id'] in DEPLOY, w)
        require(r['unit']=='W/台' and r['evidence_grade']=='published_rounded_mean',w)
        require(w not in windows and int(r['nominal_total_s'])==900,w)
        windows[w]=z=dict(id=w,dep=r['deployment_id'],x=int(r['plan_req_s']),
                           **{k:Q(r[k+'_W']) for k in 'NGBCR'})
        require(z['N']-z['G']==z['B']==z['C']+z['R'], w)
        for k in 'NG':
            require(Q(r[k+'_lo_W'])==z[k]-Q(1,2) and Q(r[k+'_hi_W'])==z[k]+Q(1,2),w)
    pairmap = index(pairs,'from_window to_window',8)
    groups = {}
    for dep in DEPLOY:
        g = sorted([w for w in windows.values() if w['dep']==dep],key=lambda w:w['x'])
        require([w['x'] for w in g]==[1,2,4,8,16],dep)
        for a,b in pairwise(g):
            k = (a['id'],b['id'])
            compare(pairmap,k,dict(pair_id='__'.join(k),deployment_id=dep,observed_event=False,
                    host_id='BW',source_id='S02',boundary='BMC_IPMI',from_rate=a['x'],to_rate=b['x'],
                    **{'delta'+s+'_W':b[s]-a[s] for s in 'NGBCR'}))
        groups[dep] = g
    require(not pairmap and len(windows)==10,'scope')
    groups['pooled'] = list(windows.values())
    return groups


def fixed_budget(g,alpha,tau,h):
    """Corner support function for 0 <= alpha,tau <= 1, symmetric ±h rounding of N and G.
    Max lower uses N+h,G-h; min upper N-h,G+h. The h corrections cancel in sums.
    """
    def bounds(t):
        lo = {w['id']:w['B']+2*h+alpha*(w['G']-h)-t*(w['N']+h) for w in g}
        hi = {w['id']:w['B']-2*h-alpha*(w['G']+h)+t*(w['N']-h) for w in g}
        L, U = max(Q(0),max(lo.values())),min(hi.values())
        def keys(d,z):
            return '|'.join(sorted(i for i,v in d.items() if v==z))
        return L,U,keys(lo,L),keys(hi,U)
    L,U,lk,uk = bounds(tau)
    bad = '|'.join(sorted(w['id'] for w in g if tau*(w['N']-h)<alpha*(w['G']+h)))
    terms = [(i['N']+j['N'],i['G']+j['G'],i['B']-j['B']+4*h) for i,j in product(g,repeat=2)]
    tmin = max((db+alpha*G)/N for N,G,db in terms)
    amin = min((tau*N-db)/G for N,G,db in terms)
    l,u,ll,uu = bounds(tmin)
    require(l==u and (L<=U)==(tmin<=tau)==(alpha<=amin) and 0<=tmin<=1,'fixed threshold')
    return dict(L_W=L,U_W=U,feasible=L<=U,gap_W=max(Q(0),L-U),L_keys=lk,U_keys=uk,
                negative_budget_keys=bad,min_tau=tmin,minimax_B_W=l,min_tau_L_keys=ll,min_tau_U_keys=uu,
                alpha_cap=amin if amin>=0 else None,feasible_at_alpha_zero=amin>=0)


def fixed(groups,table):
    old = index(table,'group alpha tau',36)
    for (group,g),alpha,tau in product(groups.items(),ALPHAS,ALPHAS[1:]):
        nominal = fixed_budget(g,alpha,tau,Q(0))
        robust = fixed_budget(g,alpha,tau,Q(1,2))
        values = dict(n_points=len(g),**nominal,**{'robust_'+k:v for k,v in robust.items()})
        compare(old,(group,alpha,tau),values)
        yield dict(group=group,alpha=alpha,tau=tau,**values,**FLAGS)
    require(not old,'unmatched v6.0 budgets')


def predict(training, target, key, method):
    ys = [r[key] for r in training]
    if method=='mean': return mean(ys)
    if method=='median': return median(ys)
    require(method in ('linear','log'),method)
    # x are exact powers of two, so log2(x) is an integer.
    def x(w):
        return Q(w['x'] if method=='linear' else w['x'].bit_length()-1)
    xs = list(map(x,training))
    xm,ym = mean(xs),mean(ys)
    slope = sum((a-xm)*(b-ym) for a,b in zip(xs,ys)) / sum((a-xm)**2 for a in xs)
    return ym+slope*(x(target)-xm)


def caps_run(n,g,error):
    spare = TAU*n-abs(error)
    if g>0:
        return spare/g,'finite'
    return None,('unbounded' if spare>=0 else 'zero_G_infeasible')


def caps_direction(center,truth,scale):
    if not truth: return None,'mismatch_at_zero','truth_zero'
    if not center: return None,'mismatch_at_zero','center_zero'
    if center*truth<0: return None,'mismatch_at_zero','opposite'
    if not scale: return None,'unbounded','no_variation'
    return abs(center)/scale,'finite','aligned'


def holdout(g,model,held):
    training = [w for w in g if w not in held]
    level = len(held)==1
    a,b = held[0],held[-1]
    test = '__'.join(w['id'] for w in held)
    dep = a['dep']
    direct = model.startswith('B_')
    train = ' '.join(w['id'] for w in training)
    region = 'interpolate' if training[0]['x']<a['x'] and b['x']<training[-1]['x'] else 'extrapolate'
    base = dict(model=model,test=test,deployment=dep,holdout='level' if level else 'adjacent',train=train)
    ctx = dict(region=region,route='direct' if direct else 'split',nominal_s=len(training)*900)
    def contrast(f):
        return f(b) if level else f(b)-f(a)
    def observed(key):
        return contrast(lambda w:w[key])
    def calc(key,method):
        return contrast(lambda w:predict(training,w,key,method))
    if direct:
        b_hat = calc('B',model.split('_')[1])
        cp=rp=ec=er=cross=None
    else:
        if model.startswith('CR_'):
            cm = rm = model.split('_')[1]
        else:
            cm,rm=(s[1:] for s in model.split('_'))
        cp,rp = calc('C',cm),calc('R',rm)
        ec,er = cp-observed('C'),rp-observed('R')
        b_hat,cross = cp+rp,2*ec*er
    err = b_hat-observed('B')
    if not direct:
        require(err**2==ec**2+er**2+cross,(model,test))
    center = b_hat+observed('G')
    truth = observed('N')
    require(center-truth==err,(model,test,'closure'))
    caps = dict(run_cap=None,free_sup=None,common_sup=None,run_status=None,
                free_status=None,common_status=None,zero_diagnosis=None)
    if level:
        caps['run_cap'],caps['run_status']=caps_run(truth,b['G'],err)
        caps['zero_diagnosis']='within_5pct' if abs(err)<=TAU*truth else 'exceeds_5pct'
    else:
        for tag,scale in [('free',a['G']+b['G']),('common',abs(b['G']-a['G']))]:
            bound,status,why = caps_direction(center,truth,scale)
            caps[tag+'_sup']=bound
            caps[tag+'_status']=status
            if why!='no_variation' or not caps['zero_diagnosis']:caps['zero_diagnosis']=why
    return dict(**base,eB_W=err,center_W=center,**caps,**ctx,
                from_window=None if level else a['id'],to_window=b['id'],
                G_from_W=None if level else a['G'],G_to_W=b['G'],observed_N_W=truth,
                observed_B_W=observed('B'),predicted_B_W=b_hat,g_given_W=observed('G'),
                pred_C_W=cp,pred_R_W=rp,eC_W=ec,eR_W=er,cross_W2=cross,**FLAGS)


def verify_detail(d,folds,holdouts):
    key = d['model'],d['test']
    shared = {k:d[k] for k in ('deployment','holdout','region','route','nominal_s','train',
                                'pred_C_W','pred_R_W','eC_W','eR_W','cross_W2')}
    b,eh = d['observed_B_W'],d['eB_W']
    compare(folds,key,dict(**shared,observed_W=b,predicted_W=d['predicted_B_W'],error_W=eh,abs_error_W=abs(eh)))
    fields = 'from_window to_window eB_W center_W observed_N_W observed_B_W predicted_B_W g_given_W info_mode formal'
    compare(holdouts,key,dict(**shared,**{k:d[k] for k in fields.split()},abs_error_W=abs(eh),
        eB_sq_W2=eh**2,eN_at_given_G_W=eh,cut_error_at_given_G_W=-eh if d['holdout']=='adjacent' else None))


def direction_class(lo,hi,d):
    if d==0:return 'zero_truth'
    if lo<=0<=hi:return 'uncertain'
    return 'hit' if lo*d>0 else 'opposite'


def stress(d,alpha):
    key = 'model test deployment holdout region nominal_s g_given_W observed_N_W center_W eB_W info_mode formal'
    z = {k:d[k] for k in key.split()}
    z.update(alpha=alpha,tau=TAU,channels='N G' if d['route']=='direct' else 'N G C',
             n_train_means=len(d['train'].split()),worst_abs_W=None,worst_share=None,within_5pct=None)
    for tag in ('free','common'):
        for field in ('lo_W','hi_W','sign_ok','class','worst_abs_W'):
            z[tag+'_'+field]=None
    truth,c,e = d['observed_N_W'],d['center_W'],d['eB_W']
    if d['holdout']=='level':
        worst = abs(e)+alpha*d['G_to_W']
        ok = worst<=TAU*truth
        z.update(worst_abs_W=worst,worst_share=worst/truth,within_5pct=ok)
        require(ok==(d['run_status']=='unbounded' or (d['run_status']=='finite' and alpha<=d['run_cap'])),d['test'])
    else:
        for tag,den in [('free',d['G_from_W']+d['G_to_W']),('common',abs(d['g_given_W']))]:
            lo,hi = c-alpha*den,c+alpha*den
            outcome = direction_class(lo,hi,truth)
            ok = outcome=='hit'
            for k,v in [('lo_W',lo),('hi_W',hi),('sign_ok',ok),('class',outcome),
                        ('worst_abs_W',max(abs(truth-lo),abs(truth-hi)))]:
                z[tag+'_'+k]=v
            s=d[tag+'_status']
            require(ok==(s=='unbounded' or (s=='finite' and alpha<d[tag+'_sup'])),(tag,d['test']))
    return z


def constraints(rows,tag):
    agg = tag+('_cap' if tag=='run' else '_sup')
    st = tag+'_status'
    invalid = [r['test'] for r in rows if r[st] in ('mismatch_at_zero','zero_G_infeasible')]
    if invalid:
        return None,('zero_G_infeasible' if tag=='run' else 'mismatch_at_zero'),' '.join(sorted(invalid))
    candidates = [r[agg] for r in rows if r[st]=='finite']
    if not candidates:return None,'unbounded',''
    low = min(candidates)
    return low,'finite',' '.join(sorted(r['test'] for r in rows if r[agg]==low))


def summarize(model,group,allrows,pressures,summaries):
    subset = [z for z in allrows if z['model']==model and (group=='pooled' or z['deployment']==group)]
    run = [z for z in subset if z['holdout']=='level']
    adj = [z for z in subset if z['holdout']=='adjacent']
    kr,sr,tr = constraints(run,'run')
    kf,sf,tf = constraints(adj,'free')
    kc,sc,tc = constraints(adj,'common')
    bad = ' '.join(sorted(d['test'] for d in adj if d['free_status']=='mismatch_at_zero'))
    def hits(records,k):
        return sum(bool(pressures[(model,z['test'],A)][k]) for z in records)
    row = dict(model=model,group=group,n_level=len(run),n_adj=len(adj),
        run_cap=kr,free_sup=kf,common_sup=kc,run_pass_03=hits(run,'within_5pct'),
        free_pass_03=hits(adj,'free_sign_ok'),common_pass_03=hits(adj,'common_sign_ok'),
        run_status=sr,free_status=sf,common_status=sc,mismatch_tests=bad,
        run_tests=tr,free_tests=tf,common_tests=tc,
        run_mae_W=mean(abs(z['eB_W']) for z in run),
        change_mae_W=mean(abs(z['eB_W']) for z in adj),
        run_fail_zero_tests=' '.join(sorted(z['test'] for z in run if z['zero_diagnosis']=='exceeds_5pct')),
        **FLAGS)
    compare(summaries,(model,group,'all',A),
        dict(n_level=len(run),n_adj=len(adj),run_mae_W=row['run_mae_W'],run_pass_count=row['run_pass_03'],
             change_mae_W=row['change_mae_W'],free_sign_hits=row['free_pass_03'],common_sign_hits=row['common_pass_03']))
    return row


def edge_tests():
    # Inclusive operating tolerance. Strict direction, even at an exactly representable endpoint.
    require(caps_run(100,0,5)==(None,'unbounded'),'G=0 equal')
    require(caps_run(100,0,6)==(None,'zero_G_infeasible'),'G=0 infeasible')
    require(caps_run(100,50,6)==(Q(-1,50),'finite'),'negative allowable error')
    require(caps_direction(Q(1),Q(1),0)[:2]==(None,'unbounded'),'common scale=0')
    for c,d,cause in [(0,3,'center_zero'),(2,0,'truth_zero'),(-1,4,'opposite')]:
        require(caps_direction(c,d,7)==(None,'mismatch_at_zero',cause),cause)
    for c,d in [(Q(3),Q(2)),(Q(-3),Q(-2))]:
        a,status,_ = caps_direction(c,d,100)
        require(a==A and status=='finite','direction threshold')
        require(direction_class(c-100*a,c+100*a,d)=='uncertain','direction touches zero')
        require(direction_class(c-100*a+Q(1,1000),c+100*a-Q(1,1000),d)=='hit','inside threshold')


def write(path,records):
    def atom(v):
        if isinstance(v,Q):v=float(v)
        require(not isinstance(v,float) or math.isfinite(v),'nonfinite estimate')
        return v
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w = csv.DictWriter(f,fieldnames=records[0].keys(),lineterminator='\n')
        w.writeheader()
        for r in records:w.writerow({k:atom(v) for k,v in r.items()})


def build(out:Path):
    out=Path(out)
    edge_tests()
    windows,pairs,source,base,ref60,stress60,summary60 = inputs()
    groups=unpack(windows,pairs)
    fixed_rows=list(fixed(groups,base))
    old_folds=index(source,'model test',180)
    old_holdout=index(ref60,'model test',180)
    old_pressure=index(stress60,'model test alpha',720)
    old_summary=index([r for r in summary60 if r['region']=='all' and Q(r['alpha'])==A],
                      'model group region alpha',30)
    detail=[]
    pressures={}
    for model,dep in product(MODELS,DEPLOY):
        g=groups[dep]
        for held in [(w,) for w in g]+list(pairwise(g)):
            d=holdout(g,model,held)
            verify_detail(d,old_folds,old_holdout)
            detail.append(d)
            for alpha in ALPHAS:
                key=model,d['test'],alpha
                s=stress(d,alpha)
                compare(old_pressure,key,s)
                pressures[key]=dict(**s,observed_event=False,independently_validated=False)
    budgets=[summarize(m,g,detail,pressures,old_summary) for m,g in product(MODELS,groups)]
    require(not (old_folds or old_holdout or old_pressure or old_summary),'unverified row')
    tables={'b_detail':detail,'b_budget':budgets,'b_fixed':fixed_rows,'b_pressure':list(pressures.values())}
    out.mkdir(exist_ok=True,parents=True)
    for name,table in tables.items():write(out/(name+'.csv'),table)
    return {k:len(v) for k,v in tables.items()}


if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser()
    cli.add_argument('--out',required=True,type=Path)
    path=cli.parse_args().out.resolve()
    if path.exists():cli.error('output directory already exists')
    print(build(path))
