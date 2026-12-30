"""A07. Generate predictions without loading the external comparison data."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from ..src import train

SIZES = (1, 3, 4, 5, 6, 8, 12, 16, 24, 32, 40, 48, 56, 64, 65, 128, 1024)
REF = dict(gpu_model='H100', gpu_tdp_W=700, cpu_model='EPYC9554', cpu_tdps_W=[360, 360])
NEW = dict(gpu_model='Scenario-980', gpu_tdp_W=980, cpu_model='Scenario-300', cpu_tdps_W=[300])
BASIS = 'S01 mixed task scenario or explicit arithmetic fixture, no field validation'
# The source and target TDPs are specified synthetic settings, not a field survey.
RATIO = dict(source_cpu_tdps_W=[360, 360], source_gpu_tdp_W=700)


def sample(name, n, width, *, template='B0', machine=None, **policy):
    hosts = {f'H{i:03d}': dict(cards=width, **(machine or REF)) for i in range(math.ceil(n/width))}
    slots = [[h, k] for h in hosts for k in range(width)][:n]
    job = dict(job_id=name, template=template, N=n, slots=slots, basis=BASIS, duration_s=900, **policy)
    return dict(job=job, hosts=hosts)


def scenarios():
    for kind, counts in [('SD', [1, 2, 4, 8, 16]), ('LoRA', [2, 4, 8, 16])]:
        for m in counts:
            yield 'native', sample(f'{kind}-{m:02d}', 4*m, 4, template=kind,
                                   machine=dict(REF, platform=train.PLATFORM))
    for kind in ('B0', 'SD', 'LoRA'):
        for n in SIZES:
            yield 'band', sample(f'grid-{kind}-{n}', n, 8, template=kind)
    for n in (3, 5, 6, 24):
        for width in (4, 8):
            yield 'layout', sample(f'layout-{n}-{width}', n, width)
    for gpu in ('keep', 'ratio'):
        for cpu in ('keep', 'ratio'):
            yield 'shift', sample(gpu+'-'+cpu, 24, 8, machine=NEW, gpu_policy=gpu, cpu_policy=cpu, **RATIO)
    for name, hw in [
        ('gpu_only', dict(REF, gpu_model=NEW['gpu_model'], gpu_tdp_W=980)),
        ('cpu_only', dict(REF, cpu_model=NEW['cpu_model'], cpu_tdps_W=[300])),
        ('equal_ratio', REF),
        ('cap', dict(NEW, limit_W=[650, None, 640, 610])),
        ('missing_gpu_target', dict(NEW, gpu_tdp_W=None, limit_W=650)),
        ('missing_cpu_target', dict(NEW, cpu_tdps_W=[None])),
    ]:
        yield 'shift', sample(name, 4, 4, machine=hw, gpu_policy='ratio', cpu_policy='ratio', **RATIO)
    yield 'shift', sample('missing_sources', 4, 4, gpu_policy='ratio', cpu_policy='ratio')
    yield 'shift', sample('missing_limit', 4, 4, machine=dict(NEW, gpu_tdp_W=None))
    yield 'shift', sample('direct', 6, 8, template='other_task', machine=dict(NEW, limit_W=650),
                          gpu_policy='direct', card_W=680, cpu_policy='direct', Cp_W=180)
    yield 'shift', sample('user_gpu', 3, 4, template='other_task', gpu_policy='direct', card_W=500)
    yield 'shift', sample('mapped', 4, 4, template='SD', business='custom_image_task',
                          machine=dict(REF, platform=train.PLATFORM))
    yield 'shift', sample('changed_limits', 4, 4, template='SD',
                          machine=dict(REF, platform=train.PLATFORM, limit_W=[600, 610, 650, 700]))


def invalid():
    for name, field, value in [
        ('no_cards', 'N', 0), ('negative', 'N', -1), ('fraction', 'N', 3.5), ('bool', 'N', True),
        ('placement', 'N', 3), ('duplicate', 'slots', [['H000', 0]]*4),
        ('wrong_host', 'slots', [['H001', k] for k in range(4)]),
        ('out_of_range', 'slots', [['H000', k+1] for k in range(4)]), ('no_mapping', 'template', 'new'),
        ('unjustified', 'basis', ''), ('direct_missing', 'gpu_policy', 'direct'),
        ('dual_input', 'card_W', 550), ('source_gpu', 'source_gpu_tdp_W', 0),
        ('source_cpu', 'source_cpu_tdps_W', [0, 0]), ('contradict', 'business', 'LoRA'),
        ('unexpected_cfg', 'configuration', 'SD-01')
    ]:
        x = sample(name, 4, 4)
        x['job'][field] = value
        yield x
    for name, field, value in [
        ('ambiguous', 'cpu_model', ['EPYC9554', 'EPYC9654']), ('wrong_size', 'limit_W', [500]),
        ('bad_limit', 'limit_W', -1), ('invalid_TDP', 'cpu_tdps_W', [360,-1]),
        ('bad_platform', 'platform', train.PLATFORM)
    ]:
        yield sample(name, 4, 4, machine=dict(NEW, **{field: value}))


def write_csv(path, data):
    with path.open('w', newline='', encoding='utf8') as f:
        w = csv.DictWriter(f, fieldnames=list(data[0]))
        w.writeheader()
        w.writerows(data)


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf8')


def components(group, x, y):
    # All experiments are conditional on an explicitly filled physical inventory.
    # 60 W and 150 W are sensitivity inputs for bare cards and Rp, not model parameters.
    m = len(y['hosts'])
    h = x['job']['duration_s']/3600
    g = y['job_gpu_W']
    cp = [v['Cp_W'] for v in y['hosts'].values()]
    cp = math.fsum(cp) if None not in cp else None
    bare = sum(t['cards'] for t in x['hosts'].values()) - y['N']
    capped = [c['capped'] for v in y['hosts'].values() for c in v['cards']]
    return dict(case=y['job_id'], group=group, route=y['route'], template=y['template'], method=y['method'],
                job_cards=y['N'], hosts=m, bare=bare, card_h=y['N']*h, host_h=m*h, bare_h=bare*h,
                active_kWh=g*h/1000 if g is not None else None, Cp_kWh=cp*h/1000 if cp is not None else None,
                idle_fixture_kWh=bare*60*h/1000, Rp_fixture_kWh=m*150*h/1000,
                host_fixture_kWh=(g+cp+bare*60+m*150)*h/1000 if None not in (g,cp) else None,
                capped_cards=capped.count(True), ratio='ratio' in (y['gpu_policy'], y['cpu_policy']),
                migrated=any(v['gpu_model'] != REF['gpu_model'] or v['cpu_model'] != REF['cpu_model']
                             for v in y['hosts'].values()))


def statistics(rows):
    result = []
    for label in ['exact','below','above','interpolation','direct','migrated','ratio','capped_cards']:
        z = [r for r in rows if (r[label] if label in r else r['method'] == label)]
        g = [r['active_kWh'] for r in z]
        result.append(dict(label=label, jobs=len(z), card_h=sum(r['card_h'] for r in z),
                           host_h=sum(r['host_h'] for r in z), unknown_jobs=g.count(None),
                           known_GPU_kWh=math.fsum(v for v in g if v is not None),
                           GPU_kWh=None if None in g else math.fsum(g)))
    return result


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    pins = {k: hashlib.sha256((train.ROOT/k).read_bytes()).hexdigest() for k in train.PINS}
    if pins != train.PINS:
        raise ValueError('Training provenance changed')
    write_json(out/'sources.json', dict(sha256=pins, parameters=train.BANDS, cpu=train.CPU,
                                        program='Step7/revision-1', source='Step7/eb61b7c2'))
    native, bands, rows, rejections, segments = [], [], [], [], []
    with (out/'calls.jsonl').open('w', encoding='utf8') as log:
        for group, x in scenarios():
            y = train.predict(**x)
            segments.append(dict(training=[y], duration_s=x['job']['duration_s']))
            log.write(json.dumps(dict(group=group, inputs=x, receipt=y), ensure_ascii=False,
                                 allow_nan=False, separators=(',', ':'))+'\n')
            rows.append(components(group, x, y))
            if group == 'native':
                z = y['native']
                s = z['segments'][0]
                native.append(dict(configuration=z['configuration'], job_nodes=s['hosts_per_job'],
                                   total_cards=y['N'], card_W=s['raw_card_W'], G_W=s['raw_G_W'],
                                   Cp_W=s['Cp_W'], K_W=s['raw_K_W'], g_id=z['model_ids'][0],
                                   cp_id=z['model_ids'][1], restriction=z['restriction']))
            if group == 'band':
                bands.append(dict(template=y['template'],job_cards=y['N'],lower_cards=y['lower_cards'],
                                  upper_cards=y['upper_cards'],method=y['method'],card_W=y['card_W'],
                                  job_gpu_W=y['job_gpu_W']))
    for x in invalid():
        try:
            train.predict(**x)
        except ValueError as exc:
            rejections.append(dict(inputs=x, reason=str(exc)))
        else:
            raise ValueError('accepted invalid job: '+x['job']['job_id'])
    write_json(out/'rejections.json', rejections)
    gpu = train.transfer('ratio', 500, 980, 700, None, 'gpu')[0]
    cpu = train.transfer('ratio', 240, 300, 2*200, None, 'cpu')[0]
    write_json(out/'arithmetic.json', dict(synthetic=True, GPU_W=gpu, capped_W=min(gpu,650), Cp_W=cpu))
    write_csv(out/'training_actual.csv', bands)
    write_csv(out/'native_actual.csv', native)
    write_csv(out/'components.csv', rows)
    write_csv(out/'statistics.csv', statistics(rows))
    compact = [dict(train_facts=train.facts(seg), duration_s=seg['duration_s']) for seg in segments]
    summary = train.summarize(segments)
    if train.summarize(compact) != summary:
        raise ValueError('compact vs full training summary')
    write_json(out/'card_statistics.json', dict(samples=summary,
               no_jobs=train.summarize([dict(training=[], duration_s=900)])))
    print(json.dumps(dict(Step7_calls=len(native), extension_calls=len(rows)-len(native),
                          unique_job_inputs=len({x['case'] for x in rows}), reused=0,
                          rejections=len(rejections), arithmetic_fixtures=1)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', required=True, type=Path)
    run(parser.parse_args().out/'evidence/train')

