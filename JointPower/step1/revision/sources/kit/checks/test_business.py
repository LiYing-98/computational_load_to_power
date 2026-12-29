"""Non-destructive example tests. Only the form of the annual schedule is verified."""
from check_business import check, table
from datetime import datetime,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import csv,json,shutil

def write(folder,name,rows):
    file=folder/(name+'.csv')
    with file.open(encoding='utf-8-sig') as f:cols=next(csv.reader(f))
    with file.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=cols)
        w.writeheader();w.writerows(rows)

def tests():
    src=Path(__file__).resolve().parents[1]/'fixtures'
    results=[check(src/s/'business') for s in ('mini_2h','continuous_72h')]
    def copy(tmp):return Path(shutil.copytree(src/'mini_2h'/'business',Path(tmp)/'sample'))
    neg=[]
    def bad(name,fn,action):
        with TemporaryDirectory() as tmp:
            q=copy(tmp)
            rows=table(q/(fn+'.csv'));action(rows);write(q,fn,rows)
            try:check(q)
            except ValueError as e:neg.append({'rejected':name,'reason':str(e).split()[0]})
            else:raise AssertionError(name)
    bad('rho mismatch','inference_load',lambda r:r[0].update(rho_exec='0.50'))
    bad('over commitment','inference_load',lambda r:r[0].update(rho_exec='1.1',rho_online_exec='0.9'))
    bad('not a number','inference_load',lambda r:r[0].update(rho_exec='NaN'))
    bad('missing service window','inference_load',lambda r:r.pop())
    bad('unknown host state','host_states',lambda r:r.pop())
    bad('duplicated inference slot','inference_slots',lambda r:r[1].update(slot='0'))
    bad('missing training slot','training_slots',lambda r:r.pop())
    bad('training and inference collide','training_slots',lambda r:r[0].update(host_id='I1'))
    bad('starts before submit','training_jobs',lambda r:r[0].update(submit=r[0]['end']))
    with TemporaryDirectory() as tmp:
        q=copy(tmp);f=q/'manifest.json'
        m=json.loads(f.read_text(encoding='utf-8-sig'))
        a='2026-01-01T00:00:00+08:00';b='2027-01-01T00:00:00+08:00'
        m.update(start=a,end=b,scenario_id='calendar_structural_no_jobs')
        f.write_text(json.dumps(m),encoding='utf8')
        groups=table(q/'inference_groups.csv')
        for row in groups:row.update(start=a,end=b)
        write(q,'inference_groups',groups)
        for name in ('training_slots','training_jobs'):write(q,name,[])
        hosts=table(q/'hosts.csv')
        write(q,'host_states',[dict(host_id=r['host_id'],start=a,end=b,source='test',
            state='inference' if r['host_id'].startswith('I') else 'off') for r in hosts])
        write(q,'inference_load',(dict(group_id=g['group_id'],start=(datetime.fromisoformat(a)+timedelta(hours=i)).isoformat(),
              duration_s=3600,rho_online_exec='0.273',rho_batch_exec='0.20',rho_exec='0.473') for g in groups for i in range(8760)))
        annual=check(q)
        if (annual['windows'],annual['rho_rows'],annual['jobs'])!=(35040,17520,0):raise AssertionError(annual)
        results.append(annual)
    print(json.dumps(dict(accepted=results,invalid=neg),indent=2))
if __name__=='__main__':tests()
