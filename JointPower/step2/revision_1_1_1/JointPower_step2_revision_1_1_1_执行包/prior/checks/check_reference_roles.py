"""Contrast the published profile selector flag with selected feature dependencies.
No model inference or code imports, only original archive entries are read."""
from pathlib import Path
import sys,gzip,json,hashlib,collections
base=Path(sys.argv[1]); entries=json.loads((base/'manifest.json').read_bytes())['files']
def read(p):
    raw=p.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==entries[p.relative_to(base).as_posix()]['sha256']
    return json.loads(gzip.decompress(raw) if p.suffix=='.gz' else raw)
result=[]
for file in sorted((base/'results').glob('*/*/effective.json')):
    d=file.parent;sel=read(d/'selection.json.gz');deploy=read(d/'deployments.json.gz'); rows=read(file)['rows']
    for group, info in deploy.items():
        subset={r['path'].rsplit('.',1)[-1]:r for r in rows if r.get('group')==group}
        p=subset['gpu_profile_id']
        cols=set(info['inputs_L'])|set(info['inputs_B'])
        features=[]
        for k in sorted(cols):
            v=sel[group]['ledger'][k]
            if v['source']!='Step8.reference_profile' or 'gpu_profile_id' not in v['dependencies']:continue
            assert subset[k]['model_used'] and 'gpu_profile_id' in subset[k]['dependencies']
            assert all(t[k]==v['value']==subset[k]['effective'] for t in [info['inputs_L'],info['inputs_B']] if k in t)
            features.append(k)
        result.append(dict(track=d.relative_to(base/'results').as_posix(),group=group,selector=p['path'],status=p['status'],
          model_used=p['model_used'],derived_selected=features,lookup=p['lookup_fields']))
assert len({v['track'] for v in result})==16
mixed=read(base/'audit/par/probes.json')['cases']['PAR-06.pair.8B.model_id']['result']
rec=next(v for v in mixed['rows'] if v['path'].endswith('x_model_benchmark_total_params_billions'))
print(json.dumps(dict(tracks=len(set(v['track'] for v in result)),groups=len(result),
    flagged_false_with_selected_dependents=sum(1 for v in result if v['derived_selected'] and not v['model_used']),
    selected_fields_per_selector=dict(collections.Counter(len(v['derived_selected']) for v in result)),example=result[0],
    static_pair_8B={k:rec[k] for k in ['source','reason','supplied','original','effective']}),indent=2))
