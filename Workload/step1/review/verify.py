"""Read-only audit of published Step1 files. Does not need the private input bundle."""
import csv
import hashlib
import json
from collections import Counter
from decimal import Decimal as D, getcontext
from pathlib import Path

getcontext().prec = 52
ROOT = Path(__file__).resolve().parents[1]


def check(ok, label):
    if not ok:
        raise ValueError(label)


def rows(name):
    with (ROOT / name).open(encoding='utf-8-sig', newline='') as f:
        yield from csv.DictReader(f)


def verify_files():
    names = set()
    for r in rows('review/files.csv'):
        name = r['path']
        f = ROOT / name
        check(f.resolve().is_relative_to(ROOT) and not f.is_symlink() and name not in names, name)
        check(f.stat().st_size == int(r['bytes']), name)
        check(hashlib.sha256(f.read_bytes()).hexdigest() == r['sha256'], name)
        names.add(name)
    check(len(names) > 100, 'incomplete release')
    print('Manifest OK:', len(names), 'files')


def verify_training():
    base = 'results/training/'
    history = {}
    seconds = 0
    ids = set()
    for r in rows(base + 'history/jobs.csv'):
        key = r['library_index']
        check(key not in history and r['job_id'] not in ids, key)
        g, t = int(r['gpu_num']), int(r['runtime_s'])
        check(g == 8*int(r['node_num']) and t > 0 and g*t == int(r['gpu_s']), key)
        seconds += g*t
        ids.add(r['job_id'])
        history[key] = r
    q = json.loads((ROOT / (base+'history/quality.json')).read_text(encoding='utf-8-sig'))
    check(len(ids) == q['jobs'] == 3775 and seconds == q['gpu_s'] == 13415929312, 'history totals')
    for d in rows(base + 'sampling/period_decisions.csv'):
        count = total = 0
        for r in rows(base+'sampling/submissions_'+d['period_key']+'.csv'):
            item = history[r['library_index']]
            check(all(r[k] == item[k] for k in ['node_num', 'gpu_num', 'runtime_s', 'state'])
                  and item['job_id'] == r['source_job_id'], r['generated_id'])
            count += 1
            total += int(r['node_num'])*int(r['runtime_s'])
        check(count == int(d['retained']) and total == int(d['total_node_s']), d['period_key'])
        print('Submissions OK:', d['period_key'], count, 'jobs')


def verify_inference():
    dist = {(r['scenario'],r['series']): r for r in rows('results/proposed/distributions.csv')}
    paths = 0
    for kind in ['reference', 'proposed']:
        base = 'results/' + kind + '/'
        for s in rows(base+'summary.csv'):
            sid = s['scenario']
            path = base if sid == 'web' else base + sid + '/'
            q = arrived = served = expired = D(0)
            series = {'online': [], 'total': []}
            for i,r in enumerate(rows(path + 'hourly.csv')):
                check(int(r['hour_index']) == i and abs(q - D(r['queue_start'])) <= D('1e-10'), (sid,i))
                add, done, exp = (D(r[k]) for k in ['batch_arrivals','batch_served','batch_expired'])
                q += add - done - exp
                arrived += add
                served += done
                expired += exp
                check(min(add,done,exp,D(r['queue_end'])) >= 0 and abs(q - D(r['queue_end'])) <= D('1e-10'), (sid,i))
                x,y,z = (D(r[k]) for k in ['rho_online_exec','rho_batch_exec','rho_exec'])
                check(0 <= z <= 1 and min(x,y) >= 0 and abs(z-x-y) <= D('1e-12'), (sid,i))
                series['online'].append(D(r['rho_online_demand']))
                series['total'].append(z)
            for col,v in [('batch_arrivals',arrived),('batch',served),('expired',expired),('end',q)]:
                check(abs(D(s[col])-v) <= D('1e-7'), (sid,col))
            for key,v in series.items():
                d = dist[sid,key]
                check(len(v) == 8760 and min(v) == D(d['minimum']) and max(v) == D(d['maximum']), sid)
                check(abs(sum(v)/len(v)-D(d['mean'])) <= D('1e-12'), sid)
                check(v.count(0) == int(d['zero_h']) and v.count(1) == int(d['full_h'])
                      and sum(0 < z < D('0.1') for z in v) == int(d['low_h']), sid)
            print('Hourly balances OK:', sid, len(series['total']))
            paths += 1
    check(paths == 6, 'scenario count')


def verify_checks():
    total = Counter()
    for g in rows('audit/validation_summary.csv'):
        c = Counter(r['status'] for r in rows('audit/' + g['file']))
        good = c['通过'] + c['PASS']
        check(good == int(g['passed']) and c['证据不足'] == int(g['insufficient'])
              and sum(c.values()) == int(g['total']) == good+c['证据不足'] and not int(g['failed']), g)
        total.update(c)
    check(total['通过'] + total['PASS'] == 607 and total['证据不足'] == 2, total)
    print('Original checks: 607 passed, 0 failed, 2 with insufficient evidence')


if __name__ == '__main__':
    verify_files()
    verify_training()
    verify_inference()
    verify_checks()
