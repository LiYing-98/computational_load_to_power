"""Test cold/warm physical caches by recording calls to the actual two predictors."""
from pathlib import Path
import argparse,json,math,subprocess,sys
from copy import deepcopy
from unittest.mock import patch
N=Path(__file__).absolute().parents[1]

def run(out):
    from .guard import protect
    protect()
    from ..src import backend as m,gpu as g,schema as sc
    from ..cli import load_case
    root=out/'evidence/physical'
    x=load_case(N.with_name('revision_1_3_1')/'cases/cross.json')
    x['config']['hosts']['H2']['limit_W']=500
    def variant(label):
        y=deepcopy(x)
        c,s=y['config'],y['schedule']
        a,b=c['hosts'].values()
        load=s['loads'][0]
        if label=='uniform':
            a['limit_W']=[1000]*4+[750]*4
            b['limit_W']=750
        elif label=='source':a['limit_W']=1000
        elif label=='reverse':load['instances']['i2'].reverse()
        elif label=='rebind':
            d=load['instances']
            d['i2'],d['i3']=d['i3'],d['i2']
            for k in ['i2','i3']:c['bindings']['instance/'+k][0]['slots']=deepcopy(d[k])
        elif label=='legacy':c['deployments']['G'].update(slot_weights={'i2':[True,1,0,0]},weight_source='   ')
        elif label=='near':
            a=str(math.nextafter(.23,1))
            load.update(rho_exec=a,rho_online_exec='0',rho_batch_exec=a)
        elif label=='missing':
            b.pop('gpu_tdp_W')
            b['limit_W']=[500,500,500,None,500,500,500,500]
        return y
    rows=[]
    l,b=g.ref.ReferencePower.predict,g.raw.predict
    counts=[0,0]
    def left(*a,**kw):
        counts[0]+=1
        return l(*a,**kw)
    def right(*a,**kw):
        counts[1]+=1
        return b(*a,**kw)
    with patch.object(g.ref.ReferencePower,'predict',left),patch.object(g.raw,'predict',right):
        for route in ['request','segment']:
            cache={}
            for label in ['tight','uniform','tight','source','reverse','rebind','near','legacy','missing','tight']:
                y=variant(label)
                s=y['schedule']
                c,_=sc.prepare(y['config'],s)
                dep=c['deployments']['G']
                load=s['loads'][0]
                slots=load['instances']['i2']
                lim=[sc.limit(c['hosts'][h],i) for h,i in slots]
                def invoke(cache):
                    if route=='request':
                        return [g.predict(dep,sc.ratio(load),cache=cache,physical=(slots,lim))]
                    a,b=s['start'],s['end']
                    return m._compute(c,s,a,b,sc.stamp(b)-sc.stamp(a),y['weather'][0],{},m.facility.initial(c['site'],a),cache)['inference']
                for mode in ('cached','disabled'):
                    counts[:]=[0,0]
                    z=invoke(cache if mode=='cached' else None)
                    primary=z[0] if route=='request' else next(i for i in z if i['instance_id']=='i2')
                    rows.append(dict(route=route,label=label,mode=mode,calls=counts[:],hits=sum(i['cache_hit'] for i in z),
                       instances=len(z),slots=slots,limits=lim,receipt=deepcopy(primary)))
                    primary['card_meter'][0]['used_W']=-77
    sc.save(root/'sequences.json',rows)
    for label in ('tight','missing'):
        y=variant(label)
        c,s=y['config'],y['schedule']
        t=sc.iso(sc.stamp(s['start'])+317)
        a=deepcopy(y)
        a['schedule']['end']=t
        d=deepcopy(y)
        d['schedule']['start']=t
        cp=m.simulate_period(**a)['checkpoint']
        methods=dict(validate=m.validate_config(c,s),resolve=m.resolve_models(c,s),simulate=m.simulate_period(**y),
            snapshot=m.predict_snapshot(y,c,m.facility.initial(c['site'],s['start'])))
        folder=root/label
        sc.save(folder/'full.json',y)
        if cp:
            methods['resume']=m.resume_simulation(cp,**d)
            sc.save(folder/'head.json',a)
            sc.save(folder/'tail.json',d)
            sc.save(folder/'checkpoint.json',cp)
        sc.save(folder/'python.json',methods)
        for name in methods:
            options=['--initial'] if name=='snapshot' else ['--checkpoint',str(folder/'checkpoint.json')] if name=='resume' else []
            f=folder/('tail.json' if name=='resume' else 'full.json')
            subprocess.run([sys.executable,'-B','-X','utf8','-m','JointPower.step1.revision_1_3_2.cli',name,str(f),*options,
                           '--out',str(folder/(name+'.json'))],check=True,cwd=sc.ROOT)
    errors={}
    for k,v in [('duplicate','{"slot_weights":[],"slot_weights":0}'),('infinite','{"weight_source":1e400}'),('nan','{"slot_weights":NaN}')]:
        p=root/(k+'.txt')
        p.write_text(v,'utf8')
        try: load_case(p)
        except ValueError as ex:errors[k]=str(ex)
    sc.save(root/'strict.json',errors)

def review(out):
    read=lambda f:json.loads(f.read_bytes())
    root=out/'evidence/physical'
    raw=read(root/'sequences.json')
    control={}
    records={}
    calls=hits=0
    for r in raw:
        z=r['receipt']
        w=r['instances']-r['hits']
        calls+=w;hits+=r['hits']
        assert r['calls']==[w,w]
        base=(r['route'],r['label'])
        normalized=dict(z,cache_hit=False)
        assert control.setdefault(base,normalized)==normalized
        if r['mode']=='disabled':
            assert not r['hits']
            continue
        d=records.setdefault(r['route'],{})
        key=z['cache_key']
        assert z['cache_hit']==(key in d or r['route']=='segment' and r['label']=='rebind')
        d[key]=z
        assert len(z['card_meter'])==len(r['slots'])==4
        pre=z['ref_W']*z['k_raw']/4
        for c,slot,(lim,src) in zip(z['card_meter'],r['slots'],r['limits'],strict=True):
            assert [c['host_id'],c['slot']]==slot and [c['limit_W'],c['limit_source']]==[lim,src]
            assert c['used_W']==(None if lim is None else min(lim,pre))
    for route,d in records.items():
        assert len(d)==7 and control[route,'tight']==control[route,'legacy']
        a=control[route,'tight'];b=control[route,'uniform']
        assert a['limit_W']==b['limit_W']==3000 and a['used_W']<b['used_W']
        assert control[route,'near']['rho']==math.nextafter(.23,1)
    assert len(records)==2 and len(raw)==40 and hits>0
    commands=0
    for label in ['tight','missing']:
        f=root/label
        py=read(f/'python.json')
        assert len(py)==(5 if label=='tight' else 4)
        for k,v in py.items():
            assert v==read(f/(k+'.json'))
            commands+=1
        assert py['snapshot']['segment']==py['simulate']['segments'][0]
        if 'resume' in py:
            assert py['resume']['segments'][0]['inference']==py['simulate']['segments'][0]['inference']
    errors=read(root/'strict.json')
    assert set(errors)=={'duplicate','infinite','nan'} and 'duplicate' in errors['duplicate'] and all('non-finite' in errors[k] for k in ('nan','infinite'))
    return dict(tested=len(control)+commands+3,expected_rejections=3,passed=len(control)+commands+3,commands=commands,
                calls_per_model=calls,hits=hits,misses=calls,steps=len(raw))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    run(p.parse_args().out.resolve())
