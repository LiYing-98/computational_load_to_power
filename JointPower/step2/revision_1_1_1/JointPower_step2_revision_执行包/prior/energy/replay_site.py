"""Read-only replay from a trusted checkout. Uses actual JP132 point and the archived per-segment server_kW (NOT an L/B rerun).
Python -B replay_site.py <repository-root> <code> [--segments path] [--results custom-base-folder] [--sample stride]
"""
from pathlib import Path
from datetime import datetime,timedelta
import argparse,csv,json,gzip,math,sys,hashlib,time
from collections import Counter
if not __debug__:raise RuntimeError('assertions required')
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('root',type=Path)
p.add_argument('code',choices=list('ABCD'))
p.add_argument('--segments',type=Path)
p.add_argument('--results',type=Path)
p.add_argument('--sample',type=int,default=1)
p.add_argument('--residue',type=int,help='check only rows with offset i %% sample == residue (supersedes event selection)')
args=p.parse_args()
assert args.sample>0 and (args.residue is None or 0<=args.residue<args.sample)

root=args.root.resolve()
sys.path.insert(0,str(root))
from JointPower.step1.revision_1_3_2.src import facility as f
jp=root/'JointPower/step2'
code=args.code
base=args.results or jp/f'results/{code}/base'
weather=root/'External/Cooling/step2/data/year_2026_01/site/weather.csv'
assert hashlib.sha256(weather.read_bytes()).hexdigest()=='0556cecfc7454778cdb0cb54d9fbaaf55ec59bc54c0578fdac5ac73014169c00'
site=json.loads((jp/f'configs/site_{code}.json').read_bytes())
summary=json.loads((base/'summary.json').read_bytes())
origin=datetime.fromisoformat(summary['start'])
hours=summary['hours']
assert hours==dict(A=8760,B=8784,C=72,D=72)[code]
with weather.open(encoding='utf-8-sig',newline='') as g:
    old={}
    for i,z in enumerate(csv.DictReader(g),2):
        assert datetime.fromisoformat(z['start'])==datetime.fromisoformat('2026-01-01T00:00:00+08:00')+timedelta(hours=i-2)
        old[z['start'][5:13]]=(i,z['start'],float(z['T_out_C']),float(z['solar_W_m2']))
assert len(old)==8760
wx=[]
with gzip.open(base/'weather.csv.gz','rt',encoding='utf-8-sig',newline='') as g:
    for i,z in enumerate(csv.DictReader(g)):
        d=origin+timedelta(hours=i)
        assert z['start']==d.isoformat() and z['end']==(d+timedelta(hours=1)).isoformat() and int(z['duration_s'])==3600
        assert all(z[k]==site[k] for k in ['site_id','facility_id','layout_version','timezone'])
        hh=z['start'][5:13]
        a=old.get(hh)
        if a is None:
            assert hh.startswith('02-29')
            a,b=old['02-28'+hh[5:]],old['03-01'+hh[5:]]
            assert z['rule']=='mean_feb28_mar01' and int(z['source_line2'])==b[0] and z['source_start2']==b[1]
            t,r=(a[2]+b[2])/2,(a[3]+b[3])/2
        else:
            assert z['rule']=='month_day_hour'
            t,r=a[2:]
        assert int(z['source_line'])==a[0] and z['source_start']==a[1]
        assert float(z['T_out_C'])==t and float(z['solar_W_m2'])==r
        wx.append(dict(T_out_C=t,solar_W_m2=r,source='synthetic_hourly_hold'))
assert len(wx)==hours
src=args.segments or base/'segments.csv.gz'
if (base/'seal.json').exists():assert hashlib.sha256(src.read_bytes()).hexdigest()==json.loads((base/'seal.json').read_bytes())['segments.csv.gz']
t0=time.monotonic()
state=f.initial(site,summary['start'])
all_kw='server shared it cooling loss aux center'.split()
ncheck='valid_s center_valid_s unmet_s out_band_s DX_s FC_s T0_C T1_C switches known_center_kWh known_cooling_kWh known_loss_kWh'.split()
sums={k:[] for k in all_kw}
counts=Counter()
st=summary['start']
mx=Counter()
minT=1e3;maxT=-1e3; worst=0
n=0
with gzip.open(src,'rt',encoding='utf-8-sig',newline='') as g:
    for i,z in enumerate(csv.DictReader(g)):
        dur=int(z['duration_s']); end=z['end']; h=int(z['weather_hour'])
        assert z['start']==st and datetime.fromisoformat(st)+timedelta(seconds=dur)==datetime.fromisoformat(end)
        assert (datetime.fromisoformat(st)-origin).total_seconds()//3600==h and (datetime.fromisoformat(end)-origin).total_seconds()<=(h+1)*3600
        assert state==json.loads(z['thermal_before'])
        next_state=json.loads(z['thermal_after'])
        for k in all_kw:sums[k].append(float(z[k+'_kW'])*dur/3600)
        server=float(z['server_kW'])
        for k in ['DX_s','FC_s','unmet_s','out_band_s','shortfall_kWh','switches']:counts[k]+=float(z[k])
        minT=min(minT,float(z['T_min_C']));maxT=max(maxT,float(z['T_max_C']))
        assert math.isclose(float(z['center_kW']),float(z['it_kW'])/site['eta_IT']+(float(z['cooling_kW'])+float(z['aux_kW']))/site['eta_nonIT'],abs_tol=1e-6)
        if (i%args.sample==args.residue if args.residue is not None else not i%args.sample or float(z['unmet_s'])>0 or int(z['switches'])):
            y=f.point(site,st,dur,server,wx[h],{},state)
            n+=1
            def check(m,key):
                d=abs(m[key]-float(z[key]))
                mx[key]=max(mx[key],d)
                assert math.isclose(m[key],float(z[key]),rel_tol=1e-9,abs_tol=1e-6),(i,st,key,m[key],z[key])
            for k in all_kw[1:]:check(y,k+'_kW')
            for k in ncheck:check(y,k)
            for k in ['T_min_C','T_max_C','heat_deficit_kWh','shortfall_kWh']:check(y['thermal'],k)
            assert y['next_state']==next_state,(i,st,'thermal')
            assert y['events']==json.loads(z['events']) and (y['mode_end'] or '')==z['mode_end']
            for seg in y['thermal']['segments']:
                if seg['short_kW']>1e-8:
                    assert seg['ramp_limited'] and not seg['thermal_short'] and not seg['cap_active']
                    counts['short_events']+=1
                    worst=max(worst,seg['short_kW'])
        state=next_state;st=end
        if i and not i%10000:print(code,i,n,round(time.monotonic()-t0,3),file=sys.stderr,flush=True)
assert st==summary['end']
e={k+'_kWh':math.fsum(q) for k,q in sums.items()}
for k,v in e.items(): assert math.isclose(v,summary[k],abs_tol=1e-6)
counts['silent_s']=hours*3600-counts['DX_s']-counts['FC_s']
print(json.dumps(dict(case=code,stride=args.sample,residue=args.residue,weather_checked=hours,segments=i+1,point_replays=n,state_connections=i+1,observed=dict(counts),
  min_C=minT,max_C=maxT,worst_short_kWth=worst,energies=e,max_abs_error=dict(mx),all_segments_replayed=n==i+1,
  scope='JP132 original facility.point without JP2 adapter, reads archived server powers, independent weather mapping'),indent=2))

