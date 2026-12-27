from common import *
sys.path.insert(0,str(B/'prototype'))
from accounting import budget,capacity,peak,D,plain
def run():
    cas=read(Q/'plans/frozen.json')
    g,c=map(lambda k:D(str(cas['SD']['response']['ledger'][0]['parts_W'][k])),['G','C_proxy'])
    k=g+c
    lo=cas['LoRA']['response']['ledger'][0]['parts_W']
    kl=sum(D(str(lo[x])) for x in ['G','C_proxy'])
    assert abs(k-D('2711.1915450016313'))<D('1e-9') and abs(2*kl-D('5254.27074769'))<D('1e-7')
    vals=[]
    for x in rows(P/'audit/paper_columns.csv'):
        n=D(x['source_N_W']);b=n-sum(map(D,x['gpu_values_or_total'].split('|')))
        z=b-D(x['source_C_W']) if x['source_C_W'] else None
        vals.append(dict(evidence='paper_table_only',source=x['family'],host=x['host'],key=x['condition'],N_W=n,B_W=b,B_N_pct=b*100/n,R_table_W=z,R_table_N_pct=z*100/n if z is not None else None,eligible=False))
    table('results/shares.csv',vals)
    out=[];effects=[]
    for pct in (1,3,5):
        for u,v in [(0,0),(30,10),(70,30)]:
            bi=budget(1,None,3000,D(pct)/100,dict(G=u,C=v,R=0))
            raw=bi['raw_allow_R_W']
            common=dict(boundary='N input; C_proxy paired',N_reference_W=3000,tolerance_pct=pct,limit_W='',planned_nodes=1,per_node_R_limit_W='',assumptions='3000 W assumed. Absolute G and C bounds are what-if values',grade='scenario')
            if u==v==0:
                out.append(dict(case_id=f'R{pct}',scope='R contribution alone',G_allowance_W=None,C_allowance_W=None,remaining_W=bi['single_R_W'],decision='single term only',**common))
            out.append(dict(case_id=f'N{pct}_{u}_{v}',scope='total adverse signs',G_allowance_W=u,C_allowance_W=v,remaining_W=raw,usable_W=bi['allow_R_W'],deficit_W=bi['shortfall_W'],decision='positive room' if raw>0 else 'cannot guarantee / exhausted',**common))
    cap=[]
    for biz,y,block,counts in [('SD',k,1,[9,10,11]),('LoRA',kl,2,[8,10,12])]:
        for n in counts:
            for u,v in [(0,0),(30,10),(70,30)]:
                z=D(30000)/n-y-u-v
                out.append(dict(case_id=f'{biz}{n}_{u}_{v}',scope='capacity',boundary='mean node input with proxy',N_reference_W=None,tolerance_pct=None,G_allowance_W=u,C_allowance_W=v,remaining_W=None,limit_W=30000,planned_nodes=n,per_node_R_limit_W=z,decision='known+allowance exceed budget' if z<0 else 'conditional',assumptions=f'{n//block} independent {biz} jobs x {block} hosts; no idle outside this budget',grade='scenario',known_W=y,agents_per_job=block))
                for step in (-1,0,1):
                    r=z+step;arg=y+u+v
                    if step:
                        v0=capacity(30000,n,arg,[r],block);feasible=v0['possible'][0];nj=v0['max_jobs'][0]
                    else:
                        # Exact equality with repeating decimal H/n is evaluated symbolically.
                        nj=n//block;feasible=True
                    cap.append(dict(business=biz,hosts_per_job=block,planned_nodes=n,limit_W=30000,known_W=y,allowance_G_C_W=u+v,critical_R_W=z,delta_R_W=step,trial_R_W=r,nonnegative_trial=r>=0,physical_scenario_possible=feasible and r>=0,interpretation="arithmetic_only_negative_R" if r<0 else "nonnegative_trial",total_W=30000+n*step,possible=feasible,max_jobs=nj,max_hosts=nj*block))
    table('results/budget.csv',out);table('results/critical.csv',cap)
    for n in (1,10,1000):
        for sec in (900,3600,31536000):
            for d in (-100,-50,-1,1,10,30,50,90,100,150):
                effects.append(dict(grade='scenario',hosts=n,duration_s=sec,per_host_bias_W=d,relative_to_assumed_N_pct=100*d/3000,system_bias_kW=d*n/1e3,delta_kWh=d*n*sec/3.6e6,sign='prediction - target'))
    table('results/effects.csv',effects)
    table('results/stair.csv',[dict(R_W=r,**{'limit_W':30000,'assumed_mean_W':k+r,'max_hosts':capacity(30000,10,k,[r])['max_hosts'][0]}) for r in range(0,901)])
    truth=[2900,3100,2800,3200];est=[2900,3200,2900,3000];ts=[0,900,1800,2700];dur=[900]*4
    table('results/peak_control.csv',[dict(start_s=a,duration_s=b,reference_W=c,trial_W=d,grade='synthetic_only')for a,b,c,d in zip(ts,dur,truth,est)])
    save('results/peak_check.json',dict(grade='synthetic_only',**peak(truth,est,ts,dur)))
    save('results/t01.json',dict(known_W=float(k),LoRA_per_host_W=float(kl),B_ratio_pct=[float(f([v['B_N_pct']for v in vals])) for f in [min,max]],R_table_pct=[float(f([v['R_table_N_pct']for v in vals if v['R_table_N_pct'] is not None])) for f in [min,max]],matched_physical_R=0))
    print(read(O/'results/t01.json'))
if __name__=='__main__':run()
