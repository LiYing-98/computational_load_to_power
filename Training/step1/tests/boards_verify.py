"""Independent S15 reconstruction. Does not import boards.py or use any upstream script."""
import argparse
import csv
import io
import json
import statistics
import tarfile
from collections import defaultdict, Counter
from hashlib import sha256
from pathlib import Path
import pyarrow.parquet as pq

HERE=Path(__file__).resolve().parents[1]
RAW=HERE.parents[1]/'Node/step2/evidence/raw'

def check(value,label):
    if not value:
        raise AssertionError(label)

def rawfile(name):
    return (HERE if name.startswith('.runtime/') else RAW)/name

def read(folder,name):
    with (folder/(name+'.csv')).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))

def verify(folder):
    errors=defaultdict(float)
    counts=Counter()
    def compare(label,a,b,limit=1e-8):
        gap=abs(float(a)-float(b))
        check(gap<=limit,label+': '+str(gap))
        errors[label]=max(errors[label],gap)
        counts[label]+=1
    runs=read(folder,'runs')
    plot=read(folder,'plot')
    observations=read(folder,'windows')
    inventory=read(folder,'inventory')
    linked={r['attempt_id']:r for r in runs if r['family_id']=='S15a'}
    trial_index=[i for i in inventory if i['family_id']=='S15b' and i['status']=='training']
    actual={}
    meters={}
    checkpoints=defaultdict(list)
    boards=set()
    second_bins=defaultdict(list)
    bins=read(folder,'bins_1s')
    for b in bins:
        if b['phase']=='core':
            second_bins[b['run_id']].append(b)
    with tarfile.open(RAW/'A4_telemetry.tar.gz','r|gz') as t:
        keys={}
        data={}
        for m in t:
            if not m.isfile():
                continue
            key=Path(m.name).parent.name
            if key in linked:
                if m.name.endswith('/meta.json'):
                    keys[key]=m.name[:-9]
                if m.name.endswith(('/meta.json','/units.csv','/samples_nvml.parquet')):
                    data[m.name]=t.extractfile(m).read()
        check(len(keys)==len(linked),'unmatched training metadata')
        for key,base in keys.items():
            meta=json.loads(data[base+'meta.json'])
            boards.add(meta['gpu_uuid'])
            run_id=linked[key]['run_id']
            mk={k['name']:(k['t_epoch_s'],k['e_mj']) for k in meta['marks']}
            schema={'core':('pre_setup','setup','warmup','core'),'save':('pre_setup','setup','warmup','steady','save','idle'),
                    'resume':('load','resume')}[meta.get('e10_phase','core')]
            edges=list(mk.values())
            for phase,((a,x),(b,y)) in zip(schema,zip(edges,edges[1:])):
                meters[run_id+'-'+phase]=(b-a,(y-x)*.001)
            sec=meta['t1_epoch_s']-meta['t0_epoch_s']
            J=(meta['e1_mj']-meta['e0_mj'])*.001
            u=csv.DictReader(io.StringIO(data[base+'units.csv'].decode()))
            total=sum(int(x['units']) for x in u if meta['t0_epoch_s']<float(x['t_epoch_s'])<=meta['t1_epoch_s'])
            actual[run_id]=(sec,J,total)
            if meta.get('experiment')=='E10':
                k=meta['run_key'].split('_',1)[1]
                checkpoints[k].append(run_id)
            if run_id in second_bins:
                # Direct overlap for each sampled interval with whole-second bins.
                table=pq.read_table(io.BytesIO(data[base+'samples_nvml.parquet']),
                                    columns=['t_epoch_s','energy_mj'],use_threads=False)
                ts=table['t_epoch_s'].to_pylist()
                en=table['energy_mj'].to_pylist()
                gaps=[v-u for u,v in zip(ts,ts[1:])]
                maxgap=3*statistics.median(gaps)
                nr=int(sec)
                elapsed=[0.0]*nr
                swept=[0.0]*nr
                for i,dt in enumerate(gaps):
                    if dt>maxgap:
                        continue
                    a=ts[i]-meta['t0_epoch_s']
                    b=ts[i+1]-meta['t0_epoch_s']
                    for j in range(max(0,int(a)),min(nr,int(b)+1)):
                        overlap=max(0,min(j+1,b)-max(j,a))
                        elapsed[j]+=overlap
                        swept[j]+=(en[i+1]-en[i])*overlap/(1000*dt)
                check(len(second_bins[run_id])==nr,'bin count')
                for i,rec in enumerate(second_bins[run_id]):
                    compare('coverage_s',elapsed[i],rec['coverage'])
                    if elapsed[i]>=.95:
                        compare('one_second_W',swept[i]/elapsed[i],rec['W'])
                    else:
                        check(not rec['W'],'partial bin leakage')
    join={frozenset((r['save_leg'],r['resume_leg'])) for r in read(folder,'pause_links')}
    check(join=={frozenset(x) for x in checkpoints.values()},'checkpoint pairing')
    seen=set()
    for i in trial_index:
        mf=rawfile(i['manifest']).read_bytes()
        check(sha256(mf).hexdigest()==i['meta_sha256'],'manifest hash')
        js=json.loads(mf)
        boards.add(js['device']['uuid'])
        source=rawfile(i['trials']).read_bytes()
        h=sha256(source).hexdigest()
        check(h==js['trials_sha256'] and h not in seen,'duplicate or incorrect trial file')
        seen.add(h)
        train_secs=0
        energy=0
        units=0
        rid=i['run_id']
        for payload in source.splitlines():
            obj=json.loads(payload)
            if 'train' not in obj['phases']:
                continue
            for phase,q in obj['phases'].items():
                sec=q['t1']-q['t0']
                mj=q['energy_mj_end']-q['energy_mj_start']
                key=rid+'-'+str(obj['trial']).zfill(2)+'-'+('warmup_' if obj['trial']==0 else '')+phase
                meters[key]=(sec,mj*.001)
                if phase=='train' and obj['trial']>0:
                    train_secs+=sec
                    energy+=mj
                    units+=q['units']
        check(units==1500,'official loop count')
        actual[rid]=(train_secs,energy*.001,units)
    check(len(boards)==len(read(folder,'hardware')),'board ID count')
    check(len(meters)==len(observations)==len(set(w['window_id'] for w in observations)),'window count')
    check(len(runs)==len(actual)==len(plot)==len({r['run_id'] for r in plot}),'run keys')
    for w in observations:
        sec,J=meters[w['window_id']]
        compare('window_s',sec,w['valid_s'])
        compare('window_J',J,float(w['energy_kWh'])*3600000)
        compare('window_W',J/sec,w['mean_W'])
    for p in plot:
        sec,J,units=actual[p['run_id']]
        compare('native_work_units',units,p['work_units'],0)
        compare('job_s',sec,p['valid_s'])
        compare('job_J',J,float(p['energy_kWh'])*3600000)
        compare('job_W',J/sec,p['mean_W'])
        compare('unit_J',J/units,p['J_per_unit'])
    for row in read(folder,'power_stats'):
        group=[actual[p['run_id']] for p in plot if p['config_id']==row['group_key']]
        est=statistics.mean(J/s for s,J,_ in group) if row['weighting']=='equal job' else sum(g[1] for g in group)/sum(g[0] for g in group)
        compare('weighted_W',est,row['mean_W'])
    for row in read(folder,'contrasts'):
        s0,j0,u0=actual[row['left_ref']]
        s1,j1,u1=actual[row['right_ref']]
        compare('delta_W',j1/s1-j0/s0,row['delta_W'])
        if row['comparability']=='joint changes':
            check(not row['delta_s'] and not row['delta_kWh'],'invalid comparison')
        else:
            if row['comparability']=='native unit only':
                s0,j0,s1,j1=s0/u0,j0/u0,s1/u1,j1/u1
            compare('delta_s',s1-s0,row['delta_s'])
            compare('delta_J',j1-j0,float(row['delta_kWh'])*3600000)
            compare('relative_E_pct',100*(j1-j0)/j0,row['rel_E_pct'])
    return dict(status='PASS',method='separate archive, segment, direct overlap and trial parsing',
                counts=dict(counts),max_abs_error=dict(errors),boards=len(boards),jobs=len({r['original_job_id'] for r in runs}),
                matched_pause_chains=len(join),tolerance='1e-8 absolute in specified units (CSV rounding and summation order); exact counts')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=Path('.'))
    print(json.dumps(verify(p.parse_args().out/'boards'),indent=2))
