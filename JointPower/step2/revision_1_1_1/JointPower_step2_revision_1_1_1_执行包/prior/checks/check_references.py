"""Independent cross-check of all config references, not a model prediction."""
from pathlib import Path
import json,hashlib,sys,collections
root=Path(sys.argv[1])
expected=json.loads((root/'manifest.json').read_bytes())['files']
def read(name):
    b=(root/name).read_bytes()
    assert hashlib.sha256(b).hexdigest()==expected[name]['sha256']
    return json.loads(b)
registry=read('audit/parameter_index.json'); records=read('audit/par/references.json')
scope={'input','recommended','experiment'}
inputs={row['id']: row for row in registry if row['kind'] in scope}
loaded={}
counter=collections.Counter();changed=[];seen=set()
for k,row in inputs.items():
    assert set(row['tests'])=={'baseline','change','omitted','invalid'}
    for role,key in row['tests'].items():
        proof=records['PAR-07.'+k+'.'+role]
        path=proof['source']
        if path not in loaded:
            z=read(path);cases=z if isinstance(z,list) else z.get('cases',z.get('tests'))
            loaded[path]={x['id']:x for x in cases}
            assert len(cases)==len(loaded[path])
        assert proof['test']==key and key not in seen
        seen.add(key);case=loaded[path][key]
        assert case['status']=='PASS' and proof['negative']==case['negative'] and proof['exit']==0
        assert path==row['source'] and proof['sha256']==row['evidence_sha256']==expected[path]['sha256']
        assert proof['observation_sha256']==hashlib.sha256(json.dumps(case,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        if role in ('baseline','change'):assert not case['negative']
        if role=='invalid':assert case['negative']
        if proof['former']!=key:
            assert loaded[path][proof['former']]['negative'] and not case['negative']
            changed.append([proof['former'],key])
        counter[role+'_'+('reject' if case['negative'] else 'accept')]+=1
assert len(seen)==len(records)==4*len(inputs)
pair=read('audit/par/probes.json')['cases']
checks={}
for key in ['14B','8B']:
    q=pair['PAR-06.pair.'+key+'.model_id']['result']
    a=q['auxiliary']['model_profile']
    assert q['static'] and a['adopt_benchmark'] and a['config_revision']==a['config']['revision']
    checks[key]=dict(model=a['model_id'],revision=a['config_revision'],values=q['values'])
print(json.dumps(dict(registry=len(registry),items=len(inputs),references=len(seen),summary=counter,changed=changed,pairs=checks),indent=2))
