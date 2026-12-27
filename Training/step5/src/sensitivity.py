"""Same-target comparisons across history schemes. Exploratory, no parameter estimation."""
from common import *
from statistics import median
from comparisons import CORE
def main():
    D=read(O/'results/job_scores.csv')
    J=keyed(O/'audit/groups.csv');H={j:set(z['host_set'].split('|')) for j,z in J.items()}
    hot={x['host_id'] for x in read(O/'results/shape/hot_minutes.csv') if x['above360']=='True'}
    G=bins(read(O/'registry/folds.csv'),'params_id');L=read(O/'results/locked.csv')
    Y={(z['run_id'],z['scheme'],z['method'],z['period']):z for z in D if int(z['native_scored'])}
    X=[];comparisons=[];composition=[];anchors=[];record=[];detail=[];support=[]
    for p in L:
        if not int(p['service']):continue
        j=p['run_id'];donors=G[p['params_id']];A=donors[0]
        assert len({z['used'] for z in donors})==1
        effective=set().union(*(H[x] for x in A['used'].split('|')))
        f=len(effective&H[j])/len(H[j])
        row=dict(scheme=p['scheme'],run_id=j,method=p['method'],branch=p['branch'],parameter=p['params_id'],hosts_used=len(effective),used_overlap=f,
              actual_shared_codes='|'.join(sorted(H[j]&effective)),target_high=bool(hot&H[j]),
              donor_LoRA_share=int(A['LoRA'])/int(A['jobs']),target=J[j]['business'])
        X.append(row)
    o={(r['scheme'],r['run_id'],r['method']):r for r in X}
    def compare(a,b,ids):
        u=[float(x['MAE_W']) for x in a];v=[float(x['MAE_W']) for x in b]
        diff=[a-b for a,b in zip(u,v)]
        if not diff:return dict(common=0)
        return dict(common=len(u),mae_A_W=avg(u),mae_B_W=avg(v),gain_W=avg(diff),median_W=median(diff),
                    positive=sum(z>1.e-6 for z in diff),negative=sum(z< -1.e-6 for z in diff),minimum_change_W=min(diff),maximum_change_W=max(diff),
                    worst=ids[diff.index(min(diff))],best=ids[diff.index(max(diff))],
                    bias_A_W=avg(float(x['bias_W']) for x in a),bias_B_W=avg(float(x['bias_W']) for x in b),
                    net_A_kWh=sum(float(x['group_net_kWh']) for x in a),net_B_kWh=sum(float(x['group_net_kWh']) for x in b),
                    valid_s=sum(float(x['valid_s']) for x in a))
    for target in ('all','LoRA','SD'):
        keys=[j for j in J if target in ('all',J[j]['business'])]
        for x,y in [('leave','prior'),('leave','disjoint'),('prior','prior_disjoint'),('disjoint','prior_disjoint'),('prior','prior_size')]:
            for m in CORE:
                ids=[j for j in keys if (j,x,m,'q15') in Y and (j,y,m,'q15') in Y]
                a=[Y[j,x,m,'q15'] for j in ids];b=[Y[j,y,m,'q15'] for j in ids]
                comparisons.append(dict(business=target,A=x,B=y,method=m,ids='|'.join(ids),**compare(a,b,ids)))
        for x in ('leave','prior','disjoint','prior_disjoint'):
            for m,n in [('C0','C1'),('C1','C2N'),('C1','C3B300')]:
                ids=[j for j in keys if (j,x,m,'q15') in Y and (j,x,n,'q15') in Y]
                sets=collections.defaultdict(list)
                for j in ids:
                    a=o[x,j,n];f=a['used_overlap']
                    for tag,v in [('richer_used_hosts','none' if f==0 else 'all' if f==1 else 'partial'),('high_host_present',str(a['target_high']))]:sets[tag,v].append(j)
                for (axis,z),group in sets.items():
                    a=[Y[j,x,m,'q15'] for j in group];b=[Y[j,x,n,'q15'] for j in group]
                    support.append(dict(business=target,scheme=x,baseline=m,model=n,axis=axis,level=z,**compare(a,b,group)))
            for p in ('first','later','q15','minute','hour','full'):
                for n in ('C3B60','C3B300','C3B900','C3B300_m30','C3B300_p30'):
                    ids=[j for j in keys if (j,x,'C1',p) in Y and (j,x,n,p) in Y]
                    a=[Y[j,x,'C1',p] for j in ids];b=[Y[j,x,n,p] for j in ids]
                    anchors.append(dict(business=target,scheme=x,period=p,model=n,**compare(a,b,ids)))
    for j in sorted(J,key=lambda x:J[x]['start_local']):
        hist=next(z for z in L if z['scheme']=='prior' and z['run_id']==j and z['method']=='C0')
        l=o.get(('prior',j,'C0'),{})
        f=o.get(('prior',j,'C1'),{})
        e=Y.get((j,'prior','C1','q15'),{});c=Y.get((j,'prior','C0','q15'),{})
        composition.append(dict(run_id=j,start=J[j]['start_local'],task=J[j]['business'],nodes=J[j]['node_count'],eligible=hist['history_n'],
            same_task=hist['same_business_n'],same_config=hist['same_business_nodes_n'],prior_LoRA_share=l.get('donor_LoRA_share'),C0_W=hist['run_W'],
            C1_status=f.get('branch','unknown'),C0_bias_W=c.get('bias_W'),C1_direct_bias_W=e.get('bias_W'),
            C1_gain_W=float(c['MAE_W'])-float(e['MAE_W']) if e else None,hot_code=bool(H[j]&hot)))
    for scheme in ('leave','prior','disjoint','prior_disjoint'):
        for m in CORE:
            for mode in ['native','service']:
                rows=[z for z in D if z['scheme']==scheme and z['method']==m and z['period']=='q15' and int(z['native_scored' if mode=='native' else 'scored'])]
                a=sum(float(z['host_sum_abs_kWh']) for z in rows);b=sum(float(z['group_abs_kWh']) for z in rows)
                c=sum(abs(float(z['group_net_kWh'])) for z in rows);d=abs(sum(float(z['group_net_kWh']) for z in rows))
                assert a+1e-9>=b>=c-1e-9 and c+1e-9>=d
                record.append(dict(scheme=scheme,method=m,support=mode,jobs=len(rows),host_absolute_kWh=a,group_by_window_absolute_kWh=b,
                    group_by_job_absolute_kWh=c,all_job_abs_net_kWh=d,host_cancel_fraction=1-b/a,time_cancel_fraction=1-c/b,job_cancel_fraction=1-d/c))
    for m,L in [('membership',X),('restrictions',comparisons),('composition',composition),('anchors',anchors),('subgroups',support),('cancellation',record)]:
        put('results/sensitivity/'+m+'.csv',L)
    print('Membership histories',len(X),'restriction checks',len(comparisons),'anchor checks',len(anchors))
if __name__=='__main__':main()
