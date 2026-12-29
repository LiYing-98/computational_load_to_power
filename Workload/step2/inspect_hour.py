"""Single-hour reader for the recorded workload. Does not invoke the generators."""
import sys
sys.dont_write_bytecode=True
import argparse
from engine.base import output_path,read_csv,load,encode,require
import json

def query(folder,hour):
    meta=load(folder/'run.json')
    require(0<=hour<meta['hours'],'hour_index outside recorded period')
    base=next(x for x in read_csv(folder/'hourly.csv') if int(x['hour_index'])==hour)
    begin=hour*3600
    end=begin+3600
    running=[];waiting=[];held=ns=gs=0
    for row in read_csv(folder/'training/ledger.csv'):
        submit=int(row['submit'])
        if submit>=end or row['status']!='accepted':continue
        first,last=int(row['start']),int(row['end'])
        if last<=begin:continue
        n=int(row['needed_hosts']);g=int(row['gpu_num'])
        identity=dict(job_id=row['job_id'],needed_hosts=n,gpus=g,submit_s=submit,start_s=first,end_s=last,wait_s=int(row['wait_s']))
        if first>=end:
            waiting.append(dict(**identity,wait_so_far_s=end-submit))
            continue
        dt=min(end,last)-max(begin,first)
        if last>=end:held+=n
        ns+=dt*n;gs+=dt*g
        running.append(dict(**identity,overlap_s=dt,hosts=json.loads(row['hosts'])))
    for k,v in [('active_jobs',len(running)),('queue_end_jobs',len(waiting)),('active_node_s',ns),('active_gpu_s',gs)]:
        require(int(base['train_'+k])==v,k+' mismatch')
    return dict(summary=base,training_free_hosts_just_before_end=meta['inventory']['training_hosts']-held,
                clock='seconds relative to report start, waiting before right boundary; wait_s is total eventual wait',
                active=running,queued=waiting)
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('scenario')
    ap.add_argument('hour_index',type=int)
    args=ap.parse_args()
    print(encode(query(output_path(args.scenario),args.hour_index)))
