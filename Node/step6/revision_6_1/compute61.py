"""Rebuild research tables and figures from hash-bound primary data. No training or grading code."""
import sys,json,math,statistics,argparse
from pathlib import Path
from collections import defaultdict
V=Path(__file__).resolve().parent;R=V.parent
sys.path[:0]=[str(V),str(R/'src')]
from base6 import rows,write,digest
import gpu61,budget61
P=dict(info_mode='P',formal=False,observed_event=False,independently_validated=False)
X=dict(P,info_mode='X')
def locked(name):
    mf=V/'manifest60.csv'
    if digest(mf)!=gpu61.PIN:raise ValueError('manifest60')
    f=R/'results'/name
    row,=[r for r in rows(mf)if r['path']=='results/'+name]
    if digest(f)!=row['sha256']:raise ValueError(name)
    return rows(f)
def capacity(out):
    pairs=[z for z in locked('gpu_pairs.csv')if z['level']=='L1'and z['api_returnable']=='True']
    assert len({r['pair_id'] for r in pairs})==len(pairs)==330
    detail=[];summary=[]
    for h in [10000,30000]:
        for b in [250,500,1000]:
            nmore=nless=0;loss={};by_target=defaultdict(list)
            for r in sorted(pairs,key=lambda v:v['pair_id']):
                key=r['pair_id'];t=r['point_paper_row_id']
                y=float(r['g_ref_hat_W'])*float(r['k_hat']);g=float(r['P_point_total_W'])
                assert math.isclose(y,float(r['g_comb_supported_W']),abs_tol=1e-6,rel_tol=1e-10)and min(g,y)>0
                np=math.floor(h/(y+b));ng=math.floor(h/(g+b))
                extra=max(0.,np*(g+b)-h)
                assert (extra>0)==(np>ng)
                nmore+=np>ng;nless+=np<ng;loss[key]=extra;by_target[t].append(np!=ng)
                detail.append(dict(pair_id=key,budget_W=h,B_W=b,point_paper_row_id=t,slots_pred=np,
                    slots_actual_G=ng,over_W=extra,predicted_G_W=y,actual_G_W=g,over_pct_budget=100*extra/h,
                    changed=np!=ng,model_id=r['model_id'],**X))
            assert len(by_target)==88
            m=max(loss.values())
            summary.append(dict(budget_W=h,B_W=b,pred_more=nmore,equal=len(pairs)-nmore-nless,pred_less=nless,
                changed_pct_pair=100*(nless+nmore)/len(pairs),
                changed_pct_target_equal=100*statistics.mean(statistics.mean(v)for v in by_target.values()),
                max_over_W=m,max_over_pct_budget=100*m/h,max_over_pair_ids=' '.join(sorted(k for k,d in loss.items() if d==m)),
                pairs=len(pairs),targets=len(by_target),**X))
    write(out/'capacity_detail.csv',detail);write(out/'capacity.csv',summary)
    return dict(capacity_detail=len(detail),capacity=len(summary))
def endpoints(out):
    grid={(r['ref_id'],float(r['rho'])):r for r in locked('profile_grid.csv')}
    result=[];data=[]
    for ref in ('P0010','P0123'):
        full=float(grid[ref,1]['G_group_W'])
        for rho in [1,.5]:
            r=grid[ref,rho];g=float(r['G_group_W'])
            assert r['measured_W_input']=='False'and r['source']=='predicted' and math.isclose(full*float(r['k']),g)
            n=math.floor(10000/(g+250));u=10000/n-g if n else None
            stats=dict(slots_10kW_B250=n,B_limit_W=u,margin_W_per_node=u-250 if n else None,
                       slots_10kW_B250_G_plus_1pct=math.floor(10000/(1.01*g+250)))
            data.append(dict(ref_id=ref,rho=rho,G_W=g,**stats,**P))
        s=full-g
        z=dict(ref_id=ref,G_full_W=full,G_half_W=g,**stats)
        verdict={}
        for name,w in [('fixed_G',50),('free_3pct',50+.03*(full+g)),('common_3pct',50+.03*abs(s))]:
            z[name+'_lo_W']=s-w;z[name+'_hi_W']=s+w
            verdict[name+'_direction']='cut' if s>w else 'increase' if s< -w else 'uncertain'
        result.append(dict(**z,cut_center_W=s,**verdict,
            free_cut_sup=(s-50)/(full+g) if s>50 else None,common_cut_sup=(s-50)/abs(s) if s>50 else None,**P))
    write(out/'half_load.csv',result);write(out/'endpoint_slots.csv',data)
    return dict(half_load=len(result),endpoint_slots=len(data))
def build(out):
    if not __debug__:raise ValueError('禁用优化模式')
    out=out.resolve()
    if out.is_relative_to(R.parents[1]) and not (out.is_relative_to(R/'.runtime')or out.is_relative_to(V)):
        raise ValueError('项目内请使用 Node/step6/.runtime 下的新目录')
    out.mkdir(parents=True,exist_ok=False)
    counts={**gpu61.build(out),**budget61.build(out),**capacity(out),**endpoints(out)}
    work=gpu61.optional_workload(out)
    if work['status']=='PASS':counts['gpu_input_lengths']=work['rows']
    for table,n in counts.items():
        data=rows(out/(table+'.csv'));assert len(data)==n
        assert not any(str(x).strip().lower() in {'nan','inf','-inf','none'} for r in data for x in r.values()),table
    import charts61
    charts61.draw(out)
    print(json.dumps(dict(tables=counts,workload=work,figures=3),ensure_ascii=False))
if __name__=='__main__':
    cli=argparse.ArgumentParser();cli.add_argument('--out',required=True,type=Path)
    build(cli.parse_args().out)
