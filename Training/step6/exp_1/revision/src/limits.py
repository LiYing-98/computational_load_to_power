"""Additional laboratory-anchor boundary tests and summary denominators for the report."""
from base import *
sys.path.insert(0,str(B/'prototype'))
from supply import branch,curve
def main():
    tests=[]
    for tag,voltage in itertools.product(['Delta','HPE','Delta_nominal'],[12,54]):
        knots=curve(tag,voltage)
        for pos,x in [('low_minus',knots[0][0]-Fr(1,100)),('low',knots[0][0]),('middle',knots[2][0]),('rated',Fr(3000)),('above',Fr(300001,100)),('endpoint',knots[-1][0])]:
            y,p=branch(tag,voltage,x,1)
            ok=(knots[0][0]<=x<=knots[-1][0]) and x<=3000
            assert bool(p)==ok
            if ok:
                assert 0<y['eta']<=1
                if x in dict(knots):assert p==x/dict(knots)[x]
            else:assert y['missing']
            tests.append(dict(model=tag,rail=voltage,point=pos,output_exact_W=str(x),output_W=float(x),accepted=ok,input_W=float(p)if p else None,reason=y['missing']))
    write('tests/anchor_boundaries.csv',tests)
    obs=rows(at('results/full_span.csv'))
    e=list(map(lambda t:D(t['signed_W']),obs))
    tail=dict(runs=len(e),valid_s=sum(D(t['valid_s'])for t in obs),tail_usable_s=sum(D(t['tail_active_s'])for t in obs),
        measured_parts_kWh=sum(D(t['known_kWh'])for t in obs),run_MAE_W=sum(abs(v)for v in e)/len(e),
        run_MAPE_pct=100*sum(abs(v)/D(t['full_K_W'])for t,v in zip(obs,e))/len(e),under=sum(v<0 for v in e))
    v=rows(at('results/observations.csv'))
    split=defaultdict(list)
    for x in v:
        if x['scale']=='q'and int(x['i'])<24:split[x['run_id']].append(x)
    effect=[]
    for run,lst in split.items():
        wg=sum(D(x['G_W'])*D(x['s'])for x in lst)/sum(D(x['s'])for x in lst)
        wc=sum(D(x['C_W'])*D(x['s'])for x in lst)/sum(D(x['s'])for x in lst)
        old={int(x['i'])for x in lst if D(x['K_W'])+240>3000}
        flatc={int(x['i'])for x in lst if D(x['G_W'])+wc+240>3000}
        flatg={int(x['i'])for x in lst if D(x['C_W'])+wg+240>3000}
        effect.append(dict(run_id=run,G_span_W=max(D(x['G_W'])for x in lst)-min(D(x['G_W'])for x in lst),
            C_span_W=max(D(x['C_W'])for x in lst)-min(D(x['C_W'])for x in lst),actual_q=len(old),flat_C_q=len(flatc),
            flat_G_q=len(flatg),flat_C_removed=len(old-flatc),flat_C_added=len(flatc-old),flat_G_removed=len(old-flatg),flat_G_added=len(flatg-old)))
    write('results/replacement_crossings.csv',effect)
    r=dict(anchor_probes=len(tests),full_span=tail,flat_C_lost=sum(x['flat_C_removed'] for x in effect),
        flat_C_gained=sum(x['flat_C_added']for x in effect))
    save('tests/limit_summary.json',r);print(r)
if __name__=='__main__':main()
