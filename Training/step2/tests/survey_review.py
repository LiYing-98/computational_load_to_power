"""Independent audit of raw measurements. No imports from research implementation."""
from pathlib import Path
import argparse,csv,io,zipfile,math,statistics,json,itertools,datetime,hashlib
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/'.runtime/survey'
OLD=ROOT.parent/'step1/.runtime/survey'
def records(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def data(k):return json.loads((CACHE/k).read_text(encoding='utf8'))
def verify():
    dif=[]
    def check(key,row,seconds,joules):
        dp=abs(float(row['mean_W'])-joules/seconds)
        ds=abs(seconds-float(row['valid_s']))
        assert dp<1e-6 and ds<1e-6,(key,dp,ds)
        dif.append([key,dp,ds,abs(float(row.get('energy_kWh') or row.get('observed_kWh'))-joules/3600000)])
    def integrate(points):
        delta=statistics.median(y[0]-x[0] for x,y in itertools.pairwise(points))
        accepted=[(b-a,(b-a)*(va+vb)*.5) for (a,va),(b,vb) in itertools.pairwise(points) if 0<b-a<=3*delta and min(va,vb)>=0]
        return math.fsum(x[0] for x in accepted),math.fsum(x[1] for x in accepted)
    traces={r['source_run_sha256']:r for r in records(OUT/'x04_runs.csv')}
    assert len(traces)==251
    for path in sorted(CACHE.glob('X04_bundle??')):
        for entry in data(path.name).values():
            key=hashlib.sha256(entry['run']['run_id'].encode()).hexdigest()
            if key not in traces:continue
            row=traces.pop(key)
            clocks={}
            for s in entry['samples']:
                if s['stage'] if 'stage' in s else False:raise ValueError('unexpected attributed phase')
                clocks.setdefault(s['time_relative_s'],[]).append(s['power_w'])
            assert all(len(v)==4 for v in clocks.values())
            sec,j=integrate(sorted((t,math.fsum(ps)) for t,ps in clocks.items()))
            check(row['run_id'],row,sec,j)
    assert len(traces)==0
    for row in records(OUT/'mit_windows.csv'):
        if int(row['gap_limit'])!=3:continue
        k=row['run_id']
        streams=[[],[]]
        with (OLD/k).open() as f:
            for v in csv.DictReader(f):
                streams[int(v['gpu_index'])].append((float(v['timestamp']),float(v['power_draw_W'])))
        thresholds=[3*statistics.median(z[0]-y[0] for y,z in itertools.pairwise(s)) for s in streams]
        a,b=streams;i=j=0;ss=[];ee=[]
        while i<len(a)-1 and j<len(b)-1:
            u,v=a[i],a[i+1];y,z=b[j],b[j+1]
            s=max(u[0],y[0]);e=min(v[0],z[0])
            if s<e and v[0]-u[0]<=thresholds[0] and z[0]-y[0]<=thresholds[1]:
                ss.append(e-s)
                watts=sum(x[1]+(((s-x[0])+(e-x[0]))/2)/(q[0]-x[0])*(q[1]-x[1]) for x,q in [(u,v),(y,z)])
                ee.append(watts*(e-s))
            if v[0]<=z[0]:i+=1
            if z[0]<=v[0]:j+=1
        check(k,row,math.fsum(ss),math.fsum(ee))
    snap=records(OUT/'x06_snapshots.csv')
    assert len(snap)==51
    for x in snap:
        k,n,p=x['locator'].split('|')
        cy=data(p)['batch_metadata']['primary']['cycles']
        nopt=sum(q['phases']['optimizer'][0]>=0 and q['phases']['optimizer'][1]<=5 for q in cy)
        assert int(x['optimizer_intervals_complete'])==nopt
        assert sum(bool(q['whole']) for q in cy)==int(x['whole_cycles'])
        assert np.load(CACHE/n,allow_pickle=False).item()==float(x['nvml_snapshot_W']) and not x['energy_kWh']
    series=records(OUT/'x09_runs.csv')
    raw=records(OUT/'x09_inventory.csv')
    assert len(raw)==95 and len(set(r['reference'] for r in raw))==len(series)
    z=zipfile.ZipFile(CACHE/'X09_zip')
    cases={}
    for r in series:
        if r['status']!='ok':continue
        group=(r['gpu_type'],r['task'])
        cases.setdefault(group,[]).append(r)
    for group,group_rows in cases.items():
        for r in [group_rows[0],min(group_rows,key=lambda v:float(v['coverage'])),max(group_rows,key=lambda v:float(v['mean_W']))]:
            if any(a[0]==r['run_id'] for a in dif):continue
            path=raw[int(r['member_index'])-1]['member']
            f=io.TextIOWrapper(z.open(path),encoding='latin1',newline='')
            points=[]
            for line in csv.DictReader(f):
                try:
                    if 'timestamp' in line:
                        ts=datetime.datetime.fromisoformat(line['timestamp'])
                        w=math.fsum(float(line[f'gpu{i}_power_W']) for i in range(8))
                    else:
                        ts=datetime.datetime.strptime(line['Date']+' '+line['Time'],'%d.%m.%Y %H:%M:%S.%f')
                        w=float(line['GPU Power [W]'])
                except (ValueError,TypeError):continue
                if not points:first=ts
                points.append(((ts-first).total_seconds(),w))
            check(r['run_id'],r,*integrate(points))
    for src in ('mit','x09'):
        bins={}
        for row in records(OUT/(src+'_bins.csv')):
            if row['kept']=='True':
                k=(row['window_id'],row['representation'],row['origin_s'],row['scale_s'])
                bins.setdefault(k,[]).append(row)
        for r in records(OUT/(src+'_simplification.csv')):
            key=(r['window_id'],r['representation'],r['origin_s'],r['scale_s'])
            part=[x for x in bins[key] if r['rule_id']=='native' or x['common900']=='True']
            from_E=math.fsum(abs(float(x['actual_kWh'])-float(x['reconstructed_kWh'])) for x in part)*3600000
            assert len(part)==int(r['bins_kept']) and abs(from_E/float(r['valid_s'])-float(r['weighted_mae_W']))<1e-7
    with io.StringIO(newline='') as f:
        cw=csv.writer(f,lineterminator='\n')
        cw.writerow(['run_id','absolute_W','absolute_s','absolute_kWh']);cw.writerows(dif)
        encoded_result=f.getvalue().encode('utf-8-sig')
        target=OUT/'independent.csv'
        if target.exists():
            assert encoded_result==target.read_bytes()
        else:
            target.write_bytes(encoded_result)
    print('Survey raw independent checks:',len(dif),'max_delta_W',max(x[1] for x in dif),'max_delta_s',max(x[2] for x in dif),'X06 snapshots',len(snap))
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',default='.')
    OUT=Path(parser.parse_args().out)/'survey'
    verify()
