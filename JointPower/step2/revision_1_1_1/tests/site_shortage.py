"""R7.05. Reopen every positive B unmet segment through JP132 point, no annual cache.
python -B -X utf8 tests/site_shortage.py
python -B -X utf8 tests/site_shortage.py --reproduce audit/site/shortage/compat750/minimal.json
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
import csv,sys,gzip,json,argparse,hashlib
from datetime import datetime,timedelta
from pathlib import Path
from math import fsum,isclose
N=Path(__file__).resolve().parents[1];sys.path.insert(0,str(N.parents[2]))
from JointPower.step1.revision_1_3_2.src import facility as original
from JointPower.step2.revision_1_1_1.src import plant
TRACKS='compat750 compat750_resume stress_low750 stress_high750 rated rated_resume'.split()
def check(ok,name):
    if not ok:raise ValueError(name)
def load(p):return json.loads(p.read_bytes())
def save(p,z):
    raw=json.dumps(z,ensure_ascii=False,allow_nan=False,indent=None if p.suffix=='.gz' else 1).encode()
    stable111.atomic(p,gzip.compress(raw,mtime=0) if p.suffix=='.gz' else raw)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def plus(t,d):return (datetime.fromisoformat(t)+timedelta(seconds=d)).isoformat()
def compare(x,y,msg):
    check(isclose(x,y,abs_tol=1e-6,rel_tol=1e-9),msg+f' {x} versus {y}')
def table(p):
    with gzip.open(p,'rt',encoding='utf8',newline='') as f:yield from csv.DictReader(f)
def replay(x):
    y=original.point(**x['kwargs'])
    r=y['thermal']
    compare(y['unmet_s'],x['expected']['unmet_s'],'unmet_s')
    compare(r['shortfall_kWh'],x['expected']['shortfall_kWhth'],'shortfall')
    check(y['next_state']==x['expected']['next_state'],'state')
    return dict(start=y['start'],unmet_s=y['unmet_s'],shortfall_kWhth=r['shortfall_kWh'],status='PASS')
def audit(folder,out,legacy):
    summary=load(folder/'summary.json');seal=load(folder/'seal.json');bind=load(folder/'binding.json')
    if not legacy:
        receipt=load(folder/'complete.json')
        check(receipt['seal']==sha(folder/'seal.json') and receipt['run_id']==summary['run_id']==bind['lock']['id'],'seal')
        check(bind['site']==plant.site('B'),"unexpected station")
    for fn in ('summary.json','binding.json','segments.csv.gz','weather.csv.gz'):check(sha(folder/fn)==seal[fn],fn)
    site=bind['site'];origin=summary['start'];end=summary['end']
    meteo={x['start']:x for x in plant.weather(site,origin,end)}
    for w in table(folder/'weather.csv.gz'):
        check(all(float(w[k])==meteo[w['start']][k] for k in ('T_out_C','solar_W_m2')),'weather')
    pairs=[];rows=[];err={};cursor=origin;previous_power=None;count=0;fixture=None
    for r in table(folder/'segments.csv.gz'):
        count+=1;start=r['start'];d=int(r['duration_s']);power=float(r['server_kW'])
        check(cursor==start and r['end']==plus(start,d) and d>0,'clock '+start);cursor=r['end']
        if float(r['unmet_s'])>0:
            before=json.loads(r['thermal_before'])
            wx=meteo[start[:13]+':00:00+08:00']
            kwargs=dict(site=site,start=start,dt_s=d,server_kW=power,weather=wx,action={},state=before)
            y=original.point(**kwargs)
            check(y['complete'] and y['thermal_complete'] and y['duration_s']==d==y['center_valid_s'],'coverage')
            check(y['next_state']==json.loads(r['thermal_after']) and y['events']==json.loads(r['events']),'thermal state/events')
            for k in 'it_kW shared_kW cooling_kW loss_kW aux_kW center_kW out_band_s unmet_s DX_s FC_s T0_C T1_C switches'.split():
                val=float(r[k])
                if k in ('out_band_s','unmet_s','DX_s','FC_s','switches'):check(val==y[k],k)
                else:compare(val,y[k],k)
                gap=abs(val-y[k])
                if k not in err or gap>err[k]['abs']:err[k]=dict(abs=gap,start=start)
            pairs.append(dict(before=before,weather=wx,reply=y))
            if fixture is None:
                fixture=dict(source=seal['segments.csv.gz'],kwargs=kwargs,versions=original.VERSIONS,
                    expected=dict(unmet_s=y['unmet_s'],shortfall_kWhth=y['thermal']['shortfall_kWh'],next_state=y['next_state']))
            for seg in y['thermal']['segments']:
                if seg['short_kW']>0:
                    rows.append(dict(start=plus(start,seg['start_s']),event_start=start,duration_s=seg['duration_s'],
                        previous_server_kW=previous_power,server_kW=power,initial_phase_us=before['phase_us'],
                        initial_budget_kWth=before['remaining_kW'],initial_Q_prev_kWth=before['Q_prev_kW'],
                        remaining_step_s=site['spec']['control']['dt_s']-before['phase_us']/1e6,
                        ramp_kWth_s=site['spec']['control']['ramp_kWth_s'],
                        request_kWth=seg['Q_req_kW'],delivered_kWth=seg['Q_act_kW'],
                        short_kWth=seg['short_kW'],short_kWhth=seg['short_kW']*seg['duration_s']/3600,
                        ramp_limited=seg['ramp_limited'],thermal_short=seg['thermal_short'],cap_active=seg['cap_active'],
                        DX_max_kWth=seg['Q_DX_max_kW'],FC_max_kWth=seg['Q_FC_max_kW'],mode=seg['mode'],reason=seg['reason'],
                        T0_C=seg['T0_C'],T1_C=seg['T1_C']))
        previous_power=power
    check(cursor==end,'end')
    seconds=fsum(r['duration_s'] for r in rows);energy=fsum(r['short_kWhth'] for r in rows)
    check(seconds==summary['unmet_s'],'unmet seconds');compare(energy,summary['shortfall_kWh'],'shortfall energy')
    status=dict(code='B',run=folder.name,source=seal['segments.csv.gz'],run_id=summary.get('run_id'),
                scope='legacy control' if legacy else 'revision B replay',segments=count,replayed=len(pairs),
                substeps=len(rows),unmet_s=seconds,shortfall_kWhth=energy,out_band_s=summary['out_band_s'],
                maximum=max(rows,key=lambda r:r['short_kWth']) if rows else None,
                first=rows[0] if rows else None,errors=err,status='PASS')
    for key in ('ramp_limited','thermal_short','cap_active'):
        status[key+'_within_unmet_s']=fsum(z['duration_s'] for z in rows if z[key])
    out.mkdir(exist_ok=True,parents=True)
    if rows:
        with (out/'episodes.csv').open('w',encoding='utf8',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
        save(out/'receipts.json.gz',pairs)
        save(out/'minimal.json',fixture)
        status['reproducer']=replay(load(out/'minimal.json'))
        status['files']={f:sha(out/f) for f in ['episodes.csv','receipts.json.gz','minimal.json']}
    save(out/'summary.json',status)
    print(folder.name,count,len(rows),seconds,energy,flush=True)
    return status
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--reproduce',type=Path)
    parser.add_argument('--legacy-test',action='store_true')
    args=parser.parse_args()
    if args.reproduce:print(json.dumps(replay(load(args.reproduce))))
    elif args.legacy_test:audit(N.parent/'results/B/base',N/'audit/site/historical_B',True)
    else:
        out=N/'audit/site/shortage'
        checks=[audit(N/'results/B'/k,out/k,False) for k in TRACKS]
        check(len(set(x['run_id'] for x in checks))==len(TRACKS),'duplicated run')
        save(out/'summary.json',dict(status='PASS',runs=checks,script=sha(Path(__file__))))

