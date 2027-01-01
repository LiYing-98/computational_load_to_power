"""Build and seal the received business index before any independent audit.
Run from repo root: python -B -X utf8 JointPower/step2/revision_1_1_1/tests/biz_index.py
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
from pathlib import Path
import sys
import subprocess
import time
import csv
import json
import gzip
import io

NEW = Path(__file__).resolve().parents[1]
ROOT = NEW.parents[2]
sys.path.insert(0,str(ROOT))
from JointPower.step2.revision_1_1_1.src import business as api
from JointPower.step1.revision_1_3_2.src.schema import need

SOURCES = ROOT/'Workload/step2/results'
CACHE = NEW/'local/index'
DEFAULT = NEW/'audit/biz'


def save(p,data):
    stable111.save_text(p,json.dumps(data,ensure_ascii=False,allow_nan=False,indent=1)+'\n', encoding='utf8')


def write_rows(p,fields,values):
    with p.open('w',encoding='utf8',newline='') as file:
        out = csv.writer(file,lineterminator='\n')
        out.writerow(fields)
        out.writerows(values)


def quarter(b):
    rows = list(b.events())
    bottom = [0]*len(api.KEYS)
    window = 0
    for i,(start,leave,enter,counts) in enumerate(rows):
        stop = rows[i+1][0] if i+1<len(rows) else b.seconds
        cursor = start
        while cursor<stop:
            right = min(stop,window+900)
            bottom = [v+(right-cursor)*counts[k] for k,v in zip(api.KEYS,bottom)]
            if right == window+900:
                yield [b.iso(window),b.iso(right),*bottom]
                bottom = [0]*len(api.KEYS)
                window += 900
            cursor = right
    need(window == b.seconds, 'quarter ledger incomplete')


def pack(b,jid):
    # One host is one run if source rows are contiguous and slots are in
    # increasing order. No requirement for contiguous allocation across hosts.
    values = []
    h = last = slot = -1
    for code, line in zip(b._slots[jid],b._lines[jid]):
        new, num = code>>16,code&65535
        if new!=h or line!=last+1 or num<=slot:
            if h>=0: values.append(f'{h}:{mask:x}:{first}')
            first,mask,h = line,0,new
        slot,last = num,line
        mask |= 1<<num
    values.append(f'{h}:{mask:x}:{first}')
    return '|'.join(values)


def produce(source,out,cache):
    import psutil
    t0 = time.perf_counter()
    b = api.load(source, cache)
    need(b.meta['scenario_id']==source.name, 'scenario_id and folder')
    out.mkdir(parents=True,exist_ok=True)
    # These numbers derive exclusively from production event and registration facts.
    write_rows(out/'quarter.csv',['start','end',*(k+'_s' for k in api.KEYS)],quarter(b))
    write_rows(out/'hosts.csv',['host_index',*api.INVENTORY.split(','),*(k+'_s' for k in api.KEYS)],
               ([i,*r.values(),*b._host_totals[h].values()] for i,(h,r) in enumerate(b.hosts.items())))
    write_rows(out/'instances.csv',['group_id','instance_id','host_id','slots'],
               ([g,i,pairs[0][0],'|'.join(str(k) for h,k in pairs)]
                for g,ii in b.instances.items() for i,pairs in ii.items()))
    keys = [*api.HEAD['inference_load.csv'].split(','),'end','unit']
    write_rows(out/'loads.csv',keys,([r[k] for k in keys] for rr in b.loads.values() for r in rr))
    write_rows(out/'bare.csv',api.HEAD['card_states.csv'].split(','),(list(r.values()) for r in b._bare))
    with (out/'job_placement.csv.gz').open('wb') as f, gzip.GzipFile(fileobj=f,mode='wb',compresslevel=5,mtime=0) as g, \
            io.TextIOWrapper(g,encoding='utf8',newline='') as stream:
        writer = csv.writer(stream,lineterminator='\n')
        writer.writerow([*api.HEAD['training_jobs.csv'].split(','),'nodes','slot_runs'])
        for j,r in b.jobs.items():
            writer.writerow([*(r[k] for k in api.HEAD['training_jobs.csv'].split(',')),b.job_hosts(j),pack(b,j)])
    receipt = b.receipt.copy()
    receipt.update(groups=b.groups,binding=b.binding,hosts=len(b.hosts),cards=sum(b.cards.values()),
                   memory_peak_bytes=getattr(psutil.Process().memory_info(),'peak_wset',None),
                   total_s=time.perf_counter()-t0,script='tests/biz_index.py',source='synthetic',
                   evidence='actual registry, execution, and event checks only; no audit input, no power',
                   formal=False)
    save(out/'input.json',receipt)
    files = ['quarter.csv','hosts.csv','instances.csv','loads.csv','bare.csv','job_placement.csv.gz','input.json']
    save(out/'sealed.json',{f:api.sha(out/f) for f in files})
    print(source.name,len(b.jobs),len(b._events),round(receipt['total_s'],3),receipt['memory_peak_bytes'],
          'cache' if b.receipt['cache_hit'] else 'cold',flush=True)


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=DEFAULT)
    parser.add_argument('--cache', type=Path, default=CACHE)
    parser.add_argument('--source', type=Path)
    args = parser.parse_args()
    if args.source:
        produce(args.source,args.out/args.source.name,args.cache)
    else:
        for case in ('C_crossday','B_leap_2040','A_baseline_2025','custom_example'):
            subprocess.run([sys.executable,'-B','-X','utf8',__file__,'--source',str(SOURCES/case),
                            '--out',str(args.out),'--cache',str(args.cache)],check=True)

