"""Four way public argument contract. Boolean substitutions, unknown and duplicate inputs are rejected."""
from core import *
from JointPower.step2.revision_1_1_1.src import guard
from inspect import signature
from JointPower.step2.revision_1_1_1.src.engine import simulate_annual
from JointPower.step2.revision_1_1_1.src.trace import query_window
def main():
    d=ROOT/'scenario';p=setting(d)
    start='2027-01-01T00:00:00+08:00';ver=read(p)['business_version']
    a=dict(config=p,source=C)
    x=api.inspect_inputs(C,cache);selections=api.resolve_bindings(C,p,cache)
    assert x['seconds']==259200 and len(selections)==3 and all(v['readiness']['instance_metering_ready'] for v in selections.values())
    book=read(N/'configs/stress.json')
    alt=d/'separate.json';save(alt,dict(book,low=.85))
    def run(name,**kw):return api.simulate_annual(out=ROOT/name,**a,**kw)
    default=run('default')
    explicit=run('base',hours=72,cuts=[],stop=None,cache=None,emit_host_power=False,stress=None,design=None,run='base')
    assert sha(ROOT/'default/quarter.csv')==sha(ROOT/'base/quarter.csv')
    spec=dict(cuts=[431],cache=cache,emit_host_power=True,run='renamed',hours=1,stress='low',design=alt)
    pause=run('selected',stop=431,**spec)
    cp=ROOT/'selected/checkpoints/431.json'
    full=api.resume_annual(cp,C,p,ROOT/'selected',**spec)
    lock=read(cp)['lock']
    assert lock['design']['sha256']==sha(alt) and lock['design']['factor']==.85
    assert full['hours']==1 and full['run']=='renamed'
    with gzip.open(ROOT/'selected/segments.csv.gz','rt') as f:
        y=next(csv.DictReader(f));assert len(json.loads(y['host_W']))==5
    assert read(ROOT/'selected/input.json')['cache_hit']
    def q(**kw):return api.query_window(C,p,ROOT/'default',start,**kw)
    q0=q();q1=q(seconds=900,host=None,job=None,instance=None,run='base',version=ver,cache=None,diagnostic=False)
    assert q0==q1
    z=q(host='H03',slot=2,instance='Live_000001',cache=cache,version=ver,diagnostic=True,seconds=15)
    row=z['segments'][0]
    assert row['host']['slots'][2]['owner']=='Live_000001' and row['overlap_s']==15 and z['diagnostic']
    tr=q(job='C1')['segments'][0]['training'];assert tr['age_s']==3600
    q2=api.query_window(C,p,ROOT/'selected',start,seconds=15,run='renamed',stress='low',design=alt)
    assert q2['run_id']==full['run_id']
    valid=dict(hours=full['hours'],run=full['run'],cuts=lock['cuts'],stop=pause['paused'],cache=read(ROOT/'selected/input.json')['cache_hit'],emit_host_power=len(json.loads(y['host_W'])),stress=lock['design']['tier'],design=lock['design']['factor'],seconds=row['overlap_s'],host=row['host']['host_id'],slot=row['host']['slots'][2]['slot'],instance=row['inference'][0]['instance'],job=tr['row']['job_id'],version=z['version'],diagnostic=z['diagnostic'])
    defaults=dict(hours=72,run=default['run'],cuts=[],stop='completed',cache=False,emit_host_power=False,stress='not used',design='not opened',seconds=q0['segments'][0]['overlap_s'],host='unfiltered',slot='unfiltered',instance='unfiltered',job='unfiltered',version=q0['version'],diagnostic=q0['diagnostic'])
    bad=dict(hours=(False,'positive integer'),run=('','run:'),cuts=([True],'cuts:'),stop=(0,'stop:'),cache=(p,'File exists'),emit_host_power=(1,'emit_host_power'),stress=('off','tier conflict'),design=(alt,'design requires'),seconds=(0,'positive integer'),host=('None','host filter'),slot=(-1,'slot filter'),instance=('BAD','instance filter'),job=('BAD','job filter'),version=('bad','business version'),diagnostic=(1,'diagnostic:'))
    for key,v in valid.items():
        for variant,target in [('base',defaults[key]),('omitted',defaults[key]),('valid',v)]:
            record('R1.03','api.'+key+'.'+variant,'observed documented consumer',target,True,command='tests/options.py',evidence='selected' if variant=='valid' else variant)
        val,err=bad[key]
        fn=(lambda:q(**{key:val})) if key in ('seconds','host','slot','job','instance','version','diagnostic') else lambda:run('bad',**{key:val})
        if key=='cache':
            file=next(cache.glob('*.idx'));raw=file.read_bytes();file.write_bytes(raw[:-1])
            fn=lambda:api.inspect_inputs(C,cache);err='business cache integrity'
        reject('R1.03','api.'+key+'.invalid',err,fn)
        if key=='cache':file.write_bytes(raw)
    for i,bad in enumerate([0,-1,2.5,True,73]):
        reject('R3.03','hours.'+str(i),'whole-hour' if bad==73 else 'positive integer',lambda:run('bad',hours=bad))
    for i,bad in enumerate([0,-1,2.5,True,259201]):
        reject('R3.03','seconds.'+str(i),'outside period' if bad==259201 else 'positive integer',lambda:q(seconds=bad))
    reject('R3.03','query.run.high','requested run mismatch',lambda:q(run='high'))
    reject('R3.03','unexpected','unexpected keyword',lambda:run('bad',unexpected=123))
    baseline=read(p)
    for k in ['limit_W','actions','weather','hours','stress','emit_host_power','filter','Rp_W']:
        save(p,dict(baseline,**{k:500}))
        reject('R3.02','misplaced.'+k,'unknown field',lambda:run('bad'))
    for i,exp in enumerate(['"hours":0,"hours":2','"notes":{"x":NaN}','"notes":{"x":1e999}']):
        p.write_text('{'+exp+'}',encoding='utf8')
        reject('R3.01','json.'+str(i),'duplicate JSON key' if i==0 else 'non-finite',lambda:run('bad'))
    for key in baseline:
        c=deepcopy(baseline);del c[key];save(p,c)
        if key=='notes':assert br.opt(p)[1]==c
        else:reject('R3.01','missing.'+key,'missing fields',lambda:run('bad'))
    save(p,baseline)
    record('R3.01','public.inspect','verified full business and ready groups',dict(seconds=x['seconds'],groups=list(selections)))
    save(DEST/'api_cases.json',cases)
if __name__=='__main__':main()
