"""Independent S15 cross-check. Only reads source and reconstructed data. No imports from production modules."""
from pathlib import Path
from collections import defaultdict
import csv,io,hashlib,json,statistics as st,math,argparse,tarfile,bisect
import pyarrow.parquet as pq

ROOT=Path(__file__).resolve().parents[1]
OLD=ROOT.parent/'step1'
RAW=ROOT.parents[1]/'Node/step2/evidence/raw'
def read(file):
    with file.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def need(b,msg):
    if not b: raise AssertionError(msg)
def clipped(t,y,a,b,cumulative):
    times=[s-t[0] for s in t]
    dt=[v-u for u,v in zip(times,times[1:])]
    threshold=3*st.median(dt)
    end=int(b-a)
    ns=[0.]*end
    nj=[0.]*end
    for k,d in enumerate(dt):
        if d>threshold or t[k+1]<=a or t[k]>=a+end:continue
        for i in range(max(0,math.floor(t[k]-a)),min(end,math.ceil(t[k+1]-a))):
            l=max(a+i,t[k]);h=min(a+i+1,t[k+1])
            if h<=l:continue
            ns[i]+=h-l
            rate=(y[k+1]-y[k])/d
            if cumulative:
                joules=rate*(h-l)/1000
            else:
                joules=(h-l)*(y[k]+rate*((l-t[k])+(h-t[k]))/2)/1000
            nj[i]+=joules
    ok=[i for i in range(end) if ns[i]>=.95-1e-8]
    mu=sum(nj[i] for i in ok)/sum(ns[i] for i in ok)
    return len(ok),math.sqrt(sum(ns[i]*(nj[i]/ns[i]-mu)**2 for i in ok)/sum(ns[i] for i in ok))
def run(dest):
    errors=defaultdict(float)
    n=defaultdict(int)
    def compare(tag,raw,result,tol=1e-7):
        err=abs(float(raw)-float(result))
        need(err<=tol,(tag,raw,result,err))
        n[tag]+=1
        errors[tag]=max(errors[tag],err)
    def table(name):
        return read(dest/(name+'.csv'))
    index={r['attempt_id']:r['run_id'] for r in table('runs') if r['source_version_id']=='S15a'}
    windows={r['window_id']:r for r in table('time_energy')}
    ref={r['run_id']:r for r in table('points')}
    sec={r['window_id']:r for r in table('sensitivity') if r['rule_id']=='3x/0.95'}
    marks=defaultdict(list)
    for r in table('events'):
        marks[r['run_id']].append(r)
    q={}
    for z in table('bins'):
        if z['alignment']=='start' and z['scale_s']=='60' and z['representation'] in ('event','constant'):
            q.setdefault((z['window_id'],z['representation']),[]).append(z)
    oldids={r['run_id']:r for r in read(OLD/'boards/runs.csv')}
    need(set(oldids)==set(ref),'missing calls')
    original={}
    card={}
    idle=defaultdict(list)
    with tarfile.open(RAW/'A4_telemetry.tar.gz','r|gz') as stream:
        for f in stream:
            who=Path(f.name).parent.name
            if who not in index or not f.isfile():continue
            rid=index[who]
            if f.name.endswith('/meta.json'):
                meta=json.loads(stream.extractfile(f).read())
                levels=meta['marks']
                origin=levels[0]['t_epoch_s']
                bounds=[s['t_epoch_s']-origin for s in levels]
                local=sorted(marks[rid],key=lambda row:float(row['start_s']))
                card[rid]=meta['gpu_uuid']
                need(len(local)==len(levels)-1,'marker mismatch')
                for i,r in enumerate(local):
                    w=windows[r['window_id']]
                    dt=bounds[i+1]-bounds[i]
                    J=.001*(levels[i+1]['e_mj']-levels[i]['e_mj'])
                    compare('mark W',J/dt,w['mean_W'])
                    compare('mark J',J,3600000*float(w['valid_kWh']))
            elif f.name.endswith('/units.csv'):
                rr=csv.DictReader(io.StringIO(stream.extractfile(f).read().decode()))
                units=sum(int(l['units']) for l in rr if meta['t0_epoch_s']<float(l['t_epoch_s'])<=meta['t1_epoch_s'])
                original[rid]=(meta['window_s'],.001*(meta['e1_mj']-meta['e0_mj']),units)
            elif f.name.endswith('/samples_nvml.parquet'):
                d=pq.read_table(io.BytesIO(stream.extractfile(f).read()),columns=['t_epoch_s','energy_mj'],use_threads=False)
                t=[float(k)-origin for k in d[0].to_pylist()]
                e=d[1].to_pylist()
                if local[-1]['event_type']=='idle':
                    wid=local[-1]['window_id']
                    count,sd=clipped(t,e,bounds[-2],bounds[-1],True)
                    compare('idle second bins',count,sec[wid]['kept_1s'],0)
                    compare('idle SD W',sd,sec[wid]['bin_sd_W'])
                    idle['S15a'].append(sd)
                maxgap=3*st.median(v-u for u,v in zip(t,t[1:]))
                # Sweep raw intervals onto independent phase x minute intersections.
                for role in ('all','main'):
                    main=next(i for i,r in enumerate(local) if windows[r['window_id']]['primary']=='True')
                    a,b=(bounds[0],bounds[-1]) if role=='all' else (bounds[main],bounds[main+1])
                    raw=defaultdict(lambda:[0.,0.])
                    for i,(l,h) in enumerate(zip(t,t[1:])):
                        if h-l>maxgap or l>=b or h<=a:continue
                        left=max(a,l);right=min(b,h)
                        while left<right:
                            phase=bisect.bisect_right(bounds,left)-1
                            j=math.floor((left-a)/60)
                            cut=min(right,bounds[phase+1],a+(j+1)*60)
                            if cut<=left: break
                            obs=raw[j,phase]
                            obs[0]+=cut-left
                            obs[1]+=(e[i+1]-e[i])*.001*(cut-left)/(h-l)
                            left=cut
                    phases=sorted(set(j for i,j in raw))
                    total={j:sum(r[1] for (i,k),r in raw.items() if k==j)/sum(r[0] for (i,k),r in raw.items() if k==j) for j in phases}
                    avg=sum(v[1] for v in raw.values())/sum(v[0] for v in raw.values())
                    for rep in ('constant','event'):
                        for j,y in enumerate(q[rid+'-sample-'+role,rep]):
                            measured=sum(raw[j,k][1] for k in phases)
                            span=sum(raw[j,k][0] for k in phases)
                            calc=sum(raw[j,k][0]*(total[k] if rep=='event' else avg) for k in phases)
                            compare('bin coverage s',span,y['valid_s'])
                            compare('bin energy J',measured,float(y['actual_kWh'] or 0)*3600000)
                            compare('reconstruction J',calc,float(y['reconstructed_kWh'] or 0)*3600000)
                            need((y['kept']=='True')==((j+1)*60<=b-a and span>=57-1e-8),'unexpected minute mask')
    for i in table('inventory'):
        if i['family_id']!='S15b':continue
        rid=i['run_id']
        def bytes_at(p):
            return ((OLD if p.startswith('.runtime/') else RAW)/p).read_bytes()
        mf=json.loads(bytes_at(i['manifest']))
        card[rid]=mf['device']['uuid']
        src=bytes_at(i['trials'])
        need(hashlib.sha256(src).hexdigest()==mf['trials_sha256'],'mismatch trial bytes')
        elapsed=energy=units=0
        for line in src.splitlines():
            obj=json.loads(line)
            if 'train' not in obj['phases']:continue
            k=obj['trial']
            for phase in ('idle','train'):
                field=obj['phases'][phase]
                wid=rid+'-'+str(k).zfill(2)+'-'+('warmup_' if k==0 else '')+phase
                dt=field['t1']-field['t0']
                joules=(field['energy_mj_end']-field['energy_mj_start'])/1000
                compare('mark W',joules/dt,windows[wid]['mean_W'])
                compare('mark J',joules,float(windows[wid]['valid_kWh'])*3600000)
                if not k:continue
                if phase=='train':
                    elapsed+=dt;energy+=joules;units+=field['units']
                else:
                    ts,ps=zip(*obj['samples'])
                    count,sd=clipped(ts,ps,field['t0'],field['t1'],False)
                    compare('idle second bins',count,sec[wid]['kept_1s'],0)
                    compare('idle SD W',sd,sec[wid]['bin_sd_W'])
                    idle['S15b'].append(sd)
        original[rid]=(elapsed,energy,units)
    bycard=defaultdict(set)
    for rid,(dt,j,count) in original.items():
        p=ref[rid]
        bycard[card[rid]].add(p['hardware_id'])
        compare('point W',j/dt,p['mean_W'])
        compare('point s',dt,p['valid_s'])
        compare('point J/unit',j/count,p['J_per_unit'])
        compare('point count',count,p['work_units'],0)
    need(len(bycard)==100 and all(len(g)==1 for g in bycard.values()),'identity mismatch')
    need(len(original)==169 and n['mark W']==1504,'count')
    for row in table('pairs'):
        a,b=original[row['left']],original[row['right']]
        compare('paired power percent',100*(b[1]*a[0]/b[0]/a[1]-1),row['change_mean_W_pct'])
        if row['change_J_per_unit_pct']:
            compare('paired J percent',100*(b[1]*a[2]/b[2]/a[1]-1),row['change_J_per_unit_pct'])
    for row in table('closure'):
        compare('state residual',row['residual_W'],0)
    # Cross-check prior review against direct point recomputation, no use of prior review as a label.
    for r in read(ROOT/'Training_step2_kit/reference/13_cross_board_pairs.csv'):
        a,b=original[r['left']],original[r['right']]
        compare('prior ratio pct',100*(b[1]*a[2]/b[2]/a[1]-1),r['change_J_per_unit_pct'])
    for target in table('fingerprints'):
        need(hashlib.sha256((ROOT.parents[1]/target['path']).read_bytes()).hexdigest()==target['before']==target['after'],'upstream hash')
    return dict(status='PASS',checks=dict(n),max_abs_diff=dict(errors),tolerance='counts exact; continuous 1e-7 absolute after float reduction and CSV',median_idle_W={k:st.median(v) for k,v in idle.items()},limitations='internal closure only for state contributions; primary aligned minute bins audited for constant and event; no second physical meter')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',default='.')
    report=run(Path(p.parse_args().out)/'boards')
    print(json.dumps(report,indent=2))
