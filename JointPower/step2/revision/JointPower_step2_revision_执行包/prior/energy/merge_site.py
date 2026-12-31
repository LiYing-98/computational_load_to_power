"""Join disjoint stride-based replays. Example: python -B merge_site.py A0.json A1.json A2.json A3.json > A.json."""
import json,sys
from pathlib import Path
if not __debug__:raise RuntimeError('assertions required')
runs=[json.loads(Path(p).read_bytes()) for p in sys.argv[1:]]
ref=runs[0];n=len(runs)
assert all(x['stride']==n for x in runs) and sorted(x['residue'] for x in runs)==list(range(n))
for x in runs:
    for k in ['case','weather_checked','segments','state_connections','energies','scope']:
        assert x[k]==ref[k]
    assert x['point_replays']==len(range(x['residue'],ref['segments'],n))
    assert {k:v for k,v in x['observed'].items() if k!='short_events'}=={k:v for k,v in ref['observed'].items() if k!='short_events'}
merged=dict(ref,stride=None,residue=None,partitions=n)
merged['point_replays']=sum(x['point_replays'] for x in runs)
assert merged['point_replays']==merged['segments']
merged['all_segments_replayed']=True
merged['observed']['short_events']=sum(x['observed'].get('short_events',0) for x in runs)
merged['worst_short_kWth']=max(x['worst_short_kWth'] for x in runs)
merged['max_abs_error']={k:max(x['max_abs_error'][k] for x in runs) for k in ref['max_abs_error']}
print(json.dumps(merged,indent=2))
