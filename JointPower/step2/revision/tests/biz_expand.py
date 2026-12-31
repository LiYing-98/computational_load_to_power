"""J10 full enumeration of selected quarters. Never import JP2 dispatch, estimate,
train profile, event counters, or window aggregators to compute expected values.
Samples are chosen by tests/biz_rules.json, fixed before A/B outputs were sealed.
"""
from pathlib import Path
import sys
import csv
import json
import gzip
import argparse
import math
import time
from collections import Counter,defaultdict
from contextlib import ExitStack

NEW = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(NEW.parents[2]))
from JointPower.step2.revision.src.bridge import data,section,read,save,sha,sig
from JointPower.step1.revision_1_3_2.src import gpu,schema,train

RULES = Path(__file__).with_name('biz_rules.json')
need = schema.need
terms = ('infer_gpu','train_gpu','bare','cpu_split','residual_split','direct','whole')
extras = ('infer_pre','train_pre','infer_model','train_cpu','train_residual','infer_cpu','infer_residual')
integers = ('active_node','active_gpu','unused_gpu','inference_gpu','whole_gpu','train_capped',
            'infer_capped','standby','idle','off')
fields = {
    'slots':'start,end,host_id,slot,domain,object,age_s,pre_W,limit_W,source,used_W,capped',
    'hosts':'start,end,host_id,state,path,active_W,bare_W,cpu_W,residual_W,direct_W,whole_W,total_W',
    'training':'start,end,job_id,N,age_s,actual_start,actual_end,method,template,hosts,ref_W,used_W,slots_sha256,reply_sha256',
    'inference':'start,end,group_id,instances,cards,rho_online_exec,rho_batch_exec,rho_exec,L,B,fit_id,ratio_id,ref_W,k_raw,k_used,precap_W,reply_sha256,assignment_sha256',
}


def selection(code,b,quarters):
    rules = read(RULES)
    need(rules['revision']=='JP2-expand-1' and rules['width_s']==900, 'expansion version')
    length = len(quarters)
    points = {'first':0,'last':length-1}
    timing = sorted(b.offset(j[k]) for j in b.jobs.values() for k in ('start','end'))
    interior = [t//900 for t in timing if 0<t<length*900 and t%900]
    points.update(first_non_grid_job_event=interior[0],last_non_grid_job_event=interior[-1])
    if code in ('A','B'):
        dates = {r['start'][5:16]:k for k,r in enumerate(quarters)}
        ranking = sorted(range(length),key=lambda k:(-float(quarters[k]['center_kWh']),k))
        points.update(February_last=dates['03-01T00:00']-1,March_first=dates['03-01T00:00'],
                      July_15_12=dates['07-15T12:00'],April_1_12=dates['04-01T12:00'],
                      first_full_peak=ranking[0],first_minimum=min(range(length),key=lambda k:float(quarters[k]['center_kWh'])))
        chosen = {name:points[name] for name in rules['AB']}
        if code=='A':
            need(rules['A_extra']==['top5_by_mean_then_earliest'],'top 5 rule')
            chosen.update({f'peak_{i+1}':k for i,k in enumerate(ranking[:5])})
    else:
        if code=='C':
            points['resident_online_zero'] = next(i for g in b.loads if b.groups[g]['pool_mode']=='online_only'
                                                  for i,r in enumerate(b.loads[g]) if schema.ratio(r)==0)*4
        chosen = {name:points[name] for name in rules[code]}
    return chosen


def compare(errors,name,key,a,b,unit):
    diff = abs(a-b)
    limit = 1e-10 if unit=='coefficient' else 1e-6
    rtol = 1e-10 if unit=='coefficient' else 1e-9
    need(math.isclose(a,b,rel_tol=rtol,abs_tol=limit),f'{key} {name} {a} vs {b}')
    if unit not in errors or diff>errors[unit]['max_abs']:
        errors[unit] = dict(max_abs=diff,at=key,field=name,expanded=a,annual=b)


def one(b,c,s,t,u,dt,writers,counts,replies):
    states,loads,jobs,profiles,owners = schema.frame(c,s,t,u)
    machines = c['hosts']
    values,cp,seen = {},{},{}
    sums = defaultdict(list)
    n = Counter()
    def slot(h,k,kind,who,age,pre,limit,source,watt):
        need((h,k) not in values and owners[h,k]==(kind,who),f'duplicate or wrong owner {t} {h}/{k}')
        hw = machines[h]
        if kind!='bare':
            cap,origin = schema.limit(hw,k)
            need(limit==cap and watt==min(pre,limit) and
                 (source==origin or (source,origin) in [('limit_W','actual_limit'),('gpu_tdp_W','TDP')]),
                 f'limit check {t} {h}/{k}')
        values[h,k] = watt
        writers['slots'].writerow((t,u,h,k,kind,who,age,pre,limit,source,watt,watt<pre))
    for r in loads:
        g = r['group']
        d = gpu.enrich(c['deployments'][g],c,s)
        all_instances = r['instances']
        first = next(iter(all_instances.values()))
        # One raw prediction per homogeneous group per segment. Check binding
        # and retrieve physical limits again, individually for EVERY instance.
        p = gpu.predict(d,schema.ratio(r),physical=(first,[schema.limit(machines[h],k) for h,k in first]))
        counts['original_gpu_calls'] += 1
        counts['instances'] += len(all_instances)
        need(p['k_used']==(1 if p['rho']==1 else p['k_raw']), 'endpoint coefficient')
        writers['inference'].writerow((t,u,g,len(all_instances),len(first),r['rho_online_exec'],r['rho_batch_exec'],
                                       r['rho_exec'],p['L'],p['B'],p['fit_id'],p['candidate_id'],p['ref_W'],
                                       p['k_raw'],p['k_used'],p['precap_W'],sig(p),sig(all_instances)))
        replies.append(dict(group=g,start=t,end=u,request=r['start'],reply=p))
        for i,slots in all_instances.items():
            need(i in d['instances'] and len(slots)==len(first)==d['cards'], f'width {g}/{i}')
            limits = schema.allocation(c,d,i,slots,t)
            used = gpu.meter_cards(p['precap_W'],[z[0] for z in limits])
            average = p['precap_W']/len(slots)
            sums['infer_model'].append(p['model_W'])
            sums['infer_pre'].append(p['precap_W'])
            for (h,k),(cap,origin),w in zip(slots,limits,used,strict=True):
                slot(h,k,'inference',i,None,average,cap,origin,w)
                sums['infer_gpu'].append(w)
                n['inference_gpu'] += 1
                n['infer_capped'] += w<average
    for j in jobs:
        jid = j['job_id']
        age = schema.stamp(t)-schema.stamp(j['actual_start'])
        req = dict(j,age_s=age,duration_s=dt)
        p = train.predict(req,machines)
        counts['original_training_calls'] += 1
        expected = set(map(tuple,j['slots']))
        exposed = set()
        writers['training'].writerow((t,u,jid,j['N'],age,j['actual_start'],j['actual_end'],p['method'],p['template'],
                                      len(p['hosts']),p['card_W'],p['job_gpu_W'],sig(j['slots']),sig(p)))
        for h,host in p['hosts'].items():
            need(h not in cp, f'duplicate training CPU {h}')
            cp[h] = host['Cp_W']
            n['active_node'] += 1
            for item in host['cards']:
                k = item['slot']
                exposed.add((h,k))
                pre = item['precap_W']
                w = item['used_W']
                slot(h,k,'training',jid,age,pre,item['limit_W'],item['limit_source'],w)
                sums['train_pre'].append(pre)
                sums['train_gpu'].append(w)
                n['active_gpu'] += 1
                n['train_capped'] += w<pre
        need(expected==exposed and len(expected)==j['N'], f'training layout {jid}')
    for r in schema.active(s['bare'],t):
        h,k,state = r['host_id'],r['slot'],r['state']
        w = machines[h]['states_W'][state]
        slot(h,k,'bare',state,None,w,None,r['power_key'],w)
        sums['bare'].append(w)
        n['unused_gpu'] += 1
    need(values.keys()==owners.keys(), f'coverage {t}')
    for h,hw in machines.items():
        mode = states[h]
        path = 'whole'
        whole = cpu = residual = direct = active = bare = 0
        if mode in ('training','inference'):
            q = profiles[h]
            path = q['path']
            remaining = [k for k in range(hw['cards']) if owners[h,k][0]=='bare']
            bare = math.fsum(values[h,k] for k in remaining)
            active = math.fsum(values[h,k] for k in range(hw['cards']) if k not in remaining)
            if path=='split':
                key = 'train' if mode=='training' else 'infer'
                cpu,residual = (cp[h],q['Rp_W']) if mode=='training' else (q['C_W'],q['R_W'])
                sums['cpu_split'].append(cpu)
                sums['residual_split'].append(residual)
                sums[key+'_cpu'].append(cpu)
                sums[key+'_residual'].append(residual)
            else:
                need(path=='direct','unexpected profile')
                direct = q['B_W']
                sums['direct'].append(direct)
        else:
            n[mode] += 1
            n['whole_gpu'] += hw['cards']
            whole = hw['states_W'][mode]
            sums['whole'].append(whole)
        total = math.fsum([whole,cpu,residual,direct,active,bare])
        sums['server'].append(total)
        writers['hosts'].writerow((t,u,h,mode,path,active,bare,cpu,residual,direct,whole,total))
    counts['host_rows'] += len(machines)
    counts['active_slot_rows'] += len(values)
    counts['whole_slot_rows_implicit'] += n['whole_gpu']
    need(len(values)+n['whole_gpu']==sum(v['cards'] for v in machines.values()), 'physical slot closure')
    kw = {k+'_kW':math.fsum(sums[k])/1000 for k in (*terms,*extras,'server')}
    need(math.isclose(kw['server_kW'],math.fsum(kw[k+'_kW'] for k in terms),abs_tol=1e-9,rel_tol=1e-12),
         'independent host/branch closure')
    return dict(start=t,end=u,duration_s=dt,active_jobs=len(jobs),jobs_sha256=sig(sorted(j['job_id'] for j in jobs)),
                **{k+'_s':n[k]*dt for k in integers},**kw)

def table(p):
    with (gzip.open(p,'rt',encoding='utf8',newline='') if p.suffix=='.gz' else p.open(encoding='utf8',newline='')) as f:
        yield from csv.DictReader(f)


def run(code,src,out,cache):
    t0 = time.perf_counter()
    source = src/code/'compat750'
    out = out/code
    seal = read(source/'seal.json')
    for f in ('quarter.csv','segments.csv.gz','inference.csv.gz','binding.json'):
        need(sha(source/f)==seal[f], 'unsealed result '+code+'/'+f)
    b,C,P,cfg = data(code,cache=cache)
    bound = read(source/'binding.json')
    need(bound['raw']==b.meta and bound['profile']==P and bound['explicit']==cfg and bound['site']==C['site']
         and bound['lock']['history']==b.fingerprint, f'input lineage {code}')
    quarters = list(table(source/'quarter.csv'))
    chosen = selection(code,b,quarters)
    starts = sorted(set(chosen.values()))
    out.mkdir(parents=True,exist_ok=True)
    rules = read(RULES)
    save(out/'windows.json',dict(rule=rules,rule_sha256=sha(RULES),
                                 windows={k:quarters[i]['start'] for k,i in chosen.items()}))
    counts = Counter()
    expanded = {}
    replies = []
    t1 = time.perf_counter()
    with ExitStack() as stack:
        writers = {}
        for k,cols in fields.items():
            f = stack.enter_context(gzip.open(out/(k+'.csv.gz'),'wt',encoding='utf8',newline='',compresslevel=3))
            writers[k] = csv.writer(f,lineterminator='\n')
            writers[k].writerow(cols.split(','))
        for i in starts:
            x = section(b,C,P,i*900,i*900+900)
            c,s = x['config'],x['schedule']
            need(s['start']==quarters[i]['start'] and s['end']==quarters[i]['end'], 'calendar alignment')
            for t,u,dt in schema.intervals(c,s):
                need(t not in expanded, 'duplicate segment '+t)
                expanded[t] = one(b,c,s,t,u,dt,writers,counts,replies)
    save(out/'direct_replies.json.gz',replies)
    save(out/'expanded.json',list(expanded.values()))
    t2 = time.perf_counter()
    errors = {}
    seen = set()
    for r in table(source/'segments.csv.gz'):
        if b.offset(r['start'])//900 not in starts: continue
        t = r['start']
        need(t in expanded and t not in seen, 'unmatched segment '+t)
        seen.add(t)
        for k,v in expanded[t].items():
            if k.endswith('_kW'): compare(errors,k,t,v,float(r[k]),'kW')
            else: need(str(v)==r[k], f'wrong identity/count {t} {k} {v} vs {r[k]}')
    need(seen==expanded.keys(), 'missing segment')
    proof = []
    for i in starts:
        q = quarters[i]
        subset = [x for t,x in expanded.items() if q['start']<=t<q['end']]
        need(sum(x['duration_s'] for x in subset)==900, 'quarter duration')
        for k in integers:
            need(sum(x[k+'_s'] for x in subset)==int(q[k+'_s']), f'{k} seconds {i}')
        e = {k+'_kWh':math.fsum(x[k+'_kW']*x['duration_s']/3600 for x in subset) for k in (*terms,*extras,'server')}
        for k,v in e.items():
            compare(errors,k,q['start'],v,float(q[k]),'kWh')
        proof.append(dict(index=i,start=q['start'],end=q['end'],segments=len(subset),**e,
                          annual_server_kWh=float(q['server_kWh']),annual_center_kWh=float(q['center_kWh'])))
    lookup = {(p['group'],p['request']) for p in replies}
    output = {}
    for r in table(source/'inference.csv.gz'):
        key = r['group'],r['start']
        if key in lookup:
            need(key not in output,'expected homogeneous cap stratum')
            output[key]=r
    need(output.keys()==lookup,'missing deployment receipt')
    for rec in replies:
        r = output[rec['group'],rec['request']]
        p = rec['reply']
        need(p['fit_id']==r['fit_id'] and p['candidate_id']==r['ratio_id'] and p['L']==r['L'] and p['B']==r['B']
             and str(p['endpoint_override'])==r['endpoint'] and p['card_meter']==json.loads(r['sample_meter']),
             'professional identity/physical receipt '+rec['start'])
        for k in ('ref_W','precap_W','used_W','model_W','k_raw','k_used'):
            compare(errors,k,rec['start'],p[k],float(r[k]),'W' if k.endswith('_W') else 'coefficient')
    report = dict(case=code,scenario_id=b.meta['scenario_id'],business_version=b.meta['business_version'],
                  source='synthetic',formal=False,status='PASS',seal_sha256=sha(source/'seal.json'),
                  scope='Every server, occupied slot, unused slot and job in selected quarters only. '
                        'One frozen GPU call per homogeneous deployment per event segment, individual limits reapplied. '
                        'Whole hosts counted once, no artificial division among inactive slots. Center power is a locator only.',
                  rules_sha256=sha(RULES),windows=len(starts),segments=len(expanded),calls=dict(counts),
                  seconds=dict(input=t1-t0,original_calls_and_export=t2-t1,comparison=time.perf_counter()-t2),
                  max_abs=errors,identity_count_and_clock_mismatches=0,quarters=proof)
    imported=[]
    for name,mod in list(sys.modules.items()):
        f=getattr(mod,'__file__',None)
        if not f or not str(f).endswith('.py'):continue
        path=Path(f).resolve()
        if path.is_relative_to(NEW.parents[2]) and not path.is_relative_to(NEW.parents[2]/'step4/.venv'):
            imported.append(dict(name=name,path=path.relative_to(NEW.parents[2]).as_posix(),sha256=sha(path)))
    save(out/'imported.json',sorted(imported,key=lambda r:r['path']))
    save(out/'verification.json',report)
    print(code,'PASS',len(starts),len(expanded),dict(counts),round(time.perf_counter()-t0,2),flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--case',nargs='+',default=['C','D','B','A'])
    ap.add_argument('--results',type=Path,default=NEW/'results')
    ap.add_argument('--out',type=Path,default=NEW/'audit/biz/expand')
    ap.add_argument('--cache',type=Path,default=NEW/'local/index')
    args = ap.parse_args()
    for code in args.case: run(code,args.results,args.out,args.cache)

