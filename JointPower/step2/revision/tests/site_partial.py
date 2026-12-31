"""Actual JP1.3.2 facility calls and REV accumulator. Only C's archived server
readings are reused in these lower-layer tests, as specified by the R4 contract."""
import csv,sys,gzip,json,hashlib,math
from datetime import datetime,timedelta
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from copy import deepcopy
N=Path(__file__).resolve().parents[1];sys.path.insert(0,str(N.parents[2]))
from JointPower.step2.revision.src import plant,windows,partial
from JointPower.step2.revision.src.bridge import save,read,sha
D=N/'audit/site/partial'
BASE=N.parent/'results/C/base'
CASES='control unknown_count zero_count mixed aux_zero aux_unknown thermal_prefix'.split()
def main():
    with gzip.open(BASE/'segments.csv.gz','rt',encoding='utf8') as f:
        src=csv.DictReader(f)
        rows=[next(src) for _ in range(4)]
    meta=read(BASE/'summary.json')
    B=SimpleNamespace(meta={k:meta[k] for k in ('scenario_id','business_version')})
    assert sha(BASE/'segments.csv.gz')==read(BASE/'seal.json')['segments.csv.gz']
    origin=rows[0]['start']; dt=datetime.fromisoformat(origin)
    for i,row in enumerate(rows):
        assert row['start']==(dt+timedelta(seconds=i*900)).isoformat() and int(row['duration_s'])==900
        assert float(row['server_kW'])==float(rows[0]['server_kW'])
    save(D/'basis.json',dict(scope='C/compat facility-only probes on OLD sealed C server, no GPU replay',
         server_digest=sha(BASE/'segments.csv.gz'),server=rows,config=sha(N/'configs/site_C.json'),
         script=sha(Path(__file__)),weather=plant.WEATHER_POLICY,dependencies=plant._f.ENTRIES))
    def timeline(case):
        n=8 if case in ('boundary','repaired','interrupted') else 4
        t=datetime.fromisoformat('2027-01-31T23:00:00+08:00') if n==8 else dt
        def iso(off):return (t+timedelta(seconds=off)).isoformat()
        raw=read(N/'configs/site_C.json')
        raw['spec']['start']=iso(0)
        d0=plant.normalize(raw,iso(0)); th=plant.initial(d0,iso(0))
        wx=plant.weather(d0,iso(0),iso(n*900))
        out=D/case;out.mkdir(exist_ok=True,parents=True)
        driver=[]; q=[]; quarter=Counter(); hour=Counter(); agg=Counter()
        schedule=sorted(set(range(0,n*900+1,900))|({3150,4050} if n==8 else set()))
        for i,(a,b) in enumerate(zip(schedule,schedule[1:])):
            u=a//900; frame=rows[u%4]
            active=deepcopy(raw)
            network=active['plan']['groups']['network'][0]
            if case in ('unknown_count','aux_zero') or case in ('disjoint','mixed') and u>=2 or case=='interrupted' and a==3150:
                network['count']=None
            elif case=='zero_count':network['count']=0
            if case=='aux_zero':
                active.update(aux_kW=0)
                active['spec']['room'].update(light_W_m2=0,other_sensible_kW=0)
            if case=='aux_unknown' or case=='disjoint' and u<2 or case=='boundary' and 2700<=a<4500:
                active.update(aux_kW=None)
            action={'control_mode':'B','cap_kW':.1} if case=='thermal_prefix' else {}
            s=plant.normalize(active,iso(0))
            pt=plant.bind(s,iso(0))
            if a==0:th=plant.initial(s,iso(0))
            if case=='repaired' and a==3150:
                # Restore only from a reliable, pre-fault state. Recalculate every later step.
                cp=read(D/'interrupted/3150.json')
                assert cp['state']==th and cp['quarter']==quarter and cp['sum']==agg
                th=cp['state']; quarter=Counter(cp['quarter']); hour=Counter(cp['hour']);agg=Counter(cp['sum'])
            before=th
            y=pt(s,iso(a),b-a,float(frame['server_kW']),wx[a//3600],action,th)
            th=y['next_state']
            r={'start':iso(a),'end':iso(b),'duration_s':b-a}
            for k in windows.COUNTS:
                z=int(frame[k])*(b-a)
                assert z%900==0
                r[k]=z//900
            for k in windows.COMP[:8]+windows.EXTRA:r[k+'_kW']=float(frame[k+'_kW'])
            for k in windows.COMP[8:]:r[k+'_kW']=y[k+'_kW']
            for k in windows.THERM:r[k]=y[k] if k in y else y['thermal'][k]
            partial.annotate(r,y)
            facts=windows.integrate(r)
            for acc in (quarter,hour,agg):acc.update(facts)
            driver.append(dict(active=active,before=before,weather=wx[a//3600],action=action,
                               receipt=y,after=th,event=r))
            if b%900==0:
                q.append(windows.window(iso(b-900),iso(b),quarter));quarter=Counter()
            if b%3600==0:hour=Counter()
            if b in (3150,4050):
                snap=dict(time=iso(b),quarter=quarter,hour=hour,sum=agg,state=th,can_continue=th is not None)
                save(out/f'{b}.json',snap)
                if th is not None:
                    restored=read(out/f'{b}.json')
                    assert restored==snap
                    th=restored['state'];quarter=Counter(restored['quarter']);hour=Counter(restored['hour']);agg=Counter(restored['sum'])
        save(out/'events.json.gz',driver)
        windows.generate(out,q,B,case)
    for name in [*CASES,'disjoint','boundary','interrupted','repaired']:
        timeline(name)
    # Read the actual window exports back. Do not regenerate any energy in this adapter.
    def extract(file):
        with file.open(encoding='utf8',newline='') as f:
            for row in csv.DictReader(f):
                yield dict(start=row['start'],duration_s=int(row['duration_s']),reason=row['reason'],
                    missing=row['missing'],**{k:float(row[k]) if row[k] else None for m in partial.METER
                        for k in (m+'_kWh','known_'+m+'_kWh',m+'_valid_s')})
    cases={k:dict(quarters=list(extract(D/k/'quarter.csv')),hour=next(extract(D/k/'hour.csv')),
                  refs={f:sha(D/k/f) for f in ('events.json.gz','quarter.csv','hour.csv')}) for k in CASES}
    save(N/'audit/partial_windows.json',dict(cases=cases))
    print('R4 actual facility',len(cases),sum(len(r['quarters'])+1 for r in cases.values()),'windows')
if __name__=='__main__':main()
