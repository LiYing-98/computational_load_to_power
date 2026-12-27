"""Export one minimal training record per independent source group.
The separate forecast process consumes only the permitted rows, never the scoring table.
"""
from common import *
def main():
    jobs=keyed(O/'results/jobs.csv')
    stages=bins(read(O/'results/meter/stages.csv'))
    groups=keyed(O/'audit/groups.csv')
    hist=[]
    for j,z in sorted(jobs.items()):
        assert z['group_id']==groups[j]['group_id'] and z['business']==groups[j]['business']
        r=dict(run_id=j,business=z['business'],nodes=z['hosts'],full_W=z['cpu_proxy_mean_W'])
        for a in stages[j]:
            r[a['position']+a['split_s']+'_W']=a['cpu_W'] if float(a['valid_s'])>0 else None
        assert len(r)==10 and float(z['valid_s'])>0
        hist.append(r)
    put('registry/history.csv',hist)
    put('audit/host_sets.csv',[dict(run_id=k,host_set=g['host_set']) for k,g in sorted(groups.items())])
if __name__=='__main__':main()
