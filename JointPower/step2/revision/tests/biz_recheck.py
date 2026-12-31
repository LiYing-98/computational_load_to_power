"""Independent, standard-library readback. No import of JP2, JP132, upstream calculators
or the external answer key. Run ONLY after biz_index.py has sealed all four sets."""
from pathlib import Path
from array import array
from collections import Counter, defaultdict
from decimal import Decimal, localcontext
from datetime import datetime,timedelta
import argparse
import csv
import gzip
import hashlib
import json
import time

NEW = Path(__file__).resolve().parents[1]
W = NEW.parents[2]/'Workload/step2'


def check(ok, condition):
    if not ok:
        raise ValueError(condition)


def rows(p):
    with (gzip.open(p,'rt',encoding='utf8',newline='') if p.suffix=='.gz'
          else p.open(encoding='utf-8-sig',newline='')) as f:
        yield from csv.DictReader(f,strict=True)


def read(p):
    return json.loads(p.read_bytes())


def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def intervals(dest,left,right,n):
    # Integrate raw job intersections directly into destination windows.
    q,r = left//900, (right-1)//900
    if q==r:
        dest[q] += n*(right-left)
    else:
        dest[q] += n*((q+1)*900-left)
        for k in range(q+1,r): dest[k] += n*900
        dest[r] += n*(right-r*900)


def verify(case,out):
    t0 = time.perf_counter()
    out = out/case
    source,external = W/'results'/case, W/'audit'/case
    raw = source/'business'
    seal = read(out/'sealed.json')
    for f,d in seal.items():
        check(sha(out/f)==d,'unsealed business input '+f)
    receipt = read(out/'input.json')
    info = read(raw/'manifest.json')
    check(info==receipt['manifest'] and info['scenario_id']==case, 'manifest identity')
    origin = datetime.fromisoformat(info['start'])
    def sec(t):
        return int((datetime.fromisoformat(t)-origin).total_seconds())
    def iso(t):
        return (origin+timedelta(seconds=t)).isoformat()
    T = sec(info['end'])
    ref = read(external/'physical_summary.json')
    summary = read(source/'summary.json')
    check(ref['scenario_id']==case and info['business_version']==ref['business_version']==summary['business_version'],
          'identity mismatch')
    queue = summary['training']
    hosts = list(rows(out/'hosts.csv'))
    check([r['host_id'] for r in hosts] == [r['host_id'] for r in rows(source/'inventory.csv')], 'host identity')
    H = [r['host_id'] for r in hosts]
    hostnum = {h:i for i,h in enumerate(H)}
    allcards = sum(int(h['installed_gpus']) for h in hosts)
    jobs = {r['job_id']:r for r in rows(raw/'training_jobs.csv')}
    slots = receipt['files']['business/training_slots.csv']['rows']
    # Rebuild a compact mapping keyed by *raw* slot row (not by job sort order).
    card_index = array('Q',[0])*(slots+1)
    job_hosts = {}
    totals = Counter()
    nj = {j:i+1 for i,j in enumerate(jobs)}
    tt,gt,unused = [[0]*(T//900) for _ in range(3)]
    for r in rows(out/'job_placement.csv.gz'):
        j = r['job_id']
        check(j in jobs and j not in job_hosts and all(r[k]==v for k,v in jobs[j].items()),f'job declaration {j}')
        occupied = {}
        for token in r['slot_runs'].split('|'):
            h,m,p = token.split(':')
            h,m,p = int(h),int(m,16),int(p)
            check(0 < m < 1<<int(hosts[h]['installed_gpus']) and not occupied.get(H[h],0)&m,f'mask {j} {token}')
            occupied[H[h]] = occupied.get(H[h],0)|m
            code = (nj[j]<<32)+(h<<16)
            while m:
                bit = m & -m
                if p<1 or card_index[p]:
                    raise ValueError(f'row collision {p} {j}')
                card_index[p] = code+(bit.bit_length()-1)
                m ^= bit
                p += 1
        job_hosts[j] = set(occupied)
        n = sum(v.bit_count() for v in occupied.values())
        check(int(r['allocated_gpus'])==n and int(r['nodes'])==len(occupied),f'host/card counts {j}')
        a, b = sec(r['start']),sec(r['end'])
        x, y = max(0,a),min(T,b)
        check(x<y and a>=sec(r['submit']) and b-a==int(r['sampled_duration_s']),f'job chronology {j}')
        intervals(tt,x,y,len(occupied))
        intervals(gt,x,y,n)
        totals['opening_running_jobs'] += a<0<b
        totals['start_exactly_at_origin'] += a==0
        totals['closing_running_jobs'] += a<T<b
        totals['remaining_running_card_s'] += max(0,b-T)*n
        totals['over64_card_s'] += (y-x)*n*(n>64)
        totals['over64_jobs'] += n>64
        totals['max_gpus'] = max(n,totals['max_gpus'])
    check(job_hosts.keys()==jobs.keys(),'job coverage')
    # Compare raw registration on every line; streamed no grouping assumptions.
    context = {j:(v['start'],v['end'],i<<32) for i,(j,v) in enumerate(jobs.items(),1)}
    k = 0
    with (raw/'training_slots.csv').open(encoding='utf-8-sig',newline='') as f:
        reader = csv.reader(f,strict=True)
        check(next(reader)==['job_id','host_id','slot','start','end'],'training_slots header')
        for k,(j,h,i,a,b) in enumerate(reader,1):
            x,y,code = context[j]
            if a!=x or b!=y or card_index[k] != code+(hostnum[h]<<16)+int(i):
                raise ValueError(f'raw slot {k} {j} {h}/{i} [{a},{b})')
    check(k==slots,'placement length')
    del card_index
    for r in rows(raw/'card_states.csv'):
        intervals(unused,sec(r['start']),sec(r['end']),1)
    # Queue evidence is never consumed in production.
    excluded = []
    opening_queue = 0
    before = set()
    ids = set()
    for r in rows(source/'training/ledger.csv'):
        j = r['job_id']
        check(j not in ids, 'duplicate ledger '+j)
        ids.add(j)
        if r['status']=='accepted' and int(r['end'])<=0:
            check(j not in jobs and int(r['year_node_s'])==int(r['year_gpu_s'])==0, 'warm-up metered '+j)
            before.add(j)
            continue
        if r['status']=='rejected' or int(r['start']) >= T:
            reason = 'rejected' if r['status']=='rejected' else 'unstarted_year_end'
            check(j not in jobs and int(r['year_node_s'])==int(r['year_gpu_s'])==0, 'excluded but metered '+j)
            excluded.append(dict(job_id=j,reason=reason,source_reason=r['reason'],submit_s=r['submit'],
                                 start_s=r['start'],end_s=r['end'],metered_training_card_s=0))
            continue
        check(r['status']=='accepted' and j in jobs, 'ledger missing job '+j)
        v = jobs[j]
        opening_queue += int(r['submit'])<0<=int(r['start'])
        check(all(sec(v[k])==int(r[k]) for k in ('start','end','submit')) and set(json.loads(r['hosts']))==job_hosts[j],
              'ledger schedule conflict '+j)
        check(int(r['gpu_num'])==int(v['allocated_gpus']), 'ledger card count '+j)
    rejected = {r['job_id'] for r in excluded if r['reason']=='rejected'}
    unstarted = {r['job_id'] for r in excluded if r['reason']=='unstarted_year_end'}
    check(ids==set(jobs)|before|rejected|unstarted,'ledger population')
    check({r['job_id'] for r in rows(source/'training/after_year.csv')}==unstarted, 'after-year ledger')
    with (out/'excluded.csv').open('w',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=['job_id','reason','source_reason','submit_s','start_s','end_s','metered_training_card_s'])
        writer.writeheader()
        writer.writerows(excluded)
    totals.update(dict(active_job_count=len(jobs),unstarted_year_end=len(unstarted),rejected_jobs=len(rejected),
                       prehistory_completed_jobs=len(before),opening_queue_jobs=opening_queue,executed_node_s=sum(tt),executed_gpu_s=sum(gt)))
    for k in ('executed_node_s','executed_gpu_s','active_job_count','rejected_jobs','opening_running_jobs',
              'opening_queue_jobs','closing_running_jobs','unstarted_year_end'):
        check(queue[k]==totals[k],f'{case} {k} {queue[k]} != {totals[k]}')
    # Derive resident card counts from the original assignment, without multiplying by rho.
    physical = {(r['instance_id'],r['host_id'],int(r['slot'])) for r in rows(raw/'inference_slots.csv')}
    decoded = {(r['instance_id'],r['host_id'],int(k)) for r in rows(out/'instances.csv') for k in r['slots'].split('|')}
    check(physical==decoded, 'instance occupancy')
    loads = {(r['group_id'],r['start']):r for r in rows(out/'loads.csv')}
    demand = {}
    def as_dec(x): return Decimal(x)
    with localcontext() as ctx:
        ctx.prec = 128
        for g in receipt['groups']:
            zero = batch = combined_zero = full = 0
            batch_levels = set()
            count = 0
            for r in rows(source/'inference'/g/'hourly.csv'):
                v = loads[g,r['time_beijing']]
                a,b,c = [as_dec(v[k]) for k in ('rho_online_exec','rho_batch_exec','rho_exec')]
                check(a+b==c and all(v[k]==r[k] for k in ('rho_online_exec','rho_batch_exec','rho_exec')),
                      f'{g} exact rho {v}')
                combined_zero += c==0
                full += c==1
                count += 1
                if as_dec(r['rho_online_demand'])==0:
                    zero += 1
                    batch += b>0
                    batch_levels.add(b)
            item = summary['inference'][g]
            check(count==T//3600 and zero==item['zero_demand_hours'] and combined_zero==item['zero_exec_hours']
                  and full==item['full_hours'],f'{g} load count')
            demand[g] = dict(hours=count,online_zero_h=zero,batch_positive_when_online_zero_h=batch,
                             batch_min_max_when_online_zero=[str(min(batch_levels)),str(max(batch_levels))] if batch_levels else [],
                             combined_zero_h=combined_zero,combined_full_h=full)
    quarter, hourly = list(rows(external/'physical_quarters.csv')),list(rows(external/'physical_hourly.csv'))
    q = list(rows(out/'quarter.csv'))
    check(len(q)==len(quarter)==T//900==4*len(hourly), 'missing windows')
    for i,r in enumerate(q):
        check(r['start']==quarter[i]['start']==iso(i*900) and r['end']==iso((i+1)*900)
              and int(quarter[i]['window_index'])==i, f'window time {i}')
        check(tt[i]==int(r['training_s'])==int(quarter[i]['active_node_s']) and
              gt[i]==int(r['train_gpu_s'])==int(quarter[i]['active_gpu_s']),f'training seconds {i}')
        check(int(r['bare_s'])+int(r['inactive_s'])==unused[i] and int(r['infer_gpu_s'])==len(physical)*900
              and int(r['whole_gpu_s'])+gt[i]+unused[i]+len(physical)*900==allcards*900,f'card balance {i}')
        check(sum(int(r[k+'_s']) for k in ('training','inference','idle','standby','off'))==len(H)*900,
              f'host balance {i}')
    for i,r in enumerate(hourly):
        check(i==int(r['hour_index']) and sum(tt[4*i:4*i+4])==int(r['active_node_s']) and
              sum(gt[4*i:4*i+4])==int(r['active_gpu_s']),f'hour {i}')
    href = {r['host_id']:r for r in rows(external/'physical_hosts.csv')}
    check(set(href)==set(H),'physical host list')
    for r in hosts:
        h = r['host_id']
        v = href[h]
        check(v['installed_gpus']==r['installed_gpus'] and
              all(v[k+'_node_s']==r[k+'_s'] for k in ('training','inference','idle','off','standby'))
              and r['train_gpu_s']==v['active_gpu_s'] and r['infer_gpu_s']==v['inference_gpu_s'] and
              int(r['bare_s'])+int(r['inactive_s'])==int(v['unused_gpu_s']), 'host totals '+h)
    totals.update(dict(inference_gpu_s=T*len(physical),unused_gpu_s=sum(unused),installed_gpu_s=T*allcards,
                       whole_gpu_s=sum(int(r['whole_gpu_s']) for r in q),hours=len(hourly),
                       windows=len(q),hosts=len(H),jobs=len(jobs)))
    for k in ('hosts','jobs','windows','hours','executed_node_s','executed_gpu_s','inference_gpu_s','unused_gpu_s'):
        check(totals[k]==ref[k], k+' summary')
    result = dict(case=case,business_version=info['business_version'],status='PASS',source='synthetic',
                  formal=False,scope='business only, no power predictor',seal=sha(out/'sealed.json'),
                  checked_raw_training_slots=slots,checked_inference_slots=len(physical),
                  ledger_jobs=len(ids),totals=dict(totals),demand=demand,max_integer_difference=0,
                  excluded=sha(out/'excluded.csv'),duration_s=time.perf_counter()-t0)
    (out/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=1)+'\n',encoding='utf8')
    print(case,'PASS',len(q),len(hourly),len(jobs),len(rejected),len(unstarted),flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,default=NEW/'audit/biz')
    ap.add_argument('--case',nargs='+',default=['C_crossday','B_leap_2040','custom_example','A_baseline_2025'])
    options = ap.parse_args()
    for name in options.case: verify(name,options.out)

