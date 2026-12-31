"""Read-only offline check. Use --record only when explicitly rebuilding acceptance receipts."""
import collections,hashlib,json,csv,sys,gzip,io,copy,tempfile,shutil,argparse
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from inventory_sources import N,R,A,K,need,read,sha,save,snapshot,runtime,pythonfiles
from inventory_index import category,flatten,MODES
PREF='JointPower/step2/revision_1_1/'
CMD='python -I -S -B -X utf8 tests/inventory_guard.py'
def strict(p):
    def unique(items):
        result=dict(items)
        need(len(items)==len(result),'duplicate JSON key: '+p.name)
        return result
    def fail(v):raise ValueError('invalid number '+v)
    return json.loads(p.read_bytes(),object_pairs_hook=unique,parse_constant=fail)
def code(base,locked,ids):
    seen=json.loads(json.dumps(snapshot(base)))
    api=set()
    for file,spec in seen.items():
        need(file in locked,'unregistered module '+file)
        for method,names in spec['api'].items():
            for k in names:
                tag=('migration.' if method=='migrate' else 'api.')+k
                need(tag in ids,'unregistered runtime parameter '+tag)
                api.add(tag)
        need(spec['retired']==locked[file]['retired'],'retired field remains in '+file)
        need(spec['candidates']==locked[file]['candidates'],'unreviewed scenario constant or fallback in '+file)
        need(spec==locked[file],'code changed '+file)
    need(seen==locked,'runtime coverage changed')
    need(set(k for k in ids if k.startswith(('migration.','api.')))==api,'extra API entries')
    return len(api)
def paths(base,current):
    actual={}
    for file in sorted((base/'configs').rglob('*.json')):
        key=file.relative_to(base/'configs').as_posix()
        for t,v in flatten(strict(file)):
            loc=key+'#'+t
            need(loc not in actual,'ambiguous path '+loc)
            actual[loc]=category(key,t)
            need(loc in current,'unregistered leaf '+loc)
    need(actual==current,'missing or misclassified template leaf')
    return len(actual)
# Replacing immutable upstream identifiers or protocol constants is a refusal probe, not a legal scenario.
FIXED_REFUSALS={
    'upstream':{'hardware.business_version','hardware.sockets_placeholder','profiles.cards'},
    'model':{'profiles.gpu_profile_id'},
    'contract':{'hardware.formal','hardware.residual.donor','hardware.source','hardware.training.template',
                'hardware.version','stress.method','stress.only_above','stress.version'}}
def receipts(base,table):
    loaded={};verified=set()
    for row in table:
        tag=row['id'];loc=row['source']
        need(loc.startswith('audit/') and '..' not in Path(loc).parts,'evidence loc '+loc)
        if loc not in loaded:
            p=base/loc
            data=strict(p)
            detail=data if type(data)==list else data.get('cases',data.get('tests'))
            need((type(data)==list or data.get('status')=='PASS') and detail,'bad receipt '+loc)
            idx={r['id']:r for r in detail}
            need(len(idx)==len(detail),'duplicate test detail '+loc)
            loaded[loc]=(idx,sha(p))
        idx,digest=loaded[loc]
        refs=row['tests']
        if row['kind'] in ('input','recommended','experiment'):
            need(set(refs)==set(MODES) and len(set(refs.values()))==4,'four tests absent '+tag)
        for key in [row['test_ref'],*refs.values(),*([row['consistency_ref']] if 'consistency_ref' in row else [])]:
            need(key in idx,'missing receipt '+key)
            r=idx[key]
            need(r.get('status')=='PASS' and {'id','actual','expected','negative'}<=r.keys() and type(r['negative'])==bool,'bad test '+key)
            if key==refs.get('invalid'):need(r['negative'],'expected rejection '+key)
            if key==refs.get('baseline'):need(not r['negative'],'expected baseline '+key)
            if key==refs.get('change'):
                fixed=tag in FIXED_REFUSALS.get(row['kind'],set())
                need(r['negative']==fixed,'expected fixed protocol refusal' if fixed else 'expected legal change '+key)
            verified.add(key)
        need(row['evidence_sha256']==digest,'stale receipt '+loc)
    return len(verified)
def sources():
    summary=strict(A/'sources_summary.json')
    need(sha(A/'runtime.json')==summary['runtime_sha256'] and sha(A/'sources.json.gz')==summary['sha256'],'census digest')
    with gzip.open(A/'sources.json.gz','rb') as f:detail=json.load(f)
    records=detail['files']
    need([{k:v for k,v in row.items() if k!='candidates'} for row in records]==summary['modules'],'inventory summary drift')
    files={r['file']:r for r in records}
    need(len(files)==len(records)==summary['reviewed'],'duplicate sources')
    old={r['file']:r['sha256'] for r in read(K/'prior/pa_core/sources.json')}
    need({k:r['prior_sha256'] for k,r in files.items() if r['prior']}==old and len(old)==89,'history mismatch')
    need(sum(k.startswith('JointPower/step2/') for k in old)==49,'historical program count')
    loaded=collections.defaultdict(list)
    for f in sorted((N/'audit/biz/expand').glob('*/imported.json')):
        for r in read(f):
            name=r['path']
            need(files[name]['sha256']==r['sha256'],'import receipt '+name)
            if f.parent.name not in loaded[name]:loaded[name].append(f.parent.name)
    need({k:v['expanded_imports'] for k,v in files.items() if v['expanded_imports']}==loaded,'import coverage')
    need(detail['dependencies']==read(N/'results/C/compat750/binding.json')['dependencies'],'dependencies differ')
    current=set(PREF+p.relative_to(N).as_posix() for p in pythonfiles(N))
    for k,row in files.items():
        need(row['role'] and row['reason'] and row['sha256'],'no role or fingerprint '+k)
        if row['prior']:need(row['prior_sha256']==row['sha256'],'legacy digest drift '+k)
        if k.startswith(PREF):
            need(k in current and sha(N/k[len(PREF):])==row['sha256'],'new or changed source '+k)
            current.remove(k)
    need(not current,'additional scripts must be classified '+str(sorted(current)[:5]))
    return len(files),len(loaded)
def details(rows):
    kinds='input recommended derived upstream model experiment metadata contract retired'.split()
    ids=set();old={};cur={}
    for row in rows:
        tag=row['id']
        need(tag not in ids,'duplicate parameter '+tag);ids.add(tag)
        need(row['kind'] in kinds,'unknown parameter role '+tag)
        for field in ('owner','unit','title','type','policy','test_ref','scope','domain','default_source','conflict','consumer','entry'):
            need(type(row[field])==str and row[field].strip(),'missing '+field+' '+tag)
        for group,target in [('before',old),('after',cur)]:
            for path in row[group]:
                need(path not in target,'duplicate leaf '+path)
                target[path]=tag
        need(row['before'] or row['after'] or row['non_file'],'missing non-template source '+tag)
        if row['kind']=='retired':need(not row['after'],'retired leaf '+tag)
    history=read(K/'prior/pa_core/fields.json')
    need(len(old)==len(history)==763 and {r['file']+'#'+r['path']:category(r['file'],r['path']) for r in history}==old,'old allocation')
    need(sum(r['kind']=='retired' for r in rows)==3,'retired count')
    return ids,cur
def run():
    cases=[]
    def emit(key,criterion,expected,actual,**extra):
        need(expected==actual,'mismatch '+key)
        cases.append(dict(id='inventory.'+key,criterion=criterion,expected=expected,actual=actual,status='PASS',
                          command=CMD,negative='error' in extra,**extra))
    idx=strict(N/'audit/parameter_index.json');ids,cur=details(idx)
    locked=strict(A/'runtime.json')
    refs={k:[name for _,name in m['retired']] for k,m in locked.items() if m['retired']}
    need(refs=={'src/plant.py':['hold_s','recovery_tol_K','recovery_tol_kWe']},'retired registrations')
    count,nloaded=sources()
    emit('legacy','R1.01',[49,40],[sum(r['prior'] and r['file'].startswith('JointPower/step2/') for r in strict(A/'sources_summary.json')['modules']),
          sum(r['prior'] and not r['file'].startswith('JointPower/step2/') for r in strict(A/'sources_summary.json')['modules'])],
          inventory=count,seen_in_expansion=nloaded)
    emit('api','R1.01',sum(x.startswith(('api.','migration.')) for x in ids),code(N,locked,ids))
    emit('old','R1.02',763,sum(len(r['before']) for r in idx))
    emit('templates','R1.02',len(cur),paths(N,cur),semantic_groups=len(idx),roles=dict(collections.Counter(x['kind'] for x in idx)))
    with (N/'audit/parameter_index.csv').open(encoding='utf-8-sig',newline='') as f:
        table=csv.reader(f);headers=next(table)
        emit('csv','R1.02',True,[r[0] for r in table if len(r)==len(headers)]==[r['id'] for r in idx])
    refs=receipts(N,idx)
    n=sum(r['kind'] in ('input','recommended','experiment') for r in idx)
    emit('evidence','R1.03',n*4,sum(len(r['tests']) for r in idx if r['kind'] in ('input','recommended','experiment')),references=refs)
    def deny(key,fn,expected,mutation):
        try:fn()
        except ValueError as e:
            why=str(e)
            need(why.startswith(expected),'unexpected failure '+why)
            emit(key,'R1.05',expected,why[:len(expected)],error=why,injected=mutation)
            return
        raise ValueError('fault escaped '+key)
    # Isolated real copies, never patch the working source or live receipts.
    with tempfile.TemporaryDirectory(prefix='jp-census-') as tmp:
        base=Path(tmp)
        shutil.copytree(N/'configs',base/'configs')
        for path in runtime(N):
            target=base/path.relative_to(N)
            target.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(path,target)
        for loc in {row['source'] for row in idx}:
            (base/loc).parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(N/loc,base/loc)
        need(paths(base,cur)==len(cur) and code(base,locked,ids)>0 and receipts(base,idx)==refs,'fixture not identical')
        f=base/'configs/C.json'
        save(f,dict(strict(f),gpu_maximum_W=699))
        deny('unknown',lambda:paths(base,cur),'unregistered leaf C.json#gpu_maximum_W','C.json gpu_maximum_W=699')
        f=base/'src/engine.py'
        original=f.read_bytes()
        for name,edit,expected in [
            ('constant',b'\nCAP_W=743\n','unreviewed scenario constant or fallback in src/engine.py'),
            ('retired',b'\ndef scenario_override(d):return d.get("hold_s")\n','retired field remains in src/engine.py')]:
            f.write_bytes(original+edit)
            deny(name,lambda:code(base,locked,ids),expected,edit.decode().strip())
        f.write_bytes(original.replace(b'def simulate_annual(source,',b'def simulate_annual(source,unread,',1))
        deny('no_consumer',lambda:code(base,locked,ids),'unused runtime parameter unread','simulate_annual addition unread')
        f=base/'audit/biz/binding.json';payload=strict(f)
        tag=next(row['test_ref'] for row in idx if row['source']=='audit/biz/binding.json')
        payload['cases']=[r for r in payload['cases'] if r['id']!=tag];save(f,payload)
        deny('no_proof',lambda:receipts(base,idx),'missing receipt '+tag,'remove '+tag)
    return dict(status='PASS',cases=cases,generator=sha(Path(__file__)),files={k:sha(N/k) for k in (
        'audit/parameter_index.json','audit/parameter_index.csv','audit/inventory/sources_summary.json','audit/inventory/runtime.json')})
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--record',action='store_true')
    args=p.parse_args()
    result=run()
    if args.record:save(A/'check.json',result)
    else:need(strict(A/'check.json')==result,'stale inventory receipt')
    print('PASS',len(result['cases']),sum(c['negative'] for c in result['cases']),'negative injections')

