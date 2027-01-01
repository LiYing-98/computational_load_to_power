"""Validate enumerated business evidence before handing it to the consolidated matrix."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
from pathlib import Path
import json,sys,hashlib,csv,gzip
from collections import Counter
D=Path(__file__).resolve().parents[1]; A=D/'audit/biz'
def read(f):return json.loads(f.read_bytes())
def sha(f):
    with f.open('rb') as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def need(v,reason):
    if not v:raise ValueError(reason)
def main():
    records=[];inputs={}
    def ingest(path):
        inputs[path.relative_to(D).as_posix()]=sha(path)
        return read(path)
    def case(tag,key,expected,actual,path,**details):
        need(expected==actual,(key,expected,actual))
        records.append(dict(id='biz.'+key,criterion=tag,status='PASS',expected=expected,actual=actual,negative=False,
                            command='python -I -S -B -X utf8 tests/biz_check.py',evidence_path=path.relative_to(D).as_posix(),
                            evidence_sha256=sha(path),**details))
    for name in ['old','index','recheck','queue','negative','binding','optional','scopes','offline',*['expand_'+k for k in 'ABCD']]:
        p=A/'process'/(name+'.json');z=ingest(p)
        need(z['exit']==0 and z['stdout'].strip() and z['version'].startswith('3.12.') and
             z['script_sha256']==sha(D/z['command'][z['command'].index('utf8')+1]),'failed or obsolete process '+name)
    for file in ('binding','optional'):
        p=A/(file+'.json')
        evidence=ingest(p)
        need(evidence['status']=='PASS' and evidence['cases'],'missing evidence '+file)
        if file=='binding':
            for fn,expected in evidence['production'].items():need(sha(D/'src'/fn)==expected,'stale input '+fn)
        for r in evidence['cases']:
            need(r['status']=='PASS' and 'actual' in r and (not r['negative'] or r.get('error')),'bad result '+r['id'])
            records.append(dict(r,evidence_path=p.relative_to(D).as_posix(),evidence_sha256=sha(p)))
    p=A/'negative.json';z=ingest(p); parts=z['public_parts']
    need(z['status']==parts['status']=='PASS' and z['actual_rejections']==z['expected_rejections']==len(z['cases'])>0,'rejections')
    for item in z['cases']:
        need(item['status']=='PASS' and item['expected'] in item['actual'],'reason '+item['id'])
        records.append(dict(item,id='biz.negative.'+item['id'],criterion='J02',negative=True,error='ValueError',
                            command='python -B -X utf8 tests/biz_negative.py',evidence_path='audit/biz/negative.json',evidence_sha256=sha(p)))
    need(parts['catalog_sha256']==sha(A/'parts.csv'),'parts catalog')
    with (A/'parts.csv').open(encoding='utf-8-sig') as f:
        want=Counter(r['original'] for r in csv.DictReader(f))
    case('J02','parts',dict(want),{k:v['parts'] for k,v in parts['tables'].items()},p,count=parts['parts'])
    case('J02','index.cache','C full allocation+events',z['positive_cache_replay'],p)
    case('J02','roundtrip',ingest(A/'C_crossday/input.json')['files']['business/training_slots.csv']['sha256'],z['positive_part_roundtrip']['sha256'],p)
    ntracks=0
    for code in 'ABCD':
        loc=A/read(D/'configs'/(code+'.json'))['scenario_id']
        q=loc/'verification.json';v=ingest(q)
        meta=ingest(loc/'input.json')
        need(v['status']=='PASS' and v['business_version']==meta['manifest']['business_version'] and v['seal']==sha(loc/'sealed.json'),'source version')
        case('J02',code+'.allocation',0,v['max_integer_difference'],q,rows=v['checked_raw_training_slots'],inference_slots=v['checked_inference_slots'])
        t=v['totals']
        queue=ingest(loc/'queue.json')['summary']
        if code=='A':
            for k,j in dict(jobs=38930,opening_running_jobs=14,start_exactly_at_origin=1,closing_running_jobs=22,unstarted_year_end=147).items():
                case('R7.02','A.'+k,j,t[k],q)
            case('J12','A.tail',828417168,sum(queue[k]['remaining_card_s'] for k in ('closing_running','closing_queue')),loc/'queue.json')
        elif code=='B':
            case('R7.02','B.jobs',4863,t['jobs'],q)
            case('R7.02','B.unused',4*8784*3600,t['unused_gpu_s'],q)
            with (loc/'quarter.csv').open() as f:
                r=list(csv.DictReader(f))
                count=sum(1 for x in r if int(x['bare_s'])==4*900 and int(x['inactive_s'])==0)
                case('J11','B.bare_count',35136,count,q)
                case('J11','B.leap_day',96,sum(x['start'].startswith('2040-02-29') for x in r),q)
        elif code=='C':
            with (loc/'quarter.csv').open() as f:
                r=list(csv.DictReader(f))
                for j,x,y in [(116,1800,5323),(236,1072,3216)]:
                    case('R7.03','C.quarter.'+str(j),[x,y],[int(r[j]['training_s']),int(r[j]['train_gpu_s'])],loc/'quarter.csv')
        else:
            case('R7.02','D.jobs',727,t['jobs'],q)
            case('R7.02','D.rejected',189,t['rejected_jobs'],q)
        ex=A/'expand'/code/'verification.json'
        report=ingest(ex)
        need(report['status']=='PASS' and report['seal_sha256']==sha(D/'results'/code/'compat750/seal.json')
             and report['segments']>=report['windows']>0 and report['calls']['original_gpu_calls']>0,'invalid expansion '+code)
        case('J10',code+'.expanded',0,report['identity_count_and_clock_mismatches'],ex,windows=report['windows'],
             segments=report['segments'],measurements=report['max_abs'],counts=report['calls'],elapsed=report['seconds'])
        for name,r in ingest(loc/'metered_scope.json').items():
            ntracks+=1
            need(r['run']==name and r['status']=='PASS' and r['seal_sha256']==sha(D/'results'/code/name/'seal.json'),'track scope '+name)
            case('J13' if code=='D' else 'R7.02',code+'.'+name+'.metered',8 if code=='D' else t['jobs'],r['period_jobs'],loc/'metered_scope.json',
                 negative_examples_excluded=r['rejected_before_allocation'],unmetered_future=r['start_at_or_after_slice_before_business_end'])
            case('R7.02',code+'.'+name+'.exclusion',[0,0,0],[r['excluded_card_s'],r['excluded_training_gpu_kWh'],r['duplicate_or_unexpected_jobs']],loc/'metered_scope.json')
    need(ntracks==16 and len({v['id'] for v in records})==len(records),'missing tracks or repeated id')
    verdict=dict(status='PASS',cases=records,inputs=inputs,tracks=ntracks,executed=len(records),
                 rejections=sum(r['negative'] for r in records),generator=sha(Path(__file__)))
    artifact=A/'check.json'
    if '--check' in sys.argv:need(read(artifact)==verdict,'obsolete biz/check.json')
    else:stable111.save_text(artifact,json.dumps(verdict,ensure_ascii=False,indent=1,allow_nan=False),encoding='utf8')
    print('PASS',ntracks,len(records),verdict['rejections'])
if __name__=='__main__':main()
