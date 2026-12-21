"""O5N C2a. All outputs are derivations of the same raw partitions, for X only."""
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import math
from collections import defaultdict
from pathlib import Path
import numpy as np
from common5 import R, read, out, save, sha, groups
from orfeo_maskcheck5 import verify
from orfeo_mask5 import align, roll, intervals, gate, periods

DEST = R/'revision/orfeo/mask'
ORIGINAL = R/'revision/orfeo/routes/legacy_windows.csv'
START = dt.datetime(2026,3,2,tzinfo=dt.timezone.utc)
POWERS = {'NG':'NGB', 'NGC':'NGCBR'}
MASKS = ('NG','NGC')
WIDTHS = (60,900)


def utc(t):
    return (START+dt.timedelta(seconds=float(t))).isoformat()


def key(h,w,i):
    return f'{h}_{w}_{w*i}'


def finite(x):
    return float(x) if math.isfinite(x) else ''


def record(h,w,i,ng,ngc):
    r = dict(window_id=key(h,w,i),source_id='O5N',family_id='ORFEO',host_id=h,
             session_id='UTC0302',start_utc=utc(i*w),end_utc=utc((i+1)*w),duration_s=w)
    for m,x in zip(MASKS,(ng,ngc)):
        r['valid_'+m+'_s'] = x.sec
        r['coverage_'+m] = x.sec/w
        r['pass95_'+m] = gate(x.sec,w)
        for c in POWERS[m]:
            r[c+'_'+m+'_W'] = finite(getattr(x,c))
    return r


def fingerprints(t):
    return hashlib.sha256(np.rint(t * 1e9).astype('<i8').tobytes()).hexdigest()


def raw_support(data, alignment, taken, width):
    """Both interpolation knots of every positive-duration cell, no guessed purge."""
    grid, mid, dt, valid, _ = alignment
    use = valid & taken[(mid // width).astype(int)]
    knots = {}
    for k,(t,x) in data.items():
        if k == 'Sum':
            continue
        right = np.searchsorted(t, mid[use])
        assert (right>0).all() and (right<len(t)).all()
        flags = np.zeros(len(t),dtype=bool)
        flags[right] = flags[right-1] = True
        knots[k] = t[flags]
    return knots


def noon(h,w,channels,full,split,report):
    for method,branch in [('whole_day',full),('split_raw',split),('drop_last_NG',full)]:
        calibrate, evaluate = {}, {}
        for m in MASKS:
            frame, series = branch[m]
            passed = gate(series[w].sec.to_numpy(),w)
            cut = np.arange(len(series[w])) * w < 43200
            train = passed & cut
            test = passed & ~cut
            removed = ''
            if method == 'drop_last_NG' and m == 'NG' and train.any():
                i = np.flatnonzero(train)[-1]
                removed = key(h,w,i)
                train[i] = False
            calibrate[m] = (raw_support(channels[m],frame,train,w),train,removed)
            evaluate[m] = (raw_support(channels[m],frame,test,w),test)
        for a,b in [('NG','NG'),('NG','NGC'),('NGC','NGC')]:
            train,tr,removed = calibrate[a]
            test,te = evaluate[b]
            assert not (tr & te).any()
            for k in test:
                x = train.get(k,np.array([]))
                y = test[k]
                common = np.intersect1d(x,y,assume_unique=True)
                if method == 'split_raw':
                    assert not len(common) and (x<43200).all() and (y>=43200).all()
                report.append(dict(host_id=h,duration_s=w,method=method,train_mask=a,
                    test_mask=b,channel=k,train_windows=int(tr.sum()),test_windows=int(te.sum()),
                    train_last=key(h,w,np.flatnonzero(tr)[-1]) if tr.any() else '',
                    test_first=key(h,w,np.flatnonzero(te)[0]) if te.any() else '',
                    dropped=removed,train_keys=len(x),test_keys=len(y),
                    train_keys_sha256=fingerprints(x),test_keys_sha256=fingerprints(y),
                    train_last_raw=utc(x[-1]) if len(x) else '',test_first_raw=utc(y[0]) if len(y) else '',
                    train_outside=int((x>=43200).sum()),test_outside=int((y<43200).sum()),
                    shared_raw_n=len(common),shared_raw_utc='|'.join(map(utc,common))))


def perturbations(data, base, m, tick):
    calc = lambda **kw: align(data,scheduled=m=='NGC',check=False,**kw)
    yield 'main',base,0
    yield 'trim5s',base,5
    yield 'tight',calc(gap=1.5),0
    if all(k in tick for k in data if k != 'Sum'):
        yield 'typical_cap',calc(gap=tick),0
    channels = [('N',),('G',)]
    if m == 'NGC':
        channels += [('C0',),('C1',),('C0','C1')]
    for keys in channels:
        if any(k not in tick for k in keys):
            continue
        for sign in (-1,1):
            shift = {k:tick[k]*sign for k in keys}
            label = {'N':'n','G':'g','C0':'c0','C1':'c1','C0C1':'c01'}[''.join(keys)]
            suffix = 'tick' if label!='n' else ''  # N has an observed 1 s median
            yield f'{label}{sign:+d}{suffix}',calc(shift=shift),0
    if m=='NGC' and {'C0','C1'}<=tick.keys():
        # Same absolute shift applied to both packages; no change of their relative phase.
        joint_tick = .5*(tick['C0']+tick['C1'])
        for sign in (-1,1):
            yield f'joint{sign:+d}tick',calc(shift=dict(C0=sign*joint_tick,C1=sign*joint_tick)),0
    # Single-channel caps, holding all remaining limits at 2 s.
    for k in data:
        if k != 'Sum' and k in tick:
            yield 'cap_'+k,calc(gap={k:tick[k]}),0


def write_detail(stream,h,w,m,label,frame,trim):
    """One row for every scheduled test. Unscheduled CPU slots never imply 0 W."""
    for i,x in enumerate(frame.itertuples()):
        if m=='NGC' and i*w%10800>=900:
            continue
        stream.writerow((key(h,w,i),m,label,w-2*trim,x.sec,gate(x.sec,w-2*trim),
                         *[finite(getattr(x,c,np.nan)) for c in 'NGCBR']))


def summarize(h,w,m,label,base,alt,trim,diag):
    total = w-2*trim
    support = gate(base.sec.to_numpy(),w)
    def rho(a,b):
        if len(b)<4 or min(np.std(a,ddof=1),np.std(b,ddof=1))<=1e-8:
            return ''
        return round(float(np.corrcoef(a,b)[0,1]),6)
    def safe(v,fn):
        return finite(fn(v)) if len(v) else '' 
    target = 'B' if m=='NG' else 'R'
    for limit in ([.9,.95,.99] if label=='main' else [.95]):
        use = gate(alt.sec.to_numpy(),total,limit)
        ids = use & support
        x = alt[target].to_numpy()[use]
        d = abs(alt[target].to_numpy()[ids]-base[target].to_numpy()[ids])
        delta = {}
        for k in POWERS[m]:
            values = abs(alt[k].to_numpy()[ids]-base[k].to_numpy()[ids])
            delta['max_abs_'+k+'_W'] = safe(values,np.max)
        def keys(take):
            return '|'.join(key(h,w,j) for j in np.flatnonzero(take))
        diag.append(dict(host=h,mask=m,metric=target,perturbation=label,threshold=limit,
                    n=int(use.sum()),common=int(ids.sum()),mean_W=safe(x,np.mean),
                    negative=int((x<0).sum()),mean_abs_shift=safe(d,np.mean),max_abs_shift=safe(d,np.max),
                    corr_G=rho(alt.G.to_numpy()[use],x),corr_C=rho(alt.C.to_numpy()[use],x) if target=='R' else '',
                    width_s=w,nominal_s=total,valid_s=alt.sec.to_numpy()[use].sum(),
                    added=int((use & ~support).sum()),removed=int((~use & support).sum()),
                    added_keys=keys(use & ~support),removed_keys=keys(~use & support),
                    max_key=key(h,w,np.flatnonzero(ids)[d.argmax()]) if len(d) else '',
                    status='matched' if len(d) else 'no common eligible windows',**delta))


def aggregate(h,m,tables,version,result):
    short,long = tables[60],tables[900]
    seconds = short.sec.to_numpy().reshape(-1,15)
    values = {k:short[k].to_numpy().reshape(-1,15) for k in POWERS[m]}
    for j,x in enumerate(long.itertuples()):
        s = seconds[j]
        observed = s>0
        total = math.fsum(s)
        assert abs(total-x.sec) < 1e-7
        d = dict(window_id=key(h,900,j),mask=m,version=version,parts=int(observed.sum()),
                 valid_s=total,direct_s=x.sec,pass95=gate(total,900),
                 minute_pass95=int(gate(s,60).sum()))
        if total:
            for c in POWERS[m]:
                v = float(np.average(values[c][j][observed],weights=s[observed]))
                err = v-getattr(x,c)
                assert abs(err) < 1e-6
                d[c+'_weighted_W'],d[c+'_direct_W'],d[c+'_diff_W']=v,getattr(x,c),err
        result.append(d)


def wide_comparison(old,new,split):
    """Pair exact physical keys. No PUE, threshold or anchor adjustments."""
    assert old['window_id']==new['window_id']==split['window_id']
    r = {k:new[k] for k in ('window_id','host_id','start_utc','end_utc','duration_s')}
    w = r['duration_s']
    for m in MASKS:
        sec = 'valid_'+m+'_s'
        for f in [sec]+[c+'_'+m+'_W' for c in POWERS[m]]:
            x,y,z = old[f],new[f],split[f]
            r['old_'+f],r['new_'+f]=x,y
            r['delta_'+f] = y-x if x!='' and y!='' else ''
            r['split_delta_'+f] = z-y if y!='' and z!='' else ''
        for prefix,tab in [('old',old),('new',new),('split',split)]:
            r[prefix+'_pass95_'+m] = gate(tab[sec],w)
        for level in (.9,.95,.99):
            change = int(gate(new[sec],w,level))-int(gate(old[sec],w,level))
            r[f'key_change_{m}_{round(level*100)}']=change
    return r


def index_windows(rows):
    index = {}
    for r in rows:
        k = r['window_id']
        if not k or k in index:
            raise ValueError('missing or duplicate window_id: '+str(k))
        index[k] = r
    return index


class Audit:
    def __init__(self):
        assert __debug__
        self.archive_sha = ''
        self.reference = {}
        if ORIGINAL.exists():
            self.archive_sha = sha(ORIGINAL)
            assert self.archive_sha=='2e0a17e7bed198c0e5b4d20d99bf290e5723a36908db81ba6977a142aee4df46'
            self.reference = index_windows(r for r in read(ORIGINAL)
                                           if r['source_id']=='O5N' and r['session_id']=='UTC0302')
        self.no_replay = {}
        self.legacy,self.isolated,self.raw,self.support,self.aggregation = [],[],[],[],[]
        self.spans = []
        self.raw_checks = []
        self.scenarios = io.BytesIO()
        self.compressor = gzip.GzipFile(fileobj=self.scenarios,mode='wb',mtime=0,compresslevel=4)
        self.txt = io.TextIOWrapper(self.compressor,encoding='utf-8-sig',newline='')
        self.writer = csv.writer(self.txt,lineterminator='\n')
        self.writer.writerow(('window_id','mask','perturbation','nominal_s','valid_s',
                            'pass95','N_W','G_W','C_W','B_W','R_W'))

    def measure(self,h,ng,tr,a,b,diag):
        tr = {k:(np.asarray(t,dtype=float),np.asarray(x,dtype=float)) for k,(t,x) in tr.items()}
        for k in ('C0','C1'):
            tr.setdefault(k,(np.array([]),np.array([])))
        tick = periods(tr)
        for k,(t,x) in tr.items():
            t = t[(t>=0)&(t<86400)]
            gaps = np.diff(t)
            self.raw.append(dict(host_id=h,channel=k,samples=len(t),first_utc=utc(t[0]) if len(t) else '',
                       last_utc=utc(t[-1]) if len(t) else '',time_ns_sha256=fingerprints(t),
                       positive_gaps_under_5s=int(((gaps>0)&(gaps<5)).sum()),period_s=tick.get(k,''),
                       max_gap_s=max(gaps,default=''),refresh_s='unknown',clock_error_s='unknown'))
        # Keep the archived gate in a separate path: N ∩ G ∩ C0 ∩ C1 ∩ Sum.
        source = {'NG':ng,'NGC':tr}
        tables = lambda t:{w:roll(t,w) for w in WIDTHS}
        full = {'NG':(a,tables(a)),'NGC':(b,tables(b))}
        legacy = {'NG':full['NG'][1], 'NGC':tables(b.check) if b.check is not None else None}
        if legacy['NGC'] is None:
            self.no_replay[h] = ('Sum missing' if 'Sum' not in tr else
                                 'no valid N/G/C0/C1/Sum overlap')
        split = {}
        for m in MASKS:
            alt = align(source[m],split=43200,scheduled=m=='NGC',check=False)
            split[m] = alt,tables(alt)
            for l,u in intervals(alt):
                self.spans.append(dict(mask_id=h+m+'split',start_s=l,end_s=u,duration_s=u-l))
            for version,table in [('whole_day',full[m][1]),('split_raw',split[m][1]),('legacy',legacy[m])]:
                if table is not None:
                    aggregate(h,m,table,version,self.aggregation)
                    if version!='legacy' or m=='NGC':
                        verify(h,tr,'NGCcheck' if version=='legacy' else m,version,table,self.raw_checks)
            for label,t,trim in perturbations(source[m],full[m][0],m,tick):
                for w in WIDTHS:
                    base = full[m][1][w]
                    frame = base if label=='main' else roll(t,w,trim)
                    write_detail(self.writer,h,w,m,label,frame,trim)
                    summarize(h,w,m,label,base,frame,trim,diag)
        for w in WIDTHS:
            noon(h,w,source,full,split,self.support)
            for dest,tab in [(self.isolated,{m:split[m][1] for m in MASKS}),(self.legacy,legacy)]:
                if tab['NGC'] is None:
                    continue
                assert len(tab['NG'][w])==len(tab['NGC'][w])==86400//w
                for i,(x,y) in enumerate(zip(tab['NG'][w].itertuples(),tab['NGC'][w].itertuples(),strict=True)):
                    dest.append(record(h,w,i,x,y))

    def finish(self,windows,spans):
        self.txt.close()
        idx = index_windows(r for r in windows if r['source_id']=='O5N')
        split = index_windows(self.isolated)
        replay = index_windows(self.legacy)
        assert idx.keys()==split.keys()
        # A known missing diagnostic suppresses only that host's replay. Any
        # other dropped or extra window on the computed paths is a hard error.
        assert replay.keys()=={k for k,r in idx.items() if r['host_id'] not in self.no_replay}
        out(DEST/'noon_split.csv',self.isolated)
        out(DEST/'noon_support.csv',self.support)
        out(DEST/'sampling.csv',self.raw)
        out(DEST/'independent.csv',self.raw_checks)
        out(DEST/'aggregation.csv',self.aggregation)
        out(DEST/'intervals.csv',self.spans+[
            dict(mask_id=r['mask_id'],start_s=r['start_s'],end_s=r['end_s'],duration_s=r['duration_s'])
            for r in spans if r['mask_id'].endswith(('NG','NGC','NGCcheck'))],
            ('mask_id','start_s','end_s','duration_s'))
        (DEST/'stress_windows.csv.gz').write_bytes(self.scenarios.getvalue())
        compare = []
        discrepancy = defaultdict(float)
        unverified = {}
        for keyid,actual in idx.items():
            z = split[keyid]
            for field in ('host_id','duration_s','start_utc','end_utc'):
                assert z[field]==actual[field], (keyid,field)
            if keyid not in replay:
                unverified[keyid] = self.no_replay[actual['host_id']]
                continue
            if keyid not in self.reference:
                unverified[keyid] = 'archive window unavailable'
                continue
            old,ref = replay[keyid],self.reference[keyid]
            assert actual['host_id']==old['host_id']==ref['host_id']
            assert actual['duration_s']==old['duration_s']==int(ref['duration_s'])
            assert actual['start_utc']==old['start_utc']==ref['start_utc']
            assert actual['end_utc']==old['end_utc']==ref['end_utc']
            for m in MASKS:
                for k in ['valid_'+m+'_s']+[c+'_'+m+'_W' for c in POWERS[m]]:
                    assert (old[k]=='')==(ref[k]=='')
                    if old[k]!='':
                        err = abs(old[k]-float(ref[k]))
                        assert err < (1e-7 if k.endswith('_s') else 1e-6), (keyid,k,err)
                        discrepancy[k] = max(discrepancy[k],err)
            compare.append(wide_comparison(old,actual,z))
        assert len(compare)+len(unverified)==len(idx)
        out(DEST/'comparison.csv',compare,('window_id',))
        summary = []
        for (h,w),group in groups(compare,'host_id','duration_s').items():
            for m in MASKS:
                sec = 'valid_'+m+'_s'
                g = dict(host_id=h,duration_s=w,mask=m,nominal=len(group),
                         changed_seconds_n=sum(abs(x['delta_'+sec])>1e-7 for x in group),
                         gain_s=math.fsum(x['delta_'+sec] for x in group))
                for branch in ('old','new','split'):
                    g[branch+'_pass95_n'] = sum(bool(x[branch+'_pass95_'+m]) for x in group)
                for level in [90,95,99]:
                    d = 'key_change_'+m+'_'+str(level)
                    g['enter_'+str(level)] = '|'.join(x['window_id'] for x in group if x[d]==1)
                    g['exit_'+str(level)] = '|'.join(x['window_id'] for x in group if x[d]==-1)
                for col in POWERS[m]:
                    s = col+'_'+m+'_W'
                    for prefix in ['delta_','split_delta_']:
                        v = [x for x in group if x[prefix+s]!='']
                        if v:
                            x = max(v,key=lambda y:abs(y[prefix+s]))
                            g[prefix+'max_abs_'+col+'_W']=abs(x[prefix+s])
                            g[prefix+'max_abs_'+col+'_key']=x['window_id']
                summary.append(g)
        out(DEST/'summary.csv',summary,('host_id','duration_s','mask'))
        changed = [x['window_id'] for x in compare if abs(x['delta_valid_NGC_s'])>1e-7]
        missing = sorted(set(unverified.values()))
        extra = {}
        if unverified:
            extra['unverified_windows'] = unverified
        if self.reference.keys()-idx.keys():
            extra['archive_only_windows'] = sorted(self.reference.keys()-idx.keys())
        save(DEST/'audit.json',dict(archive_sha256=self.archive_sha,legacy_replay_n=len(compare),
              max_abs_legacy_vs_archive=dict(discrepancy),new_n=len(idx),
              recovered_NGC_support=changed,gate95_changes=sum(
              abs(x['key_change_'+m+'_95']) for x in compare for m in MASKS),
              raw_time_partition='UTC day 2026-03-02, N/G all, C preselected 8x900 s per host',
              missing_inputs=missing,formal=False,**extra))
        print('C2a',len(compare),changed,'unverified',len(unverified))
