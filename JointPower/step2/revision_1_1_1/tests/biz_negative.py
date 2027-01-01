"""Production-facing parser probes on isolated fixtures and the upstream split catalog."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
from pathlib import Path
import csv
import hashlib
import json
import shutil
import sys
import tempfile
import argparse
from collections import defaultdict

N = Path(__file__).resolve().parents[1]
R = N.parents[2]
sys.path.insert(0,str(R))
from JointPower.step2.revision_1_1_1.src.business import load,restore_parts,sha,need

W = R/'Workload/step2'
SOURCE = W/'results/C_crossday'
CATALOG = N/'audit/biz/parts.csv'


def probe(path,out):
    tests = []
    def reject(name, reason, fn):
        try:
            fn()
        except ValueError as e:
            need(reason in str(e), f'{name}: expected {reason}, got {e}')
            tests.append(dict(id=name,expected=reason,actual=str(e),status='PASS'))
            return
        raise ValueError(name+' accepted')
    def fresh(key):
        s = path/key
        s.mkdir()
        for f in ('binding.json','inventory.csv','business_index.csv'):
            shutil.copyfile(SOURCE/f,s/f)
        shutil.copytree(SOURCE/'business',s/'business')
        return s
    def bad(key,filename,old,new,reason):
        # New fixtures ONLY. The untouched official corpus and its controls are never rewritten.
        s = fresh(key)
        f = s/'business'/filename
        raw = f.read_bytes()
        need(old.encode() in raw, 'mutation anchor '+key)
        stable111.atomic(f,raw.replace(old.encode(),new.encode(),1))
        idx = s/'business_index.csv'
        with idx.open(encoding='utf-8-sig',newline='') as file: rows = list(csv.DictReader(file))
        for row in rows:
            if row['file']==filename:
                row.update(bytes=f.stat().st_size,sha256=sha(f),rows=int(row['rows'])+new.count('\n')-old.count('\n'))
        with idx.open('w',encoding='utf8',newline='') as file:
            writer = csv.DictWriter(file,fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
        reject(key,reason,lambda:load(s))
    broken = fresh('truncated')
    sfile = broken/'business/training_slots.csv'
    stable111.atomic(sfile,sfile.read_bytes()[:-4])
    reject('truncated','training_slots.csv bytes or sha256',lambda:load(broken))
    mixed = fresh('cross_version')
    f = mixed/'business_index.csv'
    stable111.atomic(f,f.read_bytes().replace(b'wl2_',b'mixed_',1))
    reject('cross_version','card_states.csv business_version',lambda:load(mixed))
    bad('timezone','manifest.json','Asia/Shanghai','UTC','manifest timezone')
    bad('clock','manifest.json','+08:00','+09:00','clock +08:00')
    bad('duplicate_header','training_slots.csv','C1,H01,0','job_id,host_id,slot,start,end\nC1,H01,0',
        'card coverage H01 2027-01-01T00:00:00+08:00 training mask 0/15')
    bad('duplicate_header_load','inference_load.csv','Mixed,2027-01-01T00',
        'group_id,start,duration_s,rho_online_exec,rho_batch_exec,rho_exec\nMixed,2027-01-01T00','duplicate header')
    bad('slot_collision','training_slots.csv','C1,H01,1','C1,H01,0','duplicate training slot')
    bad('equipment_count','hosts.csv','scenario_gpu,4','scenario_gpu,3','inventory conflict H01')
    bad('count_shift','training_jobs.csv','pending_training_5','pending_training_6','template N C1')
    bad('foreign_interval','training_slots.csv','05:01:17','05:01:16','mismatch job/interval')
    bad('wrong_idle','host_states.csv','H02,2027-01-03T11:02:52+08:00,2027-01-04T00:00:00+08:00,standby',
        'H02,2027-01-03T11:02:52+08:00,2027-01-04T00:00:00+08:00,training','card coverage H02')
    bad('standby_slot','card_states.csv','H01,3,',
        'H05,3,2027-01-03T11:02:52+08:00,2027-01-04T00:00:00+08:00,inactive,pending_inactive\nH01,3,',
        'card coverage H05')
    bad('rho','inference_load.csv',',0.95\n',',0.9500000000000000001\n','rho_exec != online + batch')
    bad('wrong_pool','inference_groups.csv',',shared,',',online_only,','online_only')
    bad('duplicate_instance_slot','inference_slots.csv','Mixed_000001,H03,1','Mixed_000001,H03,0','collision or split instance')
    cache = path/'cache'
    original = load(SOURCE,cache)
    other = load(SOURCE,cache)
    need(other.receipt['cache_hit'] and original._events==other._events and
         all(original.job_trace(j)==other.job_trace(j) for j in original.jobs),'cache replay')
    ix, = cache.glob('*.idx')
    stable111.atomic(ix,ix.read_bytes()[:-1])
    reject('cache_damage','business cache integrity',lambda:load(SOURCE,cache))
    # Manufacture tiny parts solely from the original C bytes and use its
    # original business_index.csv as the expected checksum.
    f = 'training_slots.csv'
    with (SOURCE/'business_index.csv').open(encoding='utf-8-sig') as inp:
        ref = next(v for v in csv.DictReader(inp) if v['file']==f)
    lines = (SOURCE/'business'/f).read_bytes().splitlines(keepends=True)
    pp = []
    for i,(x,y) in enumerate(((1,4),(5,8),(9,len(lines)-1))):
        p = path/f'fragment_{i}.csv'
        stable111.atomic(p,lines[0]+b''.join(lines[x:y+1]))
        pp.append(dict(original='business/'+f,part=p.name,start_row=x,end_row=y,bytes=p.stat().st_size,sha256=sha(p)))
    rebuilt = restore_parts(path,pp,ref,path/'restored.csv')
    reject('parts_gap','parts gap/order', lambda:restore_parts(path,[pp[0],pp[2]],ref,path/'gap.csv'))
    reject('parts_duplicate','parts duplicate', lambda:restore_parts(path,[pp[0],pp[0]],ref,path/'dup.csv'))
    reject('parts_mix','parts mixed original', lambda:restore_parts(path,[pp[0],dict(pp[1],original='B/'+f)],ref,path/'mix.csv'))
    reject('parts_tail','parts total mismatch',lambda:restore_parts(path,pp[:2],ref,path/'tail.csv'))
    reject('parts_bytes','parts bytes/sha256',lambda:restore_parts(path,[dict(pp[0],sha256='0'*64)],ref,path/'bytes.csv'))
    return dict(status='PASS',cases=tests,expected_rejections=len(tests),actual_rejections=len(tests),
                positive_part_roundtrip=rebuilt,positive_cache_replay='C full allocation+events')


def published():
    # Derive expected public chunks from local complete bytes; do NOT substitute
    # the upstream aggregate totals for the bytes of the original files.
    allparts = defaultdict(list)
    with CATALOG.open(encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f): allparts[r['original']].append(r)
    report = {}
    for name,rows in allparts.items():
        path = (W/name).resolve()
        need(path.is_relative_to(W), 'path')
        total,count,h = 0,0,hashlib.sha256()
        with path.open('rb') as f:
            header = f.readline()
            for r in rows:
                need(int(r['start_row'])==count+1, 'gap '+name)
                body = f.read(int(r['bytes'])-len(header))
                need(body.endswith(b'\n') and hashlib.sha256(header+body).hexdigest()==r['sha256'], 'chunk '+r['part'])
                if not count: h.update(header)
                h.update(body)
                total += len(body)
                count += body.count(b'\n')
                need(count==int(r['end_row']), 'end row '+name)
            need(not f.read(1), 'trailing '+name)
        report[name] = dict(parts=len(rows),rows=count,total_bytes=total+len(header),sha256=h.hexdigest())
    return dict(snapshot='365d556ec61b6a7837ee5271065ff60e400c22e9',
                catalog_blob='14cb975482ed9d0e8f993f9c1f92fe2f174704bd',catalog_sha256=sha(CATALOG),
                evidence='Local original bytes split in memory by public row/size catalog; no downloaded chunks.',
                tables=report,parts=sum(r['parts'] for r in report.values()),status='PASS')


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=N/'audit/biz')
    out = p.parse_args().out
    out.mkdir(exist_ok=True,parents=True)
    (N/'local/biz_negative').mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=N/'local/biz_negative') as d:
        report = probe(Path(d),out)
    report['public_parts'] = published()
    stable111.save_text(out/'negative.json',json.dumps(report,ensure_ascii=False,indent=1)+'\n',encoding='utf8')
    print('PASS',report['actual_rejections'],'rejections,',report['public_parts']['parts'],'part hashes')

