"""Piecewise integration on actual common support. No forward extrapolation or raw imputation."""
from bisect import bisect_right
from math import fsum
from ledger5 import nonneg, number, known


def fraction(valid_s, duration, threshold=.95):
    if not nonneg(valid_s) or not nonneg(duration) or duration==0 or valid_s > duration+1e-7:
        raise ValueError('时长非法')
    if not nonneg(threshold) or threshold > 1:
        raise ValueError('覆盖阈值非法')
    return valid_s > 0 and valid_s/duration+1e-12 >= threshold


def counter_step(a, b, seconds, modulus=None, status='ok', max_W=None):
    """Counter value in joules. An unexplained fall or possible multiple wraps invalidates the interval."""
    if not all(nonneg(v) for v in (a,b,seconds)) or not seconds or status not in ('ok','single_wrap'):
        return None
    if modulus is not None:
        if not nonneg(modulus) or max(a,b)>=modulus or not nonneg(max_W) or max_W*seconds >= modulus:
            return None
    delta = b-a
    if delta < 0:
        if status != 'single_wrap' or modulus is None:
            return None
        delta += modulus
    elif status == 'single_wrap':
        return None
    if max_W is not None and (not nonneg(max_W) or delta>seconds*max_W):
        return None
    return delta


def segments(readings, kind, max_gap_s, offset_s=0., modulus=None, max_W=None):
    """Rows of (seconds, measurement, quality). Offset is added to the channel clock.

    The two values in each validated segment are linear ends, or the same interval mean.
    End-anchored means and cumulative counters use the previous timestamp as left edge.
    """
    if kind not in ('instant_W','mean_end_W','counter_J') or not number(offset_s) or not nonneg(max_gap_s) or not max_gap_s:
        raise ValueError('计量类型、时钟或刷新间隔非法')
    if any(not number(r[0]) for r in readings):
        raise ValueError('时戳非法')
    rows=sorted(readings,key=lambda row: row[0])
    result=[]
    for (t0,v0,q0),(t1,v1,q1) in zip(rows,rows[1:]):
        dt=t1-t0
        if dt<=0:
            raise ValueError('同一通道时戳重复')
        if dt>max_gap_s:
            continue
        if kind=='counter_J':
            if q0 not in ('ok','single_wrap'):
                continue
            joules=counter_step(v0,v1,dt,modulus,q1,max_W)
            if joules is None:
                continue
            left=right=joules/dt
        else:
            if q1!='ok' or not nonneg(v1) or (kind=='instant_W' and (q0!='ok' or not nonneg(v0))):
                continue
            left,right=(v0,v1) if kind=='instant_W' else (v1,v1)
            if max_W is not None and max(left,right)>max_W:
                continue
        result.append((t0+offset_s,t1+offset_s,left,right))
    return result


def _negative_span(seconds, left, right):
    """Measure the open set where the linear residual is strictly below zero."""
    low,high=sorted((left,right))
    if low>=0:
        return 0.
    if high<=0:
        return seconds
    # A zero crossing divides the length in proportion to endpoint magnitudes.
    # Use local durations, avoiding rounding a new knot on an epoch clock.
    return seconds*(-low/(high-low))


def summarize(parts,duration,threshold=.95,*,ends=None):
    """Parts = (start,stop,N,G,C). The same partition can yield two different sets of weights."""
    out={}
    masks={}
    for keys in ('NG','NGC'):
        valid=[p for p in parts if all(nonneg(v) for v in p[2:2+len(keys)])]
        seconds=fsum(b-a for a,b,*_ in valid)
        if any(not number(p[0]) or not number(p[1]) or p[1]<=p[0] for p in valid):
            raise ValueError('区间非法')
        if any(x[1]>y[0] for x,y in zip(valid,valid[1:])):
            raise ValueError('有效区间有重叠')
        out['pass_'+keys]=fraction(seconds,duration,threshold)
        out['valid_'+keys+'_s']=seconds
        out['coverage_'+keys]=seconds/duration
        avg={}
        for j,k in enumerate(keys,2):
            avg[k]=fsum((p[1]-p[0])*p[j] for p in valid)/seconds if seconds else None
        avg['B']=avg['N']-avg['G'] if seconds else None
        if keys=='NGC':
            avg['R']=avg['B']-avg['C'] if seconds else None
        out.update({k+'_'+keys+'_W':v for k,v in avg.items()})
        out.update({k+'_'+keys+'_Wh':v*seconds/3600 if seconds else None for k,v in avg.items()})
        out['negative_'+keys]=any(x is not None and x<0 for x in avg.values())
        if ends is None:  # Input consists solely of interval means.
            out['negative_s_'+keys]=fsum(b-a for a,b,n,g,c in valid if n-g-(c if keys=='NGC' else 0)<0)
        else:
            spans=[]
            for a,b,*_ in valid:
                n,g,c=ends[a,b]
                left,right=(n[i]-g[i]-(c[i] if keys=='NGC' else 0) for i in (0,1))
                spans.append(_negative_span(b-a,left,right))
            out['negative_s_'+keys]=fsum(spans)
        masks[keys]=[(p[0],p[1]) for p in valid]
    return out,masks


def align(channels,start,end,threshold=.95):
    """channels maps N,G,C to lists of physical channels with validated segments.

    Physical completeness is validated by the caller before creating the lists.
    """
    if not number(start) or not number(end) or end<=start:
        raise ValueError('目标时间窗非法')
    knots={start,end}
    index={}
    for name in 'NGC':
        members=channels.get(name,[])
        index[name]=[]
        for x in members:
            prior=None
            for a,b,p,q in x:
                if b<=a or (prior is not None and prior>a) or not all(number(v) for v in (a,b)) or not all(nonneg(v) for v in (p,q)):
                    raise ValueError('通道区间非法')
                if start<a<end:
                    knots.add(a)
                if start<b<end:
                    knots.add(b)
                prior=b
            index[name].append(([r[0] for r in x],x))
    def total(name,u,v):
        items=index[name]
        if not items:
            return None
        left,right=[],[]
        for starts,intervals in items:
            i=bisect_right(starts,u)-1
            if i<0:
                return None
            a,b,p,q=intervals[i]
            if v>b:
                return None
            # Both ends must come from this segment, even at a jump to a new mean.
            left.append(p if u==a else p+(q-p)*((u-a)/(b-a)))
            right.append(q if v==b else p+(q-p)*((v-a)/(b-a)))
        return fsum(left),fsum(right)
    ticks=sorted(knots)
    ends={(u,v):tuple(total(k,u,v) for k in 'NGC') for u,v in zip(ticks,ticks[1:])}
    parts=[(u,v,*(None if z is None else (z[0]+z[1])/2 for z in values))
           for (u,v),values in ends.items()]
    return (*summarize(parts,end-start,threshold,ends=ends), parts)


def interval_means(d):
    t=0.
    parts=[]
    for seconds,n,g,c in zip(d['seconds'],d['N_W'],d['G_W'],d['C_W'],strict=True):
        if not nonneg(seconds) or not seconds:
            raise ValueError('时长非法')
        parts.append((t,t+seconds,n,g,c))
        t+=seconds
    return summarize(parts,t,d.get('min_coverage',.95))[0]


def paired(a,b,component='B',allow_reverse=False):
    """Only matched windows. The B result on the stricter mask is always distinct."""
    if not all(known(a.get(k)) and a.get(k)==b.get(k) for k in ('host_id','session_id','policy','boundary','topology_id')):
        raise ValueError('主机、会话、策略或计量边界不一致')
    for field in ('block_id','run_id'):
        if (field in a or field in b) and (not known(a.get(field)) or a[field]!=b.get(field)):
            raise ValueError('实验块或运行键不一致')
    if a.get('window_id')==b.get('window_id') or not known(a.get('window_id')) or not known(b.get('window_id')):
        raise ValueError('窗口键不明或重复')
    if not all(number(row.get(k)) for row in (a,b) for k in ('start_s','end_s')):
        raise ValueError('窗口时序非法')
    if a['start_s']>=a['end_s'] or b['start_s']>=b['end_s']:
        raise ValueError('窗口时序非法')
    if not (a['end_s']<=b['start_s'] or (allow_reverse and b['end_s']<=a['start_s'])):
        raise ValueError('时间交叠或方向不符')
    if a['state'] not in ('S0','S1','S2') or b['state'] not in ('S0','S1','S2'):
        raise ValueError('状态不明')
    if 'S0' not in (a['state'],b['state']) and (not known(a.get('deployment_id')) or a['deployment_id']!=b.get('deployment_id')):
        raise ValueError('部署不一致')
    if 'S0' in (a['state'],b['state']):
        bare,loaded=(a,b) if a['state']=='S0' else (b,a)
        if (bare.get('deployment_id') and bare['deployment_id']!=loaded.get('deployment_id') or
            bare.get('service_mode') not in ('',None,'bare',loaded.get('service_mode'))):
            raise ValueError('裸空闲与原实验不匹配')
    elif 'service_mode' in a or 'service_mode' in b:
        if not known(a.get('service_mode')) or a['service_mode']!=b.get('service_mode'):
            raise ValueError('服务模式不一致')
    if component not in ('B','R'):
        raise ValueError('核算分项非法')
    mask='NG' if component=='B' else 'NGC'
    if not all(x.get('pass_'+mask) is True and x.get('negative_'+mask) is False for x in (a,b)):
        raise ValueError('共同区间覆盖不足或负差')
    for row in (a,b):
        if 'valid_'+mask+'_s' in row:
            if not fraction(row['valid_'+mask+'_s'],row['end_s']-row['start_s']) or row.get('negative_s_'+mask):
                raise ValueError('共同区间覆盖不足或负差')
        if 'mask_'+mask in row and row['mask_'+mask]!=row['window_id']+' / intervals.'+mask:
            raise ValueError('计量掩码与窗口键不一致')
        if any(not nonneg(row.get(k+'_'+mask+'_W')) for k in ('NGB' if component=='B' else 'NGCBR')):
            raise ValueError('端点计量不全')
        if abs(row['N_'+mask+'_W']-row['G_'+mask+'_W']-row['B_'+mask+'_W'])>1e-6 or (
           component=='R' and abs(row['B_NGC_W']-row['C_NGC_W']-row['R_NGC_W'])>1e-6):
            raise ValueError('单窗计量不闭合')
    delta={}
    for k in ('NGB' if component=='B' else 'NGCBR'):
        v=k+'_'+mask+'_W'
        delta['delta'+k+'_W']=b[v]-a[v]
        delta['cut'+k+'_W']=-delta['delta'+k+'_W']
    delta['gap_B_W']=delta['deltaN_W']-delta['deltaG_W']-delta['deltaB_W']
    if component=='R':
        delta['gap_R_W']=delta['deltaB_W']-delta['deltaC_W']-delta['deltaR_W']
    if any(abs(v)>1e-7 for k,v in delta.items() if k.startswith('gap_')):
        raise ArithmeticError('端点差与分项差不闭合')
    return dict(delta, mask=mask,from_window=a['window_id'],to_window=b['window_id'])


def drift(pre, run, post, key):
    """Reference choices on bracketed timestamps. Does not create a new physical state."""
    mid = lambda r: (r['start_s']+r['end_s'])/2
    if not (pre['end_s']<=run['start_s']<run['end_s']<=post['start_s']):
        raise ValueError('无有效前后基线')
    if pre['state']!=post['state'] or pre['state'] not in ('S0','S1'):
        raise ValueError('前后基线状态不一致')
    component='R' if '_NGC_' in key else 'B'
    paired(pre,run,component)
    paired(run,post,component)
    wt=(mid(run)-mid(pre))/(mid(post)-mid(pre))
    left=run[key]-pre[key]
    right=run[key]-post[key]
    return dict(pre_delta_W=left, post_delta_W=right, interpolated_delta_W=left*(1-wt)+right*wt,
                drift_W=post[key]-pre[key], sign_flip=left*right<0, post_weight=wt)
