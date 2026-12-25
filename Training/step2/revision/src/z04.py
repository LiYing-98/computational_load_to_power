"""Z04 local TTA node_0 log audit. No reference results or network access."""
from __future__ import annotations

import argparse
import bisect
import csv
import hashlib
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

S = Path(__file__).resolve().parents[1]
STEP = S.parent
TTA = 'TTA/results/TTA_4xH100NVL_NVLink/llama31_8b/'
REV = 'd5458b9f8c3c4a767e6f2c894b008cb95200e6f7'
mean = statistics.mean
PHASES = ('block', 'eval')


def read(name):
    with (STEP/'node'/f'{name}.csv').open(encoding='utf-8-sig',newline='') as stream:
        return list(csv.DictReader(stream))


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def one(rows, key):
    result = {key(x): x for x in rows}
    require(len(result)==len(rows), 'non-unique keys')
    return result


def read_log(file, record):
    raw = file.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    require(digest == record['sha256'], 'source SHA-256 mismatch')
    git_key = hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\x00'+raw).hexdigest()
    require(git_key == record['git_blob'], 'source git object mismatch')
    decoder = json.JSONDecoder()
    for n,line in enumerate(raw.splitlines(), 1):
        if b':::MLLOG ' not in line:
            continue
        require(line.count(b':::MLLOG ')==1, 'multiple records on one line')
        rec = decoder.raw_decode(line.split(b':::MLLOG ')[1].decode('utf8'))[0]
        require(isinstance(rec['time_ms'],int), 'non-integral millisecond')
        yield n,rec


def adjacent(rows):
    """Validate actual application order, without sorting or pairing by list lengths."""
    seq = [x for x in rows if x[1]['key'] in
           ('run_start','run_stop','block_start','block_stop','eval_start','eval_stop')]
    n, rem = divmod(len(seq)-2,4)
    expected=['run_start']+['block_start','block_stop','eval_start','eval_stop']*n+['run_stop']
    require(n>0 and rem==0 and [x[1]['key'] for x in seq]==expected, 'non-adjacent or missing pair')
    require(all(i<j and a['time_ms']<=b['time_ms'] for (i,a),(j,b) in zip(seq,seq[1:])),
            'source line inversion or time overlap')
    require(all(u[1]['time_ms']<v[1]['time_ms'] for u,v in zip(seq[1:-1:2],seq[2:-1:2])),
            'empty phase')
    return seq[0], [seq[j:j+4] for j in range(1,len(seq)-1,4)], seq[-1]


class Power:
    """Prefix integral of a piecewise linear signal. Times are integer ms, energies J."""
    def __init__(self, readings):
        self.lines, self.t, self.y = zip(*readings)
        require(len(self.t)>1 and all(math.isfinite(x) and x>0 for x in self.y),'invalid reading')
        dt = [b-a for a,b in zip(self.t,self.t[1:])]
        require(min(dt)>0, 'time reversal or duplicate raw time')
        self.dt = statistics.median(dt)
        self.max_dt = max(dt)
        self.slows = sum(d>self.dt for d in dt)
        # Fail closed: on any invalid support do not infer phase power across the gap.
        require(max(dt)<=3*self.dt, 'gap exceeds threshold, no cross-gap interpolation')
        self.prefix = [0.]
        for i,d in enumerate(dt):
            self.prefix.append(self.prefix[-1]+d*(self.y[i]+self.y[i+1])/2000)

    def point(self, t):
        require(self.t[0]<=t<=self.t[-1], 'out of meter range')
        i = min(bisect.bisect_right(self.t,t)-1, len(self.t)-2)
        shift = t-self.t[i]
        w = self.y[i]+shift*(self.y[i+1]-self.y[i])/(self.t[i+1]-self.t[i])
        return self.prefix[i]+shift*(self.y[i]+w)/2000, i, w

    def boundary(self, t, prefix):
        _, i, w = self.point(t)
        return {prefix+'_line_l':self.lines[i],prefix+'_line_r':self.lines[i+1],
                prefix+'_offset_ms':t-self.t[i],prefix+'_span_ms':self.t[i+1]-self.t[i],
                prefix+'_W':w}

    def J(self, lo,hi):
        require(lo<=hi,'negative interval')
        return self.point(hi)[0]-self.point(lo)[0]

    def W(self, lo,hi):
        require(lo<hi,'empty interval')
        return self.J(lo,hi)*1000/(hi-lo)


def tail_check(meter,lo,hi,block_W,final):
    if not final:
        return {'trim_status':'中途保留'}
    if hi-lo<=15000:
        return {'trim_status':'末次时长不超过15秒，无法裁边'}
    cut = hi-15000
    w = meter.W(lo,cut)
    return dict(trim_status='仅去末次末15秒',trim_end_ms=cut,trim_duration_s=(cut-lo)/1000,
                trimmed_eval_W=w,tail15_W=meter.W(cut,hi),
                delta_trim_eval_tail15_W=w-block_W,tail_effect_W=meter.W(lo,hi)-w)


def compose(rows, rid, groups, start, stop, meter, event_lookup, source):
    last, last_start, step, total = start, None, 0, 0
    spans = []
    for k,g in enumerate(groups,1):
        final = int(k==len(groups))
        block, train_end, evaluation, end = [r['time_ms'] for _,r in g]
        md = [r['metadata'] for _,r in g]
        require(md[0]['step']==step and md[0]['step']<md[1]['step']==md[2]['step']==md[3]['step'],
                'step mismatch at evaluation')
        step = md[3]['step']
        total += md[1]['samples_count']
        require(total==md[2]['samples_count']==md[3]['samples_count'], 'work mismatch at evaluation')
        for j,typ in enumerate(PHASES):
            (l1,x),(l2,y) = g[2*j:2*j+2]
            lo,hi=x['time_ms'],y['time_ms']
            old=event_lookup[rid,typ,k]
            require((l1,l2)==(int(old['line_start']),int(old['line_end'])) and old['source_ref']==source
                    and lo-start==round(1000*float(old['start_s']))
                    and hi-start==round(1000*float(old['end_s'])), 'event source conflict')
            spans.append((lo,hi,typ))
            event = dict(run_id=rid,order=2*k-1+j,pair_no=k,phase=typ,is_final_eval=int(final and j==1),
                         line_start=l1,line_end=l2,start_ms=lo,end_ms=hi,start_s=(lo-start)/1000,
                         end_s=(hi-start)/1000,gap_before_ms=lo-last,duration_s=(hi-lo)/1000,
                         step_start=x['metadata']['step'],step_stop=y['metadata']['step'],
                         energy_J=meter.J(lo,hi),mean_W=meter.W(lo,hi),
                         **meter.boundary(lo,'start_meter'),**meter.boundary(hi,'end_meter'))
            rows['events'].append(event)
            last=hi
        b=meter.W(block,train_end)
        e=meter.W(evaluation,end)
        rows['pairs'].append(dict(run_id=rid,pair_no=k,is_final=final,group='final' if final else 'interim',
            block_order=2*k-1,eval_order=2*k,block_start_ms=block,block_end_ms=train_end,
            eval_start_ms=evaluation,eval_end_ms=end,gap_ms=evaluation-train_end,block_s=(train_end-block)/1000,
            eval_s=(end-evaluation)/1000,eval_interval_s=None if last_start is None else (evaluation-last_start)/1000,
            block_W=b,eval_W=e,delta_W=e-b,negative=int(e<b),step=step,samples_count=total,
            **tail_check(meter,evaluation,end,b,final)))
        last_start=evaluation
    categories={}
    for typ in PHASES:
        selected=[(lo,hi) for lo,hi,p in spans if p==typ]
        sec=sum(b-a for a,b in selected)/1000
        J=math.fsum(meter.J(a,b) for a,b in selected)
        categories.update({typ+'_s':sec,typ+'_J':J,typ+'_W':J/sec})
    empty = 0
    prior = start
    for a,b,typ in spans+[(stop,stop,'stop')]:
        if a>prior:
            rows['gaps'].append(dict(run_id=rid,start_ms=prior,end_ms=a,before=typ,
                                    gap_ms=a-prior,energy_J=meter.J(prior,a)))
            empty+=a-prior
        prior=b
    require(sum(b-a for a,b,_ in spans)+empty==stop-start, 'unassigned time')
    categories.update(unclassified_s=empty/1000,unclassified_share=empty/(stop-start),
                      end_gap_ms=stop-last,unclassified_J=meter.J(start,stop)-categories['block_J']-categories['eval_J'])
    return spans,categories


def split_full(start,stop,scale):
    for lo in range(start,stop,scale*1000):
        hi=min(stop,lo+scale*1000)
        yield lo,hi,int(hi-lo==scale*1000)


def binning(rows,rid,start,stop,spans,categories,meter):
    whole=meter.W(start,stop)
    for scale in (60,900):
        boxes=[]
        for idx,(lo,hi,full) in enumerate(split_full(start,stop,scale),1):
            seconds={typ:0 for typ in PHASES}
            for a,b,typ in spans:
                seconds[typ]+=max(0,min(b,hi)-max(a,lo))
            unclassified=(hi-lo)-sum(seconds.values())
            require(unclassified>=0, 'double counted phase')
            J=meter.J(lo,hi)
            estimate=sum(categories[typ+'_W']*seconds[typ] for typ in PHASES)+whole*unclassified
            measured=1000*J/(hi-lo)
            phase=estimate/(hi-lo)
            box=dict(run_id=rid,scale_s=scale,bin_no=idx,full=full,start_s=(lo-start)/1000,
                     end_s=(hi-start)/1000,valid_s=(hi-lo)/1000,block_s=seconds['block']/1000,
                     eval_s=seconds['eval']/1000,unclassified_s=unclassified/1000,actual_J=J,
                     actual_W=measured,whole_W=whole,phase_W=phase,
                     whole_abs_W=abs(whole-measured),phase_abs_W=abs(phase-measured))
            box['matched']=int(full and hi-start<=(stop-start)//900000*900000)
            box['eval_overlap']='none' if not seconds['eval'] else ('entire' if seconds['eval']==hi-lo else 'partial')
            boxes.append(box)
        require(abs(math.fsum(x['actual_J'] for x in boxes)-meter.J(start,stop))<1e-5, 'bin energy loss')
        for typ in ('block','eval','unclassified'):
            require(abs(math.fsum(x[typ+'_s'] for x in boxes)-categories[typ+'_s'])<1e-7, 'phase support mismatch')
        rows['bins'].extend(boxes)
        for suffix in ('','matched_'):
            flag='matched' if suffix else 'full'
            retained=[b for b in boxes if b[flag]]
            tail=[b for b in boxes if not b[flag]]
            stats=dict(run_id=rid,scale_s=scale,bins=len(retained),retained_s=scale*len(retained),
                       retained_share=scale*len(retained)*1000/(stop-start),
                       tail_s=sum(b['valid_s'] for b in tail),tail_J=sum(b['actual_J'] for b in tail))
            for kind in ('whole','phase'):
                err=kind+'_abs_W'
                worst=max(retained,key=lambda b:b[err])
                stats[kind+'_mae_W']=mean(b[err] for b in retained)
                stats[kind+'_peak_bias_W']=max(b[kind+'_W'] for b in retained)-max(b['actual_W'] for b in retained)
                stats[kind+'_worst_W']=worst[err]
                stats[kind+'_worst_bin']=worst['bin_no']
                stats[kind+'_abs_kWh']=math.fsum(b[err]*scale for b in retained)/3.6e6
            stats['mae_change_W']=stats['phase_mae_W']-stats['whole_mae_W']
            rows[suffix+'scale'].append(stats)
            if suffix:
                for role in ('none','partial','entire','any'):
                    selected=[b for b in retained if role==b['eval_overlap'] or role=='any' and b['eval_s']>0]
                    if not selected:
                        continue
                    rows['overlap'].append(dict(run_id=rid,scale_s=scale,eval_overlap=role,n=len(selected),
                        mean_W=mean(r['actual_W'] for r in selected),
                        median_W=statistics.median(r['actual_W'] for r in selected),
                        mean_eval_s=mean(r['eval_s'] for r in selected),
                        whole_mae_W=mean(r['whole_abs_W'] for r in selected),
                        phase_mae_W=mean(r['phase_abs_W'] for r in selected),
                        max_abs_whole_W=max(r['whole_abs_W'] for r in selected),
                        max_abs_phase_W=max(r['phase_abs_W'] for r in selected)))

def terminal_support(rows,rid,start,stop,spans,meter):
    a,b,phase=spans[-1]
    require(phase=='eval','missing terminal evaluation')
    for scale in (60,900):
        edge=start+((stop-start)//(scale*1000))*(scale*1000)
        kept=max(0,min(edge,b)-a)
        tail=stop-edge
        part=max(0,min(edge,b)-(b-15000)) if b-a>15000 else None
        rows['terminal'].append(dict(run_id=rid,scale_s=scale,full_end_ms=edge,
            tail_s=tail/1000,tail_kWh=meter.J(edge,stop)/3.6e6,
            final_s=(b-a)/1000,final_kept_s=kept/1000,
            final_omitted_s=(b-a-kept)/1000,last15_kept_s=None if part is None else part/1000,
            last15_omitted_s=None if part is None else (15000-part)/1000))


def audit_trial(rows,job,lookup,streams,ev):
    rid=job['run_id']
    require(job['version']==REV and job['v']=='6.1' and job['task']=='llama31_8b' and job['nodes']=='1',
            'out of scope submission')
    trial=job['trial'][:-4]
    app=TTA+trial+'.txt'
    power=TTA+'power/'+trial+'/node_0.txt'
    require(streams[rid]['path']==power and streams[rid]['tag']=='node_0', 'unexpected meter point')
    def raw(path,role):
        obj=lookup[path]
        rows['sources'].append(dict(run_id=rid,trial=trial,role=role,version=REV,path=path,
                                  git_blob=obj['git_blob'],sha256=obj['sha256']))
        return read_log(STEP/'.runtime/node/obj'/obj['git_blob'],obj)
    first,groups,last=adjacent(raw(app,'application'))
    t0=first[1]['time_ms']
    t1=last[1]['time_ms']
    require(last[1]['metadata']['status']=='success','unexpected status')
    points=[]; info={}
    for i,x in raw(power,'meter'):
        if x['key']=='power_reading':
            points.append((i,x['time_ms'],x['value']))
        else:
            require(x['key'] not in info,'duplicate meter field')
            info[x['key']]=x
    m=Power(points)
    spans,cats=compose(rows,rid,groups,t0,t1,m,ev,app)
    left=bisect.bisect_left(m.t,t0)
    right=bisect.bisect_left(m.t,t1)
    require(info['power_measurement_start']['time_ms']<=m.t[0]<=t0 and
            t1<=m.t[-1]<=info['power_measurement_stop']['time_ms'], 'incomplete boundary')
    detail=dict(run_id=rid,trial=trial,run_start_line=first[0],run_stop_line=last[0],
                start_ms=t0,end_ms=t1,first_power_ms=m.t[0],last_power_ms=m.t[-1],
                readings=len(points),before=left,in_window=right-left,after=len(points)-right,
                median_step_ms=m.dt,max_step_ms=m.max_dt,above_median_count=m.slows,
                invalid_intervals=0,conversion_eff_metadata=info['conversion_eff']['value'],
                pairs=len(groups),span_s=(t1-t0)/1000,valid_s=(t1-t0)/1000,coverage=1,
                whole_W=m.W(t0,t1),energy_kWh=m.J(t0,t1)/3.6e6,
                **m.boundary(t0,'start_meter'),**m.boundary(t1,'end_meter'),**cats)
    rows['runs'].append(detail)
    binning(rows,rid,t0,t1,spans,cats,m)
    terminal_support(rows,rid,t0,t1,spans,m)


def distribution(values):
    vals=sorted(values)
    q1,med,q3=statistics.quantiles(vals,n=4,method='inclusive') if len(vals)>1 else [vals[0]]*3
    return dict(n=len(vals),mean=mean(vals),minimum=vals[0],q25=q1,median=med,q75=q3,maximum=vals[-1],
                negatives=sum(v<0 for v in vals))


def summarize(rows):
    for group in ('all','interim','final'):
        pairs=[p for p in rows['pairs'] if group=='all' or p['group']==group]
        measures=['block_s','eval_s','eval_interval_s','block_W','eval_W','delta_W']
        if group=='final':
            measures+=['delta_trim_eval_tail15_W','trimmed_eval_W','tail15_W','tail_effect_W']
        for measure in measures:
            by_run=defaultdict(list)
            for p in pairs:
                if p.get(measure) is not None:
                    by_run[p['run_id']].append(p[measure])
            for rid,xs in by_run.items():
                rows['within_run'].append(dict(run_id=rid,group=group,metric=measure,**distribution(xs)))
            raw=[x for vs in by_run.values() for x in vs]
            for weighting,xs in [('event',raw),('run',[mean(x) for x in by_run.values()])]:
                rows['summary'].append(dict(group=group,metric=measure,weighting=weighting,
                                        events=len(raw),runs=len(by_run),**distribution(xs)))
    for suffix in ('','matched_'):
        for scale in (60,900):
            xs=[x for x in rows[suffix+'scale'] if x['scale_s']==scale]
            rows[suffix+'summary' if suffix else 'scale_summary'].append(dict(scale_s=scale,runs=len(xs),bins=sum(x['bins'] for x in xs),
                whole_mae_W=mean(x['whole_mae_W'] for x in xs),phase_mae_W=mean(x['phase_mae_W'] for x in xs),
                mae_change_W=mean(x['mae_change_W'] for x in xs),improved=sum(x['mae_change_W']<-1e-5 for x in xs),
                tied=sum(abs(x['mae_change_W'])<=1e-5 for x in xs),worse=sum(x['mae_change_W']>1e-5 for x in xs),
                worst_run=max(xs,key=lambda x:x['mae_change_W'])['run_id'],
                worst_change_W=max(x['mae_change_W'] for x in xs)))


def counterexample(rows):
    cfg='S04-gpt3-64-GB2048'
    data=[x for x in read('phase_nodes') if x['config_id']==cfg and x['accepted']=='1']
    for port in ('ac','dc'):
        subset=[r for r in data if r['port']==port]
        a,b=[one([r for r in subset if r['phase']==phase],lambda x:x['window_id']) for phase in PHASES]
        require(set(a)==set(b),'S04 supports differ')
        by_run=defaultdict(list)
        for key,x in a.items():
            y=b[key]
            by_run[x['run_id']].append((float(x['mean_W']),float(y['mean_W'])))
        block,evaluation=[mean(mean(v[i] for v in vs) for vs in by_run.values()) for i in (0,1)]
        curves=[r for r in read('curve_summary') if r['config_id']==cfg and r['port']==port and
                r['support']=='own' and r['method']=='phase' and r['rule']=='start']
        for r in curves:
            require(int(r['windows'])==len(a),'S04 figure support')
            rows['gpt3'].append(dict(config_id=cfg,port=port,runs=len(by_run),windows=len(a),
                block_W=block,eval_W=evaluation,delta_W=evaluation-block,scale_s=r['scale_s'],bins=r['bins'],
                whole_mae_W=r['same_whole_mae_W'],phase_mae_W=r['mean_mae_W']))


def compute():
    rows=defaultdict(list)
    files=one([x for x in read('files') if x['source_version_id']=='ML61' and x['path'].startswith(TTA)],lambda x:x['path'])
    runs=one([x for x in read('later') if x['run_id'].startswith('ML61-')],lambda x:x['run_id'])
    streams=one([x for x in read('later_streams') if x['run_id'].startswith('ML61-')],lambda x:x['run_id'])
    ev=one([x for x in read('later_events') if x['run_id'].startswith('ML61-')],lambda x:(x['run_id'],x['phase'],int(x['idx'])))
    require(set(runs)==set(streams) and len(runs)==10 and len(files)==20,'scope changed')
    require({x['trial'] for x in runs.values()}=={f'result_{i}.txt' for i in range(10)},'trials')
    for rid in sorted(runs):
        audit_trial(rows,runs[rid],files,streams,ev)
    require(len(rows['events'])==len(ev),'original event count mismatch')
    summarize(rows)
    counterexample(rows)
    return rows


def write(folder,rows):
    folder.mkdir(parents=True,exist_ok=True)
    for key,values in rows.items():
        fields=list(dict.fromkeys(k for r in values for k in r))
        with (folder/f'{key}.csv').open('w',encoding='utf-8-sig',newline='') as stream:
            w=csv.DictWriter(stream,fieldnames=fields,lineterminator='\n')
            w.writeheader()
            for x in values:
                w.writerow({k:(format(v,'.15g') if isinstance(v,float) else v) for k,v in x.items()})
    (folder/'report.md').write_text(report(rows),encoding='utf8')


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=S)
    location=p.parse_args().out/'results/z04'
    rows=compute()
    write(location,rows)
    print({k:len(v) for k,v in rows.items()})


def report(rows):
    totals=rows['runs']
    tt=sum(x['valid_s'] for x in totals)
    non=sum(x['unclassified_s'] for x in totals)
    n=sum(x['readings'] for x in totals)
    def summary(group,key,w='event'):
        return next(x for x in rows['summary'] if (x['group'],x['metric'],x['weighting'])==(group,key,w))
    def rng(text,r):
        return f"|{text}|{r['n']}|{r['mean']:.3f}|{r['minimum']:.3f}|{r['q25']:.3f}|{r['median']:.3f}|{r['q75']:.3f}|{r['maximum']:.3f}|"
    cadence='\n'.join(rng(name,summary('all',key)) for name,key in
                      [('训练块','block_s'),('评估','eval_s'),('相邻评估起点','eval_interval_s')])
    ae=summary('interim','delta_W')
    ar=summary('interim','delta_W','run')
    fe=summary('final','delta_W')
    tr=summary('final','delta_trim_eval_tail15_W')
    ex=min((x for x in rows['pairs'] if not x['is_final']),key=lambda z:z['delta_W'])
    changes=[]
    for key,method in [('scale_summary','各尺度独立'),('matched_summary','共同刻钟')]:
        for r in rows[key]:
            changes.append(f"|{method}|{r['scale_s']}|{r['bins']}|{r['whole_mae_W']:.6f}|{r['phase_mae_W']:.6f}|{r['mae_change_W']:+.6f}|{r['improved']} / {r['tied']} / {r['worse']}|{r['worst_run']}，{r['worst_change_W']:+.6f}|")
    scale_rows='\n'.join(changes)
    terminal_rows=[]
    for scale in (60,900):
        t=[x for x in rows['terminal'] if x['scale_s']==scale]
        terminal_rows.append(f"|{scale}|{sum(x['tail_s'] for x in t):.3f}|{sum(x['final_kept_s']>0 for x in t)}|{sum(x['final_kept_s'] for x in t):.3f}|{sum(x['last15_kept_s']>0 for x in t)}|{sum(x['last15_kept_s'] for x in t):.3f}|")
    tails='\n'.join(terminal_rows)
    g=next(x for x in rows['gpt3'] if x['port']=='ac' and x['scale_s']=='60')
    return f"""# Z04　规律评估与节点功率

## 结论与限制

在 10 次 TTA 运行中，评估按近似固定节奏出现，中途功率差有正有负。末次均值偏低，对最后 15 秒很敏感。按完整刻钟计算的事后分段收益很小，但这些箱没有覆盖任一次末评最后 15 秒。此结果不能说明收尾操作对负荷没有影响。

保留原报告的 S04 反例与 ML61 计时段结果，补充事件相邻关系、末次裁边与分箱支持的限制。训练方式、并行、平台、计量端口及事件内容可共同变化。没有证据将末尾变化归因于卸载、停机、评估算法或时钟偏移中的某一个原因。输入表可登记计划评估节奏，实际评估位置和实测功率只能用于事后分析。没有可据此移植的评估修正量。

## 记录、对时和覆盖

[MLCommons Training v6.1 固定提交](https://github.com/mlcommons/training_results_v6.1/tree/{REV}/{TTA}) 的 TTA Llama 3.1 8B、单节点四卡 H100 NVL，result_0 至 result_9。按 Step2 的 node/files.csv 取本地缓存，逐文件核对 SHA-256 与 Git 对象，按 node/later_streams.csv 和 node/later_events.csv 核验流、事件行号和起止时间。读数为原报 node_0，不用 0.94 换算，不指定 AC 或 DC，也不推算四卡功率。应用与电表同名毫秒时间戳未获独立校准。不能把这十次运行当作十套独立硬件。上游记录按来源归属使用，原日志和缓存不随表分发。

从 run_start 到 run_stop 共 {tt:.3f} 秒，即 {tt/3600:.6f} 小时，合计 {sum(x['energy_kWh'] for x in totals):.6f} kWh。{n} 个读数中，计时窗前 {sum(x['before'] for x in totals)} 个、窗内 {sum(x['in_window'] for x in totals)} 个、终点及之后 {sum(x['after'] for x in totals)} 个。时间窗左闭右开，边界功率在相邻原始读数间线性插值，保留窗外夹点用于裁边。积分用梯形，不将计时段外电量算入结果。所有流时间严格递增、功率有效，采样间隔中位数 1 秒，最大 2 秒，未超过中位数的三倍。所有边界被原始区间覆盖。若出现严重缺口、非正时差、读数非法或边界不足，程序拒绝生成，以免跨缺口插值。

日志顺序为运行开始、成对的训练块与评估、运行结束。每次评估对应紧前块，按实际发生顺序取末次。相邻步号和累计样本同步回查，每条事件保留起止行号和测点夹值。未见时间重叠。计时窗内有 {len(rows['gaps'])} 个未标注间隙，合计 {non:.3f} 秒，约占 {non/tt:.9%}，属于事件分类之外的有效时段，仍有仪表读数。

## 事件节奏与差值

时长与间隔单位为秒，按事件等权，分位数用包含端点的线性插值。起点间隔限同次运行内，首个评估留空。

|类别|项数|均值|最小|25%|中位数|75%|最大|
|---|---:|---:|---:|---:|---:|---:|---:|
{cadence}

差值统一为评估均功率减紧前块均功率，单位 W。{ae['n']} 个中途事件等权均差 {ae['mean']:+.4f}，中位数 {ae['median']:+.4f}，其中 {ae['negatives']} 个为负。例如 {ex['run_id']} 第 {ex['pair_no']} 次差 {ex['delta_W']:+.3f}。先在同次运行内取平均再对运行等权为 {ar['mean']:+.4f}，有 {ar['negatives']} 次运行均差为负。事件共享 10 次运行。

10 个末次各自只有一个紧前块，事件与运行等权一致。全保留均差 {fe['mean']:+.4f}，范围 {fe['minimum']:+.4f} 至 {fe['maximum']:+.4f}。只裁末次评估最后 15 秒，保持紧前块和评估起点不变，均差 {tr['mean']:+.4f}，仍有 {tr['negatives']} 个为负。末次时长均超过 15 秒。此为探索性边界敏感性，不替换原配对，不作用于中途评估或分箱，也不与两端各裁 5 秒的另一项检查混用。

## 完整箱与遗漏时间

从本次计时起点分别切 60、900 秒箱，拒绝跨运行拼接。阶段平均先在每次运行内将同类总积分除以同类时长。每箱合成值为训练块、评估及未分类三者功率按箱内实际重叠秒数加权，其中未分类用本次全窗均值。各法使用同一箱和有效秒。先取运行内绝对误差的时间加权均值，再按运行等权。表中差为阶段减全窗，±0.00001 W 内算持平。

|支持|秒|完整箱|常值 MAE W|阶段 MAE W|差 W|改善 / 持平 / 变差|最大恶化及差 W|
|---|---:|---:|---:|---:|---:|---:|---|
{scale_rows}

逐尺度完整箱是登记分析。为核对独立审查表 14、16 的分母，另在相同完整刻钟内保留对应的 15 个分钟。后者另少 57 个完整分钟，刻钟相同。两套结果均保留。以下为各尺度独立分析在尾端所含的时间，共同刻钟下的分钟与刻钟尾界一致。

|秒|剔除尾段合计 s|覆盖部分末评的运行数|覆盖末评 s|涉及最后 15 秒的运行数|覆盖最后 15 秒 s|
|---|---:|---:|---:|---:|---:|
{tails}

最后 15 秒仍通过全程统计影响阶段均值，但完整刻钟实测箱没有直接观察这些秒。上述误差仅说明在已知当次曲线和边界时的事后重构效果。

S04 GPT-3 交流标签用旧阶段明细复核，{g['runs']} 次尝试内 {g['windows']} 条曲线先按记录再按尝试等权，训练块 {g['block_W']:.2f} W、评估 {g['eval_W']:.2f} W，同一差值定义得 {g['delta_W']:+.2f} W。旧计时起点下各尺度可用分钟的 MAE 为 {float(g['whole_mae_W']):.2f} → {float(g['phase_mae_W']):.2f} W。该反例说明评估阶段可能有明显差异。计量与任务条件不同，两份样本各自解释，既不合并也不跨来源相减。

## 表与字段

所有表位于本目录。run_id 为原 Step2 运行键，trial 为提交文件名去扩展名。行号和序号从 1 起。时间绝对值为日志毫秒，带 _s 的时标除跨度、时长、间隔外均相对运行起点。_W、_J、_kWh 分别为瓦、焦耳、千瓦时，share 和 coverage 为 0 至 1 比例，0/1 分别表示否和是。空值限无前项、不适用或不允许裁边。

- [sources.csv](sources.csv) 每次应用及功率日志各一行。role 为用途，version 和 path 为公开提交和路径，git_blob 和 sha256 分别标识缓存对象及内容摘要。
- [runs.csv](runs.csv) 每次一行。run_start_line、run_stop_line 是应用日志行号。first_power_ms、last_power_ms 为读数边界。readings、before、in_window、after 为总、前、内、后点数。step_ms 为采样间隔，above_median_count 为长于中位间隔的间隔数，invalid_intervals 为不合规数。conversion_eff_metadata 仅记原字段。whole 为整窗，block、eval 为两类事件汇总，unclassified 为余时，end_gap_ms 为末评后余时。start_meter、end_meter 字段记录起止的夹点行号 l、r、左点至裁边偏移 offset、夹点跨度 span 和插值功率。
- [events.csv](events.csv) 每个训练块或评估一行，order 为运行内顺序，pair_no 为对号。line_start、line_end 为源行，gap_before_ms 为前一阶段结束至本段开始，is_final_eval 标末评。step 记录原步号。夹点字段同上。[gaps.csv](gaps.csv) 每段未标注区间一行，before 表示下一事件或结束。
- [pairs.csv](pairs.csv) 每次评估一行。block_order、eval_order 对应事件表。gap_ms 为紧前块至评估间隙。eval_interval_s 为相邻评估起点间距。negative 标差值为负。step 与 samples_count 为末步号和累计日志样本。is_final 为末次，trim 字段仅该行适用，tail15_W 为末 15 秒均值，tail_effect_W 为完整评估减裁边后均值。delta_trim_eval_tail15_W 为裁边后减原紧前块。
- [within_run.csv](within_run.csv) 与 [summary.csv](summary.csv) 按运行或跨运行、group、metric 给出分布。all、interim、final 分别指全部、中途、末次。weighting 的 event 直接计事件，run 先取运行均值。events 是可用事件或间隔数，runs 是涉及运行数，n 为实际统计项数。negatives 对应当前分母的负值数。
- [bins.csv](bins.csv) 每次每尺度每箱一行，bin_no 从起点编号。full 标完整箱，matched 标完整刻钟及对应分钟，actual 为原积分，whole 为常值，phase 为阶段法，abs 为绝对误差。[terminal.csv](terminal.csv) 每次每尺度一行，full_end_ms 是完整箱终点，tail 记录剔除量，final、last15 给出末评及最后 15 秒保留与遗漏的秒数。
- [scale.csv](scale.csv) 和 [matched_scale.csv](matched_scale.csv) 每次每尺度一行。bins、retained、tail 分别为入选箱数、保留量及被排除的尾段。peak_bias 为估值峰值减实测峰值，worst 为最大绝对误差及箱号，abs_kWh 为逐箱绝对电量差之和。[scale_summary.csv](scale_summary.csv) 与 [matched_summary.csv](matched_summary.csv) 是运行等权摘要。worst_run 取 MAE 差最大者。[overlap.csv](overlap.csv) 仅共同刻钟支持，按评估重叠分 none、partial、entire 和 any，any 是后两者的并集，不能四组相加。
- [gpt3.csv](gpt3.csv) 每端口每尺度一行，阶段均值重算自原 node/phase_nodes.csv，分箱结果引用原 node/curve_summary.csv 的 start、own、phase 行。未另行读取 S04 原始测点。
- 在修订目录依次执行 `python -B src/z04.py --out .` 与 `python -B tests/z04.py --out .`。[独立复核](../../audit/check_z04.csv) 另读原日志，将测点、阶段边界、裁边及箱边界合成一个时标网格逐小段积分。核对逐条结果后再读取审查表。第 17 表只按末次核对裁边列。第 14 表的双端裁边不作本研究目标。单测以合成异常输入检查末次误配、时戳、缺口、边界、短事件和尾箱。
"""


if __name__=='__main__':
    main()
