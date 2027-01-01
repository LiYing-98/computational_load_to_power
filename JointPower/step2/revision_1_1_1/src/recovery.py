"""Bounded, per-run transaction chain.  Only committed.json advances the cursor."""
from .bridge import Path,need,sig,sha,read,atomic,dump,json_bytes,sync_directory
from . import guard,telemetry
from .windows import integrate,window,COUNTS,THERM,COMP,EXTRA,METER
from collections import Counter
import io,csv,math,gzip,json,hashlib,os

VERSION=telemetry.VERSION

def boundary(label,out,cursor):
    """Inert seam used only by the independent process-termination tests."""

def digest(data):return hashlib.sha256(data).hexdigest()

def same(a,b,what):
    need(a==b,what+' expected '+str(b)[:180]+' found '+str(a)[:180])

def active_ref(b,active,t):
    return {j:[b.jobs[j]['N'],t-b.offset(b.jobs[j]['start']),b.jobs[j]['end'],sig(b.slots(j))] for j in sorted(active)}

def file(d,name):
    p=d/name
    need(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(d.resolve()),'missing or foreign '+name)
    return p

def snapshot(cp):
    return {**cp['previous'],'checkpoints/'+str(cp['cursor'])+'.json':digest(json_bytes(cp))}

def pointer(cp):
    rec=dict(version=VERSION,run_id=cp['lock']['id'],cursor=cp['cursor'],path=str(cp['cursor'])+'.json',
             sha256=digest(json_bytes(cp)),base=cp['parts'][-1]['start_s'],parent=cp['parent'],
             part=cp['parts'][-1],static_sha=cp['static_sha'])
    rec['checksum']=sig(rec)
    return rec

def read_checkpoint(d,path):
    if (d/'complete.json').exists():
        guard.sealed(d,diagnostic=True)
        raise ValueError('sealed output')
    path=Path(path)
    need((d/'committed.json').is_file(),'no committed checkpoint')
    need(not (d/'checkpoints').is_symlink() and not path.is_symlink() and path.is_file() and
         path.resolve().parent==d.resolve()/'checkpoints','checkpoint path or missing checkpoint')
    tip=read(file(d,'committed.json'))
    need(isinstance(tip,dict) and tip.get('version')==VERSION,'checkpoint version mismatch, require '+VERSION)
    need(tip.get('path')==path.name,'uncommitted or altered checkpoint path '+path.name)
    actual=sha(path)
    same(actual,tip.get('sha256'),'uncommitted or altered checkpoint '+path.name)
    cp=read(path)
    need(isinstance(cp,dict) and cp.get('version')==VERSION,'checkpoint version mismatch')
    same(tip,pointer(cp),'checkpoint pointer')
    need(cp['checksum']==sig({k:v for k,v in cp.items() if k!='checksum'}),'checkpoint checksum')
    guard.static(d,cp['static_sha'],cp['lock'])
    guard.verify(d,cp['previous'])
    guard.verify(d,{'blocks/'+x['quarters']:x['quarter_sha256'] for x in cp['parts']})
    need(not (d/'seal.json').exists() or cp['cursor']==cp['lock']['end'],'sealed output')
    return cp

def names(d,key):
    p=d/key
    if not p.exists():return set()
    need(p.is_dir() and not p.is_symlink(),key+' path')
    return {x.name for x in p.iterdir()}

def orphan(d,cp):
    """Recognize only this run's pending files. Never adopt their contents."""
    f=d/'next.json'
    if not f.exists():return {}
    need(cp['cursor']<cp['lock']['end'],'extra checkpoint intent after end')
    z=read(file(d,'next.json'))
    need(z.get('version')==VERSION and z.get('checksum')==sig({k:v for k,v in z.items() if k!='checksum'}),'untrusted checkpoint intent')
    u=z['cursor']
    need(z['run_id']==cp['lock']['id'] and z['base']==cp['cursor'] and z['static_sha']==cp['static_sha'] and
         z['parent']==sig(pointer(cp)) and type(u) is int and cp['cursor']<u<=cp['lock']['end'] and
         z['path']==f'{u}.json' and z['part']['quarters']==f'{u}.json.gz','foreign checkpoint intent')
    extra={}
    for key,h in [('blocks/'+z['part']['quarters'],z['part']['quarter_sha256']),('checkpoints/'+z['path'],z['sha256'])]:
        if (d/key).exists():
            guard.verify(d,{key:h})
            extra[key]=h
        pending=d/(key+'.tmp')
        if pending.exists():
            # A partial same-volume temp may contain fewer bytes; its exact destination
            # and transaction owner have already been committed in next.json.
            file(d,key+'.tmp')
            extra[key+'.tmp']=None
    return extra

def members(d,checkpoints,parts,extra):
    allowed={*checkpoints,*extra,*('blocks/'+p['quarters'] for p in parts)}
    for folder in ('checkpoints','blocks'):
        actual={folder+'/'+k for k in names(d,folder)}
        expected={k for k in allowed if k.startswith(folder+'/')}
        same(sorted(actual),sorted(expected),folder.rstrip('s')+' membership')

def verify_bytes(d,parts,allow_tail=False):
    h=hashlib.sha256();offset=0
    p=file(d,'segments.csv.gz')
    with p.open('rb') as stream:
        for part in parts:
            same(part['offset'],offset,'history offset '+part['start'])
            raw=stream.read(part['bytes'])
            same(digest(raw),part['sha256'],'history digest segments.csv.gz '+part['start']+'..'+part['end'])
            offset+=len(raw);h.update(raw)
        tail=os.fstat(stream.fileno()).st_size-offset
        need(tail==0 or (allow_tail and tail>0),'history offset expected '+str(offset)+' extra '+str(tail)+' segments.csv.gz')
    return h.hexdigest(),tail

def committed(d,cp,extra=None,allow_tail=False):
    """Check the durable pointer, expected membership and exact concatenated gzip members."""
    tip=pointer(cp)
    guard.verify(d,{'committed.json':digest(json_bytes(tip))})
    stamps=snapshot(cp)
    guard.verify(d,stamps)
    guard.static(d,cp['static_sha'],cp['lock'])
    guard.verify(d,{'blocks/'+p['quarters']:p['quarter_sha256'] for p in cp['parts']})
    members(d,stamps,cp['parts'],extra or {})
    return verify_bytes(d,cp['parts'],allow_tail)

def discard_suffix(d,cp,extra,tail):
    # Called only after validating the complete chain, inputs, caller and unfinished windows.
    if tail:
        with file(d,'segments.csv.gz').open('r+b') as f:
            same(os.fstat(f.fileno()).st_size,cp['offset']+tail,'history offset before truncate')
            f.truncate(cp['offset']);f.flush();os.fsync(f.fileno())
    for name in extra:file(d,name).unlink()
    if (d/'next.json').exists():file(d,'next.json').unlink()
    committed(d,cp)

def commit(d,prior,record,raw,quarters,check):
    """Staging intent is the future pointer; a single rename commits it or leaves the old tip."""
    u=record['cursor'];block=record['parts'][-1]
    key='checkpoints/'+str(u)+'.json'
    qkey='blocks/'+block['quarters']
    record['parent']=sig(pointer(prior)) if prior else None
    record['previous']=snapshot(prior) if prior else {}
    record['checksum']=sig(record)
    tip=pointer(record)
    need(not (d/'next.json').exists(),'another checkpoint transaction')
    if prior:
        committed(d,prior)
    else:
        need(not (d/'committed.json').exists() and not (d/'segments.csv.gz').exists(),'unexpected history')
        members(d,{},[],{})
    need(not (d/'seal.json').exists() and not (d/'complete.json').exists(),'sealed output')
    atomic(d/'next.json',json_bytes(tip))
    with (d/'segments.csv.gz').open('ab') as stream:
        same(stream.tell(),block['offset'],'output offset changed')
        stream.write(raw);stream.flush();os.fsync(stream.fileno())
    boundary('after_segment',d,u)
    atomic(d/qkey,quarters)
    boundary('after_block',d,u)
    atomic(d/key,json_bytes(record),lambda:boundary('checkpoint_tmp',d,u))
    boundary('after_checkpoint',d,u)
    check()
    if prior:
        guard.verify(d,{'committed.json':digest(json_bytes(pointer(prior)))})
    else:need(not (d/'committed.json').exists(),'unexpected first checkpoint')
    guard.verify(d,{'next.json':digest(json_bytes(tip)),**snapshot(record)})
    guard.static(d,record['static_sha'],record['lock'])
    guard.verify(d,{'blocks/'+p['quarters']:p['quarter_sha256'] for p in record['parts']})
    members(d,snapshot(record),record['parts'],{})
    verify_bytes(d,record['parts'])
    os.replace(d/'next.json',d/'committed.json')
    sync_directory(d)
    boundary('after_pointer',d,u)

def checkpoints(d,tip):
    """Each historical checkpoint is verified against its successor's pinned predecessor."""
    lock=tip['lock'];pinned={};parent=None;cursor=0;offset=0
    for i,p in enumerate(tip['parts']):
        u=p['end_s']
        need(p['start_s']==cursor and type(u) is int and cursor<u<=lock['end'] and p['offset']==offset and
             p['quarters']==f'{u}.json.gz' and type(p['bytes']) is int and p['bytes']>0,'checkpoint sequence at '+str(cursor))
        offset+=p['bytes'];key='checkpoints/'+str(u)+'.json'
        cp=read(file(d,key))
        need(cp['version']==VERSION and cp['checksum']==sig({k:v for k,v in cp.items() if k!='checksum'}),'checkpoint checksum '+key)
        need(cp['previous']==pinned and cp['parent']==parent and cp['parts']==tip['parts'][:i+1],'checkpoint ancestry '+key)
        need(cp['static_sha']==tip['static_sha'] and cp['binding_hash']==tip['binding_hash'] and cp['lock']==lock,
             'checkpoint identity '+key)
        need(cp['cursor']==u and cp['offset']==offset and cp['time']==p['end'] and cp['thermal'] and
             cp['thermal']['start']==cp['time'],'checkpoint clock '+key)
        pinned[key]=digest(json_bytes(cp));parent=sig(pointer(cp));cursor=u
        yield cp
    need(snapshot(tip)==pinned and cp==tip,'checkpoint tip mismatch')

NUMBER=tuple(dict.fromkeys(['duration_s',*COUNTS,*THERM]+[k+'_kW' for k in COMP+EXTRA]+[k+'_valid_s' for k in METER]+['known_'+k+'_kWh' for k in METER]))
def numeric(v):
    if v=='':return None
    if v.isdecimal():return int(v)
    x=float(v)
    need(math.isfinite(x),'non-finite segment')
    return x

def replay(d,b,tip,diagnostic=False):
    """Decode each member once; check event clock, thermal continuity and all partial sums.
    This function never calls a predictor or advances a thermal controller.
    """
    bind=read(d/'binding.json');lock=bind['lock'];end=lock['end']
    need(tip['lock']==lock and tip['binding_hash']==sha(d/'binding.json'),'binding receipt')
    th=bind['initial'];last=0;agg=Counter();partial=Counter();hour=Counter();q0=0
    allq=[];checked={} if diagnostic else {cp['cursor']:cp for cp in checkpoints(d,tip)}
    columns=None
    edges={t:(leave,enter,c) for t,leave,enter,c in b.events() if t<tip['cursor']}
    active,counts=b.state(0)
    stops={p['end_s'] for p in tip['parts']}
    times=iter(sorted({*edges,*range(0,tip['cursor'],900),*stops}))
    same(next(times),0,'clock origin')
    with file(d,'segments.csv.gz').open('rb') as stream:
        for p in tip['parts']:
            same(p['start_s'],last,'part start')
            same(p['start'],b.iso(last),'part iso')
            raw=stream.read(p['bytes'])
            same(digest(raw),p['sha256'],'history digest segments.csv.gz '+p['start'])
            rows=csv.DictReader(io.StringIO(gzip.decompress(raw).decode('utf8'),newline=''),fieldnames=columns)
            columns=rows.fieldnames;z=[];events=0
            for row in rows:
                t=last;u=next(times,None);events+=1
                need(u is not None and row['start']==b.iso(t) and row['end']==b.iso(u) and int(row['duration_s'])==u-t,
                     'segment clock '+str(t))
                if t and t in edges:
                    leave,enter,counts=edges[t];active.difference_update(leave);active.update(enter)
                need(int(row['active_node_s'])==counts['training']*(u-t) and int(row['active_gpu_s'])==counts['train_gpu']*(u-t)
                     and row['jobs_sha256']==sig(sorted(active)),'segment job membership '+str(t))
                need(json.loads(row['thermal_before'])==th,'thermal discontinuity '+str(t))
                th=json.loads(row['thermal_after'])
                need((th is None and diagnostic) or th and th['start']==row['end'],'segment thermal clock '+str(u))
                x={k:numeric(row[k]) for k in NUMBER};x['missing']=row['missing']
                facts=integrate(x)
                agg.update(facts);partial.update(facts);hour.update(facts)
                if not u%900:z.append(window(b.iso(q0),b.iso(u),partial));partial=Counter();q0=u
                if not u%3600:hour=Counter()
                last=u
            need(events==p['events'] and last==p['end_s'] and p['end']==b.iso(last),'checkpoint interval '+p['end'])
            expected=read(d/'blocks'/p['quarters'])
            need(z==expected and len(z)==p['quarter_count'],'quarter history digest '+p['quarters'])
            allq.extend(expected)
            if diagnostic:continue
            cp=checked[last]
            need(cp['thermal']==th and cp['sums']==dict(agg) and cp['quarter']==dict(partial) and cp['hour']==dict(hour),
                 'checkpoint thermal or accumulated sums '+str(last))
            # At the endpoint the stored owners are those of the last real interval.
            jobs,occupancy=b.state(last) if last<end else (active,counts)
            need(cp['counts']==occupancy and cp['running']==active_ref(b,jobs,last),'committed assignments or age '+str(last))
    need(next(times,None) is None and last==tip['cursor']==agg['duration_s'],'checkpoint coverage')
    return allq

def diagnostic_commit(d,record,raw,quarters):
    # No restart point is offered without an actual terminal thermal state.
    p=record['parts'][-1]
    with (d/'segments.csv.gz').open('ab') as f:
        same(f.tell(),p['offset'],'diagnostic offset')
        f.write(raw);f.flush();os.fsync(f.fileno())
    atomic(d/'blocks'/p['quarters'],quarters)
    atomic(d/f"diagnostic_{p['end_s']}.json",json_bytes(dict(part=p,execution=record['execution'])))

def final_hashes(d,tip):
    """Derive protected entries from prior commitments, not from a new directory census."""
    lock=tip['lock']
    if tip['thermal'] is not None:
        seg,_=committed(d,tip)
        items={**snapshot(tip),'committed.json':digest(json_bytes(pointer(tip)))}
    else:
        guard.static(d,tip['static_sha'],lock)
        seg,_=verify_bytes(d,tip['parts'])
        items={}
        if (d/'committed.json').exists():
            last=read(file(d,'committed.json'))
            cp=read(file(d,'checkpoints/'+last['path']))
            need(cp['lock']==lock and cp['parts']==tip['parts'][:len(cp['parts'])],'diagnostic prefix')
            items={**snapshot(cp),'committed.json':digest(json_bytes(pointer(cp)))}
        members(d,{k for k in items if k.startswith('checkpoints/')},tip['parts'],{})
    items.update({'static.json':tip['static_sha'],'segments.csv.gz':seg,**read(d/'static.json')['entries']})
    items.update({'blocks/'+p['quarters']:p['quarter_sha256'] for p in tip['parts']})
    guard.verify(d,items)
    return items

