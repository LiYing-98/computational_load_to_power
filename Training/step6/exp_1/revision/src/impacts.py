"""Counting errors in equivalent synchronous-load conditions. Separate real intervals from unit annualisation."""
from base import *
def main():
    all_rows=rows(at('results/deployment_risk.csv'))
    report=[]
    for mode,sc in sorted({(r['mode'],r['scale'])for r in all_rows}):
        block=[x for x in all_rows if x['mode']==mode and x['scale']==sc];ok=[r for r in block if r['comparable_W']]
        high=[x for x in ok if int(x['count_high'])];low=[x for x in ok if int(x['count_low'])]
        mx=max(ok,key=lambda r:D(r['over_at_proposed_W']))
        report.append(dict(mode=mode,scale=sc,n=len(block),compared=len(ok),unknown=len(block)-len(ok),baseline_hosts=block[0]['proposed'],
         estimate_too_high_windows=len(high),estimate_too_low_windows=len(low),equal_windows=len(ok)-len(high)-len(low),
         max_count_high=max(int(x['count_high'])for x in ok),max_count_low=max(int(x['count_low'])for x in ok),
         max_excess_proposed_W=mx['over_at_proposed_W'],max_excess_ten_W=max(D(x['over_at_ten_W'])for x in ok),
         worst_run=mx['run_id']if high else None,worst_i=mx['i']if high else None,
         exposure_proposed_kWh=sum(D(x['over_at_proposed_W'])*D(x['s'])for x in ok)/3600000,
         scope='同窗功率等幅复制的条件对比，不是多机同时观测或预测验证'))
    write('results/risk_summary.csv',report)
    exposures=rows(at('results/occupancy.csv'));plans=[]
    for n in sorted({x['plan']for x in exposures}):
        obs=[r for r in exposures if r['plan']==n]
        active=sum(D(r['s'])for r in obs if r['declared_active']=='True')
        known=sum(D(r['s'])for r in obs if r['matched_known']=='True')
        plans.append(dict(name=n,ledger_node_s=sum(D(r['s'])for r in obs),active_node_s=active,matched_node_s=known,
            conditional_50W_active_kWh=active*50/3600000 if active else None,
            conditional_50W_matched_kWh=known*50/3600000 if known else None,
            note='给定时段内的分项偏差传播，缺报不填，非全年或任务总量'))
    write('results/occupancy_summary.csv',plans)
    # Decimal step applied to common supports, without importing the capacity function.
    rows_out=[];v=rows(at('results/scales.csv'))
    k=D(countmap(get('known_groups.csv'),'configuration')['SD-01']['frozen_W'])
    for name,base in [('frozen',k)]+[(r['sample']+'_'+r['scale'],D(r['max_K_W']))for r in v if r['mode']=='R240']:
        for a in (0,40):
            h=D(3000)-base-a
            u=(h*100//1)/100
            assert u>=0 and u<=h<u+D('.01')
            rows_out.append(dict(support=name,allowance_W=a,base_W=base,headroom_W=h,executed_W=f'{u:.2f}',
                 next_W=u+D('.01'),ten_margin_executed_W=(h-u)*10,ten_margin_next_W=(h-u-D('.01'))*10,
                 max_uniform_hosts_if_R240=int(30000//(base+a+240)),real_AC_measured=False))
    write('results/scale_thresholds.csv',rows_out)
    print('R04',len(report),'risk cells,',len(plans),'plans')
    for r in report:
        if r['mode']in ['HPE_150','Delta_150','R240']:print(r['mode'],r['scale'],r['baseline_hosts'],r['estimate_too_high_windows'],r['estimate_too_low_windows'],str(r['max_excess_proposed_W'])[:10])
if __name__=='__main__':main()
