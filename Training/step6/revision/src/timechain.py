"""Independent R03 provenance audit. No downloads or execution of source notebooks."""
from __future__ import annotations
import bisect
import collections
import csv
import datetime as dt
import hashlib
import io
import itertools
import json
import math
import os
from pathlib import Path
import statistics
import struct
import zipfile
import zlib
from concurrent.futures import ProcessPoolExecutor
from zoneinfo import ZoneInfo

B = Path(__file__).resolve().parents[1]
O = Path(os.environ.get('REVR_OUT', B)).resolve()
F = B/'.runtime/fixed'
P = F/'Training/step6'
D = B.parent/'.runtime/sources'
RAW = B.parent/'.runtime/eagle'
assert __debug__ and (O == B or O.is_relative_to(B/'.runtime'))
UTC, DEN = dt.timezone.utc, ZoneInfo('America/Denver')
NAMES = {b'gpu0_power_usage_report': 'G0', b'gpu1_power_usage_report': 'G1'}
AUX = {b'gpu0_temp', b'gpu1_temp', b'cpu_idle', b'gpu0_mem_util', b'gpu1_mem_util'}
METRICS = {'N': ('N',), 'G': ('G0', 'G1'), 'gpu_temp': ('gpu0_temp', 'gpu1_temp'),
           'cpu_idle': ('cpu_idle',), 'gpu_mem_util': ('gpu0_mem_util', 'gpu1_mem_util')}
DAY = '2022-11-06'
MONTHS = (b'2022-09-', b'2022-10-', b'2022-11-')
CLOCKS = ('as_Z', 'Denver_local')


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def read(p):
    with p.open('r', encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def write(which, rows, private=False):
    p = O/('.runtime/timechain' if private else 'audit')/('timechain_'+which+'.csv')
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    return digest(p)


def sec(z):
    t = dt.datetime.fromisoformat(z)
    assert t.tzinfo is not None and not t.microsecond
    return int(t.timestamp())


def rawcenter(boundary, clock):
    """UTC -> wall digits in one of the two preregistered interpretations."""
    x = dt.datetime.fromisoformat(boundary)
    assert all((x+dt.timedelta(seconds=k)).astimezone(DEN).utcoffset() == dt.timedelta(hours=-6)
               for k in (-1200, 0, 1200))  # all 25 jobs predate the 2022 fold
    z = UTC if clock == 'as_Z' else DEN
    return int(x.astimezone(z).replace(tzinfo=UTC).timestamp())


def scan(params):
    meta, parents = params
    h, kind = meta['host'], meta['source']
    p = RAW/(kind+'_'+h+'.zip')
    assert p.stat().st_size == int(meta['archive_bytes']) and digest(p) == meta['archive_sha256']
    minutes = {dt.datetime.fromtimestamp(t, UTC).strftime('%Y-%m-%dT%H:%M').encode()
               for r in parents if r['host'] == h for edge in ('start_utc', 'end_utc')
               for clock in CLOCKS for c in [rawcenter(r[edge], clock)]
               for t in range(c-1080, c+1140, 60)}
    days = {m[:10] for m in minutes}
    times, fall, event = collections.defaultdict(list), [], collections.defaultdict(list)
    counts = collections.Counter()
    index = 0
    is_n = kind == 'ilo-power'
    sha = hashlib.sha256(b'z,channel,W\n')
    with zipfile.ZipFile(p) as z:
        member, = z.namelist()
        assert member == f'esif.hpc.eagle.{kind}.gpu.sixnodes_{h}.csv'
        with z.open(member) as f:
            assert f.readline().rstrip() == (b'__time,dv,vl' if is_n else b'__time,dv,mt,vl')
            tail = b''
            while block := f.read(4<<20):
                data, sep, tail = (tail+block).rpartition(b'\n')
                assert sep
                if not any(m in data for m in MONTHS):
                    index += data.count(b'\n') + 1
                    continue
                for index, line in enumerate(data.splitlines(), start=index+1):
                    if not line.startswith(MONTHS):
                        continue
                    hit = line[:10] in days and line[:16] in minutes
                    if is_n:
                        stamp, host, value = line.split(b',')
                        channel = 'N'
                    else:
                        if b'_power_usage_report,' not in line and not hit:
                            continue
                        stamp, host, metric, value = line.split(b',')
                        if metric not in NAMES and metric not in AUX:
                            continue
                        channel = NAMES[metric] if metric in NAMES else metric.decode()
                    assert host == h.encode() and stamp.endswith(b'Z') and math.isfinite(float(value))
                    label = stamp.decode()
                    t = sec(label)
                    if hit:
                        event[channel].append((t, float(value)))
                    if channel not in ('N', 'G0', 'G1'):
                        continue
                    old_channel = channel[-1]
                    sha.update(b','.join([stamp, old_channel.encode(), value])+b'\n')
                    counts[label[:7]+'.'+old_channel] += 1
                    times[channel].append((t, float(value)))
                    if label.startswith(DAY):
                        fall.append((index, channel, label, float(value)))
            assert not tail.strip()
    assert counts == json.loads(meta['monthly_rows'])
    assert sha.hexdigest() == meta['selection_sha256']
    samples, outages = [], {}
    for ch, data in sorted(times.items()):
        seen = collections.defaultdict(set)
        for t, value in data:
            seen[t].add(value)
        ts = sorted(seen)
        outages[h,ch] = {period: (selected[0],selected[-1],[(x,y) for x,y in itertools.pairwise(selected)
                                                              if y-x>120])
                         for period,left,right in [('pre','2022-09-01',DAY),('post','2022-11-07','2022-12-01')]
                         for selected in [ts[bisect.bisect_left(ts,sec(left+'T00:00:00Z')):
                                             bisect.bisect_left(ts,sec(right+'T00:00:00Z'))]]}
        intervals = collections.Counter(b-a for a, b in itertools.pairwise(ts))
        assert all(len(s) == 1 for s in seen.values())
        samples.append(dict(host=h, channel=ch, rows_Sep_Nov=len(data), suffix_Z=len(data),
            same_second_extra=len(data)-len(ts), conflicting_seconds=sum(len(s)>1 for s in seen.values()),
            input_backsteps=sum(b[0]<a[0] for a, b in itertools.pairwise(data)),
            mode_s=intervals.most_common(1)[0][0], mode_count=intervals.most_common(1)[0][1],
            gaps_over_120=sum(v for k, v in intervals.items() if k>120), max_gap_s=max(intervals),
            archive_sha256=meta['archive_sha256'], selection_sha256=sha.hexdigest()))
    return h, samples, fall, dict(event), outages


def inspect_fold(data):
    # Retain exact source order before any sorting, aggregation or deduplication.
    out, hourly, daily = [], [], []
    daystart = sec(DAY+'T00:00:00Z')
    for host, samples, fall, _, _ in data:
        for line, ch, label, _ in fall:
            z = dt.datetime.fromisoformat(label)
            local = z.astimezone(DEN)
            f0 = z.replace(tzinfo=DEN, fold=0)
            f1 = z.replace(tzinfo=DEN, fold=1)
            amb = f0.utcoffset() != f1.utcoffset()
            out.append(dict(host=host, channel=ch, data_record=line, original=label,
                suffix=label[-1], Z_in_Denver=local.isoformat(), Z_fold=local.fold,
                L_offset_0=f0.strftime('%z'), L_utc_0=f0.astimezone(UTC).isoformat(),
                L_offset_1=f1.strftime('%z') if amb else '', L_utc_1=f1.astimezone(UTC).isoformat() if amb else ''))
        for sample in samples:
            ch = sample['channel']
            pts = [(sec(label)-daystart, v) for i, k, label, v in fall if k==ch]
            for hour in [None, *range(24)]:
                interval = [(t,v) for t,v in pts if hour is None or t//3600 == hour]
                times = [t for t,v in interval]
                unique = sorted(set(times))
                vals = collections.defaultdict(set)
                for t, v in interval:
                    vals[t].add(v)
                gap = [b-a for a,b in itertools.pairwise(unique)]
                counts = collections.Counter(t//60 for t in times)
                row = dict(host=host, channel=ch, rows=len(times), unique_s=len(unique),
                    duplicate_extra=len(times)-len(unique), conflict_s=sum(len(x)>1 for x in vals.values()),
                    occupied_min=len(counts), multirow_min=sum(v>1 for v in counts.values()),
                    empty_min=(60 if hour is not None else 1440)-len(counts),
                    prior_time_decreases=sum(b<a for a,b in itertools.pairwise(times)),
                    backsteps_over_30min=sum(a-b>1800 for a,b in itertools.pairwise(times)),
                    gaps_over_120=sum(x>120 for x in gap), max_gap_s=max(gap, default=None),
                    leading_s=unique[0]-(hour or 0)*3600 if times else None,
                    last_to_next_s=((hour+1)*3600 if hour is not None else 86400)-unique[-1] if times else None)
                if hour is None:
                    daily.append(row)
                else:
                    z = dt.datetime.fromtimestamp(daystart+hour*3600, UTC)
                    local = z.astimezone(DEN)
                    offsets = list(dict.fromkeys(z.replace(tzinfo=DEN, fold=i).strftime('%z') for i in (0,1)))
                    hourly.append(dict(raw_hour=hour, suffix='Z', Z_as_Denver=local.isoformat(), Z_fold=local.fold,
                        L_possible_offsets='|'.join(offsets), **row))
    # This order ledger is local only. No measurement values, no de-duplicated fold choices.
    private_hash = write('order', out, private=True)
    write('day', daily)
    write('hour', hourly)
    write('archives', [m for _, samples, _, _, _ in data for m in samples])
    print('301 fold', len(out), 'rows. Local order sha256', private_hash, flush=True)
    return private_hash


def metadata():
    records = {row['item']: row for row in read(P/'audit/sources/files.csv')}
    keep = ['BT1_config','BT1_join','BT1_runs','BT1_energy','EGL_card','EGL_power_readme',
            'EJOB_card','EJOB_tailpower','EJOB_m9power','EJOB_m10power','EJOB_m11power']
    for k in keep:
        assert (D/k).stat().st_size == int(records[k]['bytes']) and digest(D/k) == records[k]['sha256']
    write('sources', [{k:v for k,v in records[n].items() if k!='locator'} for n in keep])
    md301 = (D/'EGL_card').read_text('utf-8')
    md295 = (D/'EJOB_card').read_text('utf-8')
    nb = json.loads((D/'BT1_join').read_text('utf-8'))
    cells = [''.join(c['source']) for c in nb['cells']]
    tz_cell, = [i+1 for i,x in enumerate(cells) if '.tz_localize("US/Mountain")' in x]
    assert 'SELECT "__time", "dv", "vl"' in md301 and 'SELECT * FROM "esif.hpc.eagle.ganglia"' in md301
    assert 'LEX accounting' in md295 and 'not publicly released' in md295
    assert 'instantaneous snapshots' in (D/'EGL_power_readme').read_text('utf-8')
    return records, tz_cell


def job_partition(month, records):
    import pyarrow.parquet as pq
    archive = 'EJOB_tailpower'
    block = f'EJOB_m{month}power'
    def pos(k):
        return int(records[k]['extent'].split(' ')[1].split('-')[0])
    with zipfile.ZipFile(io.BytesIO((D/archive).read_bytes())) as z:
        info, = (m for m in z.infolist() if m.filename.endswith(f'2022{month:02d}_0.parquet'))
    assert info.header_offset+pos(archive) == pos(block)
    buf = (D/block).read_bytes()
    n,m = struct.unpack_from('<HH',buf,26)
    assert info.compress_type==8 and info.filename==buf[30:30+n].decode()
    raw = zlib.decompress(buf[30+n+m:30+n+m+info.compress_size],-15)
    assert len(raw)==info.file_size and zlib.crc32(raw)==info.CRC
    return pq.ParquetFile(io.BytesIO(raw))


def schedules(jobs, hosts, records):
    """Rebuild Slurm overlaps and card/host checks using only the 295 monthly records."""
    import pyarrow as pa
    import pyarrow.compute as pc
    intervals = collections.defaultdict(list)
    witness, parts, fold_rows = {}, [], []
    reference = sec(DAY+'T08:00:00Z')
    keys = ['job_id','nodelist','nodes_used','gpus_requested','start_time_tz','end_time_tz',
            'state_simple','start_time','end_time']
    strings = ['gpu_energy_timeseries_'+f+'_array' for f in ('timestamp','node','gpu','watts')]
    wanted = {r['job']:r for r in jobs}
    for m in (9,10,11):
        p = job_partition(m, records)
        schema = p.schema_arrow
        typ = lambda k: str(schema.field(k).type)
        assert typ('start_time_tz')==typ('end_time_tz') and schema.field('start_time_tz').type.tz
        assert schema.field('start_time_tz').type.unit == 'us'
        assert str(schema.field(strings[0]).type.value_type)=='timestamp[us]'
        slots = p.read(columns=keys)
        nodes = slots['nodelist'].combine_chunks()
        mask = pc.is_in(pc.list_flatten(nodes), value_set=pa.array(hosts))
        sub = slots.take(pc.unique(pc.filter(pc.list_parent_indices(nodes),mask)))
        used = 0
        for v in sub.to_pylist():
            a,b = v['start_time_tz'], v['end_time_tz']
            if not ((v['nodes_used'] or 0)>0 and a and b and a<b):
                continue
            k = str(v['job_id'])
            for h in sorted(set(v['nodelist']) & set(hosts)):
                intervals[h].append((k, sec(a.isoformat()), sec(b.isoformat())))
                used+=1
                x,y=sec(a.isoformat()),sec(b.isoformat())
                if x<reference+3600 and y>reference-3600:
                    fold_rows.append(dict(host=h, before=int(x<reference and reference-3600<y),
                            after=int(x<reference+3600 and reference<y), spanning=int(x<reference<y),
                            boundaries=sum(reference-3600<=u<reference+3600 for u in (x,y)),
                            naive_start_agrees=int(v['start_time']==a.astimezone(DEN).replace(tzinfo=None)),
                            naive_end_agrees=int(v['end_time']==b.astimezone(DEN).replace(tzinfo=None)),
                            is_training_sweep=int(k in wanted)))
        parents = pc.is_in(slots['job_id'], value_set=pa.array(sorted(map(int, wanted))))
        n_parents = pc.sum(parents).as_py()
        if n_parents:
            arrays = p.read(columns=strings).filter(parents)
            for v,q in zip(slots.filter(parents).to_pylist(),arrays.to_pylist(), strict=True):
                k = str(v['job_id'])
                r = wanted[k]
                assert k not in witness
                ts,nn,gg,ww = (q[s] or [] for s in strings)
                assert len(ts)==len(nn)==len(gg)==len(ww)==int(r['g_rows'])
                assert all(t.tzinfo is None for t in ts)
                assert v['nodes_used']==1 and v['nodelist']==[r['host']] and v['gpus_requested']==2
                assert v['state_simple']==r['state']
                a,b = v['start_time_tz'], v['end_time_tz']
                assert (sec(a.isoformat()),sec(b.isoformat()))==(sec(r['start_utc']),sec(r['end_utc']))
                assert (k,sec(a.isoformat()),sec(b.isoformat())) in intervals[r['host']]
                assert set(nn)<={r['host']}
                witness[k] = dict(host=r['host'],job=k,state=r['state'],match_UTC=1,
                    same_naive_as_Denver=int(all(v[t]==v[t+'_tz'].astimezone(DEN).replace(tzinfo=None)
                                                 for t in ['start_time','end_time'])),
                    requested_cards=v['gpus_requested'], observed_cards=len(set(gg)), G_rows=len(ts),
                    G_2card=int(set(gg)=={0,1}),
                    G_cropped=sum(a<=t.replace(tzinfo=DEN)<b for t in ts))
                assert witness[k]['G_cropped']==int(r['g_clipped'])
        parts.append(dict(month=m, parent_rows=len(slots), five_named_assignments=used,
                          joined=n_parents, start_type=typ('start_time_tz'),end_type=typ('end_time_tz'),
                          naive_type=typ('start_time'), gpu_time_type=typ(strings[0])))
    assert set(witness)==set(wanted)
    write('295',parts)
    write('slurmfold',[dict(host=h,n_allocations=sum(r['host']==h for r in fold_rows),
          **{k:sum(r[k] for r in fold_rows if r['host']==h)
             for k in ('before','after','spanning','boundaries','naive_start_agrees','naive_end_agrees','is_training_sweep')})
          for h in hosts])
    config = {v['HOSTNAMES'].strip(): v[' GRES'].strip() for v in read(D/'BT1_config')}
    identity = collections.Counter()
    with zipfile.ZipFile(D/'BT1_runs') as z, z.open('butter_e_metadata.csv') as stream:
        for v in csv.DictReader(io.TextIOWrapper(stream,encoding='utf-8-sig',newline='')):
            k = v['slurm_job_id']
            if k not in wanted:
                continue
            run = json.loads(v['run_data'])
            assert v['host_name']==wanted[k]['host'] and run['gpus']==[0,1]
            assert 'MirroredStrategy' in str(run['strategy'])
            identity[k]+=1
    with zipfile.ZipFile(D/'BT1_energy') as z:
        for r in jobs:
            k, h = r['job'],r['host']
            assert identity[k]==int(r['run_count']) and config[h]=='gpu:v100:2'
            a,b = sec(r['start_utc']), sec(r['end_utc'])
            live = sum(j!=k and x<b and y>a for j,x,y in intervals[h])
            assert live==int(r['other_parents'])
            with z.open(f'butter_e_energy/{k}.csv') as f:
                stamps = [v for v in csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig',newline=''))]
            assert len(stamps)==int(r['n_rows'])
            assert all(s['timestamp'].endswith('Z') and s['node']==h for s in stamps)
            clipped = sum(a<=dt.datetime.fromisoformat(s['timestamp']).replace(tzinfo=DEN).timestamp()<b
                          for s in stamps)
            assert clipped==int(r['n_clipped'])
            check = witness[k]
            ok = int(check['G_2card'] and check['G_cropped']>0 and clipped>0 and live==0)
            assert ok==int(r['ok'])
            check.update(GRES=config[h],metadata_runs=identity[k], N_rows=len(stamps), N_cropped=clipped,
                         other_during_job=live, parent_ok=ok)
    write('parents',[witness[k] for k in sorted(witness)])
    return intervals

def intervals(rows, channels, a, b):
    """One independent interval sweep. A next observation must actually exist."""
    points, limits = {}, {a,b}
    for ch in channels:
        series = rows[ch]
        stamps = sorted(series)
        i = max(0, bisect.bisect_right(stamps,a)-1)
        j = bisect.bisect_left(stamps,b)+1
        selected = stamps[i:j]
        limits.update(t for t in selected if a<t<b)
        points[ch] = selected
    for l,r in itertools.pairwise(sorted(limits)):
        values = []
        for ch in channels:
            ts = points[ch]
            i = bisect.bisect_right(ts,l)-1
            if i<0 or i+1>=len(ts) or ts[i+1]-ts[i]>120:
                break
            vals = rows[ch][ts[i]]
            if len(vals)!=1:
                break
            values.append(next(iter(vals)))
        if len(values)==len(channels):
            yield r-l, sum(values)


def average(rows, metric, a, b):
    channels = METRICS[metric]
    denom = 2 if len(channels)==2 and metric!='G' else 1
    weighted = list(intervals(rows,channels,a,b))
    total = sum(d for d,_ in weighted)
    return total, (math.fsum(d*v/denom for d,v in weighted)/total if total*20>=19*(b-a) else None)


def test_events(jobs, data, slots):
    raw = collections.defaultdict(dict)
    for h,_,_,events,_ in data:
        for ch,rows in events.items():
            assert ch not in raw[h]
            raw[h][ch] = collections.defaultdict(set)
            for t,v in rows:
                raw[h][ch][t].add(v)
    out = []
    for p in jobs:
        h, j = p['host'], p['job']
        for edge,width in itertools.product(('start','end'), (300,900)):
            stamp = p[edge+'_utc']
            utc = sec(stamp)
            def concurrent(a,b):
                return len({k for k,t,u in slots[h] if k!=j and t<b and u>a})
            pre, post = concurrent(utc-width,utc), concurrent(utc,utc+width)
            iso = int(p['ok']=='1' and pre==post==0)
            for metric in METRICS:
                pair = []
                for clock in CLOCKS:
                    t = rawcenter(stamp, clock)
                    x,a = average(raw[h], metric, t-width, t)
                    y,b = average(raw[h], metric, t, t+width)
                    change = None if (a is None or b is None) else (b-a if edge=='start' else a-b)
                    pair.append(dict(host=h,job=j,edge=edge,width_s=width,metric=metric,mapping=clock,
                        state=p['state'],parent_ok=int(p['ok']),other_before=pre,other_after=post,isolated=iso,
                        valid_before_s=x,valid_after_s=y,before=a,after=b,in_minus_out=change))
                paired = int(all(t['in_minus_out'] is not None for t in pair))
                out.extend(dict(t,paired=paired) for t in pair)
    assert len(out)==1000
    write('events',out)
    return out


def compare(target, actual, keys, numeric):
    def key(s):
        return tuple(str(s[k]) for k in keys)
    old = read(P/'audit'/target)
    seen = {key(r):r for r in old}
    assert set(seen) == set(map(key,actual)) and len(actual)==len(seen)==len(old)
    diffs = []
    for r in actual:
        z = seen[key(r)]
        for col, value in r.items():
            if col in numeric and value is not None:
                diffs.append(abs(float(z[col])-value))
            else:
                assert z[col]==('' if value is None else str(value)), (col,key(r))
    assert max(diffs)<1e-9
    return dict(keys=list(keys),distinct=len(seen),continuous_fields_checked=len(diffs),
                max_abs_diff=max(diffs),other_fields_match=True)


def leave_out(events,hosts):
    summary, checks = [], []
    for edge,width,metric,clock,scope in itertools.product(
            ('start','end'), (300,900), METRICS, CLOCKS, ('all','isolated')):
        group = [r for r in events if (r['edge'],r['width_s'],r['metric'],r['mapping'])==
                 (edge,width,metric,clock) and r['paired'] and (scope=='all' or r['isolated'])]
        for omit in ['none',*hosts]:
            keep = [r for r in group if r['host']!=omit]
            change = [r['in_minus_out'] for r in keep]
            avg = lambda k: statistics.fmean(r[k] for r in keep) if keep else None
            base = dict(edge=edge,width_s=width,metric=metric,mapping=clock,scope=scope,
                n_events=len(keep),n_hosts=len({r['host'] for r in keep}),
                before_mean=avg('before'),after_mean=avg('after'),delta_mean=avg('in_minus_out'),
                delta_median=statistics.median(change) if keep else None,
                positive=sum(v>0 for v in change),negative=sum(v<0 for v in change),zero=change.count(0))
            if omit=='none':
                checks.append(base)
            summary.append(dict(omit=omit,removed=len(group)-len(keep),**base,
                timeouts=sum(r['state']=='TIMEOUT' for r in keep),
                completed=sum(r['state']=='COMPLETED' for r in keep),
                failed=sum(r['state']=='FAILED' for r in keep),
                unmapped=sum(not r['parent_ok'] for r in keep),
                with_neighbor=sum(bool(r['other_before'] or r['other_after']) for r in keep)))
    write('leave',summary)
    return dict(events=compare('events.csv',events,('job','host','edge','width_s','metric','mapping'),
                                   ('before','after','in_minus_out')),
                summaries=compare('events_summary.csv',checks,('edge','width_s','metric','mapping','scope'),
                                   ('before_mean','after_mean','delta_mean','delta_median')))

def interruptions(order):
    """Post hoc support only. Compare two hypotheses on observed holes, no shift search."""
    streams = collections.defaultdict(list)
    for v in order:
        streams[v['host'],v['channel']].append(sec(v['original']))
    long_gap = {}
    for key, ticks in streams.items():
        ts = sorted(set(ticks))
        long_gap[key], = [(x,y) for x,y in itertools.pairwise(ts) if y-x>120]
    def utc(gap, clock):
        def cv(t):
            if clock=='as_Z':
                return t
            v = dt.datetime.fromtimestamp(t,UTC).replace(tzinfo=DEN)
            assert v.replace(fold=0).utcoffset()==v.replace(fold=1).utcoffset()
            return int(v.timestamp())
        return tuple(map(cv,gap))
    report=[]
    for host, ch in sorted(long_gap):
        if ch=='N':
            continue
        a,b = utc(long_gap[host,'N'], 'Denver_local')
        for clock in CLOCKS:
            c,d = utc(long_gap[host,ch],clock)
            report.append(dict(host=host,channel=ch,mapping=clock,ilo_gap_s=b-a,
                gpu_gap_s=d-c,start_gpu_minus_ilo_s=c-a,end_gpu_minus_ilo_s=d-b,
                overlap_s=max(0,min(b,d)-max(a,c)),criterion='gap>120s',scope='posthoc missingness'))
    write('gap', report)
    return report

def seasonal(data):
    """Post hoc falsification of a single-day gap anecdote. No values, no lag fitting."""
    traces = {k:v for d in data for k,v in d[-1].items()}
    def overlap(a,b):
        return [(max(u,x),min(v,y)) for u,v in a for x,y in b if u<y and x<v]
    output=[]
    for period in ['pre','post']:
        def offset(t):
            x = dt.datetime.fromtimestamp(t, UTC).replace(tzinfo=DEN)
            assert x.replace(fold=0).utcoffset()==x.replace(fold=1).utcoffset()
            return -int(x.utcoffset().total_seconds())
        # Require complete bracketing in the common observation span of all 15 channels
        # under both hypotheses. A gap crossing that span boundary is not an event.
        spans = [v[period] for v in traces.values()]
        shift, = {offset(t) for a,b,_ in spans for t in (a,b)}
        lo=max(a+shift for a,b,_ in spans)
        hi=min(v[period][1]+(shift if k[1]=='N' else 0) for k,v in traces.items())
        assert hi>lo
        for limit in (None,3600):
            for clock in CLOCKS:
                parts = {'N': [(lo,hi)], 'G': [(lo,hi)]}
                for key,raw in sorted(traces.items()):
                    _,_,gaps = raw[period]
                    side = key[1][0]
                    adjust = shift if side=='N' or clock=='Denver_local' else 0
                    take = [(x+adjust,y+adjust) for x,y in gaps
                            if (not limit or y-x<=limit) and x+adjust>=lo and y+adjust<=hi]
                    parts[side] = overlap(parts[side],take)
                h,g=parts['N'],parts['G']
                shared = overlap(h,g)
                output.append(dict(scope='posthoc missingness',period=period, mapping=clock,
                    offset_L_s=shift, common_seconds=hi-lo, max_original_gap_s=limit,
                    N_all5=len(h),G_all10=len(g),N_seconds=sum(y-x for x,y in h),
                    G_seconds=sum(y-x for x,y in g), overlaps=len(shared),
                    N_touched=sum(bool(overlap([i],g)) for i in h),
                    G_touched=sum(bool(overlap(h,[i])) for i in g),
                    overlap_s=sum(y-x for x,y in shared),largest_overlap_s=max((y-x for x,y in shared),default=0)))
    write('season',output)
    return output

def main():
    sources = read(P/'audit/eagle_verify_sources.csv')
    hosts = sorted({s['host'] for s in sources})
    assert len(hosts)==5 and len(sources)==10
    jobs = [r for r in read(P/'audit/sources/jobs.csv') if r['host'] in hosts]
    assert len(jobs)==25 and len({r['job'] for r in jobs})==25
    with ProcessPoolExecutor(3) as pool:
        data = list(pool.map(scan, [(s,jobs) for s in sources]))
    order_hash = inspect_fold(data)
    gaps = interruptions(read(O/'.runtime/timechain/timechain_order.csv'))
    season = seasonal(data)
    records, cell = metadata()
    slots = schedules(jobs, hosts, records)
    events = test_events(jobs,data,slots)
    checked = leave_out(events, hosts)
    review = dict(archive_sha256_matches=len(sources),reselected_sha256_matches=len(sources),
        hosts=len(hosts),clock_zone=DEN.key,local_private_order_sha256=order_hash,
        notice='calculation under two clock hypotheses only',source_files_verified=11,
        BUTTER_notebook_cell_1based=cell,check=checked,approved=False)
    (O/'audit/timechain_review.json').write_text(json.dumps(review,ensure_ascii=False,indent=2,
        allow_nan=False)+'\n',encoding='utf-8',newline='\n')
    print('R03',checked,flush=True)


if __name__=='__main__':
    main()
