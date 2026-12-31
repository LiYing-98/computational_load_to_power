"""Read sealed month members by offset and link them back to original source rows."""
from .bridge import *
from . import guard
import io
def parts(out,left,right):
    summary=read(out/'summary.json')
    if not summary['energy_complete']:
        with gzip.open(out/'segments.csv.gz','rt',encoding='utf8') as f:
            for row in csv.DictReader(f):
                if row['end']>left and row['start']<right:yield row
        return
    cp=read(out/'checkpoints'/(str(summary['duration_s'])+'.json'))
    need(sig({k:v for k,v in cp.items() if k!='checksum'})==cp['checksum'],'trace checkpoint')
    with (out/'segments.csv.gz').open('rb') as f:
        for j,z in enumerate(cp['parts']):
            if z['end']<=left or z['start']>=right:
                f.seek(z['bytes'],1); continue
            data=f.read(z['bytes'])
            need(hashlib.sha256(data).hexdigest()==z['sha256'],'trace history altered')
            rows=csv.DictReader(io.StringIO(gzip.decompress(data).decode()),fieldnames=None if not j else head(out))
            for row in rows:
                if row['end']>left and row['start']<right:yield row
def head(out):
    with gzip.open(out/'segments.csv.gz','rt',encoding='utf8') as f:return next(csv.reader(f))
def query_window(source,config,out,start,seconds=900,*,host=None,slot=None,job=None,instance=None,cache=None,version=None,run=None,stress=None,design=None,diagnostic=False):
    need(type(seconds)==int and seconds>0,'seconds: positive integer')
    need(type(diagnostic)==bool,'diagnostic: bool')
    need(type(start) in (str,int),'start: ISO time or second offset')
    out=Path(out)
    lock=guard.sealed(out,diagnostic)
    need(run is None or run==lock['run'],'requested run mismatch')
    need(guard.options(lock['run'],stress,design)==lock['design'],'stress identity')
    need(guard.inputs(config)==lock['inputs'],'config identity')
    need(sig(guard.dependencies(read(out/'deployments.json.gz')))==lock['dependencies'],'query dependency drift')
    b,C,P,cfg=data(config,source,cache)
    bind=read(out/'binding.json')
    if version is not None:need(b.meta['business_version']==version,'business version')
    need(bind['lock']['history']==b.fingerprint and bind['lock']['config']==sig([cfg,C,P]),'trace version/config')
    start=b.iso(b.offset(start));end=b.iso(b.offset(start)+seconds)
    need(b.start<=start<end<=read(out/'summary.json')['end'],'outside period')
    if slot is not None:need(type(slot)==int and host in b.hosts and 0<=slot<b.cards[host],'slot filter')
    if host is not None:need(host in b.hosts,"host filter")
    if job is not None:need(job in b.jobs,'job filter')
    groups=read(out/'deployments.json.gz')
    lookup={i:(g,st) for g,d in groups.items() for st,s in enumerate(d['strata']) for i in s['instances']}
    if instance is not None:need(instance in lookup,'instance filter')
    receipts={}
    with gzip.open(out/'inference.csv.gz','rt',encoding='utf8') as f:
        for r in csv.DictReader(f):
            if r['end']>start and r['start']<end:receipts[r['group'],int(r['stratum']),r['start']]=r
    table=read(out/'training.json')['table']
    segments=[]
    mapping=[r for r in csv.DictReader(gzip.open(out/'weather.csv.gz','rt',encoding='utf8'))]
    for r in parts(out,start,end):
        t=r['start'];idx=int(r['weather_hour'])
        a=b.host_trace(t,host) if host else None
        ids={x['owner'] for x in a['slots'] if slot is None or x['slot']==slot} if a else set()
        if host and (instance and instance not in ids or job and job not in ids):continue
        train=job or (a and a['job_id'] if slot is None or (a and a['job_id'] in ids) else None)
        if train and not b.jobs[train]['start']<=t<b.jobs[train]['end']:continue
        target=[instance] if instance else sorted(v for v in ids if v in lookup)
        samples=[]
        for i in target:
            g,k=lookup[i];load=b.loads[g][idx]
            samples.append(dict(instance=i,slots=b.instances[g][i],load=load,group=b.groups[g],
                receipt=receipts[g,k,load['start']],version=groups[g]['version']))
        tr=dict(**b.job_trace(train),age_s=b.offset(max(t,start))-b.offset(b.jobs[train]['start']),receipt=table[str(b.jobs[train]['N'])]) if train else None
        seconds=min(jp.stamp(end),jp.stamp(r['end']))-max(jp.stamp(start),jp.stamp(t))
        segments.append(dict(record=r,overlap_s=seconds,host=a,training=tr,inference=samples,
            deployed=list(b.groups),active_jobs=sorted(b.state(t)[0]),weather=mapping[idx]))
    return dict(run_id=lock['id'],ledger='effective.json',ledger_sha256=sha(out/'effective.json'),diagnostic=diagnostic,version=b.meta['business_version'],run=bind['lock']['run'],start=start,end=end,segments=segments,
        scope='matching event segments, station kW; no task power allocation',slot=slot)

