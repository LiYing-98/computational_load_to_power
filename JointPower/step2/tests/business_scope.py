"""Independent metered/excluded population reconciliation based on sealed extracts.
The main procedure is reusable in read-only mode in business_offline.py.
"""
import argparse
import csv
import gzip
import hashlib
import json
import math
from datetime import datetime
from pathlib import Path

N = Path(__file__).resolve().parents[1]


def need(value,field):
    if not value: raise ValueError(field)


def rows(p):
    with (gzip.open(p,'rt',encoding='utf8',newline='') if p.suffix=='.gz' else p.open(encoding='utf8',newline='')) as f:
        yield from csv.DictReader(f,strict=True)


def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()


def scope(receipts,run):
    read = lambda p:json.loads(p.read_bytes())
    seal = read(run/'seal.json')
    for f in ('training.csv.gz','quarter.csv','summary.json'):
        need(sha(run/f)==seal[f],'metering seal '+f)
    result = read(run/'summary.json')
    identity = result['scenario_id']
    folder = receipts/identity
    verified = read(folder/'verification.json')
    index = read(folder/'input.json')
    info = index['manifest']
    need(sha(folder/'sealed.json')==verified['seal'],'business seal')
    for f in ('job_placement.csv.gz','quarter.csv'):
        need(sha(folder/f)==read(folder/'sealed.json')[f], 'business seal '+f)
    need(result['start']==info['start'] and info['business_version']==verified['business_version']==result['business_version'],
         'business origin')
    begin = datetime.fromisoformat(result['start'])
    seconds = lambda t:int((datetime.fromisoformat(t)-begin).total_seconds())
    length = seconds(result['end'])
    need(0<length<=seconds(info['end']) and result['duration_s']==length and length%900==0,'metering duration')
    jobs = {}
    for r in rows(run/'training.csv.gz'):
        k = r['job_id']
        need(k not in jobs, 'duplicate '+k)
        jobs[k]=r
    metered = set()
    future = set()
    opened = closed = total_cards = total_hosts = tail = 0
    for job in rows(folder/'job_placement.csv.gz'):
        k = job['job_id']
        a,b = seconds(job['start']),seconds(job['end'])
        s = min(b,length)-max(a,0)
        if s<=0:
            need(k not in jobs and a>=length, 'unexpected future '+k)
            future.add(k)
            continue
        metered.add(k)
        r = jobs[k]
        gpu,nodes = int(job['allocated_gpus']),int(job['nodes'])
        need(r['start']==job['start'] and r['end']==job['end'] and int(r['N'])==gpu and int(r['nodes'])==nodes,
             'job identity '+k)
        need(int(r['card_s'])==gpu*s and int(r['host_s'])==nodes*s and int(r['age_open_s'])==max(0,-a)
             and int(r['remaining_s'])==max(0,b-length) and int(r['remaining_gpu_s'])==gpu*max(0,b-length),
             'job exposure '+k)
        total_cards += gpu*s
        total_hosts += nodes*s
        opened += a<0
        closed += b>length
        tail += max(0,b-length)*gpu
    rejected,unstarted = set(),set()
    for row in rows(folder/'excluded.csv'):
        (rejected if row['reason']=='rejected' else unstarted).add(row['job_id'])
    need(metered==set(jobs) and not metered.intersection(rejected|unstarted|future) and
         len(metered|future)==verified['totals']['active_job_count'], 'metered set')
    need(total_cards==result['active_gpu_s'] and total_hosts==result['active_node_s'], 'metered physical totals')
    for key,target in (('kWh','train_gpu_kWh'),('pre_kWh','train_pre_kWh'),('cpu_kWh','train_cpu_kWh')):
        need(math.isclose(math.fsum(float(v[key]) for v in jobs.values()),result[target],
                          rel_tol=1e-9,abs_tol=1e-6),'metered energy '+key)
    q = 0
    for x,y in zip(rows(folder/'quarter.csv'),rows(run/'quarter.csv')):
        need(x['start']==y['start'] and x['end']==y['end'] and int(x['training_s'])==int(y['active_node_s'])
             and int(x['train_gpu_s'])==int(y['active_gpu_s']) and int(x['infer_gpu_s'])==int(y['inference_gpu_s'])
             and int(x['bare_s'])+int(x['inactive_s'])==int(y['unused_gpu_s'])
             and int(x['whole_gpu_s'])==int(y['whole_gpu_s']), 'window '+str(q))
        q += 1
    need(q*900==length, 'window coverage')
    digest=lambda x:hashlib.sha256(json.dumps(sorted(x),separators=(',',':')).encode()).hexdigest()
    return dict(status='PASS',scenario_id=identity,business_version=info['business_version'],formal=False,
                source='synthetic',start=result['start'],end=result['end'],duration_s=length,quarters=q,
                period_jobs=len(metered),opening_in_progress=opened,closing_in_progress=closed,
                closing_remaining_card_s=tail,card_s=total_cards,host_s=total_hosts,
                training_gpu_kWh=result['train_gpu_kWh'],training_cpu_proxy_kWh=result['train_cpu_kWh'],
                annual_business_jobs=len(metered|future),start_at_or_after_slice_before_business_end=len(future),
                rejected_before_allocation=len(rejected),start_at_or_after_business_end=len(unstarted),
                warmup_completed_before_period=verified['totals']['prehistory_completed_jobs'],
                duplicate_or_unexpected_jobs=0,excluded_card_s=0,excluded_training_gpu_kWh=0,
                metered_ids_sha256=digest(metered),future_ids_sha256=digest(future),
                rejected_ids_sha256=digest(rejected),unstarted_ids_sha256=digest(unstarted))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--case',nargs='+',default=list('CDBA'))
    ap.add_argument('--business',type=Path,default=N/'audit/business')
    ap.add_argument('--results',type=Path,default=N/'results')
    options=ap.parse_args()
    for code in options.case:
        result = scope(options.business,options.results/code/'base')
        out = options.business/result['scenario_id']/'metered_scope.json'
        out.write_text(json.dumps(result,ensure_ascii=False,indent=1)+'\n',encoding='utf8')
        print(code,result['period_jobs'],'metered,',result['rejected_before_allocation'],'rejected,',
              result['start_at_or_after_slice_before_business_end'],'outside power slice,',
              result['start_at_or_after_business_end'],'unstarted at business-period end')

