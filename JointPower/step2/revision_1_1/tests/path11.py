"""Independent C fixtures. Keep raw inputs, L1 and B3, caches, query, and exports."""
from core import *
D=A/'path11'
variants=dict(reference=[],concurrency=[('c.profiles.P0399.features.x_deployment_max_num_seqs',64)],temp=[('s.initial.T_C',25)],masked=[('h.training.source_gpu_tdp_W',720)],cap=[('h.limit_W',650)],R=[('h.inference.R_W',250)])
for v,changes in variants.items():
    path=D/v
    cfg=setting(path,changes)
    sel=api.resolve_bindings(None,cfg)['Mixed']
    gpu=br.hosts.gpu
    k=gpu.raw.predict_many('B3',[.5],gpu._validate(sel['values'],'B3'))[0]['k']
    save(path/'resolve.json',dict(k=k,sel=sel,changes=changes))
    for mode in ('cold','warm','resume'):
        out=path/mode
        args=dict(hours=1,cuts=[450],run=v+'_'+mode,cache=ROOT/v)
        if mode=='resume':
            api.simulate_annual(None,cfg,out,stop=450,**args)
            api.resume_annual(out/'checkpoints/450.json',None,cfg,out,**args)
        else:api.simulate_annual(None,cfg,out,**args)
        q=api.query_window(None,cfg,out,0,900,host='H01',cache=ROOT/v)
        save(path/(mode+'_query.json'),q)
        print(v,mode,k,subset(out)['server'],sha(out/'seal.json'),sha(path/(mode+'_query.json')),flush=True)

