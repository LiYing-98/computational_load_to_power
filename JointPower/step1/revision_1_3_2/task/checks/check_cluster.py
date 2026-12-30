"""Independent JP 1.3.2 acceptance. Reference mode reads fixed inputs and archived control powers only.
Live mode requires the actual project environment, all professional weights and the new public backend.
"""
import argparse, json, math, sys
from copy import deepcopy
from importlib import import_module
from pathlib import Path

PACK=Path(__file__).resolve().parents[1]
AB=1e-6
def require(b,message):
    if not b: raise ValueError(message)

def close(x,y,k):
    if y is None:
        require(x is None,k+' must be null')
    else:
        require(type(x) in (int,float) and math.isfinite(x) and math.isclose(x,y,abs_tol=AB,rel_tol=1e-9),
                f'{k} expected {y!r} got {x!r}')

def read(p):return json.loads(p.read_bytes())
def total(a):return None if None in a else math.fsum(a)
def per_card(P,L):
    mean=P/len(L)
    return [None if v is None else min(mean,v) for v in L]
def compare(a,b,n):
    require(type(a)==list and len(a)==len(b),n+' cardinality')
    for j,(x,y) in enumerate(zip(a,b)):close(x,y,n+' slot '+str(j))
def vectors(gpu):
    rec=[]
    for case in read(PACK/'fixtures/card_vectors.json'):
        k=case['id']; p=case['precap_W']; ls=case['limits_W']
        expected=per_card(p,ls)
        compare(expected,case['expected_W'],k)
        close(total(expected),case['total_W'],k)
        if gpu is not None:
            v=gpu.meter_cards(p,deepcopy(ls))
            compare(v,expected,k)
            close(total(v),case['total_W'],k)
        rec.append(dict(id=k,W=expected,total_W=total(expected)))
    return rec
def negatives(gpu):
    out=[]
    for name,L in [('empty',[]),('boolean',[True]),('zero',[0]),('negative',[-1]),
                   ('nan',[float('nan')]),('inf',[float('inf')]),('string',['500'])]:
        try:gpu.meter_cards(800,L)
        except ValueError as e:out.append(dict(id=name,error=str(e)[:180]))
        else:raise ValueError(name+' invalid limit accepted')
    return out

def setup(base):
    raw=read(base/'cases/cross.json')
    same=read(base/'results/cross/segments.json')
    require(len(same)==1 and len(same[0]['inference'])==3,'cross changed')
    for r in same[0]['inference']:
        close(r['precap_W'],2843.4266859319714,'cross seed')
        require((r['L'],r['B'],r['rho'])==('L3','B3',.23),'unexpected deployment')
    variants={}
    for tag in ['equal','900','tight','same_total','reverse','old_fields','hybrid','within','missing','nocache']:
        x=deepcopy(raw);c=x['config']; h=c['hosts'];d=c['deployments']['G']
        if tag=='900':h['H2']['limit_W']=900
        if tag in ['tight','reverse','old_fields','hybrid','nocache']:h['H2']['limit_W']=500
        if tag=='same_total':
            h['H1']['limit_W']=[None]*4+[750]*4
            h['H2']['limit_W']=[750]*4+[None]*4
        if tag=='reverse':
            for sl in x['schedule']['loads'][0]['instances'].values():sl.reverse()
            for rows in c['bindings'].values():
                for row in rows:row['slots'].reverse()
        if tag=='old_fields':
            d['slot_weights']={'i2':[.1,.2,.3,.4],'i3':[.4,.3,.2,.1]}
            d['weight_source']='JP131 legacy'
        if tag=='hybrid':
            h['H2']['power']=dict(path='direct',boundary='host_AC',source='same AC total',B_W=350)
        if tag=='within':h['H1']['limit_W']=[400,None,650,750,1000,1000,1000,1000]
        if tag=='missing':
            h['H2']['limit_W']=[500,500,500,None,500,500,500,500]
            h['H2'].pop('gpu_tdp_W',None)
        if tag=='nocache':c['cache']=False
        variants[tag]=x
    return variants

def expected(x,tag):
    a=x['schedule']['loads'][0]['instances']
    assert_keys={'i1','i2','i3'}
    require(set(a)==assert_keys,'cross instances')
    rows={}; host={'H1':350.,'H2':590.} # H2 also has 4 bare slots x 60 W.
    for key,slots in a.items():
        require(len(slots)==4,'physical cards')
        out=[]
        for hid,i in slots:
            h=x['config']['hosts'][hid]; L=h.get('limit_W')
            if isinstance(L,list):L=L[i]
            src='actual_limit'
            if L is None:
                L=h.get('gpu_tdp_W');src='TDP' if L is not None else 'unresolved'
            before=2843.4266859319714/4
            w=min(L,before) if L is not None else None
            out.append(dict(host_id=hid,slot=i,precap_W=before,limit_W=L,limit_source=src,
                            used_W=w,capped=None if w is None else w<before))
            host[hid]=total([host[hid],w])
        rows[key]=out
    g=total([c['used_W'] for r in rows.values() for c in r])
    g=None if g is None else g/1000
    return dict(cards=rows,host_AC_W=host,power_kW=dict(
        infer_gpu=g,train_gpu=0,bare=.24,whole=0,direct=.35 if tag=='hybrid' else 0,
        cpu_split=.2 if tag=='hybrid' else .4,residual_split=.15 if tag=='hybrid' else .3,
        non_gpu=.7,gpu_total=None if g is None else g+.24,server=None if g is None else g+.94))
def index(rows,key):
    items={key(r):r for r in rows}
    require(len(items)==len(rows),'duplicate key')
    return items
def pair(r):
    require(type(r['slot']) is int,'slot must be int')
    return r['host_id'],r['slot']
def check_seg(s,e,tag,view):
    p=s['power_kW']
    for k,v in e['power_kW'].items():close(p[k],v,tag+' '+k)
    idx=index(s['inference'],lambda r:r['instance_id'])
    require(idx.keys()==e['cards'].keys(),'missing or extra instances')
    for k,v in idx.items():
        close(v['precap_W'],2843.4266859319714,tag+' uncapped')
        close(v['used_W'],total([i['used_W'] for i in e['cards'][k]]),tag+' instance')
        actual=index(v['card_meter'],pair);ref=index(e['cards'][k],pair)
        require(actual.keys()==ref.keys(),tag+' physical addresses')
        for slot,r in ref.items():
            for col in ['precap_W','used_W','limit_W']:close(actual[slot][col],r[col],f'{tag} {slot} {col}')
            require(actual[slot]['limit_source']==r['limit_source'] and actual[slot]['capped'] is r['capped'],
                    tag+' source/cap')
    if view:
        h=index(s['hosts'],lambda z:z['host_id'])
        require(h.keys()==e['host_AC_W'].keys(),'host detail')
        for k,v in e['host_AC_W'].items():close(h[k]['AC_W'],v,tag+' host '+k)
    else:
        require(not any(r.get('AC_W') is not None for r in s.get('hosts',[]) or []),'optional host AC leaked')
    if tag=='missing':
        for k in ['it','center','cooling','loss']:close(p[k],None,tag+' '+k)
    else:
        close(p['it'],p['server']+p['shared'],tag+' IT')
        close(p['center'],math.fsum(p[k] for k in ['it','cooling','loss','aux']),tag+' center')
    return p['center']

def run_live(be,variants,refs):
    out={}
    for name,x in variants.items():
        oo=[]
        for flag in [None,False,True]:
            y=deepcopy(x);c=y['config'];s=y['schedule']
            if flag is not None:c['emit_host_power']=flag
            check=be.validate_config(c,s)
            require(check['physical_layout_valid'] is True,name+' occupancy')
            rr=be.resolve_models(c,s)['G']['readiness']
            require(rr['instance_metering_ready'] is (name!='missing'),name+' metering readiness')
            z=be.simulate_period(**y)
            require(len(z['segments'])==1 and z['segments'][0]['duration_s']==900,'duration')
            e=refs[name]
            center=check_seg(z['segments'][0],e,name,flag)
            if name=='old_fields':
                require('slot_weights' in json.dumps(check,ensure_ascii=False),'missing deprecation notice')
            if name=='missing':
                close(z['summary']['center_kWh'],None,name)
            else:
                close(z['summary']['center_kWh'],center*.25,name)
            th=be.facility.initial(c['site'],s['start'])
            snap=be.predict_snapshot(y,c,th)
            close(check_seg(snap['segment'],e,name,flag),center,name+' snapshot')
            oo.append(center)
        for v in oo:close(v,oo[0],name+' view consistency')
        out[name]=oo[0]
    for key in ['reverse','old_fields','hybrid','nocache']:close(out[key],out['tight'],key+' vs tight')
    for key in ['same_total','900']:close(out[key],out['equal'],key+' vs equal')
    require(out['tight']<out['same_total'],'same-total limit contrast missing')
    return out

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--mode',choices=['reference','live'],required=True)
    ap.add_argument('--repo',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args()
    require(not a.out.exists(),'use a fresh --out')
    repo=a.repo.resolve()
    base=repo/'JointPower/step1/revision_1_3_1'
    gpu=be=None
    if a.mode=='live':
        sys.path.insert(0,str(repo))
        pkg='JointPower.step1.revision_1_3_2.src.'
        gpu,be=map(import_module,(pkg+'gpu',pkg+'backend'))
        for m in [gpu,be]:
            require(Path(m.__file__).resolve().parent==(repo/'JointPower/step1/revision_1_3_2/src').resolve(),'wrong import')
    variants=setup(base)
    refs={n:expected(x,n) for n,x in variants.items()}
    p=lambda name:refs[name]['power_kW']['server']
    close(p('tight'),8.626853371863943,'four active H2 caps')
    close(p('same_total'),9.470280057795913,'same limit sum')
    close(p('missing'),None,'unresolved')
    res=dict(mode=a.mode,live_executed=False,vectors=vectors(gpu),expected=refs)
    if gpu is not None:
        res.update(invalid=negatives(gpu),live_center_kW=run_live(be,variants,refs),live_executed=True)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open('x',encoding='utf-8') as f:json.dump(res,f,indent=2,ensure_ascii=False,allow_nan=False)
    print(a.mode,'vectors',len(res['vectors']),'cross variants',len(refs),'live_executed',res['live_executed'])
if __name__=='__main__':main()

