"""Isolated diagnostic on commit ff4f08b95282c2dfe53ac4f0777d85ad9cff0a60.
Run python -B state_probe.py REPO [--archived-L1] and read the final JSON line.
Use the matching project environment and trusted model artifacts only.
No project files are modified. Checkpoints, queries and test damage use temporary copies.
The optional archived mode reuses sealed C L1 and selection receipts in isolated
function namespaces. It does not confirm L1 prediction or the full production API.
All workload, B3, training, cooling and control functions operate on actual inputs.
This is an observation script, not a pass/fail checker. Tests called "accepted"
succeeded even though damage was injected. Review any nonzero exit separately.
"""
import sys,tempfile,shutil,gzip,csv,json,argparse
from pathlib import Path
from types import FunctionType,SimpleNamespace
args=argparse.ArgumentParser(description=__doc__)
args.add_argument('repo',type=Path)
args.add_argument('--archived-L1',dest='archived',action='store_true')
opt=args.parse_args()
root=opt.repo.resolve()
sys.path.insert(0,str(root))
from JointPower.step2.revision.src import engine as en,trace,guard
orig=root/'JointPower/step2/revision/results/C/compat750'
def local(fn,**kw):
    new=FunctionType(fn.__code__,dict(fn.__globals__,**kw),fn.__name__,fn.__defaults__,fn.__closure__)
    new.__kwdefaults__=fn.__kwdefaults__
    return new
def scope(obj,**kw):return SimpleNamespace(**dict(vars(obj),**kw))
lock=guard.sealed(orig)
gp=en.read(orig/'deployments.json.gz')
sel=en.read(orig/'selection.json.gz')
assert all(g['L']=='L1' and g['B']=='B3' for g in gp.values())
assert all(en.sha(root/k)==v for k,v in en.read(orig/'binding.json')['dependencies'].items())
if opt.archived:
    assert not en.gpu.readiness('B3')
    class ArchiveL1:
        def predict(self,z):
            refs=[g['reference']for g in gp.values() if g['inputs_L']==z.to_dict('records')[0]]
            assert refs and all(r==refs[0] for r in refs)
            return en.gpu.pd.DataFrame(refs[:1])
    gpu=scope(en.gpu,reference=lambda k:ArchiveL1() if k=='L1' else None,readiness=lambda k:None if k=='L1' else en.gpu.readiness(k))
    G=scope(guard,dependencies=local(guard.dependencies,gpu=gpu))
    assert en.sig(G.dependencies(gp))==lock['dependencies']
    b,C,P,cfg=en.data('C')
    jp=scope(en.jp,resolve_models=lambda *a:sel)
    estimate=local(en.estimate,gpu=gpu)
    sim=local(en.simulate_annual,estimate=estimate,jp=jp,guard=G)
    query=local(trace.query_window,guard=G)
else:
    sim=en.simulate_annual
    query=trace.query_window
    G=guard
results={'mode':'archived C L1 and selection' if opt.archived else 'local full models'}
def must_reject(k,fn):
    try:fn()
    except Exception as e:
        results[k]=str(e)
        print(k,results[k])
    else:
        results[k]='ACCEPTED';print(k,'ACCEPTED')
with tempfile.TemporaryDirectory() as d:
    d=Path(d)
    q=query(None,'C',orig,104476,3,host='H01')
    results['query_C_before']=[(p['training']['row']['job_id'],p['training']['age_s'],p['overlap_s'])for p in q['segments']]
    for k in ['training.json','inference.csv.gz','weather.csv.gz','complete.json','checkpoints/259200.json']:
        out=d/k.replace('/','_')
        shutil.copytree(orig,out)
        query(None,'C',out,0)
        p=out/k
        if k=='complete.json':p.unlink()
        elif k=='training.json':
            v=en.read(p);v['table']['5']['scenario_W']=700;en.save(p,v)
        elif k=='inference.csv.gz':
            with gzip.open(p,'rt') as f:rows=list(csv.DictReader(f))
            rows[0]['used_W']='1234';en.write(p,rows)
        else:p.write_bytes(b'changed')
        must_reject('query_'+k,lambda:query(None,'C',out,0))
    args=dict(cuts=[450],hours=1)
    target=d/'sanity'
    fresh=sim(None,'C',target,**args)
    results['base']=fresh['center_kWh']
    assert abs(fresh['center_kWh']-15.005264)<1e-6
    out=d/'pause'
    stop=sim(None,'C',out,stop=450,**args)
    with (out/'segments.csv.gz').open('ab')as f:f.write(b'power tail')
    ok=sim(None,'C',out,resume=out/'checkpoints/450.json',**args)
    assert en.sha(out/'segments.csv.gz')==en.sha(target/'segments.csv.gz')
    results['power_tail']=ok['center_kWh']
    def interrupted(*args):raise OSError('injected interruption before final exports')
    for name,fn in [
      ('after_last_cp',local(sim,generate=interrupted)),
      ('before_complete',local(sim,guard=scope(G,finish=local(guard.finish,save=lambda path,v:interrupted() if path.name=='complete.json' else en.save(path,v)))))]:
        out=d/name
        must_reject(name+'_trigger',lambda:fn(None,'C',out,**args))
        assert en.read(out/'committed.json')['cursor']==3600 and not (out/'complete.json').exists()
        must_reject(name+'_read',lambda:query(None,'C',out,0))
        for end in [450,3600]:
            must_reject(name+'_resume_'+str(end),lambda:sim(None,'C',out,resume=out/('checkpoints/'+str(end)+'.json'),**args))
    for fname in ['checkpoints/450.json','segments.csv.gz','blocks/450.json.gz','training.json']:
        out=d/('extra_'+fname.replace('/','_'))
        def dispatch(*az):
            if az[7]==450:
                p=out/fname
                if p.suffix=='.json':
                    v=en.read(p)
                    if 'thermal' in v:v['thermal']['T_C']+=1
                    else:v['table']['5']['scenario_W']=700
                    en.save(p,v)
                else:
                    x=bytearray(p.read_bytes())
                    x[6]^=1;p.write_bytes(x)
            return en.dispatch(*az)
        try:
            z=local(sim,dispatch=dispatch)(None,'C',out,**args)
        except Exception as exc:
            results[fname]=str(exc)
            continue
        results[fname]=dict(returned=z['center_kWh'],complete=(out/'complete.json').is_file())
        must_reject(fname+'_query_start',lambda:query(None,'C',out,0,1))
        must_reject(fname+'_query_end',lambda:query(None,'C',out,3500,1))
print(json.dumps(results,ensure_ascii=False))
