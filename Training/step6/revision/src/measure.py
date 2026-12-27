"""R06: no acquisition. Reconstruct the existing joint support from cached sensor columns."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
import struct
import numpy as np
from common_rev import B, H, P, R, S, T, rows, read, save, sha, table

CACHE = T/'step1/.runtime/nlr'
Q = 900_000_000
CUT = 855_000_000
US = timedelta(microseconds=1)
OUT = 'results/measurement/'
sources = {}


def fetch(p):
    name = p.relative_to(P).as_posix() if p.is_relative_to(P) else p.relative_to(R).as_posix()
    sources[('fixed/Training/step6/' if p.is_relative_to(P) else '')+name] = sha(p)
    return rows(p)


def unique(seq, key):
    result = {}
    for r in seq:
        k = key(r)
        assert k not in result
        result[k] = r
    return result


def check_stream(r, source, match):
    name = r['channel_id']
    path = CACHE/(name+'.npz')
    assert source['cache_id'] == name and path.parent == CACHE
    assert sha(path) == r['cache_sha'] == match['array_sha256'] == source['array_sha256']
    assert match['orig_sha256'] == source['file_hash']
    assert match['exact_four_raw_columns'] == match['exact_t_us'] == '1'
    with np.load(path, allow_pickle=False) as arr:
        t, v = arr['t'], arr['v'][:, :4]
    assert t.dtype.kind == 'i' and len(t) == len(v) == int(r['rows']) == int(source['rows'])
    assert (t[0], t[-1]) == (int(source['t0_us']), int(source['t1_us']))
    dt = np.diff(t)
    assert np.all(dt>0) and np.isfinite(v).all()
    if r['channel'] == 'rapl':
        assert r['unit'] == 'uJ' and match['used_columns'] == '0,2'
        invalid = (v[1:,0] < v[:-1,0]) | (v[1:,2] < v[:-1,2])
    else:
        assert r['channel'] == 'nvml' and r['unit'] == 'mW' and match['used_columns'] == '0,1,2,3'
        bad = (v < 0).any(axis=1)
        invalid = bad[:-1] | bad[1:]
    long_gap = dt > 3*np.median(dt)
    assert invalid.sum() == int(r['invalid_deltas']) and long_gap.sum() == int(r['gaps_gt3'])
    return (int(t[0]), int(t[-1]), [(int(t[k]), int(t[k+1])) for k in np.flatnonzero(invalid|long_gap)])


def intersect(channels):
    start, end = max(a for a,_,_ in channels), min(b for _,b,_ in channels)
    blocked = sorted((max(a,start)-start,min(b,end)-start) for _,_,gaps in channels
                     for a,b in gaps if b>start and a<end)
    cursor, live = 0, []
    for a,b in blocked:
        if cursor<a:
            live.append((cursor,a))
        cursor=max(b,cursor)
    if cursor<end-start:
        live.append((cursor,end-start))
    return start, end, live


def main():
    groups = unique(fetch(S/'audit/groups.csv'), lambda r:r['run_id'])
    archived = unique(fetch(P/'audit/kestrel.csv'),lambda r:r['run_id'])
    support = unique(fetch(P/'audit/component_support.csv'),lambda r:(r['run_id'],int(r['start_s'])))
    component = fetch(T/'step2/results/components.csv')
    s01 = unique((r for r in component if r['source_version_id']=='S01'), lambda r:(r['run_id'],r['node_id']))
    n_cols = [r for r in component if r['N_W']]
    assert all(not any(r[k] for k in ('G_W','G_observed_W','G4_observed_W')) for r in n_cols)
    assert not ({r['run_id'] for r in n_cols} & set(groups))
    assert set(groups) == set(archived)
    masks = defaultdict(list)
    for r in fetch(S/'results/meter/masks.csv'):
        if r['mask'] == 'joint':
            masks[r['run_id']].append((int(r['start_us']),int(r['end_us'])))
    def key(r):
        return r['run_id'],int(Decimal(r['start_s']))
    job_win = unique((r for r in fetch(S/'results/windows.csv') if r['scale_s']=='900'),key)
    host_win = unique((r for r in fetch(S/'results/meter/host_windows.csv') if r['scale_s']=='900'),
                      lambda r:(*key(r),r['host_id']))
    index = unique(fetch(CACHE/'index.csv'),lambda r:r['cache_id'])
    matched = unique(fetch(S/'audit/raw_match.csv'),lambda r:(r['run_id'],r['host_id'],r['channel']))
    records = fetch(S/'results/meter/channels.csv')
    streams = defaultdict(dict)
    aliases = defaultdict(set)
    for r in records:
        rid,host,ch = r['run_id'],r['host_id'],r['channel']
        assert r['source_clock']=='local_us_TZ_unknown' and r['topology']=='not_verified'
        assert r['exclusive']==r['refresh']=='unknown'
        pair = streams[rid,host]
        assert ch not in pair
        ref = index[r['channel_id']]
        assert (ref['job_id'], ref['attempt_id'], ref['host_id'], ref['channel']) == (
            groups[rid]['session'],groups[rid]['attempt'],host,ch)
        pair[ch] = check_stream(r,ref,matched[rid,host,ch])
        aliases[host].add(groups[rid]['business'])
    assert set(streams) == set(s01) and len(index) == len(matched) == len(records)
    assert all(set(v)=={'rapl','nvml'} for v in streams.values())
    assert all(r['G4_observed_W'] and r['proxy_W'] and not r['N_W'] for r in s01.values())
    runs, windows, long_tails = [], [], {}
    for rid,g in sorted(groups.items()):
        hs = sorted(h for j,h in streams if j==rid)
        assert hs == sorted(g['host_set'].split('|')) and len(hs)==int(g['node_count'])
        assert g['tz']=='unknown' and not g['readable_at'] and g['start_is_application_verified']=='0'
        start,end,live = intersect([v for h in hs for v in streams[rid,h].values()])
        # Local coordinate only. No conversion to UTC or application-clock anchor.
        assert [start,end] == [(datetime.fromisoformat(g[k])-datetime(1970,1,1))//US
                               for k in ('start_local','end_local')]
        assert live == sorted(masks[rid])
        nq = 0
        duration = end-start
        for i,lo in enumerate(range(0,duration,Q)):
            hi = min(lo+Q,duration)
            pieces = [(max(lo,a),min(hi,b)) for a,b in live if a<hi and b>lo]
            valid = sum(b-a for a,b in pieces)
            mask = sha(b''.join(struct.pack('<qq',a,b) for a,b in pieces))
            full = hi-lo == Q
            eligible = full and valid>=CUT
            k = rid,lo//1_000_000
            for old in [job_win[k], *(host_win[*k,h] for h in hs)]:
                assert abs(float(old['valid_s'])-valid/1e6)<1e-7
                assert old['support_sha256']==mask and bool(int(old['eligible']))==eligible
            if eligible:
                assert support[k]['mask']==mask and int(support[k]['hosts'])==len(hs)
                nq+=1
            elif not full and valid>=CUT:
                long_tails[rid]=valid/1e6
            windows.append(dict(run_id=rid,business=g['business'],nodes=len(hs),index=i,start_s=k[1],
                nominal_us=hi-lo,GC_proxy_us=valid,mask_sha256=mask,
                status='candidate' if eligible else 'short_tail' if not full else 'insufficient',
                additional_loss_budget_us=valid-CUT if eligible else '',matched_N_nodes=0,
                measured_N_W='',B_W='',R_proxy_W='',R_W=''))
        assert nq == int(archived[rid]['GC_proxy_q15'])
        assert nq*len(hs) == int(archived[rid]['GC_proxy_host_q15'])
        runs.append(dict(run_id=rid,attempt=g['attempt'],business=g['business'],metadata=g['metadata'],
            host_codes=len(hs),raw_streams=2*len(hs),joint_blocks=len(live),job_q=nq,host_q=nq*len(hs),
            matched_N_job_q=0,matched_N_host_q=0,asset_verified=0,verified_absolute_clock=0,
            readable_at_verified=0,exclusive_verified=0,
            crosswalk_key='step5/audit/groups.csv:run_id+attempt+host_set',next_action='M01-M05'))
    good=[w for w in windows if w['status']=='candidate']
    assert len(windows)==len(job_win) and sum(w['nodes'] for w in windows)==len(host_win)
    assert len(good)==len(support)
    metrics=dict(rows=len(component),N=len(n_cols),masks=sum(map(len,masks.values())),
                 job_q=len(good),host_q=sum(w['nodes'] for w in good),
                 job_seconds=sum(w['GC_proxy_us'] for w in good)/1e6,
                 host_seconds=sum(w['GC_proxy_us']*w['nodes'] for w in good)/1e6,tails=long_tails)
    control = read(B/'reproducibility/compute.json')['stdout']['history']
    assert all(control[k]==v for k,v in metrics.items())
    card = H/'.runtime/sources/KJOB_card'
    [source] = [r for r in fetch(P/'audit/sources/files.csv') if r['item']=='KJOB_card']
    assert sha(card)==source['sha256']
    fields = ['job_id','start_time','end_time','nodelist','nodes_shared','shared_job_count',
              'consumed_energy_raw_joules','cpu_energy_tdp_estimated_used_watt_hours']
    text = card.read_text(encoding='utf-8')
    assert all('| '+f+' |' in text for f in fields)
    def section(biz):
        rr = [r for r in runs if r['business']==biz]
        return dict(business=biz,runs=len(rr),aliases=sum(biz in x for x in aliases.values()),
                    pairs=sum(r['host_codes'] for r in rr), job_q=sum(r['job_q'] for r in rr),
                    host_q=sum(r['host_q'] for r in rr),matched_N_host_q=0,matched_N_job_q=0)
    report = dict(scope='S01 component support only, independent all-input N absent',
        reconstructed=metrics, runs=len(groups), streams=len(records), run_host_pairs=len(streams),
        distinct_host_codes=len(aliases), shared_codes=sum(len(v)>1 for v in aliases.values()),
        metadata=Counter(r['metadata'] for r in runs), by_business=[section(x) for x in ('LoRA','SD')],
        raw_channel_counts=Counter(r['channel'] for r in records),
        median_interval_range_s=[min(float(r['interval_median_s']) for r in records),
                                 max(float(r['interval_median_s']) for r in records)],
        all_windows=Counter(w['status'] for w in windows),
        margins_s=[min(r['additional_loss_budget_us'] for r in good)/1e6,
                   max(r['additional_loss_budget_us'] for r in good)/1e6],
        matched_N_run_host_pairs=0, matched_N_job_q=0, matched_N_host_q=0,
        KJOB=dict(evidence='dictionary only',sha256=sha(card),fields=fields,
                  row_level='parent job', telemetry='no branch-level N in this dictionary'),
        source_sha256=sources)
    table(OUT+'runs.csv',runs)
    table(OUT+'windows.csv',windows)
    save(OUT+'coverage.json',report)
    print('R06',json_text(report))


def json_text(report):
    import json
    return json.dumps({k:v for k,v in report.items() if k not in ('source_sha256','KJOB')})


if __name__=='__main__':
    main()
