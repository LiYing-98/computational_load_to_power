"""Z04 scientific cross-check. Integrate a union grid independently, then load review tables."""
from pathlib import Path
import argparse
import csv
import importlib.util
import json
import math
import statistics
import sys
from collections import defaultdict

import numpy as np

sys.dont_write_bytecode = True
S=Path(__file__).resolve().parents[1]
STEP=S.parent
KIT=S/'Training_step2_revision_kit'
REF=KIT/'reference/out'
CACHE=STEP/'.runtime/node/obj'
POWER=1e-5
SECOND=1e-6
LOG='ML61 指定提交的应用与原报 node_0 日志'
BASE='Training/step2/node/'
audit=[]
mean=statistics.mean


def read(folder,name):
    with (folder/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def index(xs,key):
    ans={key(r):r for r in xs}
    assert len(ans)==len(xs)
    return ans


def check(metric,ref,scope,weight,unit,a,b,tol,reason,path,level='原始日志独立积分',basis=None):
    d=b-a
    assert abs(d)<=tol,(metric,scope,a,b,d,tol)
    if not basis:
        basis='计数或逻辑键相等' if tol==0 else '登记绝对容差，独立积分与浮点运算'
    audit.append(dict(check_id='Z04',metric=metric,source_ref=ref,evidence_level=level,
                      sample_scope=scope,weighting=weight,unit=unit,reference_value=a,
                      recomputed_value=b,delta=d,tolerance=tol,tolerance_basis=basis,
                      explanation=reason,evidence_path='results/z04/'+path))


class Differences:
    def __init__(self,ref,level,scope):
        self.ref,self.level,self.scope=ref,level,scope
        self.values=defaultdict(list)

    def compare(self,name,key,unit,a,b,tol,path,reason='逐键比对，记录绝对差最大处'):
        self.values[name,unit,tol,path,reason].append((key,float(a),float(b)))

    def record(self):
        for (metric,unit,tol,path,explain),triples in self.values.items():
            k,a,b=max(triples,key=lambda x:abs(x[1]-x[2]))
            check(metric,self.ref,self.scope+'，共'+str(len(triples))+'项，定位 '+str(k),
                  '逐条核对',unit,a,b,tol,explain,path,self.level)


def parsed(path):
    with path.open('rb') as stream:
        for line,raw in enumerate(stream,1):
            if b':::MLLOG ' in raw:
                data=json.loads(raw.partition(b':::MLLOG ')[-1])
                yield line,data['key'],data['time_ms'],data.get('value')


def events_independent(stream):
    running=False
    pending=None
    phases=[]
    bounds=[]
    for line,key,t,_ in stream:
        if key in ('run_start','run_stop'):
            assert (key=='run_start')!=running and pending is None
            running=not running
            bounds.append((line,t))
        if key in ('eval_start','block_start'):
            assert running and pending is None
            pending=(key.split('_')[0],line,t)
        if key in ('eval_stop','block_stop'):
            typ,first,t0=pending
            assert running and typ==key.split('_')[0] and t0<t
            phases.append((typ,t0,t,first,line))
            pending=None
    assert len(bounds)==2 and not running and pending is None
    assert all(u[2]<=v[1] and u[4]<v[3] for u,v in zip(phases,phases[1:]))
    # Pair by latest preceding block end, not by position in sorted event arrays.
    free=[p for p in phases if p[0]=='block']
    pairs=[]
    for e in (p for p in phases if p[0]=='eval'):
        b=max((p for p in free if p[2]<=e[1]),key=lambda p:p[2])
        assert not any(b[4]<other[3]<e[3] for other in phases)
        free.remove(b)
        pairs.append((b,e))
    assert not free and pairs
    return bounds,phases,pairs


def secondary(folder):
    logcheck=Differences(LOG,'独立重读原日志，联合网格切片梯形积分','十次原报读数')
    oldcheck=Differences(BASE+'later_streams.csv','原始日志重算对原阶段','TTA 十次')
    old=index([r for r in read(STEP/'node','later_streams') if r['run_id'].startswith('ML61')],lambda r:r['run_id'])
    origins=index([r for r in read(STEP/'node','files') if r['source_version_id']=='ML61'],lambda r:r['path'])
    runs=index(read(folder,'runs'),lambda r:r['run_id'])
    events=index(read(folder,'events'),lambda r:(r['run_id'],int(r['order'])))
    pairs=index(read(folder,'pairs'),lambda r:(r['run_id'],int(r['pair_no'])))
    bins=index(read(folder,'bins'),lambda r:(r['run_id'],int(r['scale_s']),int(r['bin_no'])))
    sc=index(read(folder,'scale'),lambda r:(r['run_id'],int(r['scale_s'])))
    sm=index(read(folder,'matched_scale'),lambda r:(r['run_id'],int(r['scale_s'])))
    assert set(runs)==set(old)
    assert len(events)==len(pairs)*2==2*sum(int(x['pairs']) for x in runs.values())
    terminal=index(read(folder,'terminal'),lambda r:(r['run_id'],int(r['scale_s'])))
    count=0
    for rid,source in old.items():
        trace=source['path']
        app=trace.replace('/power/','/').replace('/node_0.txt','.txt')
        header,ph,ordered=events_independent(parsed(CACHE/origins[app]['git_blob']))
        lo,hi=header[0][1],header[-1][1]
        span=hi-lo
        rr=runs[rid]
        assert len(ordered)==int(rr['pairs'])
        assert (lo,hi)==(int(rr['start_ms']),int(rr['end_ms']))
        assert (header[0][0],header[-1][0])==(int(rr['run_start_line']),int(rr['run_stop_line']))
        t,v=zip(*[(t-lo,w) for _,k,t,w in parsed(CACHE/origins[trace]['git_blob']) if k=='power_reading'])
        t=np.asarray(t,dtype=np.int64)
        v=np.asarray(v,dtype=np.float64)
        d=np.diff(t)
        assert np.all(v>0) and d.min()>0 and d.max()<=3*np.median(d) and t[0]<=0<=span<=t[-1]
        assert int(rr['readings'])==int(source['rows'])==len(t)
        assert (int(rr['before']),int(rr['in_window']),int(rr['after']))==(sum(t<0),sum((t>=0)&(t<span)),sum(t>=span))
        ticks=np.unique(np.concatenate(([0,span],t[(t>0)&(t<span)],np.arange(0,span,60000),
              [q-lo for _,a,b,_,_ in ph for q in (a,b)], [ordered[-1][1][2]-lo-15000])))
        # Piecewise trapezoid atoms, no antiderivative of individual sensor readings.
        wt=np.interp(ticks,t,v)
        duration=np.diff(ticks)/1000
        J=duration*(wt[1:]+wt[:-1])/2
        marks=np.zeros(len(J),dtype=np.int8)
        phase_mean={}
        whole=J.sum()/(span/1000)
        for key,unit,a,b,tol in [('能量','kWh',rr['energy_kWh'],J.sum()/3.6e6,1e-7),
                                  ('跨度','s',rr['span_s'],span/1000,SECOND),
                                  ('整窗功率','W',rr['whole_W'],whole,POWER)]:
            logcheck.compare(key,rid,unit,a,b,tol,'runs.csv')
        oldcheck.compare('原阶段全窗功率',rid,'W',source['mean_W'],whole,POWER,'runs.csv')
        for j,(typ,a,b,l1,l2) in enumerate(ph,1):
            low,high=np.searchsorted(ticks,[a-lo,b-lo])
            segment=slice(low,high)
            assert not marks[segment].any()
            marks[segment]=1 if typ=='block' else 2
            x=events[rid,j]
            assert typ==x['phase'] and (l1,l2,a,b)==tuple(int(x[k]) for k in ('line_start','line_end','start_ms','end_ms'))
            avg=J[segment].sum()/duration[segment].sum()
            phase_mean[l1]=avg
            logcheck.compare('事件功率',rid+'#'+str(j),'W',x['mean_W'],avg,POWER,'events.csv')
        model=np.full(len(marks),whole)
        for j,typ in [(1,'block'),(2,'eval')]:
            mask=marks==j
            mw=J[mask].sum()/duration[mask].sum()
            model[mask]=mw
            logcheck.compare(typ+'时长加权',rid,'W',rr[typ+'_W'],mw,POWER,'runs.csv')
        logcheck.compare('未分类时长',rid,'s',rr['unclassified_s'],duration[marks==0].sum(),SECOND,'runs.csv')
        for j,(a,b) in enumerate(ordered,1):
            y=pairs[rid,j]
            end=b[2]-lo
            final=b[2]==max(ev[2] for _,ev in ordered)
            assert int(y['is_final'])==int(final) and int(y['gap_ms'])==b[1]-a[2]
            logcheck.compare('紧邻差值',rid+'#'+str(j),'W',y['delta_W'],phase_mean[b[3]]-phase_mean[a[3]],POWER,'pairs.csv')
            if final:
                i,k,h=np.searchsorted(ticks,[b[1]-lo,end-15000,end])
                trim=J[i:k].sum()/duration[i:k].sum()-phase_mean[a[3]]
                logcheck.compare('末次去末15秒差值',rid,'W',y['delta_trim_eval_tail15_W'],trim,POWER,'pairs.csv')
                logcheck.compare('末次末15秒功率',rid,'W',y['tail15_W'],J[k:h].sum()/15,POWER,'pairs.csv')
            else:
                assert not y['delta_trim_eval_tail15_W']
        for scale in (60,900):
            block=ticks[:-1]//(scale*1000)
            term_start=ordered[-1][1][1]-lo
            term_end=ordered[-1][1][2]-lo
            kept=(block<span//(scale*1000))&(ticks[1:]<=term_end)
            for field,lo_cut in [('final_kept_s',term_start),('last15_kept_s',term_end-15000)]:
                included=duration[kept&(ticks[:-1]>=lo_cut)].sum()
                logcheck.compare(field,(rid,scale),'s',terminal[rid,scale][field],included,SECOND,'terminal.csv')
            secs=np.bincount(block,weights=duration)
            w=np.bincount(block,weights=J)/secs
            m=np.bincount(block,weights=duration*model)/secs
            for j,(w0,w1) in enumerate(zip(w,m),1):
                key=(rid,scale,j)
                box=bins[key]
                count+=1
                assert int(box['full'])==int(j*scale*1000<=span)
                assert int(box['matched'])==int(j*scale*1000<=span//900000*900000)
                logcheck.compare('逐箱实测',key,'W',box['actual_W'],w0,POWER,'bins.csv')
                logcheck.compare('逐箱合成',key,'W',box['phase_W'],w1,POWER,'bins.csv')
            for table,n,path in [(sc,span//(scale*1000),'scale.csv'),(sm,span//900000*(900//scale),'matched_scale.csv')]:
                record=table[rid,scale]
                assert int(record['bins'])==n
                for field,pred in [('whole',whole),('phase',m[:n])]:
                    avg=np.average(abs(w[:n]-pred),weights=secs[:n])
                    support='共同刻钟' if path=='matched_scale.csv' else '逐尺度完整箱'
                    logcheck.compare(support+' '+field+' MAE',(rid,scale),'W',record[field+'_mae_W'],avg,POWER,path)
    assert count==len(bins)
    logcheck.record()
    oldcheck.record()

def review(folder):
    # Read comparison materials only after both independent paths exist.
    runs=index(read(folder,'runs'),lambda r:r['run_id'])
    scale=index(read(folder,'matched_scale'),lambda r:(r['run_id'],r['scale_s']))
    overlap=index(read(folder,'overlap'),lambda r:(r['run_id'],r['scale_s'],r['eval_overlap']))
    events=index(read(folder,'events'),lambda r:(r['run_id'],r['phase'],r['pair_no']))
    pairs=index(read(folder,'pairs'),lambda r:(r['run_id'],r['pair_no']))
    numbers=index(read(folder,'summary'),lambda r:(r['group'],r['weighting'],r['metric']))
    for file in ('13_ML61','14_ML61_recheck','15_ML61_event','16_ML61_scale','17_ML61_pairs'):
        prefix=file[:2]
        checks=Differences('reference/out/'+file+'.csv','原始重算对独立审查表','ML61 '+prefix+' 表')
        if prefix=='13':
            review_rows=index(read(REF,file),lambda r:r['run_id'])
            assert set(runs)==set(review_rows)
            for k,x in review_rows.items():
                a=runs[k]
                for typ in ['block','eval']:
                    med=statistics.median(float(v['duration_s']) for v in events.values() if v['run_id']==k and v['phase']==typ)
                    checks.compare('13 '+typ+' 时长中位数',k,'s',x[typ+'_median_s'],med,SECOND,'events.csv')
                    checks.compare('13 '+typ+' 数',k,'个',x[typ+'_n'],a['pairs'],0,'runs.csv')
                for old,new,tag,tolerance in [('span_s','span_s','s',SECOND),('mean_W','whole_W','W',POWER),
                                                ('energy_kWh','energy_kWh','kWh',1e-7),('coverage','coverage','比例',0)]:
                    checks.compare('13 '+old,k,tag,x[old],a[new],tolerance,'runs.csv')
                checks.compare('13 完整刻钟数',k,'箱',x['full_900_possible'],scale[k,'900']['bins'],0,'matched_scale.csv')
        if prefix=='14':
            review_rows=index(read(REF,file),lambda r:r['run'])
            assert set(runs)==set(review_rows)
            for k,x in review_rows.items():
                a=runs[k]
                checks.compare('14 采样数',k,'点',x['n_readings'],a['readings'],0,'runs.csv')
                for field in ('raw_W','block_W','eval_W','block_s','eval_s','unclassified_s'):
                    power=field.endswith('_W')
                    checks.compare('14 '+field,k,'W' if power else 's',x[field],a[field.replace('raw','whole')],
                                   POWER if power else SECOND,'runs.csv')
                checks.compare('14 两类阶段差',k,'W',x['delta_W'],float(a['eval_W'])-float(a['block_W']),POWER,
                               'runs.csv','阶段总能量除阶段总秒数，区别于逐事件差')
                for s in ('60','900'):
                    z=scale[k,s]
                    for field,source in [('bins','bins'),('whole_mae_W','whole_MAE'),('phase_mae_W','stage_MAE'),
                                         ('whole_worst_W','whole_max'),('phase_worst_W','stage_max')]:
                        num=field=='bins'
                        checks.compare('14 '+s+'s '+field,k,'箱' if num else 'W',x[source+'_'+s],z[field],
                                       0 if num else POWER,'matched_scale.csv','共同整刻钟及其完整分钟')
                    checks.compare('14 '+s+'s 涉及评估',k,'箱',x['eval_bins_'+s],overlap[k,s,'any']['n'],0,'overlap.csv')
        if prefix=='15':
            review_rows=index(read(REF,file),lambda r:(r['run'],r['phase'],r['idx']))
            assert set(events)==set(review_rows)
            for k,x in review_rows.items():
                for field,old in [('start_s','begin_s'),('duration_s','seconds'),('mean_W','mean_W')]:
                    power=field.endswith('_W')
                    checks.compare('15 '+field,k,'W' if power else 's',x[old],events[k][field],
                                   POWER if power else SECOND,'events.csv')
                if events[k]['is_final_eval']=='1':
                    for field,old in [('trimmed_eval_W','trim_end15_W'),('tail15_W','last15_W')]:
                        checks.compare('15 '+field,k,'W',x[old],pairs[k[0],k[2]][field],POWER,
                                       'pairs.csv','只对末次评估核查末15秒')
        if prefix=='16':
            review_rows=index(read(REF,file),lambda r:(r['run'],r['scale'],r['eval_overlap']))
            assert set(overlap)==set(review_rows)
            for k,x in review_rows.items():
                for field in ('n','mean_W','median_W','mean_eval_s','whole_mae_W','phase_mae_W','max_abs_whole_W','max_abs_phase_W'):
                    power=field.endswith('_W')
                    checks.compare('16 '+field,k,'W' if power else '箱' if field=='n' else 's',
                                   x[field.replace('phase','stage')],overlap[k][field],
                                   POWER if power else 0 if field=='n' else SECOND,'overlap.csv')
        if prefix=='17':
            review_rows=index(read(REF,file),lambda r:(r['run'],r['idx']))
            assert set(pairs)==set(review_rows)
            for k,x in review_rows.items():
                y=pairs[k]
                assert (x['terminal']=='True')==(y['is_final']=='1')
                assert bool(x['early_interval_s'])==bool(y['eval_interval_s'])
                if y['eval_interval_s']:
                    checks.compare('17 相邻起点差',k,'s',x['early_interval_s'],y['eval_interval_s'],SECOND,'pairs.csv')
                for field,old in [('block_W','block'),('eval_W','eval'),('delta_W','delta_W')]:
                    checks.compare('17 '+field,k,'W',x[old],y[field],POWER,'pairs.csv')
                if y['is_final']=='1':
                    k15='delta_trim_eval_tail15_W'
                    checks.compare('17 仅末次裁边',k,'W',x[k15],y[k15],POWER,'pairs.csv')
            for name,flag,metric in [('interim','False','delta_W'),('final','True','delta_W'),
                                     ('final','True','delta_trim_eval_tail15_W')]:
                values=defaultdict(list)
                for row in review_rows.values():
                    if row['terminal']==flag:
                        values[row['run']].append(float(row[metric]))
                for weighting,series in [('event',[y for xs in values.values() for y in xs]),('run',[mean(x) for x in values.values()])]:
                    summary=numbers[name,weighting,metric]
                    for lab,a,op,unit,tol in [('mean',mean(series),'均值','W',POWER),
                                              ('negatives',sum(y<0 for y in series),'负数','项',0)]:
                        check(name+' '+weighting+' '+metric+' '+op,checks.ref,name+'，10 次运行','事件等权' if weighting=='event' else '先运行内均值再运行等权',
                              unit,a,float(summary[lab]),tol,'逐次评估减紧前训练块，十次末次各保留一组','summary.csv',
                              '原始重算对审查配对明细')
        checks.record()
    old=read(STEP/'node','phase_summary')
    r12=read(REF,'12_phases')
    gpt=read(folder,'gpt3')
    for x in gpt:
        if x['scale_s']!='60':
            continue
        for phase in ('block','eval'):
            earlier=next(u for u in old if u['config_id']==x['config_id'] and u['phase']==phase and u['port']==x['port'])
            assert earlier['curves']==x['windows'] and earlier['attempts']==x['runs']
            check('S04 '+phase+' '+x['port'],BASE+'phase_summary.csv','GPT-3 各端口独立','记录等权后尝试等权',
                  'W',float(earlier['mean_W']),float(x[phase+'_W']),POWER,
                  '沿用原报告反例，不与 TTA 合并','gpt3.csv','旧事件分类明细复算')
            if x['port']=='ac':
                external=next(u for u in r12 if u['config_id']==x['config_id'] and u['phase']==phase)
                check('S04 '+phase+' AC 与审查表','reference/out/12_phases.csv','GPT-3 交流标签','记录等权后尝试等权',
                      'W',float(external['mean']),float(x[phase+'_W']),POWER,'三次尝试 102 条曲线','gpt3.csv','旧事件分类明细复算')
    for x in gpt:
        if x['port']!='ac':
            continue
        for field,ref in zip(('whole_mae_W','phase_mae_W'),(64.27,43.32) if x['scale_s']=='60' else (8.96,8.59)):
            check('S04 AC '+field+' '+x['scale_s']+'秒','Training/step2/reports/final_research_report.md',
                'GPT-3 交流标签','原起点各尺度可用窗','W',ref,float(x[field]),.00500001,'原报告保留两位小数',
                'gpt3.csv','旧分箱汇总核对','末位半单位加浮点余量')

def unit():
    # Production functions are imported only to exercise malformed or synthetic inputs.
    spec=importlib.util.spec_from_file_location('subject',S/'src/z04.py')
    z=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(z)
    cases=[]
    def rejected(name,f):
        try:
            f()
        except ValueError:
            cases.append(name)
            return
        raise AssertionError(name)
    seq=['run_start','block_start','block_stop','eval_start','eval_stop',
         'block_start','block_stop','eval_start','eval_stop','run_stop']
    make=lambda xs:[(i,{'time_ms':i*1000,'key':k}) for i,k in enumerate(xs,1)]
    ok=make(seq)
    _,paired,_=z.adjacent(ok)
    assert len(paired)==2 and paired[-1][-1][0]==9
    cases.append('终评取各次末条')
    rejected('缺末评',lambda:z.adjacent(make(seq[:7]+seq[9:])))
    rejected('数量相等但次序错配',lambda:z.adjacent(make(seq[:3]+seq[5:7]+seq[3:5]+seq[7:])))
    rejected('仅末评缺结束',lambda:z.adjacent(make(seq[:8]+seq[9:])))
    rejected('重复末评',lambda:z.adjacent(make(seq[:9]+seq[7:])))
    wrong=make(seq)
    wrong[7][1]['time_ms']=6500
    rejected('起点侵入前块',lambda:z.adjacent(wrong))
    line=make(seq)
    line[7]=(7,line[7][1])
    rejected('源行号倒序',lambda:z.adjacent(line))
    raw=[(i,1000*i,100+2*i) for i in range(41)]
    meter=z.Power(raw)
    assert abs(meter.W(500,21500)-122)<1e-9
    cases.append('两端非采样时刻线性裁边')
    a=z.tail_check(meter,0,40000,100,True)
    assert a['trim_end_ms']==25000 and a['delta_trim_eval_tail15_W']==25 and a['tail15_W']==165
    cases.append('仅末次评估去末15秒')
    assert all('trim_end_ms' not in z.tail_check(meter,0,u,100,flag) for u,flag in [(40000,False),(14999,True),(15000,True)])
    cases.append('中途及短末次不裁')
    rejected('重复时间戳',lambda:z.Power(raw[:10]+raw[9:]))
    rejected('跨长缺口',lambda:z.Power(raw[:3]+raw[6:]))
    rejected('边界外插',lambda:meter.W(-1,1000))
    assert list(z.split_full(500,910000,900))==[(500,900500,1),(900500,910000,0)]
    assert list(z.split_full(0,60000,60))==[(0,60000,1)]
    cases.append('单箱与尾段')
    rejected('重复索引',lambda:z.one([1,1],lambda x:x))
    check('Z04 隔离用例','tests/z04.py','人工构造，与实测分开','逐用例','项',15,len(cases),0,
          '、'.join(cases),'report.md','异常及边界单测')
    print('unit PASS',len(cases))


def main():
    if not __debug__:
        raise RuntimeError('assertions disabled')
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,default=S)
    out=parser.parse_args().out
    folder=out/'results/z04'
    secondary(folder)
    review(folder)
    unit()
    (out/'audit').mkdir(parents=True,exist_ok=True)
    header=(KIT/'templates/audit/rechecks.csv').read_text(encoding='utf-8-sig').splitlines()[0].split(',')
    assert set(header)==set(audit[0])
    with (out/'audit/check_z04.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=header,lineterminator='\n')
        writer.writeheader()
        writer.writerows(audit)
    print('independent Z04 PASS',len(audit),'checks')


if __name__=='__main__':
    main()
