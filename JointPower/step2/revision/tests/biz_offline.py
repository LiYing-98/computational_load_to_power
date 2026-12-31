"""Independent package-only verification. No model imports, original tables, caches
or predetermined numerical anchors. Python 3.11+ standard library."""
from pathlib import Path
from datetime import datetime,timedelta
from collections import defaultdict, Counter
from decimal import Decimal,localcontext
import hashlib
import csv
import gzip
import json
import math
import argparse
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from biz_scope import scope

N = Path(__file__).resolve().parents[1]
DEFAULT = N/'audit'


def check(ok,what):
    if not ok: raise ValueError(what)


def equal(a,b,what):
    check(math.isclose(float(a),float(b),abs_tol=1e-6,rel_tol=1e-9),what)


def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()


def read(p): return json.loads(p.read_bytes())


def rows(p):
    with (gzip.open(p,'rt',encoding='utf8',newline='') if p.suffix=='.gz'
          else p.open(encoding='utf-8-sig',newline='')) as f:
        yield from csv.DictReader(f,strict=True)


def unique(stream,key):
    result = {}
    for r in stream:
        k = r[key]
        if k in result: raise ValueError(f'duplicate {k}')
        result[k]=r
    return result


def unpack(path,anchors):
    seal = read(path/'sealed.json')
    for f,h in seal.items(): check(sha(path/f)==h, 'seal '+f)
    info,receipt = read(path/'input.json'),read(path/'verification.json')
    check(receipt['seal']==sha(path/'sealed.json') and receipt['status']=='PASS', 'business receipt')
    check(receipt['excluded']==sha(path/'excluded.csv'), 'queue seal')
    meta = info['manifest']
    check(meta['scenario_id']==path.name and meta['business_version']==receipt['business_version'], 'identity')
    start = datetime.fromisoformat(meta['start'])
    sec = lambda t: int((datetime.fromisoformat(t)-start).total_seconds())
    end = sec(meta['end'])
    # Rebuild occupancy independently from assignment masks, not annual output.
    hosts = list(rows(path/'hosts.csv'))
    names = [h['host_id'] for h in hosts]
    widths = [int(h['installed_gpus']) for h in hosts]
    cards = sum(widths)
    state = [0]*len(hosts)
    slot_time = [0]*len(hosts)
    check(len(hosts)==len(set(names))==info['hosts'] and cards==info['cards'], 'installed closure')
    for i,h in enumerate(hosts):
        check(int(h['host_index'])==i and
              sum(int(h[k+'_s']) for k in ('training','inference','idle','standby','off'))==end and
              sum(int(h[k+'_s']) for k in ('bare','inactive','train_gpu','infer_gpu','whole_gpu'))==end*widths[i],
              'host balance '+names[i])
    nslots = info['files']['business/training_slots.csv']['rows']
    line_seen = bytearray(nslots)
    alljobs,selected = set(),{}
    xdelta = defaultdict(Counter)
    ref = receipt['totals']
    gt = Counter()
    for job in rows(path/'job_placement.csv.gz'):
        j = job['job_id']
        check(j not in alljobs, 'duplicate job '+j)
        alljobs.add(j)
        raw_a,raw_b = sec(job['start']),sec(job['end'])
        a,b = max(0,raw_a),min(end,raw_b)
        check(a<b and sec(job['submit'])<=raw_a and raw_b-raw_a==int(job['sampled_duration_s']),'job time '+j)
        occupied = {}
        for token in job['slot_runs'].split('|'):
            key,mask,line = token.split(':')
            h,v,left = int(key),int(mask,16),int(line)-1
            right = left+v.bit_count()
            if not (0<=h<len(hosts) and 0<v<1<<widths[h] and not occupied.get(h,0)&v and
                    0<=left<right<=nslots and not any(line_seen[left:right])):
                raise ValueError(f'placement {j} {token}')
            occupied[h] = occupied.get(h,0)|v
            line_seen[left:right] = b'\1'*(right-left)
        n = sum(v.bit_count() for v in occupied.values())
        check(n==int(job['allocated_gpus'])==int(job['source_nodes'])*int(job['source_gpus_per_node'])
              and len(occupied)==int(job['nodes']), 'N and nodes '+j)
        if j in anchors:
            selected[j] = (job,{(names[h],k) for h,m in occupied.items() for k in range(widths[h]) if m&(1<<k)})
        for h,v in occupied.items():
            state[h] += b-a
            slot_time[h] += (b-a)*v.bit_count()
        for t,sign in ((a,1),(b,-1)):
            xdelta[t]['train_gpu'] += sign*n
            xdelta[t]['training'] += sign*len(occupied)
        gt['over64_card_s'] += (b-a)*n*(n>64)
        gt['over64_jobs'] += n>64
        gt['opening_running_jobs'] += raw_a<0
        gt['closing_running_jobs'] += raw_b>end
        gt['remaining_running_card_s'] += n*max(0,raw_b-end)
    check(len(alljobs)==info['jobs']==ref['jobs'] and all(line_seen) and selected.keys()==anchors,'job set/slot lines')
    for k,v in gt.items(): check(v==ref[k],'training statistic '+k)
    for h,r in enumerate(hosts):
        check(state[h]==int(r['training_s']) and slot_time[h]==int(r['train_gpu_s']), 'job-host time '+names[h])
    excluded = unique(rows(path/'excluded.csv'),'job_id')
    excluded_groups = Counter(r['reason'] for r in excluded.values())
    check(not (excluded.keys() & alljobs) and all(int(r['metered_training_card_s'])==0 for r in excluded.values()) and
          excluded_groups['unstarted_year_end']==ref['unstarted_year_end'] and excluded_groups['rejected']==ref['rejected_jobs'],
          'queue exclusion')
    for r in rows(path/'bare.csv'):
        xdelta[sec(r['start'])][r['state']] += 1
        xdelta[sec(r['end'])][r['state']] -= 1
    inst,assigned = {},set()
    for r in rows(path/'instances.csv'):
        i = r['instance_id']
        gr = info['groups'][r['group_id']]
        pairs = {(r['host_id'],int(k)) for k in r['slots'].split('|')}
        check(i not in inst and len(pairs)==int(gr['cards_per_instance']) and not pairs&assigned,'instance '+i)
        assigned |= pairs
        inst[i] = (r['group_id'],pairs)
    seen = set()
    with localcontext() as ctx:
        ctx.prec=128
        for r in rows(path/'loads.csv'):
            g,t = r['group_id'],sec(r['start'])
            check(r['unit']=='fraction' and g in info['groups'] and t%3600==0 and sec(r['end'])==t+3600<=end
                  and t>=0 and (g,t) not in seen and
                  Decimal(r['rho_online_exec'])+Decimal(r['rho_batch_exec'])==Decimal(r['rho_exec']),
                  f'{g} load at {t}')
            seen.add((g,t))
    check(len(seen)==len(info['groups'])*(end//3600),'load coverage')
    fields = ('training','train_gpu','bare','inactive')
    events,levels,bucket = sorted(xdelta.items(),reverse=True),Counter(),Counter()
    total = Counter()
    left = 0
    for r in rows(path/'quarter.csv'):
        right = left+900
        check(sec(r['start'])==left and sec(r['end'])==right,'quarter identity')
        cursor = left
        while cursor<right:
            if events and events[-1][0]==cursor:
                levels.update(events.pop()[1])
            stop = min(right,events[-1][0]) if events else right
            check(cursor<stop,'event order')
            for k in fields: bucket[k]+=levels[k]*(stop-cursor)
            cursor = stop
        for k in fields: check(bucket[k]==int(r[k+'_s']),f'physical window {left} {k}')
        check(int(r['infer_gpu_s'])==900*len(assigned) and bucket['train_gpu']+bucket['bare']+
              bucket['inactive']+int(r['whole_gpu_s'])+900*len(assigned)==900*cards, 'card balance')
        total.update(bucket)
        left,bucket = right,Counter()
    check(left==end and total['training']==ref['executed_node_s'] and total['train_gpu']==ref['executed_gpu_s']
          and total['bare']+total['inactive']==ref['unused_gpu_s'] and end*len(assigned)==ref['inference_gpu_s'],
          'duration and physical totals')
    return info,selected,inst,{r['host_id']:int(r['installed_gpus']) for r in hosts}


def expand(root,results,code):
    folder = root/'biz/expand'/code
    report = read(folder/'verification.json')
    check(report['status']=='PASS' and report['rules_sha256']==sha(N/'tests/biz_rules.json'),'expansion rule')
    jobs = list(rows(folder/'training.csv.gz'))
    source = root/'biz'/report['scenario_id']
    check(report['seal_sha256']==sha(results/code/'compat750/seal.json'),'expanded track seal')
    tracks=read(source/'metered_scope.json')
    plan={r['track'] for r in rows(N/'JointPower_step2_revision_执行包/reference/tracks.csv') if r['case']==code}
    check(tracks.keys()==plan and plan,'metered training track count')
    for track,rec in tracks.items():
        check(scope(root/'biz',results/code/track)==rec,'metered training population '+track)
    info,selected,inst,widths = unpack(source,{r['job_id'] for r in jobs})
    check(report['business_version']==info['manifest']['business_version'],'version mismatch')
    expected = unique(read(folder/'expanded.json'),'start')
    check(len(expected)==report['segments'],'segment count')
    inference = {}
    for r in rows(folder/'inference.csv.gz'):
        key = r['start'],r['group_id']
        check(key not in inference and int(r['cards'])==int(info['groups'][r['group_id']]['cards_per_instance']),
              'group width')
        equal(float(r['k_used'])*float(r['ref_W']),r['precap_W'],'gpu coefficient')
        inference[key] = float(r['precap_W'])/int(r['cards'])
    active = defaultdict(set)
    for r in jobs:
        a = selected[r['job_id']][0]
        check(r['actual_start']==a['start'] and r['actual_end']==a['end'] and r['N']==a['allocated_gpus']
              and r['actual_start']<=r['start']<r['end']<=r['actual_end'] and
              int(r['age_s'])==(datetime.fromisoformat(r['start'])-datetime.fromisoformat(r['actual_start'])).total_seconds(),
              'training age '+r['job_id'])
        active[r['start']].add(r['job_id'])
    count = 0
    slotvalues = defaultdict(list)
    physical = defaultdict(set)
    gpu = defaultdict(Counter)
    for r in rows(folder/'slots.csv.gz'):
        t,h,k = r['start'],r['host_id'],int(r['slot'])
        who,role = r['object'],r['domain']
        pre,used = float(r['pre_W']),float(r['used_W'])
        if not(0<=k<widths[h] and (h,k) not in physical[t] and r['end']==expected[t]['end']):
            raise ValueError(f'slot {t} {h}/{k}')
        physical[t].add((h,k))
        if role=='training':
            check(who in active[t] and (h,k) in selected[who][1],'job slot')
            gpu[t]['train_gpu'] += used
        elif role=='inference':
            check((h,k) in inst[who][1],'instance slot')
            equal(pre,inference[t,inst[who][0]],'group mean')
            gpu[t]['infer_gpu'] += used
        else:
            check(role=='bare' and who in ('inactive','bare'),'unused slot')
            gpu[t]['bare'] += used
        equal(used,min(pre,float(r['limit_W'])) if role!='bare' else pre,'slot limit')
        check(r['capped']==str(used<pre),'cap status')
        slotvalues[t,h].append((role,used))
        count += 1
    seen = set()
    totals = defaultdict(Counter)
    for r in rows(folder/'hosts.csv.gz'):
        t,h = r['start'],r['host_id']
        check((t,h) not in seen and r['end']==expected[t]['end'],'repeated host')
        seen.add((t,h))
        occupied = slotvalues[t,h]
        check(len(occupied)==(widths[h] if r['path']!='whole' else 0),'active host coverage')
        equal(math.fsum(w for k,w in occupied if k!='bare'),r['active_W'],'active watts')
        equal(math.fsum(w for k,w in occupied if k=='bare'),r['bare_W'],'bare watts')
        parts = {k:float(r[f+'_W']) for f,k in (('cpu','cpu_split'),('residual','residual_split'),
                                                 ('direct','direct'),('whole','whole'))}
        equal(math.fsum(w for k,w in occupied)+math.fsum(parts.values()),r['total_W'],'host watts')
        totals[t].update(parts)
        totals[t]['server'] += float(r['total_W'])
    check(len(seen)==len(widths)*len(expected)==report['calls']['host_rows'] and
          count==report['calls']['active_slot_rows'],'expanded row counts')
    for t,r in expected.items():
        totals[t].update(gpu[t])
        for k in ('infer_gpu','train_gpu','bare','whole','direct','cpu_split','residual_split','server'):
            equal(totals[t][k]/1000,r[k+'_kW'],'expanded '+k)
    # Work against the supplied quarter table, never a model cache.
    selected_q = {q['start']:q for q in report['quarters']}
    check(set(selected_q)==set(read(folder/'windows.json')['windows'].values()), 'selected quarter set')
    qs = results/code/'compat750/quarter.csv'
    for r in rows(qs):
        a,b = r['start'],r['end']
        if a in selected_q:
            slices = [v for t,v in expected.items() if a<=t<b]
            check(sum(x['duration_s'] for x in slices)==900, 'quarter slice duration')
            for k in ('infer_gpu','train_gpu','bare','whole','direct','cpu_split','residual_split','server'):
                pred = math.fsum(totals[x['start']][k]*x['duration_s'] for x in slices)/3600000
                equal(pred,r[k+'_kWh'],f'{code} {a} {k}')
            del selected_q[a]
    check(not selected_q,'annual quarter coverage')
    print(code,'PASS',report['windows'],'quarters',len(expected),'segments',count,'active slot rows',
          info['jobs'],'full-source allocations',flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--audit',type=Path,default=DEFAULT)
    ap.add_argument('--results',type=Path,default=N/'results')
    ap.add_argument('--case',nargs='+',default=['C','D','B','A'])
    args = ap.parse_args()
    for code in args.case: expand(args.audit,args.results,code)

