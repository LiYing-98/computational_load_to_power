"""Run with python3 -B checkpoint_audit.py /path/to/JointPower/step2.
Verifies checkpoint occupancy, elapsed job age and thermal continuity against the
archived training tables and both sides of each checkpoint. No model imports.
"""
import gzip, csv, json, sys
from pathlib import Path
from datetime import datetime as dt
from math import isclose
base = Path(sys.argv[1])
def sec(a,b):
    return int((dt.fromisoformat(b)-dt.fromisoformat(a)).total_seconds())
def read(p):
    return json.loads(p.read_bytes())
def audit(d):
    jobs=list(csv.DictReader(gzip.open(d/'training.csv.gz','rt')))
    checkpoints={c['time']:c for c in (read(p) for p in (d/'checkpoints').glob('*.json'))}
    scanned={}
    for tm,c in checkpoints.items():
        active={j['job_id']:j for j in jobs if j['start']<=tm<j['end']}
        assert set(c['running'])==set(active), (d,tm)
        for key,j in active.items():
            assert c['running'][key][:3]==[int(j['N']),sec(j['start'],tm),j['end']], (d,tm,key)
        assert c['counts']['train_gpu']==sum(int(j['N']) for j in active.values())
        assert c['counts']['training']==sum(int(j['nodes']) for j in active.values())
        assert c['thermal']['start']==tm
        scanned[tm]={'jobs':len(active),'age_s_max':max([v[1] for v in c['running'].values()],default=0),
                     'phase_us':c['thermal']['phase_us'],'quarter_s':c['quarter'].get('duration_s',0)}
    before=set();after=set();total=0;energy=0;quarter_s=0;quarter_energy=0
    with gzip.open(d/'segments.csv.gz','rt') as fp:
        for r in csv.DictReader(fp):
            a,b = r['start'],r['end']
            if a in checkpoints:
                after.add(a)
                assert checkpoints[a]['thermal']==json.loads(r['thermal_before']), (d,a)
            seconds=int(r['duration_s']);current=float(r['center_kW'])*seconds/3600
            total+=seconds;energy+=current
            quarter_s+=seconds;quarter_energy+=current
            if quarter_s==900:quarter_s=0;quarter_energy=0
            if b in checkpoints:
                before.add(b);c=checkpoints[b]
                assert c['thermal']==json.loads(r['thermal_after']), (d,b)
                assert c['cursor']==total==c['sums']['duration_s']
                assert isclose(c['sums']['center_kWh'],energy,rel_tol=1e-12,abs_tol=1e-9)
                assert c['quarter'].get('duration_s',0)==quarter_s
                assert isclose(c['quarter'].get('center_kWh',0),quarter_energy,abs_tol=1e-9)
    assert before==set(checkpoints)
    assert after==set(checkpoints)-{max(checkpoints)}
    starts=sorted(c['start'] for c in map(read,d.glob('timing_*.json')) if c['start'])
    return dict(checkpoints=len(scanned),checks_of_running_jobs=sum(v['jobs'] for v in scanned.values()),
                max_age_s=max(v['age_s_max'] for v in scanned.values()), restored={k:v for k,v in scanned.items() if checkpoints[k]['cursor'] in starts})
if __name__=='__main__':
    paths=sorted([s.parent for s in base.glob('results/*/*/summary.json')])+[base/'audit/state/resume']
    print(json.dumps({p.relative_to(base).as_posix():audit(p) for p in paths},indent=2))
