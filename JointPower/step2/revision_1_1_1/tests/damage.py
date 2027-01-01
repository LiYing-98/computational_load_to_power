"""Cold and warm public API and separate CLI tests against private copies only."""
from core import *
from JointPower.step2.revision_1_1_1.src.engine import jp
import io
D=N/'results/C/compat750'; p0='2027-01-01T00:00:00+08:00'
def tamper(d,k,mode):
    p=d/k
    if mode=='missing':p.unlink();return
    if mode=='truncate':p.write_bytes(p.read_bytes()[:23]);return
    if mode=='exchange':
        file=N/'results/C/rated'/k
        assert sha(file)!=sha(p);shutil.copy2(file,p);return
    if mode=='training':
        v=read(p);assert v['table']['5']['scenario_W']==750;v['table']['5']['scenario_W']=700;save(p,v)
        with gzip.open(d/'segments.csv.gz','rt') as f:assert float(next(csv.DictReader(f))['train_gpu_kW'])==3.75
    elif mode=='inference':
        with gzip.open(p,'rt',newline='') as f:rows=list(csv.DictReader(f))
        x=next(x for x in rows if x['group']=='Live' and x['start']==p0);assert float(x['used_W'])==1500
        x['used_W']='1234';br.write(p,rows)
    else:
        a=bytearray(p.read_bytes());a[len(a)//2]^=1;p.write_bytes(a)
def trace():
    from cmd111 import plan,LOCK,ordered
    declaration=plan()['commands']
    receipts={}
    def captured(key,z,**extra):
        spec=declaration[key]
        ordered(key,z['command'],[part.replace('{core}',rel(ROOT)) for part in spec['argv_ordered']])
        if z['exit']!=spec['expected_target_exit']:raise ValueError(key+' unexpected return')
        receipts[key]=dict(sha256=sha(L/(key+'.json')),target_pid=z['pid'],**extra)
    variants=[('training.json','training'),('inference.csv.gz','inference'),('training.csv.gz','byte'),('deployments.json.gz','byte'),('weather.csv.gz','byte'),('binding.json','byte'),('summary.json','byte'),('segments.csv.gz','byte'),('binding_ledger.csv','byte'),('input.json','missing'),('selection.json.gz','truncate'),('effective.json','exchange'),('blocks/259200.json.gz','byte'),('checkpoints/259200.json','byte'),('static.json','byte'),('seal.json','byte'),('quarter.csv','exchange'),('complete.json','missing')]
    for i,(k,m) in enumerate(variants):
        root=ROOT/('bad'+str(i));shutil.copytree(D,root)
        q=lambda:api.query_window(None,'C',root,p0,cache=cache,version=read(D/'summary.json')['business_version'])
        pattern='no final receipt' if k=='complete.json' else 'missing or foreign '+k if m=='missing' else 'integrity '+k
        if i==0:
            ref=q();assert ref['segments'] and ref['run_id']==read(D/'summary.json')['run_id']
        tamper(root,k,m)
        reject('R5.03','query.cold.'+str(i),pattern,q)
        shutil.copy2(D/k,root/k)
        assert q()['segments']
        tamper(root,k,m)
        reject('R5.03','query.warm.'+str(i),pattern,q)
        key='query_cli_'+str(i)
        x=call(key,N/'run.py','query','--config','C','--out',root,'--start',p0,ok=False)
        captured(key,x,file=k,pristine=sha(D/k),altered=sha(root/k) if (root/k).exists() else None)
        record('R5.03',key,pattern,x['stderr'],x['exit']==1 and pattern in x['stderr'],True,exit=x['exit'])
        save(DEST/'trace_cases.json',cases)
    for i,args in enumerate([['query','--config','C','--out',D,'--start',p0,'--seconds','0'],['query','--config','C','--out',D,'--start',p0,'--run','high'],['resolve','--config','C','--hours','1'],['simulate','--config','C','--out',ROOT/'err','--hours','0'],['simulate','--config','C','--out',ROOT/'err','--hours','1','--hours','2']]):
        why=['seconds: positive integer','requested run mismatch','unrecognized arguments','hours: positive integer','duplicate flag'][i]
        key='option_cli_'+str(i)
        x=call(key,N/'run.py',*args,ok=False)
        captured(key,x)
        record('R3.03',key,why,x['stderr'],x['exit'] in (1,2) and why in x['stderr'],True,exit=x['exit'])
    marker=dict(worker=os.getpid(),ppid=os.getppid(),created_ns=int(ROOT.name.split('_')[1]),root=rel(ROOT),
                plan=LOCK,interpreter=sha(Path(sys.executable)),script=sha(Path(__file__)),receipts=receipts)
    print('CMD111 '+json.dumps(marker,separators=(',',':')),flush=True)
def resume():
    d=ROOT/'paused'
    a=dict(cuts=[101,453],hours=1,cache=cache)
    api.simulate_annual(None,'C',d,stop=453,**a)
    cp='checkpoints/453.json'
    def restart(root,**opt):return api.resume_annual(root/cp,None,'C',root,**dict(a,**opt))
    for k in 'training.json training.csv.gz inference.csv.gz deployments.json.gz input.json effective.json weather.csv.gz selection.json.gz binding.json blocks/101.json.gz checkpoints/101.json'.split():
        dest=ROOT/('tamper'+str(len(cases)));shutil.copytree(d,dest);tamper(dest,k,'byte')
        reject('R5.04','resume.'+k,'integrity '+k,lambda:restart(dest))
    for k in ['running','counts','thermal','time','quarter','hour','sums','lock','history','weather','slot','age']:
        dest=ROOT/k;shutil.copytree(d,dest);x=read(dest/cp)
        if k=='age':x['running']['C1'][1]+=1
        elif k=='slot':x['running']['C1'][3]='bad slot'
        elif k=='history':x['parts'][0]['end']=br.jp.iso(br.jp.stamp(x['parts'][0]['end'])-1)
        elif k=='weather':x['lock']['weather']='new future'
        elif k=='thermal':x[k]['T_C']+=.1
        elif k=='time':x[k]=br.jp.iso(br.jp.stamp(x[k])+1)
        elif k in ('quarter','hour','sums'):x[k]['duration_s']+=1
        else:x[k]={}
        x.pop('checksum');x['checksum']=br.sig(x);save(dest/cp,x)
        reject('R5.04','checkpoint.'+k,'altered checkpoint',lambda:restart(dest))
    dest=ROOT/'history_segment';shutil.copytree(d,dest);tamper(dest,'segments.csv.gz','byte')
    reject('R5.04','checkpoint.segment','history digest',lambda:restart(dest))
    reject('R5.04','checkpoint.run','checkpoint mismatch run',lambda:restart(d,run='alternative'))
    reject('R5.04','checkpoint.order','altered checkpoint',lambda:api.resume_annual(d/'checkpoints/101.json',None,'C',d,**a))
    reject('R5.04','checkpoint.query','no final receipt',lambda:api.query_window(None,'C',d,0))
    # Actual settings and weather dependency mismatches, using isolated files and no edited module globals.
    alt=setting(ROOT/'alternative',[('s.spec.weather_source','other')])
    reject('R5.05','checkpoint.future','weather_source',lambda:api.resume_annual(d/cp,None,alt,d,**a))
    w=ROOT/'weather.csv'
    data=br.plant.SOURCE.read_bytes();w.write_bytes(data[:-8]+b'FUTURE')
    reject('R5.05','checkpoint.future.bytes','SHA-256',lambda:br.plant._source(w))
    prev=read(d/cp); f=d/'segments.csv.gz'
    with f.open('ab') as fd:fd.write(b'uncommitted power loss')
    z=restart(d)
    api.simulate_annual(None,'C',ROOT/'normal',**a)
    record('R5.04','checkpoint.partial_tail','verified prefix + exact fresh output',dict(committed=prev['offset'],recovered=z['center_kWh']),sha(f)==sha(ROOT/'normal/segments.csv.gz'))
    reject('R5.04','checkpoint.duplicate','sealed output',lambda:restart(d))
    x=br.read(A/'cross/input.json');origin=jp.stamp(x['schedule']['start']);iso=lambda i:jp.iso(origin+i)
    early=dict(x,schedule=dict(x['schedule'],end=iso(3600)));prev=jp.simulate_period(**early)['checkpoint']
    tail=deepcopy(dict(x,schedule=dict(x['schedule'],start=iso(3600),end=iso(4500))))
    tail['weather'][1]['T_out_C']+=1
    good=jp.resume_simulation(prev,**tail);same=jp.simulate_period(**dict(tail,schedule=dict(tail['schedule'],start=iso(0))))
    record('R5.05','JP132.future','same new weather',good['checkpoint']['checksum'],good['checkpoint']==same['checkpoint'])
    br.save(A/'state/future.json.gz',dict(previous=prev,suffix=tail,reply=good,continuous=same))
    for name,why in [('second','history'),('assignment','history'),('dependency','signature'),('thermal','checksum')]:
        g=deepcopy(tail);p=deepcopy(prev)
        if name=='second':g['weather'][0]['end']=iso(3599)
        if name=='assignment':g['schedule']['jobs'][0]['basis']+=' changed'
        if name=='dependency':
            p['signature']='0'*64;p['checksum']=jp.digest({k:v for k,v in p.items() if k!='checksum'})
        if name=='thermal':p['thermal']['T_C']+=0.1
        reject('R5.04','JP132.'+name,why,lambda:jp.resume_simulation(p,**g))
if __name__=='__main__':
    for f in sys.argv[1:]:
        globals()[f]();save(DEST/(f+'_cases.json'),cases);cases.clear()
