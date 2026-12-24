"""External check using source time in integer milliseconds. No project module imports."""
import argparse, csv, json, statistics, math, hashlib
from pathlib import Path
from collections import defaultdict
p=argparse.ArgumentParser()
p.add_argument('--out',type=Path,default=Path('.'))
M=p.parse_args().out/'node'
B=Path(__file__).resolve().parents[1]
old=B.parent/'step1'
cache=old/'.runtime/node/blobs'
if not __debug__: raise RuntimeError('assertions disabled')
def rows(name,folder=M):
    with (folder/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)
def index(name,key):
    result={}
    for line in rows(name):
        assert line[key] not in result
        result[line[key]]=line
    return result
stats=defaultdict(list)
def check(tag,a,b,tol=1e-6):
    err=abs(float(a)-float(b))
    assert err<=tol,(tag,a,b,err)
    stats[tag].append(err)
def readings(path):
    t=[];watts=[]
    for line in path.read_bytes().splitlines():
        if b'power_reading' in line and b':::MLLOG ' in line:
            event=json.JSONDecoder().raw_decode(line.split(b':::MLLOG ')[-1].decode())[0]
            if event['key']=='power_reading':
                t.append(event['time_ms'])
                watts.append(event['value'])
    limit=3*statistics.median(y-x for x,y in zip(t,t[1:]) if y>x)
    invalid=set()
    for x,y in zip(t,t[1:]):
        if y<=x:invalid.update(v for v in t if y<=v<=x)
    return [(x,y,u,v) for x,y,u,v in zip(t,t[1:],watts,watts[1:]) if 0<y-x<=limit and u>0 and v>0 and x not in invalid and y not in invalid]
def integrate(series,lo,hi):
    J=0;s=0
    for x,y,u,v in series:
        if y<=lo or x>=hi:continue
        a=max(lo,x);b=min(hi,y)
        left=(u*(y-a)+v*(a-x))/(y-x)
        right=(u*(y-b)+v*(b-x))/(y-x)
        J+=(left+right)*(b-a)/2000
        s+=(b-a)/1000
    return s,J
hardware=index('hardware','hardware_id')
windows=index('windows','window_id')
application=index('application','run_id')
mapping=index('R01','window_id')
legacy=set(a['hardware_id'] for a in rows('hardware',old/'node'))
assert len(hardware)==len(windows)==1910
assert len(mapping)==1782
events=defaultdict(list)
for x in rows('events'):events[x['run_id'],x['event_type']].append(x)
phases={(x['window_id'],x['phase']):x for x in rows('phase_nodes')}
files={(x['source_version_id'],x['path']):x['git_blob'] for x in rows('files') if x['source_version_id']!='S04'}
unlinked=[];gpt=defaultdict(list)
for wid,win in windows.items():
    if win['source_version_id']=='S03': continue
    r=win['run_id'];a=application[r];h=hardware[win['hardware_id']]
    assert h['run_id']==r and h['port']==win['port']
    if wid in mapping:
        m=mapping[wid]
        assert win['hardware_id']==m['new_hardware_id']
        assert (m['old_hardware_id'] in legacy)==bool(int(m['old_linked']))
        if m['old_linked']=='0':unlinked.append(m)
        f=cache/m['original_git_blob']
    else:
        f=B/'.runtime/node/obj'/files[win['source_version_id'],win['source_ref'].removeprefix('raw/')]
    s=readings(f)
    lo=int(float(a['run_start_ms']));hi=int(float(a['run_stop_ms']))
    sec,J=integrate(s,lo,hi)
    check('seconds',sec,win['valid_s'])
    check('kWh',J/3600000,win['energy_kWh'],1e-8)
    if sec:check('node_W',J/sec,win['mean_W'])
    assert int(win['eligible'])==int(sec>=.95*(hi-lo)/1000)
    if 'gpt3' in win['config_id'] and win['port']=='ac':
        ws=[]
        for label in ('block','eval'):
            cuts=[integrate(s,lo+round(1000*float(x['start_s'])),lo+round(1000*float(x['end_s']))) for x in events[r,label]]
            dt,energy=map(sum,zip(*cuts))
            v=energy/dt
            check('event_W',v,phases[wid,label]['mean_W'])
            ws.append(v)
        gpt[r].append(ws[0]-ws[1])
assert (len(unlinked),len(set(m['run_id'] for m in unlinked)),sum(int(m['eligible']) for m in unlinked))==(69,47,62)
assert len(gpt)==3 and all(len(t)==34 for t in gpt.values())
check('gpt_delta',statistics.mean(map(statistics.mean,gpt.values())),579.953,.001)
bins=defaultdict(list)
for b in rows('bins'):
    if b['kept']=='1':
        check('bin_kWh',float(b['actual_W'])*float(b['valid_s'])/3600000,b['actual_kWh'],1e-8)
        bins[b['window_id'],b['rule_id'],b['scale_s']].append(b)
for x in rows('simplification'):
    if x['support']!='own' or int(x['bins_kept'])==0:continue
    bs=bins[x['window_id'],x['rule_id'],x['scale_s']]
    assert len(bs)==int(x['bins_kept'])
    actual=[float(b['actual_W']) for b in bs]
    pred=[float(b[x['representation']+'_W']) for b in bs]
    J=sum(float(b['valid_s'])*abs(p-y) for p,y,b in zip(pred,actual,bs))
    check('mae_W',J/float(x['valid_s']),x['weighted_mae_W'])
    check('peak_W',max(pred)-max(actual),x['peak_bias_W'])
    check('abs_kWh',J/3600000,x['sum_abs_error_kWh'])
for x in rows('closure'):
    check('closure',sum(float(x[k]) for k in ('sum_power_effect_W','sum_time_effect_W','sum_undivided_W')),x['delta_W'])
smc=[k for k in rows('kilt') if k['source']=='SMC']
dell=[k for k in rows('kilt') if k['source']=='Dell']
assert len(smc)==156 and len(set(k['curve_key'] for k in smc))==99 and len(dell)==9
assert set(k['curve_key'] for k in smc)<=set(r['curve_key'] for r in mapping.values() if r['port']=='dc')
assert set(k['curve_key'] for k in dell)<=set(r['curve_key'] for r in rows('later_streams'))
pairs=index('cooling','summary_id')
for x in pairs.values():check('diff_W',int(x['N_W'])-int(x['G8_W']),x['difference_reported_W'])
for x in rows('cooling_pairs'):
    for k in ('N_W','G8_W','difference_reported_W'):
        check('pair_W',int(pairs[x['air']][k])-int(pairs[x['liquid']][k]),x['delta_'+k.removeprefix('difference_')])
print('node_review PASS', {k:(len(v),max(v)) for k,v in stats.items()})
