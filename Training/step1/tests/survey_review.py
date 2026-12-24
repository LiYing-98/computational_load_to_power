"""Independent checks of released study tables using read-only local inputs."""
from pathlib import Path
import csv, collections, math, statistics, hashlib, re
root=Path(__file__).resolve().parents[1]
out=root/'survey'
cache=root/'.runtime/survey'
def read(p):
    with p.open(encoding='utf-8-sig') as fd:
        yield from csv.DictReader(fd)
def table(name):return list(read(out/(name+'.csv')))
def verify():
    # Separate visual reading of arXiv 2603.16164v1 Table 4, pre-training rows.
    rrze={'H100':[9699.3,17982.3,24853.4,27705.3,29250.,30271.],
          'H200':[8914.9,14244.7,22285.7,28338.8,31586.8,34107.2],
          'MI300X':[9200.7,11138.8,13119.8,14858.6,16391.,16724.5,16843.3]}
    vs={(r['hardware'].split()[0],int(r['configured_cap_W'])):float(r['value']) for r in table('literature')}
    assert vs=={(gpu,cap):val for gpu,arr in rrze.items() for cap,val in zip([200,300,400,500,600,700,750],arr)}
    for cluster in ['seren','kalos']:
        obs=collections.Counter(r['type'] or 'unknown' for r in read(cache/('S07_trace_'+cluster)))
        for t in ('Pretrain','SFT'):
            assert obs[t]==sum(int(x['rows']) for x in table('acme') if x['task']==t and x['cluster']==cluster)
    m=table('mit_groups')
    for g in m:
        part=[r for r in table('mit_power') if r['device']=='GPU01' and r['model']==g['model']]
        assert len(part)==4 and statistics.median(float(r['mean_W']) for r in part)==float(g['median_W'])
    labels={x['id_job']:x['model'] for x in read(cache/'S05_d_labelled_jobids')}
    assert len(labels)==3430
    runs=table('runs')
    assert len(set(x['original_job_id'] for x in runs))==len(runs)==8
    assert set(x['original_job_id'] for x in runs).issubset({'j'+hashlib.sha256(x.encode()).hexdigest()[:16] for x in labels})
    for r in table('independent'):
        assert float(r['time_delta_s'])<1e-6 and float(r['power_delta_W'])<1e-7 and float(r['energy_delta_kWh'])<1e-9
    assert len(table('independent'))==8 and len(table('windows'))==24
    assert sum(int(x['train_gpu_positive']) for x in table('alibaba_groups'))==sum(int(x['training_positive_request']) for x in table('alibaba_training'))==157350
    assert len(table('rrze_directory'))==240
    for p in out.glob('*.csv'):
        assert not re.search(r'-r\d+-n\d+\.csv',p.read_text(encoding='utf-8-sig'))
    print('PASS. RRZE 19/19, Acme raw labels, MIT 8 jobs and 24 windows, Alibaba totals.')
if __name__=='__main__':verify()
