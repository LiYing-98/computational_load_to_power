"""Independent S15 stage closure. Only writes <out>/reproducibility/board_sums.csv."""
from collections import defaultdict
from pathlib import Path
import argparse
import csv
import hashlib
import json
import math
import tarfile

BASE = Path(__file__).resolve().parents[1]
RAW = BASE.parents[1]/'Node/step2/evidence/raw'


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def read(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def run(out):
    out = Path(out).resolve()
    dest = (out/'reproducibility/board_sums.csv').resolve()
    check(dest.is_relative_to(BASE), 'output must be in Training/step2')
    data = out/'boards' if (out/'boards/points.csv').exists() else BASE/'boards'
    jobs = read(data/'inventory.csv')
    archive_keys = {r['archive_key']:r for r in jobs if r['family_id']=='S15a'}
    truth = {}
    with tarfile.open(RAW/'A4_telemetry.tar.gz', 'r|gz') as tar:
        for entry in tar:
            path = Path(entry.name)
            if path.name != 'meta.json' or path.parent.name not in archive_keys:
                continue
            r = archive_keys[path.parent.name]
            body = tar.extractfile(entry).read()
            check(hashlib.sha256(body).hexdigest()==r['meta_sha256'], 'metadata drift')
            marks = json.loads(body)['marks']
            truth[r['run_id']] = (marks[-1]['e_mj']-marks[0]['e_mj'])/1000
    check(len(truth)==123, 'missing metadata')
    for r in jobs:
        if r['family_id']!='S15b':
            continue
        p = r['trials']
        body = ((BASE.parent/'step1' if p.startswith('.runtime/') else RAW)/p).read_bytes()
        check(hashlib.sha256(body).hexdigest()==r['trial_sha256'], 'trial drift')
        phases = [trial['phases'][phase] for trial in map(json.loads,body.splitlines())
                  if 'train' in trial['phases'] for phase in ('idle','train')]
        check(len(phases)==22, 'trial count')
        truth[r['run_id']] = sum(x['energy_mj_end']-x['energy_mj_start'] for x in phases)/1000
    grouped = defaultdict(list)
    for r in read(data/'time_energy.csv'):
        grouped[r['run_id']].append(r)
    runs = {r['run_id']:r for r in read(data/'runs.csv')}
    result = []
    for row in read(data/'points.csv'):
        rid = row['run_id']
        stages = grouped[rid]
        total = math.fsum(float(x['valid_kWh']) for x in stages)*3600000
        main = float(row['energy_kWh'])*3600000
        other = math.fsum(float(x['valid_kWh']) for x in stages if x['primary']=='False')*3600000
        span = float(runs[rid]['span_s'])
        measured = math.fsum(float(x['valid_s']) for x in stages)
        resid = total-main-other
        diff = total-truth[rid]
        is_a = row['source_version_id']=='S15a'
        check(max(abs(resid),abs(diff))<1e-7, 'energy closure')
        check(span+1e-7>=measured and (not is_a or abs(span-measured)<1e-7), 'time closure')
        output = dict(run_id=rid,source_version_id=row['source_version_id'],hardware_id=row['hardware_id'],
                      study=row['study'],phase=row['phase'],workload=row['workload'],marked_windows=len(stages),
                      span_s=span,measured_s=measured,unmeasured_s=0 if is_a else span-measured,
                      main_s=row['valid_s'],nonmain_s=measured-float(row['valid_s']),main_J=main,nonmain_J=other,
                      total_marked_J=total,sum_residual_J=resid,raw_counter_J=truth[rid],raw_residual_J=diff,
                      raw_basis='outer counter' if is_a else 'disjoint counter phases',
                      external_meter='absent',full_job='unavailable')
        for phase in ('pre_setup','setup','warmup','save','idle','load','warmup_idle','warmup_train'):
            selected=[x for x in stages if x['phase']==phase]
            output[phase+'_s'] = math.fsum(float(x['valid_s']) for x in selected) if selected else None
            output[phase+'_J'] = math.fsum(float(x['valid_kWh']) for x in selected)*3600000 if selected else None
        result.append(output)
    check(len(result)==len(truth)==169 and sum(x['marked_windows'] for x in result)==1504, 'scope')
    dest.parent.mkdir(parents=True,exist_ok=True)
    with dest.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=result[0].keys(),lineterminator='\n')
        w.writeheader()
        w.writerows(result)
    print('PASS',len(result),'calls, maximum raw residual in J',max(abs(x['raw_residual_J']) for x in result))


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',default='.')
    run(parser.parse_args().out)
