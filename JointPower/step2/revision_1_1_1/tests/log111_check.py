"""No prediction or production imports. Rebuild all LOG tests from process receipts and raw bytes."""
import sys,math,hashlib,json,base64,gzip,io,csv,datetime as dt,re
from collections import Counter
from pathlib import Path
N=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(N/'tests'))
from stable111 import load_json,loads,atomic,encode,require_bytes
from log111_identity import process_fields,exercise
P=N/'audit/plan_log111.json'; A=N/'audit/log111'
def h(b):return hashlib.sha256(b).hexdigest()
def sha(p):return h(p.read_bytes())
def norm(v):return json.dumps(v,allow_nan=False,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def sig(v):return h(norm(v))
def same(a,b):assert norm(a)==norm(b),(str(a)[:130],str(b)[:130])
def exact(a,b):return norm(a)==norm(b)
def diff(x,y):return {k for k in set(x)|set(y) if x.get(k)!=y.get(k)}
def body(x,k):return blobs[x[k]]
def obj(x,k):return loads(body(x,k))
def csvrows(x,k):return list(csv.DictReader(io.StringIO(gzip.decompress(body(x,k)).decode('utf8'),newline='')))
def finite(v):return type(v) is float and math.isfinite(v) and v>=0
def loc(t):return (dt.datetime.fromisoformat('2027-01-01T00:00:00+08:00')+dt.timedelta(seconds=t)).isoformat()
def live(x,k='summary.json'):return obj(x,k)
plan=load_json(P)
r=load_json(A/'raw.json.gz')
blobs={k:base64.b64decode(v,validate=True) for k,v in r['blobs'].items()}
fixtures=r['fixtures']
version='JP2R-state-4'
def check_inputs():
    assert __debug__ and r['plan_sha256']==sha(P)=='ea7bea4a92236497fccde9d98bac4432e96806bdc76baa8988191820cf7dbd8b'
    assert r['runner']==sha(N/'tests/log111_run.py')
    assert r['launch_plan']==sha(N/'audit/plan_log111_identity.json')=='c350c399dfa62e29b02715c1e064ca18ac5ddbd90f4a8727581809c5a1167c1d'
    assert r['identity_code']==sha(N/'tests/log111_identity.py')
    assert load_json(N/'audit/plan_log111_identity.json')['created_ns']<r['start_ns']
    assert all(h(data)==k for k,data in blobs.items())
    assert r['source']=={p.relative_to(N).as_posix():sha(p) for p in (N/'src').glob('*.py')}
    assert type(r['pid']) is int and r['pid']>0 and r['version'].startswith('3.12.')
    assert re.fullmatch('log111_[0-9]+',r['session'])
    assert set(r['cases'])=={p['id'] for p in plan['cases']} and len(r['cases'])==len(plan['cases'])
    seen=set()
    for g in ('reference','combined','unknown','invalid_thermal'):
        x=fixtures[g]['files']
        z=live(x);lock=obj(x,'binding.json')['lock'];cfg=r['configs'][g]
        assert lock['id'] not in seen and lock['run']==g
        seen.add(lock['id'])
        same(lock['inputs'],dict(binding=cfg.get('研究园区.json',cfg.get('C.json')),hardware=cfg.get('device.json',cfg.get('hosts_C.json')),
                                 site=cfg.get('plant.json',cfg.get('site_C.json'))))
        assert z['scenario_id']=='C_crossday' and lock['end']==3600 and lock['cuts']==([450] if g=='combined' else [])
        for key,val in r['source'].items():assert obj(x,'binding.json')['dependencies']['JointPower/step2/revision_1_1_1/'+key]==val
        calls=fixtures[g]['origin']['calls'];assert calls[:2]==[['training'],['estimate']]
        assert calls[2:]==[['dispatch',a,b] for a,b in zip(([450] if g=='combined' else [0])+[900,1800,2700],[900,1800,2700,3600])]
        assert fixtures[g]['origin']['accepted'] is True
        same(fixtures[g]['origin']['value'],z)
        full(x,g)
    a=fixtures['paused']
    assert a['origin']['calls']==[['training'],['estimate'],['dispatch',0,450]]
    same(a['origin']['value'],{'paused':450,'checkpoint':'450.json'})
    timing(a['files'],0,450,'combined')
    for key in ['timing_0.json','registered_0.json','checkpoints/450.json']:
        assert a['files'][key]==fixtures['combined']['files'][key]
    for name,f in fixtures.items():
        if 'at' not in f:continue
        g=f['group']
        assert r['start_ns']<=f['start']<f['end']<=r['end_ns']
        assert f['calls']==fixtures[g]['origin']['calls']
        x=f['files']
        assert 'seal.json' not in x and 'complete.json' not in x and obj(x,'committed.json')['cursor']==3600
        if name.startswith('unsealed_'):assert f['at']=='before_seal' and 'summary.json' in x
        if 'after_pointer' in name:assert f['at']=='after_pointer' and 'summary.json' not in x and 'hour.csv' not in x
        if 'intent' in name:assert f['at']=='attempt_0.json' and 'attempt_0.json' in x and 'timing_0.json' not in x

def timing(x,a,b,g,external=False):
    tm=obj(x,f'timing_{a}.json')
    rows=csvrows(x,'inference.csv.gz')
    groups=loads(gzip.decompress(body(x,'deployments.json.gz')))
    training=obj(x,'training.json')
    seg=[row for row in csvrows(x,'segments.csv.gz') if loc(a)<=row['start']<loc(b)]
    fall=sum(row['thermal_before']=='null' for row in seg);points=len(seg)-fall
    used=sum(len(gr['instances']) for gr in groups.values())
    n=len({(row['group'],row['rho_exec']) for row in rows})
    calls=dict(L=len(groups),B_batch=len(groups),B_rows=n,instance_hours=used,raw_reuse=used-n,
               meter_vectors=len(rows),training=len(training['table']),bound_points=points,config_reads=1,catalog_reads=1,
               config_hits=points,catalog_hits=points,unavailable_state_fallbacks=fall)
    assert calls['L']==3 and calls['B_rows']==3 and calls['training']==1 and used==4
    if g=='combined':assert points==(1 if a==0 else 4)
    same(tm['calls'],calls);same(tm['start'],a)
    assert type(tm['pid']) is int and tm['pid']>0 and (tm['pid']!=r['pid']) is external
    assert len(tm['progress'])==1
    if not external:same(process_fields(tm),process_fields(r))
    item=tm['progress'][0]
    same(item['events'],len(seg));same(item['until'],loc(b))
    for k in ('elapsed_s','compute_s','block_s','plant_s','io_s','estimated_full_s'):assert finite(item[k])
    assert all(finite(v) for v in tm['phases'].values())
    if b==3600:assert finite(tm['total_s']) and tm['total_s']>=item['elapsed_s'] and tm['disk_bytes']>0 and tm['peak_RSS']>0
    else:assert not {'total_s','peak_RSS','disk_bytes'}&tm.keys()
    key=f'checkpoints/{b}.json'
    if key in x:
        cp=obj(x,key)
        same(cp['checksum'],sig({k:v for k,v in cp.items() if k!='checksum'}))
        same(item['output_bytes'],cp['offset']);same(item['cp_bytes'],len(body(x,key)))
    else:cp=obj(x,f'diagnostic_{b}.json')
    ex=cp['execution'];same(ex['calls'],calls);same(ex['pid'],tm['pid']);same(ex['start'],a)
    lock=obj(x,'binding.json')['lock']
    assert ex['lock']==sig(lock)
    same(process_fields(ex),process_fields(tm))
    expected={f'timing_{a}.json':x[f'timing_{a}.json']}
    if a:
        label=f'recovery_{a}.json';expected[label]=x[label]
        rec=obj(x,label);assert finite(rec['elapsed_s'])
        same({k:v for k,v in rec.items() if k!='elapsed_s'},
             dict(mode='resume',run_id=lock['id'],**process_fields(tm),resume_from=a,resume_to=b,truncated_bytes=11 if external else 0,
                  new_integration_s=b-a,dispatches=len(seg),estimated_calls=len(groups),training_calls=len(training['table'])))
    same(obj(x,f'registered_{a}.json'),dict(version=version,run_id=lock['id'],lock=sig(lock),start=a,end=b,**process_fields(tm),entries=expected))
    return calls

def full(x,g,external=False):
    lock=obj(x,'binding.json')['lock'];z=live(x)
    assert lock['id']==z['run_id'] and lock['state_version']==version
    assert z['energy_complete'] is (g in ('reference','combined')) and z['thermal_complete'] is (g!='invalid_thermal')
    assert z['energy_complete'] is (z['center_valid_s']==3600) and z['thermal_complete'] is (z['valid_s']==3600)
    same(obj(x,'complete.json'),dict(version=version,run_id=lock['id'],lock=sig(lock),seal=x['seal.json'],status='complete',energy_complete=z['energy_complete']))
    same(obj(x,'seal.json'),{k:v for k,v in x.items() if k not in ('seal.json','complete.json')})
    seg=csvrows(x,'segments.csv.gz')
    assert sum(int(v['duration_s']) for v in seg)==3600
    if g in ('reference','combined'):
        val=math.fsum(float(v['center_kW'])*float(v['duration_s'])/3600 for v in seg)
        assert abs(z['center_kWh']-val)<1e-10
        assert abs(val-(15.776096517406021 if g=='combined' else 15.005264378628858))<1e-8
    else:
        assert z['center_kWh'] is None and z['peak_15m_kW'] is None
        if g=='invalid_thermal':assert 'committed.json' not in x
    missing=[];points=[]
    for a,b in ([(0,450),(450,3600)] if g=='combined' else [(0,3600)]):
        if f'timing_{a}.json' in x:points.append(timing(x,a,b,g,external and a>0)['bound_points'])
        else:
            missing.append(f'timing_{a}.json')
            if a:missing.append(f'recovery_{a}.json')
    key='recovery_3600.json'
    same(obj(x,'measurement_status.json'),dict(run_id=lock['id'],lock=sig(lock),measurements_complete=not missing,
                                               missing_measurements=missing,finalized_later=key in x))
    if key in x:
        v=obj(x,key);assert finite(v.pop('elapsed_s'))
        same(v,dict(run_id=lock['id'],**process_fields(r),mode='finalize',truncated_bytes=0,resume_from=3600,resume_to=3600,
                    new_integration_s=0,dispatches=0,estimated_calls=0,training_calls=0,missing_measurements=missing))
        same(obj(x,'registered_3600.json'),dict(version=version,run_id=lock['id'],lock=sig(lock),**process_fields(r),start=3600,end=3600,
                                               entries={key:x[key]}))
    return dict(run_id=lock['id'],center_kWh=z['center_kWh'],points=points,energy_complete=z['energy_complete'],
                thermal_complete=z['thermal_complete'],missing=missing,finalized_later=key in x)

def verify_corruption(x,y,k,a):
    prefix='recovery' if k.startswith('recovery_') else 'timing'
    f=f'{prefix}_{a}.json'
    if k in ('duplicate','recovery_duplicate','unknown_cursor'):
        q=f'{prefix}_451.json'
        assert diff(x,y)=={q} and y[q]==x[f]
        return q
    assert diff(x,y)=={f},(k,diff(x,y))
    if k=='missing_timing':assert f not in y
    elif k in ('duplicate_key','recovery_key'):
        assert body(y,f)==b'{"pid":1,'+body(x,f)[1:]
    else:
        u=obj(x,f);v=obj(y,f)
        if k in ('dummy','fake_pause'):u['calls']={'dummy':999}
        elif k in ('L','B_rows','raw_reuse','training'):u['calls'][k]+=1
        elif k in ('pid','pause_pid','recovery_pid'):u['pid']+=1
        elif k=='start':u['start']=0
        elif k=='missing':del u['phases']
        elif k=='negative':u['calls']['training']=-1
        elif k=='bool_counter':u['calls']['training']=True
        elif k=='event_count':u['progress'][0]['events']+=1
        elif k=='wrong_until':u['progress'][0]['until']=loc(0).replace('00:00:00','00:30:00')
        elif k=='phase':u['phases']['input_s']=-1.
        elif k=='recovery_from':u['resume_from']=0
        elif k=='recovery_calls':u['estimated_calls']+=1
        elif k=='recovery_negative':u['elapsed_s']=-1.
        elif k=='recovery_missing':del u['elapsed_s']
        elif k=='recovery_dispatch':u['dispatches']+=1
        else:raise ValueError(k)
        same(u,v)
    return f

def receipt_fault(x,y,k):
    assert diff(x,y)=={'complete.json'}
    f='complete.json';expected=obj(x,f)
    values=dict(one=1,float=1.,string='true',null=None,false=False,zero=0,object_as_flag={})
    if k in values:
        expected['energy_complete']=values[k];reason='energy_complete'
    elif k in ('missing','surplus'):
        if k=='missing':del expected['lock']
        else:expected['note']='unexpected'
        reason='fields'
    elif k.startswith('bad_'):
        name=k[4:];reason=dict(seal='seal',run='run_id',version='version',status='status',lock='lock')[name]
        expected[reason]=dict(run='0'*32,version='JP2R-state-3',lock='a'*64,seal='0'*64,status='partial')[name]
    elif k=='duplicate':
        assert body(y,f)==b'{"energy_complete":true,'+body(x,f)[1:];return 'duplicate'
    elif k in ('nonfinite','overflow'):
        assert body(y,f)==body(x,f).replace(b'true',b'NaN' if k=='nonfinite' else b'1e999')
        return 'nonfinite'
    else:raise ValueError(k)
    same(obj(y,f),expected)
    return reason

def result(p):
    i=p['id'];g=p['group'];k=p['name'];req=i.split('/')[0]
    v=r['cases'][i]; src=fixtures[v['fixture']];x=src['files'];a=v['actions'];y=v['post'];pre=v.get('pre')
    assert all(h in blobs for doc in (x,y,pre or {},v.get('original',{})) for h in doc.values())
    assert a and all(type(b['accepted']) is bool and b['accepted'] is not p['negative'] and
                      r['start_ns']<=b['started']<=b['ended']<=r['end_ns'] for b in a)
    labels=[q['label'] for q in a]
    errors=[q.get('reason','') for q in a]
    actual=dict(entries=labels,accepted=not p['negative'],pid=r['pid'],elapsed_s=sum(b['ended']-b['started'] for b in a)/1e9)
    if p['negative']:
        assert all(q['error']=='ValueError' and q['reason'] for q in a)
        actual['reasons']=errors
        if pre is not None and g!='postwrite':same(pre,y)
    def reason(key):assert all(key in val for val in errors),(key,errors)
    if req in ('LOG-01','LOG-02'):
        if k=='old_cp':
            assert labels==['resume_450'] and diff(x,y)=={'committed.json'}
            same(obj(y,'committed.json'),dict(obj(x,'committed.json'),version='JP2R-state-3'))
            reason('checkpoint version')
        elif k in ('normal','diagnostic'):
            same(x,y)
            assert labels==[k]
            if k=='normal':reason('incomplete: request diagnostic=True')
            else:
                assert a[0]['value']['diagnostic'] is True and a[0]['value']['id']==live(y)['run_id']
                actual.update(full(y,g))
        else:
            assert labels==['sealed','ordinary','diagnostic','resume','offline']
            reason(receipt_fault(x,y,k))
            assert all(not q['calls'] for q in a)
    elif req=='LOG-03':
        if g=='mode':
            assert v['fixture']==dict(normal='reference',paused='paused',resumed='combined',finalize='interrupt_reference_after_pointer')[k]
            if k=='paused':
                same(x,y);same(a[0]['value'],450)
                actual['calls']=timing(y,0,450,'combined')
            else:
                actual.update(full(y,src['group']))
                assert a[0]['value'] and all(y[n]==h for n,h in a[0]['value'].items())
        elif k=='live':
            same(x,y);same(src['origin'],a[0])
            actual.update(full(y,g))
            assert actual['points']==p['expected']['points'] and abs(actual['center_kWh']-p['expected']['center_kWh'])<1e-8
        elif k=='fake_calls':
            assert labels==['simulate_count_fault'] and v['fault']=='L + 1 after estimate' and 'seal.json' not in y
            reason('dispatch calls.L expected 3 found 4')
        else:
            assert labels==['resume'] and 'seal.json' not in y
            if k in ('pause_pid','wrong_b_rows','fake_pause','unknown_cursor'):
                reason(verify_corruption(x,y,'B_rows' if k=='wrong_b_rows' else k,450 if k=='unknown_cursor' else 0))
            elif k=='borrowed_timing':
                assert diff(x,y)=={'timing_0.json'} and y['timing_0.json']==fixtures['reference']['files']['timing_0.json']
                reason('timing_0.json')
            elif k=='fake_final':
                assert diff(x,y)=={'recovery_3600.json'} and y['recovery_3600.json']==x['recovery_450.json']
                reason('recovery_3600.json')
            elif k=='missing_receipt':
                assert diff(x,y)=={'registered_450.json'} and 'registered_450.json' not in y
                reason('unregistered process record')
            elif k=='masked_digest':
                assert diff(x,y)=={'timing_450.json','registered_450.json'}
                verify_corruption(x,dict(x,**{'timing_450.json':y['timing_450.json']}),'L',450)
                marker=obj(x,'registered_450.json');marker['entries']['timing_450.json']=y['timing_450.json']
                same(marker,obj(y,'registered_450.json'));reason('calls.L expected 3 found 4')
            else:raise ValueError(k)
    elif req=='LOG-04':
        assert labels==dict(postwrite=['resume_with_write_hook'],sealed=['ordinary','offline'],finalize=['resume'])[g]
        orig=v['original'] if g=='postwrite' else x
        field=verify_corruption(orig,pre,k,450)
        actual.update(target=field,before=orig.get(field),after=pre.get(field))
        reason(field)
        assert y.get(field)==pre.get(field)
        if g=='postwrite':
            assert 'attempt_450.json' in orig and 'registered_450.json' not in orig
            assert obj(orig,'attempt_450.json')['entries']=={n:orig[n] for n in ['timing_450.json','recovery_450.json']}
            assert a[0]['calls']==fixtures['combined']['origin']['calls']
        else:
            assert all(not q['calls'] for q in a)
        assert ('seal.json' in y)==('complete.json' in y)==(g=='sealed')
        if g=='finalize':
            assert src['at']=='before_seal'
            if k=='dummy':reason('calls fields')
            if k in ('L','B_rows'):reason('calls.'+k)
    else:
        assert req=='LOG-05'
        if p['negative']:
            if k=='rollback':
                assert obj(pre,'committed.json')['cursor']==3600 and labels==['resume_old']
                reason('uncommitted or altered checkpoint')
            elif k=='duplicate_resume':reason('sealed output')
            elif k=='sealed_missing_timing':
                assert diff(x,pre)=={'timing_0.json','complete.json'};reason('timing_0.json')
            elif k=='seal_corrupt':
                assert diff(x,pre)=={'hour.csv','complete.json'} and body(pre,'hour.csv')==body(x,'hour.csv')+b' '
                reason('hour.csv')
            else:raise ValueError(k)
            assert not a[0]['calls']
        else:
            cross=k=='new_process_tail'
            actual.update(full(y,g,cross))
            if cross:
                one=a[0];directory='local/'+r['session'];target=directory+'/cross_process'
                cmd=['python','-B','-X','utf8','run.py','resume','--config',directory+'/cfg_combined/研究园区.json',
                     '--hours','1','--cuts','450','--run','combined','--out',target,'--checkpoint',target+'/checkpoints/450.json']
                same(one['argv'],cmd);same(one['exit'],0)
                assert one['script']==sha(N/'run.py') and one['cwd']=='.' and one['pid']>0 and not one['stderr']
                same(loads(one['stdout'].splitlines()[-1]),live(y))
                same(one['worker'],process_fields(obj(y,'timing_450.json')))
                actual['process_route']=exercise(one['worker'],one['pid'],r['pid'])
                assert diff(x,pre)=={'segments.csv.gz'} and body(pre,'segments.csv.gz')==body(x,'segments.csv.gz')+b'uncommitted'
                assert body(y,'segments.csv.gz')==body(fixtures['combined']['files'],'segments.csv.gz')
                assert y['checkpoints/450.json']==x['checkpoints/450.json']
                actual.update(launcher=one['pid'],worker=obj(y,'timing_450.json')['pid'],tail=11)
            else:
                assert all(not q['calls'] for q in a)
                assert abs(actual['center_kWh']-(15.005264378628858 if k=='missing_with_intent' else p['expected']['center_kWh']))<1e-8
                assert all(y[n]==h for n,h in pre.items() if n.startswith(('timing_','checkpoints/','blocks/','registered_','segments.','binding.','committed.')))
                if k=='first_last':
                    assert labels==['first','last'] and [q['value']['start'] for q in a]==[loc(0),loc(3599)]
                    assert all(q['value']['overlap_s']==1 for q in a)
                    same(pre,y)
                else:
                    same(a[0]['value'],live(y))
                    if k=='missing_complete':
                        assert diff(pre,y)=={'complete.json'};same(y,x)
                    else:
                        assert obj(y,'recovery_3600.json')['new_integration_s']==0
                        if k in ('after_pointer','missing_with_intent'):
                            assert actual['missing']==(['timing_0.json'] if g=='reference' else ['timing_450.json','recovery_450.json'])
                            assert not set(y)&set(actual['missing'])
                        else:assert not actual['missing']
            assert obj(pre,'binding.json')['lock']==obj(y,'binding.json')['lock']
            for name in ['quarter.csv','hour.csv','day.csv','month.csv','segments.csv.gz']:assert fixtures[g]['files'][name]==y[name]
    return dict(id=i,expected=p['expected'],actual=actual,passed=True,negative=p['negative'],evidence='audit/log111/raw.json.gz#cases/'+i)
if __name__=='__main__':
    assert __debug__ and sys.argv[1:] in ([],['--record'])
    check_inputs()
    rows=[]
    for p in plan['cases']:
        try:rows.append(result(p))
        except Exception:
            print('Rejected observation:',p['id']);raise
    # Independently replay the first-record path. Editing only the launcher while
    # keeping the worker and all numerical evidence unchanged must fail at linkage.
    probe=next(p for p in plan['cases'] if p['name']=='new_process_tail')
    original=r['cases'][probe['id']]['actions'][0]
    spawned=original['pid'];rejected=[]
    try:
        for wrong in (True,spawned+1,r['pid']):
            original['pid']=wrong
            try:result(probe)
            except ValueError as e:
                assert str(e) in ('typed launch identity','inconsistent parent','worker does not belong to the logged launch')
                rejected.append(str(e))
            else:raise AssertionError('false acceptance of altered launcher')
    finally:original['pid']=spawned
    same(result(probe),next(row for row in rows if row['id']==probe['id']))
    print('Launch controls',rejected)
    data=encode(rows)
    if sys.argv[1:]:atomic(A/'cases.json',data)
    else:require_bytes(A/'cases.json',data)
    print('LOG validated',len(rows),'expected rejections',sum(v['negative'] for v in rows),Counter(v['id'].split('/')[0] for v in rows))

