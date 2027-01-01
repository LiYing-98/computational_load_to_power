"""Independent replay for archived REC evidence. Standard library only; no production imports."""
import sys,math,io,datetime as dt
from rec_data import *

SEG='segments.csv.gz'
VERSION='JP2R-state-4'
METERS='server shared it cooling aux loss center'.split()
CATEGORIES='infer_gpu train_gpu bare cpu_split residual_split direct whole'.split()+METERS
POWERS=CATEGORIES+'infer_pre train_pre infer_model train_cpu train_residual infer_cpu infer_residual'.split()
ADDITIVE='duration_s active_node_s active_gpu_s unused_gpu_s inference_gpu_s whole_gpu_s train_capped_s infer_capped_s standby_s idle_s off_s center_valid_s valid_s unmet_s out_band_s DX_s FC_s switches shortfall_kWh heat_deficit_kWh'.split()
ZERO=dt.datetime.fromisoformat('2027-01-01T00:00:00+08:00')
def at(t):return (ZERO+dt.timedelta(seconds=t)).isoformat()
def sec(s):
    x=(dt.datetime.fromisoformat(s)-ZERO).total_seconds()
    assert x.is_integer() and s==at(int(x))
    return int(x)
def sha_bytes(b):return hashlib.sha256(b).hexdigest()
def sig(x):return sha_bytes(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode())
def decoded(v):return base64.b64decode(v,validate=True)
def raw(s,k):return decoded(s['data'][k])
def obj(s,k):return parse(raw(s,k))
def table(b):return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'),newline='')))
def fp_bytes(b):return dict(bytes=len(b),sha256=sha_bytes(b))
def hash_for(s,k):return s['files'][k]['sha256']
def compact(s):return {k:v for k,v in s.items() if k!='data'}
def without(z,*keys):return {k:v for k,v in z.items() if k not in keys}
def cursor(s):return s['pointer']['cursor'] if s['pointer'] else 0
def valid_file_table(s):
    for key,v in s.get('data',{}).items():assert s['files'][key]==fp_bytes(decoded(v)),key
    if 'data' in s:
        assert s['run_id']==obj(s,'binding.json')['lock']['id']
        assert s['pointer']==(obj(s,'committed.json') if 'committed.json' in s['files'] else None)
def equal(x,y,k):
    assert math.isfinite(float(x)) and math.isfinite(float(y)),k
    diff=abs(float(x)-float(y))
    tol=0 if k.endswith('_s') or k=='switches' else 1e-10 if k in ('pue','load_factor','entry_fraction') else max(1e-6,abs(float(y))*1e-9)
    assert diff<=tol,(k,x,y,diff)
    return diff
def ck(z):
    assert z['checksum']==sig(without(z,'checksum'))
def audit_seal(s,energy):
    lock=obj(s,'binding.json')['lock']
    assert lock['run']==RUN and lock['scenario']==T and lock['state_version']==VERSION
    seal=obj(s,'seal.json')
    assert set(seal)==set(s['files'])-{'complete.json','seal.json'}
    for k,h in seal.items():assert hash_for(s,k)==h,k
    assert obj(s,'complete.json')['energy_complete'] is energy
    assert obj(s,'complete.json')==dict(version=VERSION,run_id=s['run_id'],lock=sig(lock),seal=hash_for(s,'seal.json'),status='complete',energy_complete=energy)
    stat=obj(s,'static.json')
    assert stat['run_id']==s['run_id']
    for k,h in stat['entries'].items():assert hash_for(s,k)==h
    assert sig(obj(s,'binding.json')['dependencies'])==lock['dependencies']
def expected_owners(jobs,t):
    return {k:v for k,v in jobs.items() if sec(v['start'])<=t<sec(v['end'])}
def verify_membership(cp,jobs,end):
    t=cp['cursor']
    active=expected_owners(jobs,t if t<end else t-1)
    assert set(cp['running'])==active.keys() and len(active)==1
    cards=hosts=0
    for k,r in active.items():
        n=int(r['allocated_gpus']);cards+=n;hosts+=(n+3)//4
        assert cp['running'][k][:3]==[n,t-sec(r['start']),r['end']]
    assert cp['counts']==dict(training=hosts,inference=2,idle=0,standby=3-hosts,off=0,bare=0,inactive=4*hosts-cards,train_gpu=cards,infer_gpu=8,whole_gpu=4*(3-hosts))
    th=cp['thermal']
    assert th['start']==at(t) and th['phase_us']==t%5*1_000_000
    for key,period in [('quarter',900),('hour',3600)]:
        assert cp[key].get('duration_s',0)==t%period and bool(cp[key])==bool(t%period)
def line(r,jobs,thermal,incomplete):
    dt=int(r['duration_s']);t=sec(r['start']);u=sec(r['end'])
    assert dt>0 and t+dt==u and t//900==(u-1)//900 and int(r['weather_hour'])==t//3600
    assert parse(r['thermal_before'])==thermal
    after=parse(r['thermal_after'])
    if after:
        assert after['start']==r['end'] and after['phase_us']==u%5*1_000_000
        assert after['T_C']==float(r['T1_C']) and thermal['T_C']==float(r['T0_C'])
        assert after['mode']==r['mode_end']
    current=expected_owners(jobs,t)
    assert r['jobs_sha256']==sig(sorted(current)) and int(r['active_jobs'])==len(current)
    n=sum(int(v['allocated_gpus']) for v in current.values())
    assert int(r['active_gpu_s'])==n*dt and int(r['active_node_s'])==((n+3)//4)*dt
    x={k:float(r[k]) for k in ADDITIVE}
    for k in POWERS:
        value=r[k+'_kW']
        if value=='':
            assert incomplete and k in METERS
            x[k+'_kWh']=float(r['known_'+k+'_kWh'] or 0)
        else:x[k+'_kWh']=float(value)*dt/3600
        if k in METERS:
            x[k+'_valid_s']=float(r[k+'_valid_s'])
            if not incomplete:
                assert x[k+'_valid_s']==dt
                equal(x[k+'_kWh'],r['known_'+k+'_kWh'],k)
    watts=lambda k:float(r[k+'_kW'])
    equal(watts('server'),math.fsum(watts(k) for k in CATEGORIES[:7]),'server')
    equal(watts('train_gpu'),n*.75,'training cap')
    if not incomplete:
        equal(watts('it'),watts('server')+watts('shared'),'IT')
        equal(watts('center'),watts('it')/.95+(watts('aux')+watts('cooling'))/.98,'branch loss')
        equal(watts('center'),sum(watts(k) for k in ('it','loss','aux','cooling')),'center')
    return after,x
def fold(rows):
    return {k:math.fsum(x[k] for x in rows) for k in rows[0]} if rows else {}
def compare(ledger,expected,incomplete=False,public=False):
    diffs=[]
    for k,v in expected.items():
        if public and k.endswith('_kWh') and k[:-4] in METERS:
            diffs.append(equal(ledger['known_'+k],v,k))
            if incomplete and expected[k[:-4]+'_valid_s']<expected['duration_s']:
                assert ledger[k] in ('',None)
                continue
        diffs.append(equal(ledger[k],v,k))
    return max(diffs,default=0)
def audit_trace(s,jobs,*,diag=False,thermal=True,paused=False):
    valid_file_table(s)
    if not paused:audit_seal(s,not diag)
    rows=table(gzip.decompress(raw(s,SEG)))
    lock=obj(s,'binding.json')['lock']
    end=lock['end'];checkpoints=[*lock['cuts'],end] if not paused else [450]
    expected_grid=sorted({*range(0,checkpoints[-1]+1,900),*checkpoints})
    assert [sec(r['start']) for r in rows]+[sec(rows[-1]['end'])]==expected_grid
    th=obj(s,'binding.json')['initial'];energy=[];last=0
    for r in rows:
        assert sec(r['start'])==last
        th,x=line(r,jobs,th,diag)
        energy.append(x);last=sec(r['end'])
    groups=[];maxerr=0;prefix={};parent=None;parts=[];offset=0;start=0
    data=raw(s,SEG)
    def sample(a,t):return fold([x for r,x in zip(rows,energy) if a<=sec(r['start'])<t])
    for t in checkpoints:
        qkey='blocks/'+str(t)+'.json.gz'
        block=parse(gzip.decompress(raw(s,qkey)))
        assert len(block)==t//900-start//900
        groups.extend(block)
        if thermal:
            key='checkpoints/'+str(t)+'.json'
            cp=obj(s,key)
            ck(cp);verify_membership(cp,jobs,end)
            assert cp['version']==VERSION and cp['lock']==lock and cp['time']==at(t) and cp['cursor']==t
            assert cp['binding_hash']==hash_for(s,'binding.json') and cp['static_sha']==hash_for(s,'static.json')
            assert cp['previous']==prefix and cp['parent']==parent
            sub=[r for r in rows if start<=sec(r['start'])<t]
            chunk=data[offset:cp['offset']]
            part=dict(start=at(start),end=at(t),start_s=start,end_s=t,offset=offset,bytes=len(chunk),
                      sha256=sha_bytes(chunk),events=len(sub),quarters=qkey.split('/')[-1],
                      quarter_sha256=hash_for(s,qkey),quarter_count=len(block))
            parts.append(part)
            assert cp['parts']==parts and cp['thermal']==parse(sub[-1]['thermal_after'])
            assert len(gzip.decompress(chunk).decode().splitlines())==len(sub)+(not start)
            for k,a in [('sums',0),('quarter',t-t%900),('hour',t-t%3600)]:
                maxerr=max(maxerr,compare(cp[k],sample(a,t)))
            prefix[key]=hash_for(s,key)
            pointer=dict(version=VERSION,run_id=s['run_id'],cursor=t,path=key.split('/')[-1],
                         sha256=prefix[key],base=start,parent=parent,part=part,static_sha=cp['static_sha'])
            pointer['checksum']=sig(pointer);parent=sig(pointer);offset=cp['offset']
        start=t
    if thermal:assert s['pointer']==pointer and offset==len(data)
    else:assert s['pointer'] is None and not any(x.startswith('checkpoints/') for x in s['files'])
    if paused:return dict(events=len(rows),cursor=450,max_error=maxerr,offset=offset)
    assert len(groups)==end//900 and len(rows)==len(expected_grid)-1
    first=None
    for key,period in [('quarter',900),('hour',3600),('day',86400),('month',31*86400)]:
        windows=table(raw(s,key+'.csv'))
        assert len(windows)==(end+period-1)//period
        for i,r in enumerate(windows):
            a=i*period;b=min(a+period,end)
            assert r['start']==at(a) and r['end']==at(b)
            expected=sample(a,b)
            maxerr=max(maxerr,compare(r,expected,diag,True))
            if key=='quarter':
                assert groups[i]['start']==r['start'] and groups[i]['end']==r['end']
                maxerr=max(maxerr,compare(groups[i],expected,diag,True))
                if not i:first=groups[i]['center_kWh']
    z=obj(s,'summary.json')
    assert z['run_id']==s['run_id'] and z['energy_complete'] is (not diag) and z['thermal_complete'] is thermal
    assert z['run']==RUN and z['duration_s']==end and z['quarters']==end//900 and z['hours']==end//3600
    all_values=fold(energy)
    maxerr=max(maxerr,compare(z,all_values,diag,True))
    assert z['active_gpu_s']==sum(int(v['allocated_gpus'])*max(0,min(end,sec(v['end']))-max(0,sec(v['start']))) for v in jobs.values())
    if not diag:
        equal(z['pue'],all_values['center_kWh']/all_values['it_kWh'],'pue')
        equal(z['load_factor'],all_values['center_kWh']*3600/end/max(q['center_kWh']*4 for q in groups),'load_factor')
        if end==3600:
            equal(z['center_kWh'],HOUR,'center');equal(z['server_kWh'],11.600229788408623,'server')
            equal(z['train_gpu_kWh'],3.75,'train');equal(first,HOUR/4,'first quarter')
    else:
        assert z['center_valid_s']==0 and z['valid_s']==(end if thermal else 0)
        assert all(z[k] is None for k in ('center_kWh','mean_kW','peak_15m_kW','pue','load_factor','peak_hour_kW'))
    return dict(events=len(rows),quarters=len(groups),segments_sha256=hash_for(s,SEG),center_kWh=z['center_kWh'],
                first_quarter_kWh=first,train_gpu_kWh=z['train_gpu_kWh'],active_gpu_s=z['active_gpu_s'],
                max_error=maxerr,energy_complete=z['energy_complete'],thermal_complete=thermal,offset=offset,cursor=cursor(s))
def audit_query(q,s,start,end,diag=False):
    assert q['ok'] and q['action']=='query'
    a=q['value']
    assert a['start']==at(start) and a['end']==at(end) and a['diagnostic']==diag
    assert a['run_id']==s['run_id'] and a['ledger_sha256']==hash_for(s,'effective.json')
    expected=[r for r in table(gzip.decompress(raw(s,SEG))) if r['start']<a['end'] and r['end']>a['start']]
    assert expected and [u['record'] for u in a['segments']]==expected
    for r,u in zip(expected,a['segments']):
        assert u['overlap_s']==min(end,sec(r['end']))-max(start,sec(r['start']))
    assert sum(x['overlap_s'] for x in a['segments'])==end-start
    return without(a,'run_id','ledger_sha256')

