"""Read-only numeric review of the published Step3 tables (Python standard library).
Call check(Path('.../Training/step3')). Only completed derived tables are required.
This does not rerun acquisition, raw-sensor integration or the training jobs.
"""
import csv
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median

def _require(ok, context):
    if not ok:
        raise ValueError('Training Step3 review failed: ' + str(context))

def _near(x, ref, tol, context):
    x, ref = float(x), float(ref)
    _require(math.isfinite(x) and math.isfinite(ref) and abs(x-ref) <= tol,
             (context, x, ref, tol))

def _read(p):
    with p.open('r', encoding='utf-8-sig', newline='') as stream:
        yield from csv.DictReader(stream)

def _index(rows, *fields):
    data = {}
    for r in rows:
        k = tuple(r[c] for c in fields)
        key = k[0] if len(k) == 1 else k
        _require(key not in data, ('duplicate', key))
        data[key] = r
    return data

def _group(rows, field):
    out = defaultdict(list)
    for r in rows:
        out[r[field]].append(r)
    return out

def _signs(deltas):
    return [sum(x > 1e-5 for x in deltas), sum(abs(x) <= 1e-5 for x in deltas),
            sum(x < -1e-5 for x in deltas)]

def _quartile(values, q):
    v = sorted(values)
    j = (len(v)-1)*q
    k = int(j)
    return v[k]+(j-k)*(v[math.ceil(j)]-v[k])

def _morph(t, runs, main):
    shape = _index((r for r in t('shape') if r['protocol']=='A'), 'run_id')
    _require(shape.keys()==runs.keys(), 'shape denominator')
    _require(not any(r['shape']=='不可判' for r in shape.values()), 'unknown shape')
    def ids(src, task=None):
        return {k for k in main if runs[k]['source']==src and (not task or runs[k]['task']==task)}
    lora, sd, xp = ids('S01','LoRA'), ids('S01','SD'), ids('X04')
    _require(Counter(shape[k]['shape'] for k in lora)=={'阶段变化':15, '不规则或低幅':5, '孤立':1}, 'LoRA shapes')
    _require(sum(shape[k]['multi']=='True' for k in sd)==18, 'dense SD')
    _require(sum(shape[k]['shape']=='近稳' for k in xp)==33, 'steady X04')
    chain = defaultdict(int)
    cycles = _group(t('cycles'),'run_id')
    for k, arr in cycles.items():
        previous = -1
        count = best = 0
        for r in sorted(arr,key=lambda z:int(z['cycle_id'])):
            if r['complete']!='True':
                _require(not r['period_s'] and not r['duty'],('incomplete',k))
                count = 0
                continue
            a,b = float(r['start_s']),float(r['end_s'])
            _near(b-a,r['period_s'],2e-6,k)
            _near(float(r['tH_s'])+float(r['tL_s']),b-a,2e-6,k)
            _near(float(r['tH_s'])/(b-a),r['duty'],2e-7,k)
            _require(abs(float(r['gap_s']))<1e-6 and r['censored']=='False',('gap in cycle',k))
            count = count+1 if abs(a-previous)<1e-6 else 1
            best = max(count,best)
            previous = b
        chain[k] = best
    _require(all(chain[k]==int(shape[k]['max_chain']) for k in shape),'adjacent cycle chains')
    n3 = [sum(chain[k]>=3 for k in members) for members in (lora,sd,xp)]
    _require(n3==[0,3,5] and sum(chain[k]>=5 for k in main)==7,'chain eligibility')
    dips = _group(t('dips'),'run_id')
    det = _index((r for r in t('detection') if r['rule']=='main'),'run_id')
    for k in runs:
        _require(len(dips[k])==int(det[k]['count']), ('dip count',k))
        seconds = math.fsum(float(r['end_s'])-float(r['start_s']) for r in dips[k])
        _near(seconds,det[k]['duration_s'],1e-5,k)
        _require(all(float(r['duration_s'])>=float(det[k]['minimum_s'])-1e-7 for r in dips[k]),k)
    counts = [sum(len(dips[k]) for k in group) for group in (lora,sd,xp,runs.keys()-main)]
    _require(counts==[167,770,187,131],('long dips',counts))
    local = _group(t('local_dips'),'run_id')
    short = [sum(float(r['end_s'])-float(r['start_s']) < 5 for k in group for r in local[k])
             for group in (lora,sd)]
    _require(short==[305,10524],('short dips',short))
    key = 'N10742981'
    def rhythm(k,n,period,width,left=0,right=math.inf):
        g = sorted((r for r in dips[k] if r['truncated']=='False' and float(r['start_s'])>=left
                    and float(r['end_s'])<=right),key=lambda r:float(r['start_s']))
        _require(len(g)==n, ('onsets',k))
        gaps = [float(b['start_s'])-float(a['start_s']) for a,b in zip(g,g[1:])]
        lengths = [float(r['end_s'])-float(r['start_s']) for r in g]
        _near(median(gaps),period,.001,k)
        _near(median(lengths),width,.001,k)
        return g, [len(g),len(gaps),round(median(gaps),6),round(median(lengths),6)]
    focus,summary = rhythm(key,10,19.967,7.809,1190,1390)
    _near(median(float(r['mean_W']) for r in focus),568.294,.001,key)
    _require(sum(a['block']==b['block'] for a,b in zip(focus,focus[1:]))==8,'continuous onsets')
    _require(len(dips[key])==194,key)
    _near(sum(float(x['duration_s']) for x in dips[key]),2096.32,.01,key)
    for limit in (60,120,180):
        onsets=[]
        for r in sorted(dips[key],key=lambda r:float(r['start_s'])):
            lo = max(300.,float(r['start_s']))
            if min(float(runs[key]['span_s'])-60,float(r['end_s']))-lo < 5-1e-7:
                continue
            if not onsets or lo-onsets[-1][-1]>limit:
                onsets.append([])
            onsets[-1].append(lo)
        dense = [s for s in onsets if len(s)>1]
        _require(len(dense)==3,('outer',limit))
        for s,ref in zip(dense,(17.661,57.968,98.445)):
            _near(s[0]/60,ref,.001,'outer starts')
        if limit==60:
            _require([len(s) for s in dense]==[62,66,59] and len(onsets)==6,'outer groups')
    nine, = [r for r in t('states') if r['run_id']==key and r['scope']=='nine']
    _near(nine['gap_s'],.200233,1e-6,'missing seconds')
    energy = sum(float(nine[f+'_W'])*float(nine[f+'_s']) for f in ('low','trans','high'))
    _near(energy/float(nine['valid_s']),1832.12,.01,'state means')
    _near(float(nine['high_W'])-float(nine['low_W']),2132.4,.01,'state contrast')
    _,x83 = rhythm('X04_083',27,252.2,48.089)
    _,x25 = rhythm('X04_025',18,90.2,14.959)
    _require(not dips['X04_019'] and not dips['X04_005'],'counterexamples')
    return dict(chain3_LoRA_SD_X04=n3, chain5_total=7, long_dips_LoRA_SD_X04_limited=counts,
                short_local_LoRA_SD=short, N10742981=summary, X04_083=x83, X04_025=x25)

def _events(t):
    ev=_group(t('events'),'source')
    ml=_group(ev['ML61'],'run_id')
    intervals,interim,final,trim,runmeans=[],[],[],[],[]
    for rid,g in ml.items():
        g.sort(key=lambda r:float(r['start_s']))
        _require([r['is_final'] for r in g]==['0']*(len(g)-1)+['1'],rid)
        for a,b in zip(g,g[1:]):
            _require(int(b['native_counter'])-int(a['native_counter'])==384 and
                     int(b['sample_count'])-int(a['sample_count'])==12288,rid)
            intervals.append(float(b['start_s'])-float(a['start_s']))
        diffs=[float(r['during_W'])-float(r['pre_W']) for r in g]
        interim.extend(diffs[:-1])
        runmeans.append(mean(diffs[:-1]))
        final.append(diffs[-1])
        trim.append(float(g[-1]['trimmed_delta_W']))
    _require([len(ml),len(intervals),len(interim),len(final)]==[10,170,170,10],'ML61 counts')
    _require(Counter(r['match_kind'] for r in ev['ML61'])=={'未命中':168,'仅重叠':12},'ML61 onsets')
    values=[median(intervals),mean(interim),mean(runmeans),mean(final),mean(trim)]
    for v,ref in zip(values,(4041.131,5.628,5.586,-74.586,7.223)):
        _near(v,ref,.001,'ML61')
    phase = [r for r in t('ev/phase') if 'gpt3' in r['config'] and r['accepted']=='1']
    port={}
    for domain,ref in [('ac',-579.95),('dc',-580.67)]:
        byrun=defaultdict(list)
        for _,g in _group([x for x in phase if x['domain']==domain],'window_id').items():
            p=_index(g,'phase')
            byrun[g[0]['run_id']].append(float(p['eval']['mean_W'])-float(p['block']['mean_W']))
        _require(len(byrun)==3 and sum(map(len,byrun.values()))==102,domain)
        port[domain]=mean(mean(v) for v in byrun.values())
        _near(port[domain],ref,.01,domain)
    ac=[r for r in ev['S04'] if 'gpt3' in r['config'] and r['domain']=='ac' and r['delta_W']]
    _require(len(ac)==2379 and sum(r['match_kind']=='严格' for r in ac)==188,'S04 onset')
    g=[r for r in ev['X06'] if r['run_id']=='X06_04' and r['native_counter']=='1']
    _require(len(g)==6 and all(not r['during_W'] for r in ev['X06']),'X06')
    duration = {r['activity']:float(r['end_s'])-float(r['start_s']) for r in g}
    _near(sum(duration['accum'+str(k)] for k in range(4)),1.855554,1e-6,'microbatch')
    _near(duration['optimizer'],.474199,1e-6,'optimizer')
    _near(max(float(r['end_s']) for r in g)-min(float(r['start_s']) for r in g),2.330568,1e-6,'wall')
    return dict(ML61_intervals=len(intervals),ML61_median_interval_s=values[0],
                ML61_interim_runweighted_final_trim_W=values[1:],GPT3_port_delta_W=port,
                X06_captures=len(_group(ev['X06'],'run_id')))

def _supports(t,runs,main):
    # Rebuild common cohorts without using the scored flag. Minutes must all pass.
    masks = {p:_group(t(k),'run_id') for p,k in [('A','support'),('B','heldout_mask')]}
    cuts=_index(t('cutoffs'),'run_id')
    _require(cuts.keys()==main,'cutoffs')
    expected={}
    overlap={}
    for k in sorted(main):
        end=float(runs[k]['span_s'])
        cut=end/2
        _near(cuts[k]['cut_s'],cut,1e-6,k)
        _require(float(cuts[k]['fit_end_s'])<=cut+1e-7<=float(cuts[k]['score_start_s'])+2e-7,k)
        for protocol in ('A','B'):
            intervals=sorted((float(r['start_s']),float(r['end_s'])) for r in masks[protocol][k])
            _require(all(a<b for a,b in intervals) and all(a[1]<=b[0]+1e-7 for a,b in zip(intervals,intervals[1:])),k)
            _require(intervals[-1][1]<=end+1e-6,k)
            left=0 if protocol=='A' else float(cuts[k]['score_start_s'])
            _require(intervals[0][0]>=left-1e-7,('cross-cut',k))
            if protocol=='A':
                _near(math.fsum(b-a for a,b in intervals),runs[k]['valid_s'],1e-5,k)
            minutes,quarters={},{}
            for q in range(0,int(end+1e-7)-899,900):
                if protocol=='B' and q<cut:continue
                m={}
                for l in range(q,q+900,60):
                    seg=[(max(l,a),min(l+60,b)) for a,b in intervals if b>l and a<l+60]
                    m[l]=math.fsum(b-a for a,b in seg)
                    if m[l]<57-1e-7:break
                if len(m)==15 and min(m.values())>=57-1e-7:
                    minutes.update(m)
                    quarters[q]=math.fsum(m.values())
            for scale,weights in [(60,minutes),(900,quarters)]:
                key=(k,protocol,scale)
                expected[key]=weights
                overlap[key]=intervals
    coverage = _index((r for r in t('coverage') if r['scenario']=='common'),'run_id','protocol','scale_s')
    _require(len(coverage)==len(expected),'coverage denominator')
    for (k,p,s),wt in expected.items():
        r=coverage[k,p,str(s)]
        _require(len(wt)==int(r['n_bins']),('bin count',k,p,s))
        total=math.fsum(wt.values())
        _near(total,r['valid_s'],1e-5,('valid',k,p,s))
        _near(total*(2 if p=='B' else 1)/float(runs[k]['span_s']),r['coverage'],1e-7,('coverage',k,p,s))
    obs=defaultdict(dict)
    for r in t('observed'):
        if 'common' not in r['used'].split('|'):continue
        key=(r['run_id'],r['protocol'],int(r['scale_s']))
        start=int(r['start_s'])
        _require(start in expected[key] and start not in obs[key] and r['origin_s']=='0'
                 and r['cross']=='False' and r['tail']=='False',('bad observation',key,start))
        _near(expected[key][start],r['valid_s'],1e-5,key)
        _near(float(r['end_s'])-start,key[2],1e-6,key)
        obs[key][start]=float(r['actual_W'])
    for key,w in expected.items():
        _require(w.keys()==obs[key].keys(),('observed keys',key))
    for (k,p,s),w in expected.items():
        if s!=900:continue
        sub=(k,p,60)
        for q,sec in w.items():
            small=math.fsum(expected[sub][a]*obs[sub][a] for a in range(q,q+900,60))
            _near(small/sec,obs[k,p,s][q],2e-5,('minute vs quarter',k,p,q))
    key=('N10742981','A',60)
    focus=range(1200,1380,60)
    power=math.fsum(obs[key][l]*expected[key][l] for l in focus)/math.fsum(expected[key][l] for l in focus)
    _near(power,1828.39,.01,key)
    return expected,obs,overlap

def _aggregate(weights,obs,curve):
    sec=math.fsum(weights.values())
    error=math.fsum(abs(curve[a]-obs[a])*w for a,w in weights.items())
    signed=math.fsum((curve[a]-obs[a])*w for a,w in weights.items())
    peak=max(curve.values())-max(obs.values())
    swing=peak-min(curve.values())+min(obs.values())
    return dict(error_mae_W=error/sec,peak_bias_W=peak,swing_error_W=swing,
                energy_bias_kWh=signed/3.6e6,abs_bin_kWh=error/3.6e6)

def _check_stats(item,stats,ctx):
    for key,v in stats.items():
        _near(v,item[key],2e-7 if key.endswith('kWh') else 2e-5,(ctx,key))

def _scores(t,runs,main):
    weights,obs,masks=_supports(t,runs,main)
    curves=defaultdict(dict)
    def identity(r):
        return (r['run_id'],r['protocol'],int(r['scale_s']),r['method'])
    params=_index(t('parameters'),'param_id')
    for r in t('windows'):
        if 'common' not in r['scored'].split('|'):continue
        ident=identity(r)
        k,p,s,m=ident
        key=ident[:3]
        a=int(r['bin_start_s'])
        _require(r['origin_s']=='0' and r['tail']=='False' and a not in curves[ident]
                 and a in weights[key] and r['support_id']==f'{k}-{p}-common-{s}',('window',ident,a))
        _near(r['bin_end_s'],a+s,1e-7,ident)
        _near(r['actual_W'],obs[key][a],2e-5,ident)
        _near(r['valid_s'],weights[key][a],1e-5,ident)
        val=float(r['reconstructed_W'])
        _near(obs[key][a]*weights[key][a]/3.6e6,r['actual_kWh'],1e-7,ident)
        _near(val*weights[key][a]/3.6e6,r['reconstructed_kWh'],1e-7,ident)
        curves[ident][a]=val
        par=params[r['param_id']]
        _require(par['feasible']=='True' and (k,p,m)==(par['run_id'],par['protocol'],par['method']),ident)
        if m=='M0':
            _near(val,par['base_W'],1e-6,ident)
        if m=='M1':
            # Rebuild the equivalent leading/trailing rectangles on valid support.
            base=float(par['base_W'])
            span=float(runs[k]['span_s'])
            energy=0.
            for left,right in masks[key]:
                l,b=max(left,a),min(right,a+s)
                if b<=l:continue
                front=max(0.,min(float(par['head_s']),b)-l)
                tail=max(0.,b-max(l,span-float(par['tail_s'])))
                energy+=base*(b-l-front-tail)+front*float(par['head_W'])+tail*float(par['tail_W'])
            _near(energy/weights[key][a],val,3e-5,('M1 integral',ident,a))
    common=[r for r in t('scores') if r['scenario']=='common']
    pairs=[r for r in t('pairwise') if r['scenario']=='common']
    saved={identity(r):r for r in common}
    paired={identity(r):r for r in pairs}
    _require(len(curves)==len(common)==len(saved)==len(pairs)==len(paired)==2850,'score denominators')
    _require(curves.keys()==saved.keys()==paired.keys(),'score keys')
    for key,wt in weights.items():
        for m in ('M0','M1'):
            _require((key+(m,) in curves)==bool(wt),('missing reference',key,m))
    mae={};max_err=0.
    for ident,z in curves.items():
        key=ident[:3]
        wt=weights[key]
        s=saved[ident]
        _require(z.keys()==wt.keys() and len(z)==int(s['n_bins']),('support',ident))
        _near(math.fsum(wt.values()),s['valid_s'],1e-5,ident)
        stats=_aggregate(wt,obs[key],z)
        _check_stats(s,stats,ident)
        mae[ident]=stats['error_mae_W']
        max_err=max(max_err,abs(mae[ident]-float(s['error_mae_W'])))
    for ident,val in mae.items():
        key=ident[:3]
        _near(mae[key+('M0',)]-val,saved[ident]['improvement_W'],2e-5,ident)
        _near(val,paired[ident]['error_mae_W'],2e-5,ident)
        for ref in ('M0','M1','M2','M4'):
            if key+(ref,) in mae:
                _near(mae[key+(ref,)]-val,paired[ident]['vs_'+ref],2e-5,ident)
    result={}
    for r in t('paired_summary'):
        if r['scenario']!='common' or r['layer'] not in ('all','task','multi_box'):continue
        src,p,s,method=r['source'],r['protocol'],int(r['scale_s']),r['method']
        group=[k for k in sorted(main) if runs[k]['source']==src and (k,p,s,method) in mae and
               (r['layer']!='task' or runs[k]['task']==r['group']) and
               (r['layer']!='multi_box' or len(weights[k,p,s])>1)]
        bins=[len(weights[k,p,s]) for k in group]
        err=[mae[k,p,s,method] for k in group]
        delta=[mae[k,p,s,'M0']-mae[k,p,s,method] for k in group]
        vs1=[mae[k,p,s,'M1']-mae[k,p,s,method] for k in group]
        label=(src,p,s,method,r['layer'],r['group'])
        _require([len(group),sum(bins),bins.count(1)]==[int(r[a]) for a in ('runs','bins','single')],label)
        _require(_signs(delta)==[int(r[a]) for a in ('better','tie','worse')],label)
        for field,vals in [('mae',err),('improve',delta)]:
            for qi,q in [('q25',.25),('med',.5),('q75',.75)]:
                _near(_quartile(vals,q),r[field+'_'+qi],2e-5,label)
        _near(median(vs1),r['median_vs_M1'],2e-5,label)
        if method=='M1' and r['layer']=='all':
            result[f'{src}_{p}_{s}']=[len(group),sum(bins),bins.count(1),*_signs(delta),round(median(delta),6)]
    canonical={'S01_A_60':[46,5010,0,46,0,0], 'S01_A_900':[46,334,3,43,0,3],
               'S01_B_60':[31,1980,0,30,0,1], 'S01_B_900':[31,132,10,26,0,5],
               'X04_A_60':[122,12720,0,86,36,0], 'X04_A_900':[122,848,11,85,36,1],
               'X04_B_60':[111,4785,0,68,36,7], 'X04_B_900':[111,319,0,71,36,4]}
    _require({k:v[:6] for k,v in result.items()}==canonical,'M1 paired common cohorts')
    for task,n,signs in [('LoRA',10,[10,0,0]),('SD',21,[16,0,5])]:
        effects=[mae[k,'B',900,'M0']-mae[k,'B',900,'M1'] for k in sorted(main)
                 if runs[k]['task']==task and (k,'B',900,'M0') in mae]
        _require(len(effects)==n and _signs(effects)==signs,task)
    for k,p,s,m,w in [('N10742981','A',900,'M4',80.22),('N10742981','B',900,'M4',297.96),
                      ('N10742994','A',900,'M1',68.04),('N10742994','B',900,'M1',116.13),
                      ('X04_083','B',60,'M2',139.50),('X04_083','B',900,'M2',11.19),
                      ('X04_083','B',60,'M1',159.24),('X04_083','B',900,'M1',7.50)]:
        _near(mae[k,p,s,m],w,.011,(k,p,s,m))
    # Per-draw errors and the error of the average trajectory are distinct.
    simulated=defaultdict(dict)
    for r in t('sim_windows'):
        if '-common-' not in r['support_id']:continue
        k,p,_,s=r['support_id'].split('-')
        lab=(k,p,int(s),r['seed'])
        start=int(r['start_s'])
        _require(start not in simulated[lab],lab)
        simulated[lab][start]=float(r['reconstructed_W'])
    ss=[r for r in t('sim_scores') if r['scenario']=='common']
    _require(len(simulated)==len(ss)==520,'simulated paths')
    draws=defaultdict(list)
    for r in ss:
        key=identity(r)[:3]
        z=simulated[key+(r['seed'],)]
        _require(z.keys()==weights[key].keys(),('M3 support',key))
        stats=_aggregate(weights[key],obs[key],z)
        _check_stats(r,stats,key)
        draws[key].append((z,stats['error_mae_W']))
    _require(set(draws)=={k[:3] for k in mae if k[3]=='M3'},'M3 coverage')
    for key,items in draws.items():
        _require(len(items)==20,key)
        for a in weights[key]:
            _near(mean(z[a] for z,_ in items),curves[key+('M3',)][a],2e-5,'mean trajectory')
    focus=[d for _,d in draws['X04_083','B',60]]
    _near(median(focus),85.62,.011,'median trajectory error')
    _near(mean(focus),99.93,.011,'average trajectory error')
    _near(mae['X04_083','B',60,'M3'],83.06,.011,'error of average')
    return dict(common_scores=len(mae),window_rows=sum(map(len,curves.values())),
                max_MAE_difference_W=max_err,simulation_scores=len(ss),
                columns=['runs','bins','one_bin','better','tied','worse','median_improvement_W'],
                M1_vs_M0=result)

def check(root:Path):
    """Recompute published numerical evidence from derived rows. No files are written."""
    root=Path(root)
    def t(name):
        return _read(root/'results'/(name+'.csv'))
    runs=_index(t('runs'),'run_id')
    main={k for k,r in runs.items() if r['quality']!='PASS_LIMITED'}
    groups=Counter((r['source'],r['quality']) for r in runs.values())
    _require(len(main)==168 and groups=={('S01','full'):46,('X04','PASS_MAIN'):122,
                                         ('X04','PASS_LIMITED'):129},'run population')
    dist=Counter(runs[k]['source']+'-'+runs[k]['task'] for k in main)
    _require(dist=={'S01-LoRA':21,'S01-SD':25,'X04-qlora':47,'X04-lora':41,'X04-full':34},'task counts')
    morphology=_morph(t,runs,main)
    events=_events(t)
    scores=_scores(t,runs,main)
    decisions=_index((r for r in t('decisions') if r['evidence_level']=='严格条件'),'scenario','goal','route')
    _require(len(decisions)==70,'strict cost rows')
    for (scenario,goal,route),r in decisions.items():
        _require(int(r['n_total'])==dist[scenario] and int(r['n_usable'])==int(r['n_paired'])==0,
                 ('pre-job coverage',scenario,goal,route))
    acceptance={r['task']:r['status'] for r in _read(root/'audit/acceptance.csv')}
    _require(acceptance=={f'P{i:02d}':'BLOCKED' if i==4 else 'PASS' for i in range(9)},'review status')
    checks=Counter()
    for r in _read(root/'audit/rechecks.csv'):
        _require(r['verdict']=='PASS' and abs(float(r['delta']))<=float(r['tolerance']),
                 (r['sheet'],r['record']))
        checks[r['sheet']]+=1
    _require(checks=={'check_history.csv':21331,'check_numeric.csv':2943,'check_cost.csv':1610,
                      'check_mech.csv':1232,'check_events.csv':857,'check_boundary.csv':175},'checks')
    rebuild=_index(_read(root/'reproducibility/rebuild.csv'),'path')
    _require(len(rebuild)==124 and all(r['sha256']==r['rebuilt'] and r['identical']=='True'
                                      for r in rebuild.values()),'historical rebuild')
    return dict(status='PASS',stage_status='completed_with_blockers',blocked=['P04'],
                main=len(main),limited=len(runs)-len(main),population=dict(sorted(dist.items())),
                morphology=morphology,events=events,common=scores,
                strict_input_rows=len(decisions),strict_paired_runs=0,
                historical_checks=sum(checks.values()),historical_rebuild=len(rebuild))
