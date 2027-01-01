"""JP2R-state-4. The expected work is tied to the committed interval, not to a timing file.
All read paths are standard-library only. No predictor is called on terminal recovery.
"""
from pathlib import Path
import math, json, csv, gzip, hashlib, os, re

VERSION='JP2R-state-4'
def need(ok,msg):
    if not ok:raise ValueError(msg)

def digest(data):return hashlib.sha256(data).hexdigest()
def sig(value):return digest(json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False,separators=(',',':')).encode())
def sha(p):
    need(p.is_file() and not p.is_symlink(),'missing or foreign '+p.name)
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def strict(p):
    def obj(parts):
        x=dict(parts)
        need(len(parts)==len(x),'duplicate key')
        return x
    def number(s):
        v=float(s)
        need(math.isfinite(v),'nonfinite')
        return v
    need(p.is_file() and not p.is_symlink(),'missing or foreign '+p.name)
    try:
        x=json.loads(p.read_bytes().decode('utf-8'),object_pairs_hook=obj,parse_constant=number,parse_float=number)
        need(type(x) is dict,'expected object')
        return x
    except ValueError as e:raise ValueError(p.name+': '+str(e)) from e

def expect(value,target,why):
    need(type(value) is type(target) and value==target,why+' expected '+repr(target)[:90]+' found '+repr(value)[:90])

def fields(v,keys,why):
    keys=set(keys)
    need(type(v) is dict,why+' object required')
    need(set(v)==keys,why+' fields '+str(sorted(set(v)^keys)))

def count(v,label,low=0):need(type(v) is int and v>=low,label+' integer')
def seconds(v,label):need(type(v) is float and math.isfinite(v) and v>=0,label+' seconds')
def flag(v,label):need(type(v) is bool,label+' Boolean')
def hashstr(v,label):need(type(v) is str and re.fullmatch('[0-9a-f]{64}',v),label+' digest')

def make_receipt(lock,z,h):
    flag(z.get('energy_complete'),'summary energy_complete')
    expect(lock['state_version'],VERSION,'completion version')
    hashstr(h,'completion seal')
    return dict(version=VERSION,run_id=lock['id'],lock=sig(lock),seal=h,
                status='complete',energy_complete=z['energy_complete'])

def schema(v):
    label='complete.json'
    fields(v,'version run_id lock seal status energy_complete'.split(),label)
    expect(v['version'],VERSION,label+' completion version')
    expect(v['status'],'complete',label+' status')
    need(type(v['run_id']) is str and re.fullmatch('[0-9a-f]{32}',v['run_id']),label+' run_id')
    for k in ('lock','seal'):hashstr(v[k],label+' '+k)
    flag(v['energy_complete'],label+' energy_complete')

def check_receipt(v,lock,z,h):
    schema(v)
    expected=make_receipt(lock,z,h)
    for k,val in expected.items():expect(v[k],val,'complete.json '+k)
    flag(z['thermal_complete'],'summary thermal_complete')
    need(z['energy_complete'] is (z['center_valid_s']==lock['end']),'energy coverage')
    need(z['thermal_complete'] is (z['valid_s']==lock['end']),'thermal coverage')
    need(z['thermal_complete'] or not z['energy_complete'],'incomplete thermal state')

def forecast_counts(groups,hours,unique,ntrain):
    n=len(groups)
    samples=hours*sum(len(g['instances']) for g in groups.values())
    vectors=hours*sum(len(g['strata']) for g in groups.values())
    return dict(L=n,B_batch=n,B_rows=unique,instance_hours=samples,raw_reuse=samples-unique,
                meter_vectors=vectors,training=ntrain)

def planned(b,groups,end,T):
    # Every invocation prepares the full prediction horizon, but dispatch is incremental.
    h=end//3600
    unique=sum(len({row['rho_exec'] for row in b.loads[g][:h]}) for g in groups)
    return forecast_counts(groups,h,unique,len(T))

def from_input(d,end):
    with gzip.open(d/'deployments.json.gz','rb') as f:groups=json.load(f)
    train=strict(d/'training.json')
    expect(train['calls'],len(train['table']),'training table')
    entries=set();n=0
    with gzip.open(d/'inference.csv.gz','rt',encoding='utf8',newline='') as f:
        for r in csv.DictReader(f):
            need(r['group'] in groups,'unknown inference group')
            entries.add((r['group'],r['rho_exec']));n+=1
    plan=forecast_counts(groups,end//3600,len(entries),len(train['table']))
    expect(n,plan['meter_vectors'],'inference row count')
    return plan

def check_counts(c,plan,events,fallbacks,label):
    bound=events-fallbacks
    need(bound>=0,label+' event count')
    target=dict(**plan,bound_points=bound,config_reads=1,catalog_reads=1,config_hits=bound,
                catalog_hits=bound,unavailable_state_fallbacks=fallbacks)
    fields(c,target,label+' calls')
    for k,v in target.items():expect(c[k],v,label+' calls.'+k)

def process():
    return dict(pid=os.getpid(),ppid=os.getppid(),host_os=os.name)

def identity_fields(v,label):
    count(v.get('pid'),label+' pid',1)
    count(v.get('ppid'),label+' ppid')
    need(v['pid']!=v['ppid'] and v.get('host_os') in ('nt','posix'),label+' process identity')
    return {k:v[k] for k in ('pid','ppid','host_os')}

def capture(lock,start,tail,calls,plan,events,fallbacks,prior):
    check_counts(calls,plan,events,fallbacks,'dispatch')
    return dict(start=start,**process(),truncated_bytes=tail,lock=sig(lock),
                events=events,fallbacks=fallbacks,calls=calls,prior=prior)

def identity(lock,start,stop,worker):
    return dict(version=VERSION,run_id=lock['id'],lock=sig(lock),start=start,end=stop,**worker)

def write(d,lock,start,stop,docs,save,encode):
    """Announce immutable expected digests before writing the actual evidence.
    An interrupted intent can be audited but may never replace a registered record.
    """
    from .bridge import sync_directory
    token=f'attempt_{start}.json'
    final=f'registered_{start}.json'
    for name in (token,final,*docs):
        if start==stop and name==token and (d/token).exists():
            # A checked intent left before an atomic finalize write has no record yet.
            need(not (d/token).is_symlink(),'unsafe finalization intent')
            continue
        need(not (d/name).exists() and not (d/name).is_symlink(),'duplicate process record '+name)
    expected={name:digest(encode(doc)) for name,doc in docs.items()}
    mark=dict(**identity(lock,start,stop,process()),entries=expected)
    stamp=digest(encode(mark))
    save(d/token,mark)
    for name,doc in docs.items():
        save(d/name,doc)
        expect(sha(d/name),expected[name],'write receipt '+name)
    expect(sha(d/token),stamp,'write receipt '+token)
    os.replace(d/token,d/final)
    sync_directory(d)
    return {**expected,final:stamp}

PREFIX=('attempt_','registered_','timing_','recovery_','diagnostic_')
def existing(d):
    return {p.name for p in d.iterdir() if p.name.startswith(PREFIX) and p.name.lower().endswith('.json')}

def session_rows(d,lock,parts,plan):
    sessions={}
    diagnostics={}
    for p in parts:
        u=p['end_s']
        cp=d/'checkpoints'/f'{u}.json'
        if cp.exists():
            doc=strict(cp)
            ex=doc.get('execution')
            size=cp.stat().st_size
            need(doc['cursor']==u and doc['lock']==lock and doc['parts'][-1]==p,'timing checkpoint '+cp.name)
        else:
            item=d/f'diagnostic_{u}.json';doc=strict(item)
            expect(doc['part'],p,item.name)
            diagnostics[item.name]=sha(item)
            ex=doc['execution'];size=0
        label='execution '+str(u)
        fields(ex,'start pid ppid host_os truncated_bytes lock events fallbacks calls prior'.split(),label)
        a=ex['start']
        for k in ('start','truncated_bytes','fallbacks'):count(ex[k],label+' '+k)
        identity_fields(ex,label)
        expect(ex['lock'],sig(lock),label+' lock')
        if a not in sessions:
            expect(a,p['start_s'],label+' start')
            sessions[a]=[]
        block=sessions[a]
        if block:
            prev=block[-1]
            expect(prev[0]['end_s'],p['start_s'],label+' continuation')
            for k in ('pid','ppid','host_os','truncated_bytes','prior'):expect(ex[k],prev[1][k],label+' '+k)
        events=(block[-1][1]['events'] if block else 0)+p['events']
        expect(ex['events'],events,label+' events')
        if size:expect(ex['fallbacks'],0,label+' fallback')
        check_counts(ex['calls'],plan,events,ex['fallbacks'],label)
        block.append((p,ex,size))
    return sessions,diagnostics

def check_perf(x,block,start,end,name):
    p,ex,_=block[-1];done=p['end_s']==end
    keys='start pid ppid host_os phases calls progress'.split()
    if done:keys.extend(['total_s','peak_RSS','disk_bytes'])
    fields(x,keys,name)
    expect(x['start'],start,name+' start')
    for k,v in identity_fields(ex,name).items():expect(x[k],v,name+' '+k)
    fields(x['calls'],ex['calls'],name+' calls')
    for k,v in ex['calls'].items():expect(x['calls'][k],v,name+' calls.'+k)
    phases=x['phases']
    fields(phases,'input_s binding_s train_s gpu_s verification_setup_io_s'.split(),name+' phases')
    for k,v in phases.items():seconds(v,name+' '+k)
    points=x['progress']
    need(type(points) is list and len(points)==len(block),name+' progress count')
    last={}
    for q,(part,state,size) in zip(points,block):
        fields(q,'until elapsed_s compute_s block_s events plant_s io_s peak_RSS output_bytes cp_bytes estimated_full_s'.split(),name+' progress')
        for k,val in dict(until=part['end'],events=state['events'],output_bytes=part['offset']+part['bytes'],cp_bytes=size).items():
            expect(q[k],val,name+' progress.'+k)
        count(q['peak_RSS'],name+' peak_RSS',1)
        for k in ('elapsed_s','compute_s','block_s','plant_s','io_s','estimated_full_s'):
            seconds(q[k],name+' progress.'+k)
            if k not in ('block_s','estimated_full_s'):need(q[k]>=last.get(k,0),name+' decreasing '+k)
        need(q['plant_s']+q['io_s']<=q['compute_s']+1e-5 and
             q['elapsed_s']>=sum(phases.values())-1e-5,name+' elapsed progress')
        last=q
    if done:
        seconds(x['total_s'],name+' total_s')
        for k in ('disk_bytes','peak_RSS'):count(x[k],name+' '+k,1)
        need(x['total_s']>=last['elapsed_s'],name+' total duration')

def check_recovery(x,expected,name):
    fields(x,set(expected)|{'elapsed_s'},name)
    seconds(x['elapsed_s'],name+' elapsed_s')
    for k,v in expected.items():expect(x[k],v,name+' '+k)

def inspect(d,lock,parts,*,closed=False):
    """Use the authenticated execution history to interpret available telemetry.
    Missing unregistered measurements remain explicit gaps, never zero calls.
    """
    plan=from_input(d,lock['end'])
    groups,files=session_rows(d,lock,parts,plan)
    present=existing(d)
    end=lock['end'];missing=[]
    def examine(a,z,worker,targets):
        completed=f'registered_{a}.json';pending=f'attempt_{a}.json'
        marker=completed if completed in present else pending
        absent=[]
        if marker not in present:return list(targets)
        proof=strict(d/marker)
        if worker is None:worker=identity_fields(proof,marker)
        ref=identity(lock,a,z,worker)
        fields(proof,set(ref)|{'entries'},marker)
        for k,v in ref.items():expect(proof[k],v,marker+' '+k)
        files[marker]=sha(d/marker)
        fields(proof['entries'],targets,marker+' entries')
        for name in targets:
            h=proof['entries'][name];hashstr(h,marker+' '+name)
            if name not in present and marker==pending:
                absent.append(name);continue
            row=strict(d/name)
            if name.startswith('timing_'):check_perf(row,groups[a],a,end,name)
            else:
                if a==end:
                    expected=dict(run_id=lock['id'],mode='finalize',**worker,truncated_bytes=0,resume_from=end,resume_to=end,
                                  new_integration_s=0,dispatches=0,estimated_calls=0,training_calls=0,missing_measurements=missing)
                else:
                    ex=groups[a][-1][1]
                    expected=dict(run_id=lock['id'],mode='resume',**worker,truncated_bytes=ex['truncated_bytes'],
                                  resume_from=a,resume_to=z,new_integration_s=z-a,dispatches=ex['events'],
                                  estimated_calls=plan['L'],training_calls=plan['training'])
                check_recovery(row,expected,name)
            expect(sha(d/name),h,'measurement integrity '+name)
            files[name]=h
        return absent
    for a,block in groups.items():
        z=block[-1][0]['end_s'];worker=identity_fields(block[-1][1],'execution')
        expect(block[-1][1]['prior'],{k:h for k,h in files.items() if not k.startswith('diagnostic_')},'prior measurement receipt')
        names=[f'timing_{a}.json']
        if a:names.append(f'recovery_{a}.json')
        missing.extend(examine(a,z,worker,names))
    if parts[-1]['end_s']==end:
        terminal=f'recovery_{end}.json'
        absent=examine(end,end,None,[terminal])
        if closed and absent:
            last=next(reversed(groups))
            need(f'timing_{last}.json' in files and not (last and f'recovery_{last}.json' not in files),
                 'terminal timing missing without finalization')
    need(set(files)==present,'unregistered process record '+str(sorted(set(files)^present)))
    return files,missing

def status(lock,missing,records):
    return dict(run_id=lock['id'],lock=sig(lock),missing_measurements=missing,
                measurements_complete=not missing,finalized_later=f"recovery_{lock['end']}.json" in records)

def validate_records(d,lock,z,seal):
    if z['thermal_complete']:
        tip=strict(d/'checkpoints'/f"{lock['end']}.json")
        parts=tip['parts']
        for part in parts:
            name='checkpoints/'+str(part['end_s'])+'.json'
            need(name in seal,'checkpoint seal '+name)
            cp=strict(d/name)
            expect(cp['checksum'],sig({k:v for k,v in cp.items() if k!='checksum'}),'checkpoint checksum '+name)
    else:
        parts=[strict(p)['part'] for p in d.glob('diagnostic_*.json')]
        if (d/'committed.json').exists():
            parts.extend(strict(d/'checkpoints'/strict(d/'committed.json')['path'])['parts'])
        parts.sort(key=lambda x:x['start_s'])
    need(parts and parts[-1]['end_s']==lock['end'],'terminal measurement coverage')
    receipts,missing=inspect(d,lock,parts,closed=True)
    expect({k:v for k,v in seal.items() if k.startswith(PREFIX)},receipts,'sealed measurement membership')
    item='measurement_status.json'
    expect(sha(d/item),seal.get(item),'measurement status')
    expect(sig(strict(d/item)),sig(status(lock,missing,receipts)),'measurement gap disclosure')
    return receipts

def audit(d):
    """Standalone standard-library verification of sealed, unmodified evidence."""
    complete=strict(d/'complete.json');schema(complete)
    lock=strict(d/'binding.json')['lock'];z=strict(d/'summary.json')
    seal=strict(d/'seal.json')
    check_receipt(complete,lock,z,sha(d/'seal.json'))
    need(z['run_id']==lock['id'] and z['run']==lock['run'] and z['duration_s']==lock['end'],'sealed run identity')
    need({'summary.json','binding.json','deployments.json.gz','inference.csv.gz','training.json'}<=set(seal),'seal membership')
    for k,h in seal.items():
        path=d/k
        need(path.resolve().is_relative_to(d.resolve()),'foreign seal member')
        expect(sha(path),h,'integrity '+k)
    return validate_records(d,lock,z,seal)

