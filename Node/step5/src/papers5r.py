"""Independent X-only calculations with hypotheses kept separate. No learned deployment parameters."""
from common5 import *
import itertools
BW='revision/blackwell/'
OR='revision/orfeo/rounding/'
levels=(1,2,4,8,16)
limits=(5,10,20,50)
def stats(rows):
    errors=[r['error_W'] for r in rows]
    ae=list(map(abs,errors))
    return dict(n=len(ae),MAE_W=st.mean(ae),bias_W=st.mean(errors),P90_W=pct(ae),max_W=max(ae),
                worst='|'.join(x['test'] for x in rows if abs(x['error_W'])==max(ae)),
                **{'rate_over_'+str(t)+'W':sum(x>t+1e-10 for x in ae)/len(ae) for t in limits})
def comparison():
    raw=read('evidence/bw_windows.csv');data={}
    for r in raw:
        n,g,c,d=[float(r[k+'_W']) for k in ('N','G','C','DRAM')]
        a=dict(C=c,B=n-g,R=n-g-c,net=n-g-c-d,N=n,G=g,D=d,id=r['window_id'],rate=int(r['plan_req_s']))
        assert all(a[x]==float(r[x+'_W']) for x in 'BRC')
        data.setdefault(r['deployment_id'],{})[a['rate']]=a
    assert len(data)==2 and all(set(x)==set(levels) for x in data.values())
    points=[];summary=[];bounds=[];folds=[];scores=[];loss=[]
    for rate,k,operator in itertools.product(levels,'BR',('separate','pooled')):
        train=[d[rate] for d in data.values()]
        base=dict(rate=rate,quantity=k,operator=operator,nominal_s=2*3*300,mean_points=2,train='|'.join(r['id'] for r in train))
        errors=[]
        for dep,d in data.items():
            val=d[rate][k] if operator=='separate' else st.mean(x[k] for x in train)
            for x,r in d.items():
                if x==rate:continue
                errors.append(dict(base,deployment=dep,test=r['id'],predicted_W=val,observed_W=r[k],error_W=val-r[k],abs_error_W=abs(val-r[k])))
        assert len(errors)==8
        points+=errors;summary.append(dict(base,**stats(errors)))
    refs={(x['sample_id'],x['model_id']):x for x in read('validation/bw_predictions.csv') if x['regime'] in ('level','adjacent')}
    for dep,d in data.items():
        for k in ('C','R','B','net'):
            v=[a[k] for a in d.values()];half=(max(v)-min(v))/2
            bounds.append(dict(deployment=dep,quantity=k,min_W=min(v),max_W=max(v),constant_W=(max(v)+min(v))/2,minimax_AE_W=half,
                               **{'within_'+str(x)+'W':half<=x for x in limits}))
        for held in [(x,) for x in levels]+list(zip(levels,levels[1:])):
            tr=[x for x in levels if x not in held];test='__'.join(d[x]['id'] for x in held)
            def target(op):return op(held[-1])-(op(held[0]) if len(held)==2 else 0)
            def truth(k):return target(lambda x:d[x][k])
            def fit(k,model):
                vals=[d[t][k] for t in tr]
                if model in ('mean','median'):return target(lambda x:getattr(st,model)(vals))
                f=math.log2 if model=='log' else float
                m=st.linear_regression(list(map(f,tr)),vals)
                return target(lambda x:m.intercept+m.slope*f(x))
            if len(held)==2:
                for k in 'BR':
                    dn,dk=truth('N'),truth(k)
                    # Require both the omitted term and total to clear the rounding bound.
                    stable=abs(dk)>(2 if k=='B' else 3) and abs(dn)>max(5,1)
                    loss.append(dict(deployment=dep,test=test,fixed=k,known='G' if k=='B' else 'G,C',missed_W=dk,abs_missed_W=abs(dk),predicted_dN_W=dn-dk,
                                     **{'delta'+c+'_W':truth(c) for c in 'NGCBR'},net_R_change_W=truth('net'),
                                     signed_pct_N_start=100*dk/d[held[0]]['N'] if stable else None,signed_pct_dN=100*dk/dn if stable else None,
                                     relative_allowed=stable,rule='|ΔN|>5 W and component interval excludes zero'))
            for op in ('mean','median','linear','log','Clog_Rmean','Cmean_Rlog'):
                hybrid='_' in op
                spec=tuple(s[1:] for s in op.split('_')) if hybrid else (op,op)
                c,r=fit('C',spec[0]),fit('R',spec[1]);ec,er=c-truth('C'),r-truth('R')
                for route in (['split'] if hybrid else ['direct','split']):
                    name=op if hybrid else ('B_' if route=='direct' else 'CR_')+op
                    pred=fit('B',op) if route=='direct' else c+r
                    ref=refs[test,name]
                    assert set(ref['train_keys'].split())=={d[x]['id'] for x in tr}
                    assert abs(pred-float(ref['predicted_W']))<1e-6
                    error=pred-truth('B');terms={}
                    if route=='split':
                        terms=dict(pred_C_W=c,pred_R_W=r,eC_W=ec,eR_W=er,cross_W2=2*ec*er)
                        assert abs(error*error-ec*ec-er*er-2*ec*er)<1e-6
                        if op in ('linear','log','mean'):assert abs(pred-fit('B',op))<1e-6
                    folds.append(dict(deployment=dep,test=test,train=ref['train_keys'],holdout='adjacent' if len(held)==2 else 'level',
                                      region='extrapolate' if min(held)<min(tr) or max(held)>max(tr) else 'interpolate',model=name,route=route,
                                      nominal_s=len(tr)*900,observed_W=truth('B'),predicted_W=pred,error_W=error,abs_error_W=abs(error),**terms))
    for (h,m),v in groups(folds,'holdout','model').items():
        for attr in ('all','interpolate','extrapolate','BWQ','BWG'):
            f=[r for r in v if attr in ('all',r['region'],r['deployment'])]
            scores.append(dict(holdout=h,model=m,subset=attr,**stats(f),MSE_W2=st.mean(r['error_W']**2 for r in f),
                               **(dict(mean_cross_W2=st.mean(r['cross_W2'] for r in f),C_MSE_W2=st.mean(r['eC_W']**2 for r in f),R_MSE_W2=st.mean(r['eR_W']**2 for r in f)) if 'cross_W2'in f[0] else {})))
    assert len(folds)==len(refs)==180
    for name,rows in [('calibration_errors',points),('calibration',summary),('bounds',bounds),('folds',folds),('models',scores),('omission',loss)]:
        out(BW+name+'.csv',rows)
    print('Blackwell',len(points),len(folds),len(loss))
def roundings():
    import fitz
    source=R/'../step4/.runtime/h100/infra.pdf'
    with fitz.open(source) as p:tokens=p[8].get_text().split('System\n',1)[1].splitlines()
    windows={r['window_id']:r for r in read('orfeo/windows.csv') if r['source_id']=='O5P'}
    rows=[];points=[];pairs=[]
    for row in read('../step4/parameters/orfeo_serving.csv'):
        if tokens[0]==row['model']:tokens.pop(0)
        fields='active inactive output_tok_s gpu_usage_pct G_act_Wh G_inactive_Wh CPU_Wh R_Wh N_Wh facility'.split()
        vals=dict(zip(fields,tokens[:10]));del tokens[:10]
        key='O5'+row['id'];w=windows[key]
        assert all(float(vals[k])==float(row[k]) for k in fields[:-1])
        assert all(re.fullmatch(r'\d+\.\d{2}',vals[k]) for k in fields[2:-1])
        assert sha(source)==row['sha256']
        base=dict(window_id=key,table_row=row['id'],model=row['model'],active=int(vals['active']),inactive=int(vals['inactive']))
        t,g,j,c,o,n=[float(vals[k]) for k in 'output_tok_s G_act_Wh G_inactive_Wh CPU_Wh R_Wh N_Wh'.split()]
        idle=base['inactive']>0
        assert base['active']+base['inactive']==8 and (idle or j==0)
        rows.append(dict(base,**{k:vals[k] for k in fields[2:-1]},T_half_unit=.005,E_half_unit=.005,idle_half_unit=.005 if idle else 0,
                         structural_zero=not idle,source_sha256=row['sha256'],url='https://arxiv.org/pdf/2611.22160#page=9',unit='Wh/千生成词元',T_unit='生成词元/秒',Other_column='R_Wh'))
        assert all(abs(float(w[k+'_W'])-3.6*t*e)<1e-6 for k,e in [('N',n),('G',g+j),('C',c)])
        for assumption,quant,e,count in [('subtract','B',n-g-j,2+idle),('subtract','R',n-g-j-c,3+idle),('Other','B',o+c,2),('Other','R',o,1)]:
            lo,hi=e-count*.005,e+count*.005
            bounds=[v*3.6*u for v in (lo,hi) for u in (t-.005,t+.005)]
            v=e*3.6*t
            if assumption=='subtract':
                assert abs(v-float(w[quant+'_W']))<1e-6
                for suffix,u in [('_lo',min(bounds)),('_hi',max(bounds))]:assert abs(u-float(w[quant+suffix]))<1e-6
            points.append(dict(base,assumption=assumption,component=quant,E=e,E_columns=count,T=t,W=v,lo_W=min(bounds),hi_W=max(bounds)))
    for (model,h,k),v in groups(points,'model','assumption','component').items():
        for a,b in itertools.pairwise(sorted(v,key=lambda x:x['active'])):
            lo,hi=b['lo_W']-a['hi_W'],b['hi_W']-a['lo_W']
            pairs.append(dict(model=model,assumption=h,component=k,from_key=a['window_id'],to_key=b['window_id'],from_active=a['active'],to_active=b['active'],
                              delta_W=b['W']-a['W'],lo_W=lo,hi_W=hi,includes_zero=lo<=0<=hi,positive=lo>0,observed_action=False))
    for name,v in [('inputs',rows),('points',points),('differences',pairs)]:out(OR+name+'.csv',v)
    print('ORFEO',Counter((v['assumption'],v['component']) for v in pairs if v['positive']))
if __name__=='__main__':comparison();roundings()
