"""Offline second calculation. No imports from the processing code or its utilities.
Read publisher objects, compare final outputs only after recomputing from them.
"""
import json, csv, statistics, math, hashlib, sys, os, re, tarfile
from decimal import Decimal as D
from collections import Counter, defaultdict
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
CACHE=BASE/'evidence/raw'
OUT=Path(os.environ.get('NODE2_OUT',BASE)).resolve()
if not OUT.is_relative_to(BASE):raise ValueError('output path')
if (BASE.parents[2]/'.deps').is_dir():sys.path.append(str(BASE.parents[2]/'.deps'))
import fitz
from bs4 import BeautifulSoup

def table(p):
    with Path(p).open('r',encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def td(p):return table(OUT/(p+'.csv'))
def unique(filename,key):
    data=td(filename);index={i[key]:i for i in data}
    guard(len(index)==len(data),filename)
    return index
def guard(ok,what):
    if not ok:raise RuntimeError('独立复算未通过 '+str(what))
def equal(observed,expected,tol=1.e-7):
    guard(math.isclose(float(observed),float(expected),abs_tol=tol,rel_tol=0),[observed,expected])
def lines(name):
    with (CACHE/name).open(encoding='utf-8') as f:
        for text in f:yield json.loads(text,parse_float=D)
def page(name,n):
    with fitz.open(CACHE/name)as pdf:return ' '.join(pdf[n-1].get_text().split())
def html(name):
    return ' '.join(BeautifulSoup((CACHE/name).read_text('utf-8',errors='replace'),'html.parser').get_text(' ',strip=True).split())
def controlled():
    prs=unique('analysis_pairs','pair_id');par=unique('analysis_parameters','parameter_id')
    # With 40 raw values per device per condition, sum directly and divide by 40.
    evidence={}
    for stem in ('multi_gpu','perf_boost_h100_sxm','perf_boost_a100_sxm4'):
        readings=defaultdict(list);baselines=defaultdict(list)
        for t in lines('A1_'+stem+'.jsonl'):
            if t['phase']=='bare_idle':baselines[t['uuid']].append(t['power_w'])
            if t['phase'] in ('idle_power','vllm_idle'):readings[t['condition']].append((t['uuid'],t['power_w']))
        for condition,v in readings.items():
            ids=Counter(i for i,w in v)
            guard(all(n==len(baselines[i])==40 for i,n in ids.items()),condition)
            base=sum(sum(baselines[i]) for i in ids)/40
            post=sum(w for i,w in v)/40
            pid='A1_'+stem+'_'+condition
            q=prs[pid]
            equal(q['S0_W'],base);equal(q['S1_W'],post);equal(q['delta_per_card_W'],(post-base)/len(ids))
            equal(q['cards'],len(ids))
            evidence[pid]=dict(cards=len(ids),from_W=float(base),to_W=float(post),change_W=float(post-base))
    guard(len(evidence)==12,'A1 paired conditions')
    x=evidence['A1_multi_gpu_tp4_baseline'];equal(x['from_W'],286.8265);equal(x['to_W'],502.34025)
    guard(evidence['A1_perf_boost_h100_sxm_vllm_flag_on']['change_W']<0,'negative difference preserved')
    v=[t['power_w']for t in lines('A1_b200_dose_response.jsonl')if t['phase']=='bare_idle']
    equal(len(v),18);equal(max(v),233.2);equal(statistics.median(v),181.705)
    equal(sum(v)/18,par['A1_b200_dose_response_bare_idle']['mid_W'])
    lat={}
    for s in ['h100_sxm','a100_sxm4']:
        t=json.loads((CACHE/('A1_latency_retest_'+s+'.json')).read_bytes())['results']
        first={r['condition']:r['cold']['all'][0] for r in t}
        ms=(first['flag_on']-first['baseline'])*1000
        reported={r['condition']:float(r['first_request_ms']) for r in td('audit/latency') if s in r['file']}
        equal(ms,reported['flag_on']-reported['baseline']);lat[s]=ms
    return dict(pairs=evidence,first_request_difference_ms=lat,B200_bare_median_W=float(statistics.median(v)),B200_bare_mean_W=float(sum(v)/18))

def loaded():
    par=unique('analysis_parameters','parameter_id')
    dev={'NVIDIA H100 80GB HBM3':'P01','NVIDIA H200':'P04','NVIDIA L4':'P17','NVIDIA A100-SXM4-40GB':'P09','NVIDIA B200':'P06','NVIDIA A10':'P18','Tesla T4':'P22'}
    inputs={r['run_id']:r for r in table(CACHE/'A4_serverless-gpu-energy_idle_runs.csv')}
    by=defaultdict(list);uids=set();seen=set()
    with tarfile.open(CACHE/'A4_telemetry.tar.gz','r|gz') as archive:
        for item in archive:
            if not item.isfile() or not item.name.endswith('/meta.json'):continue
            data=archive.extractfile(item).read()
            x=json.loads(data)
            if x['experiment']!='E4idle':continue
            rid=x['run_id'];ref=inputs[rid];guard(rid not in seen,'duplicated run')
            seen.add(rid);uids.add(x['gpu_uuid'])
            guard(hashlib.sha256(data).hexdigest()==ref['meta_sha256'],rid)
            a,b=x['marks'][-2:]
            guard([a['name'],b['name']]==['window_end','idle_end'] and x['workload']=='W1',rid)
            # No prescribed duration in the denominator.
            sec=b['t_epoch_s']-a['t_epoch_s']
            watts=(b['e_mj']-a['e_mj'])/(1000*sec)
            equal(ref['idle_power_w'],watts);by[dev[x['gpu_name']]].append(watts)
    guard(len(seen)==len(inputs)==21 and len(uids)==7,'7 single-device post runs')
    review={}
    for k,v in by.items():
        guard(len(v)==3,k)
        review[k]=statistics.mean(v);equal(review[k],par['A4post_'+k]['mid_W'])
    # Rebuild short-idle results directly from every non-warmup vLLM trial.
    traces=defaultdict(list);other=set()
    for f in sorted(CACHE.glob('A4*trials.jsonl')):
        for t in lines(f.name):
            if t['status']!='ok' or t['warmup'] or t['workload'].get('engine')!='vllm':continue
            p=t['phases']['idle'];dt=p['t1']-p['t0']
            guard(5<=dt<=D('5.1'),'short window duration')
            power=(p['energy_mj_end']-p['energy_mj_start'])/(dt*1000)
            traces[f.name].append(power);other.add(t['device']['uuid'])
    guard(not (uids&other) and len(other)==len(traces)==36,'overlapping devices')
    base=unique('audit/engine_boards','source_id')
    for fn,v in traces.items():
        equal(len(v),60);equal(statistics.mean(v),base[fn]['mean_W'])
    return dict(devices=len(uids),windows=len(seen),post_W=review,offline_distinct=len(other),separate_from_post=True,offline_trials=sum(map(len,traces.values())))

def other_devices():
    p=unique('analysis_parameters','parameter_id')
    block=html('MI300monitor.html').split('VRAM% is at 0% before I ran the reprod script',1)[1]
    readings=[float(n)for n in re.findall(r'(\d+\.\d+)W NPS1, SPX, 0 132Mhz 900Mhz 0% auto 750\.0W 0% 0%',block)]
    guard(len(readings)==8,'MI300X pre-script');equal(sum(readings),998)
    equal(statistics.mean(readings),p['F12']['mid_W'])
    guard('entire physical GPU is one XCP' in html('AMDPartition.html'),'SPX')
    guard('current_socket_power' in html('AMDAPI.html'),'socket')
    guard('90 W' in page('OLCF.pdf',9) and 'both GCDs on MI250X' in page('OLCF.pdf',28),'MI250X full module')
    equal(p['F02']['mid_W'],90)
    guard('Approximately 50W 300W' in page('Max1100.pdf',22),'Max1100')
    equal(p['F03']['mid_W'],50)
    guard(p['F03']['target_measured']=='False','vendor estimate is not measurement')
    # Vector rectangles of both series, calibrated from height of axis in Fig. 4.
    with fitz.open(CACHE/'Execution.pdf') as paper:
        pg=paper[4];plots=[]
        for shape in pg.get_drawings():
            r=shape['rect']
            if r.x0>360 and 7.6<r.width<8 and abs(r.y1-123.87)<.05:plots.append((r.x0,r.height*250/49.15))
        guard('B200 H100 L40S A100 A6000 6000 Ada' in ' '.join(pg.get_text(clip=fitz.Rect(311,20,589,239)).split()),'axis order')
    watts=[v for left,v in sorted(plots)]
    guard(len(watts)==12,'Fig.4 vector geometry')
    for key,value in zip(['E18','E19','E20','E21','E22','E23',None,None,'X16','X17','X18','X19'],watts):
        if key:equal(value,p[key]['mid_W'],.55)
    v=[float(r['idle_power_w']) for r in table(CACHE/'lean.csv') if r['engine']=='vLLM 0.30.0']
    guard(len(v)==16 and (min(v),max(v))==(83.8,92.1),'vLLM only')
    text=html('lean.html')
    guard('5 Hz' in text and '60 s' in text and 'Server Edition' in text,'60s model-loaded idle')
    guard(sorted(v)==sorted(float(t['mid_W']) for k,t in p.items() if k.startswith('Lean_')),'vLLM values')
    return dict(MI300X_GPUs=8,MI300X_aggregate_W=sum(readings),MI250X_W_per_module=90,Intel_max1100_vendor_W=50,geometry_W=watts,RTX_PRO_server_vLLM=len(v))
def rejects():
    par=td('analysis_parameters')
    q=(CACHE/'Qwen-run.py').read_text('utf-8').splitlines()
    idx=lambda t:next(i for i,l in enumerate(q,1)if t in l)
    before,start=idx('idle = T.idle_power'),idx('srv = S.Server')
    guard(before<start,'measured pre-server')
    a=[float(r['idle_power_w']) for r in table(CACHE/'Qwen-results.csv') if r['smoke']!='True' and r['kind']=='throughput'and r['group_id'].startswith('A_') and r['idle_power_w']]
    guard((len(a),len(set(a)))==(471,11),'Qwen denominator')
    equal(statistics.median(a),113.1511752763)
    guard(not any(x['device_id'] in ('P03','P33') or (x['device_id']=='P06'and x['state']=='S1')for x in par),'no accidental substitutions')
    n=html('910bare.html')
    for w in [89.7,88.6,91.8,87.2,88.8,95.7,93.5,89.2]:guard(str(w)in n,'910B3 '+str(w))
    c=Counter(t['idle_w'] for t in lines('A3_h100_qwen2.5-7b.jsonl'))
    guard(sorted(c.values())==[6,11,24,139],'shared values')
    guard('vLLM + Qwen2.5-7B' in html('SglSame.html'),'SGLang proposal reports vLLM')
    return dict(Qwen_idle_line=before,server_start_line=start,rows=len(a),values=len(set(a)),median_W=statistics.median(a),eligible=False,A3_frequencies=sorted(c.values(),reverse=True),ascend_board_label=False,B200_S1_supplied=False)
def machines():
    s=unique('analysis_server_bases','case_id')
    for i,row in enumerate(table(BASE/'inputs/perlmutter_table_II.csv'),1):
        card=sum(D(row['gpu%d_W'%j]) for j in range(4))
        rest=D(row['node_W'])-card
        q=s['N0'+str(i)];equal(rest,q['non_GPU_W']);equal(rest-D(row['cpu_W'])-D(row['dram_W']),q['after_DRAM_W'])
    for name,pg in [('EST3.pdf',16),('EST4.pdf',17)]:
        text=page(name,pg);guard('without any APAs' in text and 'separate PCIE switch' in text,'expansion APA rule')
    raw=json.loads((CACHE/'ESTexample.json').read_bytes())[0];n=D(raw['sert_idle_measurement_watts_typical_or_single_configuration'])
    options=[n+D(raw[f'apa_{j}_reported_idle_power_watts_'])for j in (1,2)]
    guard(options==[D('179.6'),D('141.1')],'N10')
    guard(not any(x['N0_W'] for x in s.values()),'strict N0')
    guard('IPMI 648 ± 20 DCGM 287 ± 16 SMI 279 ± 14' in page('KIT.pdf',86),'KIT W')
    equal(s['N04']['non_GPU_W'],648-287);equal(s['N04']['alternative_non_gpu_W'],648-279)
    guard('Idle Node N/A 1.86' in page('BNL.pdf',10),'BNL')
    equal(s['N05']['mid_W'],1.86*1000)
    agent=page('AgentPower.pdf',3)
    guard(all(x in agent for x in ['300 s','61%','1,245 W']),'AgentPower')
    equal(s['N09']['mid_W'],1245*.61)
    sert=table(BASE/'inputs/server_config.csv')
    by=defaultdict(dict)
    for row in sert:
        if D(row['sert_idle_W'])>0:by[row['pd_id']][row['configuration']]=D(row['sert_idle_W'])
    triples=[[q[k] for k in ('low','typical_or_single','high')] for q in by.values() if len(q)==3]
    guard(len(sert)==1270 and len(triples)==410 and sum(x!=sorted(x)for x in triples)==138,'SERT')
    ori=table(BASE/'inputs/apa_accessory.csv')
    apas=unique('audit/apa_248','key')
    guard(len(apas)==len(ori)==248 and all(not a['board_S0_W'] for a in apas.values()),'APA')
    for a in ori:equal(apas[a['pd_id']+'#'+a['option']]['reported_idle_W'],a['reported_idle_W'])
    return dict(APA_verified=len(ori),N10_counterfactual_W=list(map(float,options)),strict_N0=0,source_idle_cases=sum(bool(s[f'N{j:02}']['mid_W'])for j in range(1,11)),KIT_residuals_W=[361,369],agent_loaded_W=1245*.61)


def estimates():
    # Validate the 7 post-window, per-product folds anew with a distinct intercept implementation.
    models=loaded()['post_W'];post=td('audit/telemetry_verified')
    name_to_id={r['gpu_name']:r['device_id'] for r in td('audit/post_windows')}
    limits={name_to_id[r['hardware']]:float(r['policy_W']) for r in post}
    ref={(r['target'],r['method']):r for r in td('analysis_holdouts')if r['study']=='A4_post' and r['holdout']=='product_group'}
    tested=defaultdict(list)
    for k in models:
        train=[(limits[u],y) for u,y in models.items() if k!=u]
        # Equivalent order statistic over both directions for each unequal-cap pair.
        m=statistics.median((yj-yi)/(cj-ci)for ci,yi in train for cj,yj in train if ci!=cj)
        a=statistics.median(y-c*m for c,y in train)
        for name,calc in [('median',statistics.median(y for c,y in train)),
                          ('cap_ratio',statistics.median(y/c for c,y in train)*limits[k]),
                          ('pair_slope',a+m*limits[k])]:
            equal(calc,ref[k,name]['pred_W']);tested[name].append(abs(calc-models[k]))
    for r in td('analysis_holdouts'):
        guard(set(r['excluded'].split()).isdisjoint(r['train_devices'].split()) and r['target']in r['excluded'].split(),'fold leak')
        if r['pred_W']:
            delta=float(r['pred_W'])-float(r['actual_W'])
            equal(delta,r['bias_kW_1000']);equal(delta/10,r['bias_kW_100'])
    mae={k:statistics.mean(v)for k,v in tested.items()}
    for r in td('analysis_holdout_summary'):
        if r['study']=='A4_post' and r['holdout']=='product_group':equal(mae[r['method']],r['MAE_W'])
    return mae
def accounting():
    # Absolute device power vs. the incremental approach used for mixed reference totals.
    watts=(100*72+200*126+500*500)+(1000-72*8)*100+25000
    rows=unique('analysis_scenarios','scenario_id')
    equal(watts/1e3,349.8);equal(rows['02']['mid'],watts/1000)
    equal(10000*.20*20*8760/1e6,rows['11']['mid'])
    def total(s0,s1,link):
        rest=(424 if link else 1000-8*s0)
        return (100*s0+200*s1+500*500+100*rest+25000)/1000
    results=[total(s0,s1,link)-watts/1000 for link in (False,True) for s0,s1 in [(92,126),(72,146),(92,146),(92,106)]]
    for row,v in zip([r for k,r in rows.items() if k.startswith('12-')],results,strict=True):equal(v,row['mid'])
    return dict(mixed_kW=watts/1000,system_biases_kW=[round(x,6)for x in results],annual_MWh=350.4)
def coverage():
    devices={q['candidate_id'] for q in table(BASE/'inputs/scope_candidates.csv')}
    guard(len(devices)==45,'scope')
    par=unique('analysis_parameters','parameter_id');src=unique('source_register','source_id')
    statuses=unique('coverage_matrix','target_id')
    main=[(k,s) for k in sorted(devices-{'P44','P45'}) for s in ('S0','S1','M-post','M-engine')]
    decisions=[];pairsets=defaultdict(set)
    for k,s in main:
        candidates=[p for p in par.values()if p['device_id']==k and p['state']==s]
        expected=min([p['grade']for p in candidates] or ['D'])
        cell=statuses[k+'_'+s]
        guard(cell['grade']==expected and bool(cell['mid_W'])==(expected!='D'),k+'_'+s)
        if candidates:
            pid=cell['parameter_id']
            guard(par[pid]in candidates and par[pid]['grade']==expected,pid)
            equal(par[pid]['mid_W'],cell['mid_W']);pairsets[k].add(s)
        decisions.append(expected)
    guard(Counter(decisions)==Counter(A=15,B=22,C=10,D=125),'core')
    both=sum({'S0','S1'}<=ss for ss in pairsets.values())
    guard(both==8,'both')
    for r in statuses.values():
        guard(r['source_id'] in src and r['query_ids'] and (r['grade']!='D'or r['gap_reason']),r['target_id'])
    for p in par.values():
        guard(p['source_id'] in src and p['url'] and p['locator'] and p['applicability'] and p['prohibited'],p['parameter_id'])
        if p['grade']=='C':
            ref=par[p['donors']]
            guard(ref['grade'] in ['A','B'] and ref['state']==p['state'] and ref['device_id']!=p['device_id'] and ref['url']==p['donor_url'],p['parameter_id'])
    return dict(prior=len(devices),targets=len(main),available_devices=len(pairsets),grades=Counter(decisions),both=both,links=len(src))
def run():
    checks={}
    for func in [controlled,loaded,other_devices,rejects,machines,estimates,accounting,coverage]:
        checks[func.__name__]=func()
    checks['result']='PASS'
    checks['boundary']='同一执行者以单独程序复算，未导入生产计算模块。独立于主程序的计算路径，不代表第三方评审或额外硬件实测。'
    dest=OUT/'audit/independent_review.json'
    dest.write_text(json.dumps(checks,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf8',newline='\n')
    print('independent checks passed',len(checks)-2)
if __name__=='__main__':run()
