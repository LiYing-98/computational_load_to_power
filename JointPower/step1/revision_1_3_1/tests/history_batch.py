"""Production resolver with anonymous tickets, followed by a separate attribution stage."""
from collections import defaultdict
import json

def predict(g, out, batch, calls, save, digest, inspect):
    from ..src.features import resolve_source
    # The only mapping to the original row keys is in history_ids.json, barred in this process.
    profiles={}
    records={}
    bindings={}
    def project(level,item):
        key=item['source']
        details=batch['sources'][key]
        assert key==g.signature(details)
        if level in ('B0','B1','B2','B3'):
            return g._project(details['features'],level)
        if key not in profiles:
            try:
                resolved=resolve_source(details)
            except Exception as exc:
                raise RuntimeError((level,key,details)) from exc
            profiles[key]={'values':resolved['values'],'available_levels':
                           [k for k,r in resolved['levels'].items() if r['available']],
                           'auxiliary':resolved['auxiliary']}
            if level not in profiles[key]['available_levels']:
                raise ValueError((key,details,resolved['levels'][level]))
        assert level in profiles[key]['available_levels'],(level,key)
        return g._project(profiles[key]['values'],level)

    root=g.ROOT
    for level in g.LS:
        model=g.reference(level)
        jobs=batch['batches'][level]
        inputs=[project(level,t) for t in jobs]
        frame=g.pd.DataFrame(inputs,columns=g.COLS[level])
        response=model.predict(frame)
        assert all(response.physically_positive)
        for t,a,h in zip(jobs,response.to_dict('records'),calls[-1]['inputs'],strict=True):
            records[t['ticket']]=dict(**a,input_hash=h,sha256=model.sha256,source_hash=t['source'])
        bindings[level]=dict(implementation=inspect.getfile(type(model)),
            model_path=model.model_path.relative_to(root).as_posix(),sha256=digest(model.model_path),
            fit_id=model.fit_id,target=model.target,version=model.version,columns=g.COLS[level])
        print('L actual',level,len(inputs),'reconstructed rows',len(profiles),'source bundles so far',flush=True)
    for level in g.BS:
        groups=defaultdict(list)
        for t in batch['batches'][level]:
            x=project(level,t)
            groups[g.signature(x)].append((t,x))
        for group in groups.values():
            response=g.raw.predict_many(level,[t['rho_request'] for t,x in group],group[0][1])
            for (t,x),a,h in zip(group,response,calls[-1]['inputs'],strict=True):
                assert a['rho_request']==t['rho_request'] and a['prediction_available'] and a['k']>0
                records[t['ticket']]=dict(input_hash=h,source_hash=t['source'],**a)
        bind=g.binding(level)
        assert a['sha256']==bind['sha256']==digest(root/bind['path'])
        bindings[level]=dict(model_path=bind['path'],sha256=a['sha256'],candidate_id=a['candidate_id'],
              support=a['support'],version=a['policy_version'],columns=g.B_SPEC[level]['columns'])
        print('B actual',level,len(batch['batches'][level]),'rows',len(groups),'batches',flush=True)
    assert len(records)==3050
    save(out/'history_receipts.json',records)
    (out/'history_lineage.json').write_text(
        json.dumps(profiles,ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n',encoding='utf8')
    return bindings

def rekey(g,out,save,read,table):
    """Only after sealing the predictions, restore row identity and combine the two predictions."""
    records=read(out/'history_receipts.json')
    labels=read(out/'history_ids.json')
    inputs=read(out/'inputs.json')
    assert labels.keys()==records.keys()
    tab={k:{} for k in (*g.LS,*g.BS)}
    limits={}
    for token,rec in records.items():
        d=labels[token]
        assert d['level']==rec['level']
        if d['level']=='L0':
            limits[d['reference']]=inputs[rec['input_hash']]['x']['x_hardware_aggregate_rated_power_w']
    for token,rec in records.items():
        d=labels[token]
        key=d['key']
        rid=d['reference']
        target=tab[d['level']]
        assert key not in target
        if d['level'] in g.LS:
            assert key==rid
            target[key]=dict(**rec,paper_row_id=key,limit_W=limits[key])
        else:
            target[key]=dict(pair_id=key,ref_id=rid,**rec)
    table(out/'L_actual.csv',[r for l in g.LS for r in tab[l].values()])
    table(out/'B_actual.csv',[r for b in g.BS for r in tab[b].values()])
    from step8.scripts.features import PHYSICS_COLUMNS
    assert list(PHYSICS_COLUMNS)==g.COLS['L4'][-7:]
    table(out.parents[1]/'L4_actual.csv',[dict(paper_row_id=rid,
           **{k:inputs[r['input_hash']]['x'][k] for k in PHYSICS_COLUMNS}) for rid,r in tab['L4'].items()])
    combos=[]
    for l in g.LS:
        for b in g.BS:
            for key,z in tab[b].items():
                rid=z['ref_id']
                if rid not in tab[l]:
                    continue
                a=tab[l][rid]
                row=g.meter(a['total_w'],z['k'],z['rho_request'],limits[rid])
                row['capped']=int(row['capped'])
                combos.append(dict(L=l,B=b,pair_id=key,ref_id=rid,fit_id=a['fit_id'],
                    candidate_id=z['candidate_id'],support=z['support'],**row))
    table(out/'gpu_actual.csv',combos)
    metrics=read(out/'statistics.json')
    metrics.update(history_products=len(combos),history_L_reuse=len(combos)-sum(len(tab[k]) for k in g.LS),
                   history_B_reuse=len(combos)-sum(len(tab[k]) for k in g.BS))
    save(out/'statistics.json',metrics)
    print('GPU history products',len(combos),flush=True)

