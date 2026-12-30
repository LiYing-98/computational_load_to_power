"""Collect raw short-case observations for one revision. No acceptance data enter the backend.
Use a trusted local checkout and the existing project Python environment. Do not use -O.
"""
import argparse, csv, hashlib, importlib, json, sys
from pathlib import Path
from datetime import datetime, timedelta
from copy import deepcopy as clone

ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--repo',type=Path,required=True)
ap.add_argument('--revision',choices=['1.3','1.3.2'],required=True)
ap.add_argument('--out',type=Path,required=True,help='Fresh directory')
opt=ap.parse_args()
repo=opt.repo.resolve()
base=repo/'JointPower/step1/revision_1_3'
here=Path(__file__).resolve().parents[1]/'task131'
out=opt.out.resolve()
if out.is_relative_to(base): raise ValueError('1.3 is read-only')
out.mkdir(parents=True,exist_ok=False)
sys.path.insert(0,str(repo))
rev='revision_'+opt.revision.replace('.','_')
name='JointPower.step1.'+rev
be=importlib.import_module(name+'.src.backend')
gpu=importlib.import_module(name+'.src.gpu')
ref=importlib.import_module('step8.revision_2.predict')
for mod in (be,gpu):
    if not Path(mod.__file__).resolve().is_relative_to((base.parent/rev).resolve()):
        raise ValueError('wrong module origin')
def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))
def dump(p,x):
    with (out/p).open('x',encoding='utf8') as f:
        json.dump(x,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write('\n')
with (base/'contracts/rules.csv').open(encoding='utf-8-sig',newline='') as f:
    F={int(r['id']):r['key'] for r in csv.DictReader(f)}
def src(label,l='L0',b='B1'):
    return dict(read(base/'configs/sources'/(label+'.json')),L=l,B=b)
def scenario(key):
    return read(base/('boundary/inputs' if key.startswith(('C','D')) else 'cases')/(key+'.json'))
def patched(key):
    obj=scenario(key)
    for op in read(here/'inputs'/(key+'.patch.json')):
        path=op['path'].split('/')[1:]
        parent=obj
        for word in path[:-1]:
            parent=parent[int(word)] if isinstance(parent,list) else parent[word]
        key2=path[-1]
        if op['op']=='test':
            if parent[key2]!=op['value']: raise ValueError('baseline drift')
        elif op['op']=='remove': del parent[key2]
        elif op['op'] in ['add','replace']: parent[key2]=op['value']
        else: raise ValueError(op)
    return obj
events={}
def record(k,x,op):
    if k in events:raise ValueError(k)
    event=events[k]={'input_sha256':digest(x)}
    try:
        event.update(status='returned',result=op(clone(x)))
    except ValueError as e:
        event.update(status='rejected',error=str(e))
    except Exception as e:
        event.update(status='error',error=type(e).__name__+' '+str(e))
def resolve(x):
    y=gpu.resolve(x)
    return {k:y[k] for k in ('available','available_pairs','missing','missing_inputs')}
def validate(x):
    y=be.validate_config(x['config'],x['schedule'])
    return dict(layout=y.get('physical_layout_valid'),response=y)
def ready(x):
    return be.resolve_models(x['config'],x['schedule'])['G']['readiness']
def compact(y):
    h=y['segments'][0]['hosts'][0]
    return dict(summary={k:y['summary'][k] for k in ('center_kWh','server_kWh','coverage','train_cpu_kWh')},
                first_host={k:h.get(k) for k in ('C_W','R_W','B_W','AC_W')},
                common={k:digest(y[k]) for k in ('summary','quarter','hour','training_stats','checkpoint')})
def sim(x):
    x['config']['emit_host_power']=True
    return compact(be.simulate_period(**x))
# Metering: direct, split, host, job, inference. Reuse source fixtures, never old results.
x=scenario('C04')
record('B01',x,sim)
x=patched('C04')
record('B02',x,validate)
record('B03',x,sim)
del x['config']['hosts']['0']['power']['Cp_W']
record('B04',x,sim)
for k,b in [('B05',200),('B06',350)]:
    x=patched('C04')
    x['config']['hosts']['0']['power']['B_W']=b
    record(k,x,sim)
x['config']['hosts']['0']['power']['path']='split'
record('B07',x,sim)
x['config']['hosts']['0']['power']['B_W']=100
record('B08',x,sim)
for k,drop in [('B09','R_W'),('B10','C_W')]:
    x=scenario('shared')
    p=x['config']['hosts']['H1']['power']
    p.update(path='direct',B_W=100)
    del p[drop]
    record(k,x,validate)
for k,n in [('B11','C01'),('B12','C05'),('B13','C06')]:
    record(k,scenario(n),sim)
# Static availability, independent of whether any L binary is installed.
x=src('base_L4')
record('M01',x,resolve)
del x['context']['model_type']
record('M02',x,resolve)
record('M03',dict(x,L='L4',B='B5'),resolve)
x['context']['model_type']='gemma3_text'
record('M04',x,resolve)
x=src('base_L0')
x['features'].update({F[3]:'fp32',F[8]:32,F[7]:125})
record('M05',x,resolve)
x['features'][F[14]]=None
record('M06',x,resolve)
for k,s in [('M07','missing_p90'),('M08','explicit_null_p90'),('M09','no_KV'),('M10','no_expert_basis')]:
    record(k,src(s),resolve)
for k,v in [('T01',[256,128,350,370,50,384,100]),('T02',[256,128,350,370,50,384,10]),
            ('T03',[178,306,350,370,50,384,100]),('T04',[256,128,128,128,50,384,10])]:
    x=src('base_L4','L4','B5')
    x['features'].update({F[i]:a for i,a in enumerate(v,47)})
    record(k,x,resolve)
for k,s in [('T05','constant_lengths'),('T06','single_length'),('T07','two_lengths')]:
    record(k,src(s),resolve)
for k,w,e in [('E01',None,7),('E02',None,8),('E03',1535,None),('E04',1536,None),
              ('E05',1536,7),('E06',1536,8)]:
    x=src('legacy_ready','L4','B5')
    c=x['context']=dict(model_type='qwen3_moe',shared_absence_basis='transformers4571_modeling_qwen3_moe')
    if w is not None:c['moe_intermediate_size']=w
    if e is not None:c['active_expert_count']=e
    record(k,x,resolve)
record('E07',src('legacy_ready','L4','B5'),resolve)
# Validation only. No L prediction made in the cross-host cases.
for k in ('X01','X02','X03','X04','X05','X06'):
    x=scenario('cross')
    c=x['config']
    d=c['deployments']['G']
    if k in ('X01','X06'): c['hosts']['H2']['limit_W']=900
    if k=='X02': d.update(slot_weights={'i2':[0.5]*4},weight_source='fixture')
    if k=='X03': d.update(slot_weights={'i2':[0.25]*4},weight_source='   ')
    if k=='X04': d.update(slot_weights={'i2':[True,0,0,0]},weight_source='fixture')
    if k=='X06': d.update(slot_weights={'i2':[.1,.2,.3,.4],'i3':[.25]*4},weight_source='fixture')
    record(k+'v',x,validate)
    record(k+'r',x,ready)
# Fresh, disk-roundtripped checkpoints. The task also requires separate CLI processes.
def d02(phase,kind='plain'):
    x=scenario('D02_'+phase)
    if kind=='inactive':
        d=scenario('cross')['config']['deployments']
        del d['G']['L'],d['G']['B']
        x['config']['deployments']=d
    if kind in ('weather','past','future'):
        w=x['weather'][0]
        t=x['schedule']['cuts'][0]
        x['weather']=[dict(w,end=t),dict(w,start=t)]
        if kind=='past': x['weather'][0]['T_out_C']=32
        if kind=='future': x['weather'][1]['T_out_C']=32
    return x
def issue(label,x):
    try:
        x['config']['emit_host_power']=True
        cp=be.simulate_period(**x)['checkpoint']
        if cp is None:raise ValueError('missing checkpoint')
        f='cp_'+label+'.json'
        dump(f,cp)
        return read(out/f)
    except Exception as e:
        print('Cannot issue',label,type(e).__name__,str(e))
        return None
def resume(k,cp,x):
    def operate(z):
        if z['state'] is None:raise RuntimeError('no checkpoint issued')
        z['request']['config']['emit_host_power']=True
        return compact(be.resume_simulation(z['state'],**z['request']))
    record(k,dict(request=x,state=cp),operate)
cp=issue('orig',d02('head'))
record('H01',d02('full'),sim)
resume('H02',cp,d02('tail'))
resume('H03',cp,patched('D02_tail'))
record('H04',patched('D02_full'),sim)
x=d02('tail')
x['schedule']['jobs'][1].update(cpu_policy='direct',Cp_W=500,basis='changed running job')
resume('H05',cp,x)
wcp=issue('weather',d02('head','weather'))
resume('H06',wcp,d02('tail','past'))
record('H07',d02('full','past'),sim)
resume('H08',wcp,d02('tail','future'))
record('H09',d02('full','future'),sim)
icp=issue('inactive',d02('head','inactive'))
resume('H10',icp,d02('tail','inactive'))
record('H11',d02('full','inactive'),sim)
x=d02('tail')
w=x['weather'][0]
t=datetime.fromisoformat(w['start'])
a,b=[(t+timedelta(seconds=i)).isoformat() for i in (150,151)]
x['weather']=[dict(w,end=a),dict(w,start=a,end=b,T_out_C=32),dict(w,start=b)]
resume('H12',cp,x)
# Last test uses only a disposable process. It never edits a file or weight.
def isolation(x):
    saved=clone(ref.PINS['L0'])
    y=gpu.resolve(x)
    original=y['levels']['L0']['identity']['fit_id']
    try:
        try:y['levels']['L0']['identity']['fit_id']='__mutated_by_caller__'
        except (AttributeError,TypeError):pass
        z=gpu.resolve(x)
        return dict(pin_unchanged=ref.PINS['L0']==saved,
                    next_unchanged=z['levels']['L0']['identity']['fit_id']==original==saved['fit_id'])
    finally:
        if ref.PINS['L0']!=saved:
            ref.PINS['L0'].clear()
            ref.PINS['L0'].update(saved)
record('I01',src('base_L0'),isolation)
dump('observed.json',dict(revision=opt.revision,backend=name,events=events))
print('Captured',len(events),'observations in',out/'observed.json')

