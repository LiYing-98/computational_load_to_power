"""Independent post-binding check on the four unmodified Workload reference exports.
This is not a simulator. Run without third-party packages. Never pass its output into the model.
"""
import argparse,csv,hashlib,json,math
from datetime import datetime,timedelta
from decimal import Decimal,localcontext,Inexact
from pathlib import Path

HERE=Path(__file__).resolve().parent
def need(c,msg):
    if not c: raise ValueError(msg)
def obj(s):
    def unambiguous(kv):
        d=dict(kv)
        need(len(d)==len(kv),'duplicate JSON key')
        return d
    def reject(z): raise ValueError('invalid JSON number '+z)
    return json.loads(s,object_pairs_hook=unambiguous,parse_constant=reject)
def get(path):
    return obj(Path(path).read_text(encoding='utf-8-sig'))
def stamp(s):
    d=datetime.fromisoformat(s)
    need(d.utcoffset()==timedelta(hours=8) and d.isoformat(timespec='seconds')==s,'invalid clock '+s)
    return d
def scan(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        z=csv.DictReader(f)
        need(z.fieldnames and len(set(z.fieldnames))==len(z.fieldnames),'header '+str(p))
        for k,row in enumerate(z,2):
            need(None not in row and None not in row.values(),f'row shape {p}:{k}')
            yield row
def file_info(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest(),p.stat().st_size
def summary_jobs(p,m):
    lo,hi=stamp(m['start']),stamp(m['end'])
    ids=set()
    g=big=n=mx=opening=closing=0
    for z in scan(p):
        j=z['job_id']
        a,b=stamp(z['start']),stamp(z['end'])
        cards=int(z['allocated_gpus'])
        sec=int((min(hi,b)-max(lo,a)).total_seconds())
        need(cards>0 and j and j not in ids and sec>0,'job '+j)
        ids.add(j)
        opening+=a<lo
        closing+=b>hi
        g+=sec*cards
        mx=max(mx,cards)
        if cards>64:
            big+=sec*cards
            n+=1
    return dict(jobs=len(ids),gpu_s=g,over64_gpu_s=big,over64_jobs=n,max_cards=mx,opening=opening,closing=closing)
def check_rho(p,s):
    m=s['manifest']
    n=zero=full=0
    visited=set()
    with localcontext() as ctx:
        ctx.prec=128
        ctx.traps[Inexact]=True
        for z in scan(p):
            h=stamp(z['start'])
            key=z['group_id'],h
            need(key not in visited and key[0] in s['instances'] and int(z['duration_s'])==3600,'group time')
            need(stamp(m['start'])<=h<stamp(m['end']) and (h.minute,h.second)==(0,0),'hour alignment')
            visited.add(key)
            a,b,c=[Decimal(z[k]) for k in ('rho_online_exec','rho_batch_exec','rho_exec')]
            need(all(x.is_finite() and 0<=x<=1 and len(x.as_tuple().digits)<=100 for x in (a,b,c)),'rho domain')
            need(a+b==c and ((float(c)==1)==(c==1)) and ((float(c)==0)==(c==0)),'rho addition or endpoints')
            n+=1
            zero+=c==0
            full+=c==1
    need((n,zero,full)==(s['rho_rows'],s['zero_rows'],s['full_rows']),'rho counts')
    return [n,zero,full]
def run(case,folder):
    s=get(HERE/'reference.json')['scenarios'][case]
    b=folder/'business'
    idx=list(scan(folder/'business_index.csv'))
    need(len(idx)==len(s['files']) and {r['file'] for r in idx}==set(s['files']),'index files')
    info=get(b/'manifest.json')
    need(info==s['manifest'],'manifest mismatch')
    for z in idx:
        name=z['file']
        expected=s['files'][name]
        need(z['business_version']==s['business_version'] and z['sha256']==expected['sha256'] and
             int(z['rows'])==expected['rows'] and int(z['bytes'])==expected['bytes'],'index mismatch '+name)
        path=b/name
        need(file_info(path)==(expected['sha256'],expected['bytes']),'exact input bytes mismatch '+name)
        if name.endswith('.csv'):
            with path.open(encoding='utf-8-sig',newline='') as f:
                r=csv.reader(f)
                next(r)
                need(sum(1 for _ in r)==expected['rows'],'record count '+name)
    jobs=summary_jobs(b/'training_jobs.csv',info)
    need(jobs==s['job_control'],'job aggregates '+str(jobs))
    rho=check_rho(b/'inference_load.csv',s)
    return dict(scope='fixed Workload input identity, job totals and ratios only',case=case,status='PASS',
                files=len(idx),jobs=jobs,rho_rows_zero_full=rho)
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--case',choices=['A','B','C','D'],required=True)
    a.add_argument('--source',type=Path,required=True,help='scenario root containing business_index.csv')
    opt=a.parse_args()
    print(json.dumps(run(opt.case,opt.source),ensure_ascii=False,indent=2))
