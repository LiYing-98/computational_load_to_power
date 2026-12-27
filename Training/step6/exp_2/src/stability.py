"""Post hoc intersections across alternative supplies and mutually exclusive states."""
from lib import *
def main():
    ans=[];cases=[];grouped=defaultdict(list)
    for r in rows('results/remaining.csv'):
        t=r['branch_id'].split('.')
        grouped[tuple(r[k] for k in 'scale hosts reserve_W count12'.split())+tuple(t[:2])].append(r)
    for (scale,n,h,count,hw,disk),r in grouped.items():
        assert len(r)==20
        for vendor in ('HPE','Delta','both'):
            v=[x for x in r if vendor=='both'or x['family']==vendor]
            for rule in ('idle_typical','disk_typical','disk_and_nic_stress'):
                eligible=[x for x in v if rule=='disk_and_nic_stress' or
                          (rule=='disk_typical' and x['branch_id'].endswith('.typical'))or
                          x['branch_id'].endswith('.idle.typical')]
                omitted=sum(not x['signed_rest_min_W']for x in eligible)
                lo=hi=xl=xh=None;tie1=tie2=''
                if not omitted:
                    a=max(eligible,key=lambda x:Q(x['signed_rest_min_W']))
                    b=min(eligible,key=lambda x:Q(x['signed_rest_max_W']))
                    tie1=a['family']+'_'+a['branch_id'];tie2=b['family']+'_'+b['branch_id']
                    low=Q(a['signed_rest_min_W']);high=Q(b['signed_rest_max_W'])
                    if low<=high:
                        lo=low;hi=high
                        if high>=0:xl=max(0,lo);xh=hi
                ans.append(dict(scale=scale,hosts=n,reserve_W=h,count12=count,count54=int(count)*2,hardware=hw,storage=disk,
                        family=vendor,states=rule,alternatives=len(eligible),unsupported=omitted,
                        Y_low_W=lo,Y_high_W=hi,X_low_bridge0_W=xl,X_high_bridge0_W=xh,binding_low=tie1,binding_high=tie2,
                        result='UNSUPPORTED_OPTION' if omitted else 'NO_COMMON_CENT' if lo is None else 'COMMON',
                        grade='C',meaning='Y=X+Δ，各状态、来源和该尺度各窗共用同一合量。按互斥方案求交，非实测范围'))
    save('results/stability.csv',ans)
    for scale,g in groups(rows('results/pathways.csv'),'scale').items():
        for h,f in groups(g,'reserve_W').items():
            assert len(f)==18 and all(x['skipped']=='0'for x in f)
            for n in (9,10,11):
                values=[Q(30000)-n*(Q(x['peak_W'])+Q(h))for x in f]
                cases.append(dict(scale=scale,hosts=n,reserve_W=h,scenarios=len(f),permitted=sum(x>=0 for x in values),
                    min_batch_margin_W=min(values),max_batch_margin_W=max(values),
                    min_jobs=min(int(x['max_jobs'])for x in f),max_jobs=max(int(x['max_jobs'])for x in f),
                    grade='C',basis='两种1+2曲线各9个U试点计数，不代表概率或认可配置'))
    save('results/grid_summary.csv',cases)
    print(len(ans),Counter(r['result']for r in ans),len(cases))
if __name__=='__main__':main()
