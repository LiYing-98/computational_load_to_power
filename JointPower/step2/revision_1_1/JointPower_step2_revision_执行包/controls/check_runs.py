"""Independent Python 3.12 checker. Close only the complete planning export gate.
The checks do not certify weight use, provenance, checkpoints, or supply adequacy.
The simulation must have been executed and sealed separately before reading references.
"""
import argparse, csv, hashlib, json, math, sys
from pathlib import Path
from datetime import datetime,timedelta
from itertools import zip_longest
K=Path(__file__).resolve().parents[1]
def need(ok,why):
    if not ok:raise ValueError(why)
def unique(pairs):
    d=dict(pairs);need(len(d)==len(pairs),'duplicate JSON key');return d
def fail(t):raise ValueError('nonfinite '+t)
def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'),object_pairs_hook=unique,parse_constant=fail)
def scan(p):
    with p.open(encoding='utf-8-sig',newline='')as f:
        z=csv.DictReader(f);need(z.fieldnames and len(z.fieldnames)==len(set(z.fieldnames)),str(p)+' header')
        for i,r in enumerate(z,2):
            need(None not in r and None not in r.values(),str(p)+' malformed row '+str(i))
            yield r
def numeric(v,key):
    need(type(v) in (str,float,int) and str(v).strip(),key+' missing or invalid')
    a=float(v);need(math.isfinite(a) and a>=0,key+' negative/nonfinite');return a
def close(a,b,tag,ratio=False):
    a=numeric(a,tag);b=numeric(b,tag)
    need(math.isclose(a,b,abs_tol=1e-10 if ratio else 1e-6,rel_tol=1e-10 if ratio else 1e-9),f'{tag} actual {a!r} expected {b!r}')
def same(a,b,k):
    need(type(a) is type(b) and a==b,f'{k} {a!r} vs {b!r}')
ANCHOR=load(K/'reference/anchors.json')
TRACKS={r['case']+'/'+r['track']:r for r in scan(K/'reference/tracks.csv')}
PHYS='duration_s active_node_s active_gpu_s unused_gpu_s inference_gpu_s whole_gpu_s standby_s idle_s off_s'.split()
HITS='train_capped_s infer_capped_s'.split()
E='infer_gpu train_gpu bare cpu_split residual_split direct whole server shared it cooling aux loss center infer_pre train_pre infer_model train_cpu train_residual infer_cpu infer_residual'.split()
EN=[k+'_kWh'for k in E]
TH='center_valid_s valid_s unmet_s out_band_s DX_s FC_s switches shortfall_kWh heat_deficit_kWh'.split()
FIELDS=PHYS+HITS+EN+TH
def values(r):
    x={k:numeric(r[k],k)for k in FIELDS}
    for k in PHYS+HITS+['switches']:need(x[k].is_integer(),k+' not integral')
    need(x['duration_s']==x['center_valid_s']==x['valid_s']==900,'incomplete quarter')
    e={k:x[k+'_kWh']for k in E}
    close(e['server'],math.fsum(e[k]for k in E[:7]),'server')
    close(e['cpu_split'],e['infer_cpu']+e['train_cpu'],'cpu_split')
    close(e['residual_split'],e['infer_residual']+e['train_residual'],'residual_split')
    close(e['it'],e['server']+e['shared'],'it')
    close(e['center'],e['it']+e['cooling']+e['aux']+e['loss'],'center total')
    close(e['center'],e['it']/0.95+(e['cooling']+e['aux'])/0.98,'center double check for locked site')
    return x
def verify(orig,folder,track,with_pair=None):
    a=TRACKS[track];case=a['case'];name=a['track']
    tag=a['experiment'] if a['experiment']!='none' else 'base'
    rat=name.startswith('rated')
    ref=ANCHOR['legacy'][case][tag];old=ref['summary']
    q=orig/'results'/case/tag/'quarter.csv'
    need(hashlib.sha256(q.read_bytes().replace(b'\r\n',b'\n')).hexdigest()==ref['quarter_lf_sha256'],'baseline mismatch '+str(q))
    s=load(folder/'summary.json')
    for k in 'start end scope source formal energy_complete business_version scenario_id hours quarters duration_s'.split():same(s[k],old[k],k)
    expected=datetime.fromisoformat(s['start'])
    n=0; totals={k:[]for k in FIELDS};peaks=[];starts=[]
    inputs=[scan(q),scan(folder/'quarter.csv')]
    if with_pair:inputs.append(scan(with_pair/'quarter.csv'))
    for i,rows in enumerate(zip_longest(*inputs)):
        try:
            need(None not in rows,'different row counts')
            r0,r=rows[:2]
            for row in rows:
                need(row['start']==expected.isoformat() and row['end']==(expected+timedelta(seconds=900)).isoformat(),'clock mismatch')
            x=values(r);y={k:numeric(r0[k],k)for k in FIELDS}
            if rat:
                # Only the four locked, 1,000 W scenarios: all precap per-card predictions are below TDP.
                y['infer_gpu_kWh']=y['infer_pre_kWh'];y['train_gpu_kWh']=y['train_pre_kWh']
                y.update(train_capped_s=0.,infer_capped_s=0.)
                y['server_kWh']=math.fsum(y[k]for k in EN[:7]);y['it_kWh']=y['server_kWh']+y['shared_kWh']
            for k in FIELDS:
                if not rat or case=='A' or k not in TH+['center_kWh','cooling_kWh','loss_kWh']:
                    if k in PHYS+HITS+['switches']:same(x[k],y[k],k)
                    else:close(x[k],y[k],k)
                totals[k].append(x[k])
            if with_pair:
                pair=values(rows[2])
                for k in FIELDS:
                    if k in PHYS+HITS+['switches']:same(x[k],pair[k],k)
                    else:close(x[k],pair[k],k)
            starts.append(r['start']);peaks.append(4*x['center_kWh']);n+=1
            expected+=timedelta(seconds=900)
        except Exception as ex:raise ValueError(f'{track} quarter {i} {ex}')from ex
    need(n==old['quarters'] and expected.isoformat()==s['end'],'incomplete calendar')
    sums={k:math.fsum(v)for k,v in totals.items()}
    for k,total in sums.items():
        if k in PHYS+HITS+['switches']:need(numeric(s[k],k)==total,k+' summary mismatch')
        else:close(s[k],total,k+' summary')
    peak=max(peaks)
    close(s['peak_15m_kW'],peak,'peak')
    same(s['peak_15m_at'],starts[peaks.index(peak)],'peak time')
    same(s['peak_15m_ties'],peaks.count(peak),'peak ties')
    close(s['pue'],sums['center_kWh']/sums['it_kWh'],'PUE',True)
    close(s['mean_kW'],sums['center_kWh']/s['hours'],'mean')
    close(s['load_factor'],sums['center_kWh']/s['hours']/peak,'load factor',True)
    if not rat or case=='A':
        for k in ('peak_15m_at','peak_15m_ties'):same(s[k],old[k],k)
        for k in ('center_kWh','peak_15m_kW','pue','load_factor','unmet_s','shortfall_kWh'):
            close(s[k],old[k],k,k in ('pue','load_factor'))
    if rat and case in 'CD':
        for k,v in ANCHOR['short_rated'][case].items():close(s[k],v,k,k=='pue')
    return dict(track=track,quarters=n,center_kWh=sums['center_kWh'],peak_kW=peak,pue=s['pue'],recovery_quarter_compare=bool(with_pair))
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--original',type=Path,required=True,help='original JointPower/step2')
    ap.add_argument('--runs',type=Path,help='revision/results')
    ap.add_argument('--one',choices=list(TRACKS))
    ap.add_argument('--baseline-test',action='store_true',help='four original base and four pressure runs, arithmetic self-check only')
    a=ap.parse_args();checks=[]
    if a.baseline_test:
        need(not a.one and a.runs is None,'baseline-test runs alone')
        for track,t in TRACKS.items():
            if t['execution']=='continuous' and t['track']!='rated':
                tag=t['experiment'] if t['experiment']!='none'else 'base'
                checks.append(verify(a.original,a.original/'results'/t['case']/tag,track))
    else:
        need(a.runs is not None,'--runs required')
        for track in ([a.one]if a.one else TRACKS):
            folder=a.runs/track
            same_run=a.runs/track.removesuffix('_resume') if track.endswith('_resume')else None
            need(not folder.resolve().is_relative_to((a.original/'results').resolve()),'original output supplied')
            if same_run:need(folder.resolve()!=same_run.resolve(),'same directory for resume and continuous')
            checks.append(verify(a.original,folder,track,same_run))
    print(json.dumps(dict(scope='baseline arithmetic only'if a.baseline_test else 'complete export checks only',status='PASS',checked=checks),indent=2))
if __name__=='__main__':
    try:main()
    except Exception as e:
        print(json.dumps(dict(status='FAIL',reason=str(e)),ensure_ascii=False),file=sys.stderr);sys.exit(1)

