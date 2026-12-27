"""Rebuild the state denominators at run grain, keeping host replicas and exposure seconds separate."""
from base import *
def main():
    jobs=countmap(get('jobs.csv'),'run_id')
    old=countmap(get('known_groups.csv'),'configuration');assert len(jobs)==46
    support=countmap(get('energy.csv'),'run_id')
    q=defaultdict(list);h=defaultdict(list);allq=get('quarter.csv')
    for row in allq:
        if row['status']=='candidate':q[row['run_id']].append(row)
    for row in get('hours.csv'):h[row['run_id']].append(row)
    detail=[];profile=[]
    for key,x in jobs.items():
        a=q[key];b=h[key];n=int(x['hosts']);biz=x['business'];state=x['state'];tag=f'{biz}-{n:02}';en=support[key]
        assert x['host_set_equal']=='True'and x['job_id_matches']=='1'and int(x['nodes_requested'])==n and int(D(x['gpu_requested']))==4*n
        assert tag in old and all(r['state']==state and int(r['nodes'])==n for r in a+b+[en])
        assert not x['consumed_energy_raw_J']and not x['raw_Wh'] and en['eligible']=='False' and not en['raw_J_group']
        assert not any(r['N_W']for r in a+b)
        hours={int(r['i'])for r in b};valid={int(r['i'])for r in a}
        assert hours=={i//4 for i in valid if all(k in valid for k in range(4*(i//4),4*(i//4)+4))}
        known_sec=sum(D(t['GC_proxy_us'])/1000000 for t in a)
        detail.append(dict(run_id=key,configuration=tag,business=biz,job_nodes=n,state=state,job_q=len(a),job_h=len(b),
             host_q=n*len(a),host_h=n*len(b),q_common_s=known_sec,measured_node_s=known_sec*n,all_observed_valid_s=en['valid_s'],
             raw_J=x['consumed_energy_raw_J'],raw_Wh=x['raw_Wh'],eligible_ac=en['eligible'],scheduled_entry_utc=x['scheduler_start_utc'],
             complete_trajectory=False,usage='可查在运片段，禁止视为正常全程' if state=='CANCELLED'else'调度完成，未证明功率覆盖全程或全机'))
    def summarize(items):
        return dict(runs=len(items),completed=sum(t['state']=='COMPLETED'for t in items),cancelled=sum(t['state']=='CANCELLED'for t in items),
            job_q=sum(t['job_q']for t in items),job_h=sum(t['job_h']for t in items),host_q=sum(t['host_q']for t in items),host_h=sum(t['host_h']for t in items),
            eligible=sum(t['eligible_ac']=='True'for t in items),q_covered_node_s=sum(t['measured_node_s']for t in items))
    for c,r in sorted(old.items()):
        subset=[x for x in detail if x['configuration']==c]
        v=summarize(subset)
        assert all(v[k]==int(r[l])for k,l in [('runs','n'),('completed','complete'),('job_q','n_q'),('job_h','n_h')])
        profile.append(dict(configuration=c,nodes=r['hosts_per_job'],**v,restriction='NO_COMPLETED_RUN' if v['completed']==0 else 'observed_fragments_only',
            comment='仅在运片段及外部明确占用。禁推定正常完工时间、完整电量及阶段占比。'if not v['completed']else'存在正常终态，尚缺完整曲线与全路电量'))
    totals=[]
    for biz,state in sorted({(r['business'],r['state'])for r in detail}):
        totals.append(dict(business=biz,state=state,**summarize([r for r in detail if r['business']==biz and r['state']==state])))
    grand=summarize(detail);totals.append(dict(business='ALL',state='ALL',**grand))
    assert (grand['job_q'],grand['job_h'],grand['host_q'],grand['host_h'])==(334,62,1013,120)
    write('results/runs.csv',detail);write('results/profiles.csv',profile);write('results/terminal.csv',totals)
    print(grand)
if __name__=='__main__':main()
