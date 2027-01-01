"""Separate pre/post boundary queue evidence from metered operations (stdlib only)."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
from pathlib import Path
from datetime import datetime
import argparse
import csv
import hashlib
import json

N = Path(__file__).resolve().parents[1]
SOURCE = N.parents[2]/'Workload/step2/results'


def rowset(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f,strict=True)


def check(x,label):
    if not x: raise ValueError(label)


def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()


def main(source,folder):
    read = lambda p: json.loads(p.read_bytes())
    rule = read(folder/'input.json')['manifest']
    check(sha(folder/'sealed.json')==read(folder/'verification.json')['seal'],'business seal')
    start = datetime.fromisoformat(rule['start'])
    sec = lambda t: int((datetime.fromisoformat(t)-start).total_seconds())
    T = sec(rule['end'])
    summary = read(source/'summary.json')['training']
    groups = {k:[] for k in ('opening_running','opening_queue','closing_running','closing_queue')}
    executed = set()
    def add(key,r,remaining):
        check(remaining>0,'remaining interval')
        groups[key].append(dict(job_id=r['job_id'],remaining_s=remaining,cards=int(r['gpu_num']),
                                nodes=int(r['needed_hosts']),remaining_card_s=remaining*int(r['gpu_num']),
                                remaining_node_s=remaining*int(r['needed_hosts'])))
    for r in rowset(source/'training/ledger.csv'):
        if r['status']!='accepted':continue
        a,b = int(r['start']),int(r['end'])
        if a<T and b>0:executed.add(r['job_id'])
        if a<0<b: add('opening_running',r,b)
        elif int(r['submit'])<0<=a: add('opening_queue',r,b-a)
        if a<T<b: add('closing_running',r,b-T)
        elif T<=a: add('closing_queue',r,b-a)
    tailids = {r['job_id'] for r in groups['closing_queue']}
    check(tailids=={r['job_id'] for r in rowset(source/'training/after_year.csv')} and not executed&tailids,
          'after-year execution set')
    counts = {}
    for key,items in groups.items():
        check(len(items)==summary[key+'_jobs'],key)
        counts[key] = dict(jobs=len(items),remaining_card_s=sum(r['remaining_card_s'] for r in items),
                           remaining_node_s=sum(r['remaining_node_s'] for r in items))
    for label,time in [('opening','start'),('closing','end')]:
        for unit,source_unit in [('card','gpu'),('node','node')]:
            total = sum(counts[label+'_'+k]['remaining_'+unit+'_s'] for k in ('running','queue'))
            check(total==summary[time+'_left_'+source_unit+'_s'], label+' '+unit)
    out = dict(status='PASS',scenario_id=source.name,scope='business period; excludes all power calculations',
               opening=rule['start'],closing=rule['end'],source_sha256=sha(source/'training/ledger.csv'),
               summary=counts,boundary_jobs=groups)
    stable111.save_text(folder/'queue.json',json.dumps(out,ensure_ascii=False,indent=1)+'\n',encoding='utf8')
    print(source.name,'PASS',counts['closing_running'],counts['closing_queue'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,default=N/'audit/biz')
    cfg=ap.parse_args()
    for name in ['C_crossday','B_leap_2040','custom_example','A_baseline_2025']: main(SOURCE/name,cfg.out/name)

