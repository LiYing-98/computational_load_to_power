"""Separate clock audit. Integrate each channel independently in integer watt-microseconds."""
from base import O, rows, table
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from math import fsum
import numpy as np
import pandas as pd

D = O/'.runtime/sources'
P = O/'results/diagnostic'
U = 10**6
WIN = 900 * U
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def us(s):
    return (datetime.fromisoformat(s)-EPOCH)//timedelta(microseconds=1)


def windows():
    meta = {r['job']:r for r in rows(O/'audit/sources/jobs.csv')}
    qc = {int(r['row_id']):int(r['author_final']) for r in rows(D/'bt_qc.csv')}
    by = defaultdict(list)
    for r in rows(D/'bt_join.csv'):
        if r['is_gpu'] != '1' or int(r['overlap_other_bt_runs']):
            continue
        job = r['slurm_job_id']
        m = meta[job]
        a, b = us(r['start_utc']), us(r['end_utc'])
        if m['ok'] != '1' or m['host'] != r['host_name'] or a < us(m['start_utc']) or b > us(m['end_utc']):
            continue
        rid = int(r['row_id'])
        for i in range((b-a)//WIN):
            by[int(job),m['host']].append((rid,i,qc[rid],a+i*WIN))
    return by


def integral(t, watts, points):
    # An invalid hold contributes neither time nor energy. Last reading has no right edge.
    step = np.diff(t, append=t[-1])
    step[step>120*U] = 0
    prefix_t = np.cumsum(step)-step
    prefix_e = np.cumsum(step*watts)-step*watts
    def at(q):
        idx = np.maximum(0,np.searchsorted(t,q,side='right')-1)
        width = np.clip(q-t[idx],0,step[idx])
        return prefix_t[idx]+width, prefix_e[idx]+width*watts[idx]
    ta, ea = at(points)
    tb, eb = at(points+WIN)
    return (tb-ta)==WIN, eb-ea


def run():
    by = windows()
    parts = defaultdict(dict)
    for filename in ('eg_n.csv','eg_g.csv'):
        raw = pd.read_csv(D/filename,dtype={'channel':str,'W':'int64'})
        for (job,host,ch), group in raw.groupby(['job','host','channel'],sort=False):
            key = job,host
            if key not in by:
                continue
            ts = np.array([us(x) for x in group.utc],dtype='int64')
            t,k,inv = np.unique(ts,return_index=True,return_inverse=True)
            w = group.W.to_numpy()
            assert np.array_equal(w[k][inv],w)
            start = np.array([x[-1] for x in by[key]],dtype='int64')
            parts[key][ch] = integral(t,w[k],start)
            if ch != 'N':
                # Moving both query edges forward by six hours equals moving the GPU clock back.
                parts[key][ch+'Z'] = integral(t,w[k],start+21600*U)
    records = []
    for (job,host), x in by.items():
        z = parts[job,host]
        assert set(z)=={'N','0','1','0Z','1Z'}
        keep = np.logical_and.reduce([o[0] for o in z.values()])
        for j in np.flatnonzero(keep):
            rid, i, qc, stamp = x[j]
            n, g, h, gz, hz = [int(z[c][1][j]) for c in ('N','0','1','0Z','1Z')]
            records.append(dict(row_id=rid,i=i,host=host,job=job,author_final=qc,start_us=stamp,
                                N_W=n/WIN,G0_W=g/WIN,G1_W=h/WIN,G0_Z_W=gz/WIN,G1_Z_W=hz/WIN,
                                B_W=(n-g-h)/WIN,B_W_Z=(n-gz-hz)/WIN,change_W=(g+h-gz-hz)/WIN))
    ref = {(int(r['row_id']),int(r['i'])):r for r in rows(P/'alternative.csv')}
    assert len(records)==len(ref)==34599==len({(x['row_id'],x['i']) for x in records})
    worst = 0.
    for x in records:
        v = ref[x['row_id'],x['i']]
        assert all(str(x[c])==v[c] for c in ('host','job','author_final'))
        worst = max(worst,*(abs(x[c]-float(v[c])) for c in ('B_W','B_W_Z','change_W')))
    assert worst < 1e-8, worst
    vals = sorted(abs(x['change_W']) for x in records)
    q,r = divmod((len(vals)-1)*95,100)
    stats = dict(n=len(vals),neg_local=sum(x['B_W']<0 for x in records),neg_Z=sum(x['B_W_Z']<0 for x in records),
                 mean_abs_W=fsum(vals)/len(vals),p95_abs_W=(vals[q]*(100-r)+vals[q+1]*r)/100,max_abs_W=vals[-1])
    target = next(v for v in rows(P/'clock_test.csv') if v['scope']=='paired')
    assert (stats['neg_local'],stats['neg_Z'])==(35,0)
    assert all(abs(v-float(target[k]))<1e-8 for k,v in stats.items())
    examples = [('largest_abs_change',max(records,key=lambda x:abs(x['change_W']))),
                ('lowest_B',min(records,key=lambda x:x['B_W'])),
                ('earliest',min(records,key=lambda x:x['start_us']))]
    out = [dict(check_id='all',**stats,max_abs_error_W=worst,status='PASS')]
    for label,x in examples:
        t = EPOCH+timedelta(microseconds=x.pop('start_us'))
        v = ref[x['row_id'],x['i']]
        out.append(dict(check_id=label,start_utc=t.isoformat(),valid_both_s=900,**x,
                       ref_B_W=v['B_W'],ref_B_W_Z=v['B_W_Z'],ref_change_W=v['change_W'],status='PASS'))
    table('audit/alt_verify.csv',out,list(dict.fromkeys(k for r in out for k in r)))
    print(out[0],[(r['check_id'],r['row_id'],r['i']) for r in out[1:]])


if __name__=='__main__':
    run()
