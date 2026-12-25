"""Independent event checks. No import of the production code or access to the network."""
import argparse,csv,json,hashlib,math
from pathlib import Path
from statistics import mean,median
from collections import defaultdict,Counter
import numpy as np

p=argparse.ArgumentParser()
p.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[3])
p.add_argument('--out',type=Path,default=Path(__file__).resolve().parents[1])
a=p.parse_args()
S=a.repo.resolve()/'Training/step2'
O=a.out.resolve()
R=O/'results'
E=R/'ev'
additional={}
rows=[]
def table(path):
    if S in path.parents:
        b=path.read_bytes()
        loc=path.relative_to(S.parents[1]).as_posix()
        additional[loc]=dict(path=loc,bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),role='独立核对参照')
    with path.open(encoding='utf-8-sig',newline='') as fp:return list(csv.DictReader(fp))
def check(src,key,metric,dom,ref,value,tol,unit,method,path,n=1):
    ref,value=float(ref),float(value)
    passed=math.isfinite(value) and abs(ref-value)<=tol
    rows.append(dict(task='P05' if '保持' in metric else 'P04',source=src,key=key,metric=metric,domain=dom,
        unit=unit,weight='逐项' if n==1 else f'{n} 项最大差或汇总',
        method=method,reference=ref,computed=value,delta=value-ref,tolerance=tol,
        basis='计数或布尔严格一致' if tol==0 else ('毫秒原值的浮点转换' if unit=='s' else '线性边界独立积分和历史表小数舍入'),
        verdict='PASS' if passed else 'FAIL',evidence=path))
def sub(v,**cond):
    return [x for x in v if all(x[k]==z for k,z in cond.items())]
def write(name,items):
    with (O/'audit'/name).open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=list(items[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(items)
def grouped(arr,k):
    q=defaultdict(list)
    for r in arr:q[r[k]].append(r)
    return q
def logs(path,wanted):
    dec=json.JSONDecoder()
    with path.open('rb') as fp:
        for i,ln in enumerate(fp,1):
            if b':::MLLOG ' in ln:
                rec=dec.raw_decode(ln.partition(b':::MLLOG ')[2].decode())[0]
                if rec['key'] in wanted:yield i,rec
def samples(path):
    p=[(r['time_ms'],float(r['value'])) for i,r in logs(path,['power_reading'])]
    t,w=np.asarray(p,dtype=float).T
    if not np.all((np.diff(t)>0)&(np.diff(t)<=3*np.median(np.diff(t)))) or not np.all(w>0):raise RuntimeError('discontinuous sample')
    return t,w
def W(t,w,a,b):
    # Insert integer-ms endpoints in chronological order and directly integrate.
    a=max(t[0],a)
    b=min(t[-1],b)
    loc=np.r_[a,t[np.searchsorted(t,a,side='right'):np.searchsorted(t,b,side='left')],b]
    return float(np.trapezoid(np.interp(loc,t,w),loc)/(b-a))
events=table(R/'events.csv')
activities=table(E/'activity.csv')
cad=table(E/'cadence.csv')
phases=table(E/'phase.csv')
meters={r['window_id']:r for r in table(E/'meter.csv')}
prior=table(S/'revision/results/z04/pairs.csv')
files=table(S/'revision/results/z04/sources.csv')
for run,refs in grouped(files,'run_id').items():
    paths={x['role']:S/'.runtime/node/obj'/x['git_blob'] for x in refs}
    app=list(logs(paths['application'],['eval_start','eval_stop','block_start','block_stop']))
    ev=[(i,r) for i,r in app if r['key']=='eval_start']
    done=[r for i,r in app if r['key']=='eval_stop']
    starts=[r for i,r in app if r['key']=='block_start']
    ends=[r for i,r in app if r['key']=='block_stop']
    eq=sub(events,run_id=run)
    controls=sub(prior,run_id=run)
    cycles=sub(cad,run_id=run)
    t,w=samples(paths['meter'])
    assert len(ev)==len(eq)==len(controls) and len(ev)==len(cycles)+1
    diffs=defaultdict(list)
    for j,((i,r),o) in enumerate(zip(ev,eq)):
        id=o['event_id']
        ref=controls[j]
        s,u=r['time_ms'],done[j]['time_ms']
        l,h=starts[j]['time_ms'],ends[j]['time_ms']
        b=W(t,w,l,h)
        v=W(t,w,s,u)
        check('ML61',id,'逐事件差值','node_0',o['delta_W'],v-b,1e-5,'W','原始毫秒边界插入后逐段梯形','results/events.csv')
        diffs['旧修订差值'].append(abs(float(ref['delta_W'])-v+b))
        diffs['起点行'].append(abs(int(o['app_start_line'])-i))
        diffs['同宽对照'].append(abs(W(t,w,h-(u-s),h)-float(o['control_W'])))
        if j==len(ev)-1:
            check('ML61',id,'末评去尾15秒','node_0',o['trimmed_delta_W'],W(t,w,s,u-15000)-b,1e-5,'W','原始末评终点减 15000 ms 单独积分','results/events.csv')
        if j>0:
            prev=ev[j-1][1]
            pair=cycles[j-1]
            for f,k in [('step','count_delta'),('samples_count','sample_delta')]:
                diffs[f].append(abs(r['metadata'][f]-prev['metadata'][f]-int(pair[k])))
            diffs['间隔'].append(abs((s-prev['time_ms'])/1000-float(pair['interval_s'])))
            est=done[j-1]['time_ms']+ends[j-1]['time_ms']-starts[j-1]['time_ms']
            diffs['上块保持'].append(abs((est-s)/1000-float(pair['lagged_error_s'])))
    for f,dd in diffs.items():
        unit='W' if f in ('旧修订差值','同宽对照') else 's' if f in ('间隔','上块保持') else '个'
        check('ML61',run,f,'node_0',0,max(dd),{'W':1e-5,'s':1e-7,'个':0}[unit],unit,
              '按日志原行复算或与修订值对照','results/ev/cadence.csv' if unit=='s' or f in ('step','samples_count') else 'results/events.csv',len(dd))

orig={(x['window_id'],x['phase']):x for x in table(S/'node/phase_nodes.csv')}
ref_events={x['event_id']:x for x in table(S/'node/events.csv')}
for run,act in grouped(sub(activities,source='S04'),'run_id').items():
    errs=[abs(float(y[key])-float(ref_events[y['event_id']][key])) for y in act for key in ('start_s','end_s')]
    check('S04',run,'应用事件边界','应用',0,max(errs),1e-7,'s','按原事件键回查','results/ev/activity.csv',len(errs))
for run,items in grouped([x for x in phases if x['run_id'].startswith('S04')],'run_id').items():
    diffs=defaultdict(list)
    for x in items:
        r=orig[x['window_id'],x['phase']]
        diffs['accept'].append(int(x['accepted']!=r['accepted']))
        diffs['valid_s'].append(abs(float(x['valid_s'])-float(r['valid_s'])))
        if x['accepted']=='1':diffs['mean_W'].append(abs(float(x['mean_W'])-float(r['mean_W'])))
    for key,dd in diffs.items():
        tol,unit={'mean_W':(1e-5,'W'),'accept':(0,'个'),'valid_s':(1e-6,'s')}[key]
        check('S04',run,key,'端口逐条',0,max(dd),tol,unit,'回查 Step2 node/phase_nodes','results/ev/phase.csv',len(dd))
for r in table(S/'node/phase_summary.csv'):
    summary=sub(table(E/'phase_summary.csv'),config=r['config_id'],domain=r['port'],support='historical')[0]
    check('S04',r['config_id'],r['phase'],r['port'],r['mean_W'],summary[r['phase']+'_W'],1e-5,'W',
          '旧阶段逐端口先记录后尝试等权','results/ev/phase_summary.csv',int(r['curves']))
# One AC and DC stream per GPT-3 attempt. Derive actual windows directly from application log through the object list.
objs={(r['port'],r['path']):S.parent/'step1/.runtime/node/blobs'/r['git_blob'] for r in table(S/'node/files.csv') if r['source_version_id']=='S04'}
wins={x['window_id']:x for x in table(S/'node/windows.csv')}
for item in table(S/'node/application.csv'):
    if item['source_version_id']!='S04' or '/gpt3/' not in item['ref']:continue
    run=item['run_id']
    app=list(logs(objs['ac',item['ref']],['block_start','block_stop','eval_start','eval_stop']))
    starts=[r['time_ms'] for _,r in app if r['key']=='eval_start']
    approach=[float(r['interval_s']) for r in sub(cad,run_id=run)]
    check('S04',run,'评估间隔','应用',0,max(abs(np.diff(starts)/1000-approach)),1e-7,'s','原始时戳按同次运行差分','results/ev/cadence.csv',len(approach))
    for port in ('ac','dc'):
        group=sub(events,run_id=run,domain=port)
        wid=next(x['window_id'] for x in group if x['delta_W'])
        pairs=sub(group,window_id=wid)
        path=wins[wid]['source_ref'].split('/',1)[1]
        t,w=samples(objs[port,path])
        for j,o in enumerate(pairs):
            if o['delta_W']=='':continue
            l,h,s,u=[r['time_ms'] for _,r in app[4*j:4*j+4]]
            check('S04',o['event_id']+'|'+wid,'原件逐段核对',port,o['delta_W'],W(t,w,s,u)-W(t,w,l,h),1e-5,'W',
                  '各运行取首条可比端口，在源时轴直接插值积分','results/events.csv')
# Strict onset central check, no pairing by position. Validate overlaps, exclusions and lag using the full candidate set.
all_dips=grouped(table(E/'dips.csv'),'window_id')
errs=Counter()
pairs=grouped([r for r in events if r['activity']=='eval'],'window_id')
for wid,g in pairs.items():
    lows=all_dips.get(wid,[])
    picked=set()
    for row in g:
        start=float(row['start_s'])
        end=float(row['end_s'])
        ids={u['dip_id'] for u in lows if float(u['start_s'])<end and float(u['end_s'])>start}
        listed=set(row['overlap_ids'].split('|')) if row['overlap_ids'] else set()
        errs['低谷与评估交集']+=int(ids!=listed)
        if row['delta_W']=='':continue
        tol=float(meters[wid]['dt_s'])
        possible=[(abs(start-float(x['start_s'])),x['dip_id']) for x in lows if x['dip_id'] not in picked and abs(start-float(x['start_s']))<=tol+1e-8]
        if possible:
            hit=min(possible)[1]
            picked.add(hit)
            errs['严格配对']+=int(hit!=row['matched_id'])
        else:errs['严格配对']+=int(bool(row['matched_id']))
    errs['命中不复用']+=abs(len(picked)-int(meters[wid]['strict']))
for q,n in errs.items():check('ML61+S04','全部端口',q,'逐流',0,n,0,'个','按起点集合与时间重叠另核','results/ev/dips.csv',len(pairs))
# X06: reconstitute occupied time by endpoint sweep, independent of interval union implementation.
cyc=table(E/'x06_cycles.csv')
orig_x=table(S/'survey/x06_events.csv')
for row in table(E/'x06_capture.csv'):
    run=row['run_id']
    refs=sub(orig_x,capture_id=run)
    changes=Counter()
    for piece in refs:
        changes[float(piece['clipped_start_s'])]+=1
        changes[float(piece['clipped_end_s'])]-=1
    cur=0
    last=0
    sec=0
    for t,step in sorted(changes.items()):
        if cur:sec+=t-last
        cur+=step
        last=t
    check('X06',run,'活动并集','捕获',row['union_s'],sec,1e-8,'s','按端点进出计数扫描','results/ev/x06_capture.csv')
    for q in sub(cyc,run_id=run,whole='1'):
        r=sub(refs,cycle=q['cycle'])
        duration=max(float(x['clipped_end_s']) for x in r)-min(float(x['clipped_start_s']) for x in r)
        check('X06',run+'#'+q['cycle'],'完整循环端点','捕获',q['visible_s'],duration,1e-8,'s','取微批与调用最外边界','results/ev/x06_cycles.csv')
z=next(x for x in sub(cyc,run_id='X06_04',cycle='1'))
raw=json.loads((S/'.runtime/survey/X06_011').read_bytes())['batch_metadata']['primary']['cycles'][1]
for name,key in [('accum','micro_sum_s'),('optimizer','optimizer_s'),('zero_grad','zero_s')]:
    value=sum(b-a for k,(a,b) in raw['phases'].items() if k.startswith(name))
    check('X06','X06_04#1',name,'捕获',z[key],value,1e-9,'s','原始浮点时标逐活动差分','results/ev/x06_cycles.csv')
write('check_events.csv',rows)
write('up_events_review.csv',[additional[k] for k in sorted(additional)])
bad=[x for x in rows if x['verdict']=='FAIL']
print('events audit',len(rows),'errors',len(bad))
if bad:raise RuntimeError(bad[:2])
