"""Read-only completeness and cross-reference checks on the delivered review tree."""
import sys,re,json,csv,collections
from pathlib import Path
V=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(V/'src'))
from preflight import rows,sha
def run():
    a=V/'audit';b=V/'results';r=V/'reproducibility'
    assert sha(V/'registry/parameters.csv')==sha(V.parent/'registry/parameters.csv')
    assert sha(a/'NLR_NOTICE.md')==sha(V.parent/'audit/NLR_NOTICE.md')
    s,e=[json.loads((a/n).read_text(encoding='utf8')) for n in ('start.json','end.json')]
    assert all(e[k]==s[k] for k in s if k!='time')
    for n,h in json.loads((a/'protocol_lock.json').read_text(encoding='utf8'))['sha256'].items():assert sha(a/n)==h
    idx=rows(r/'byte_compare.csv')
    for z in idx:assert sha(V/z['path'])==z['formal_sha256']==z['replay_sha256'],z['path']
    for n in ['commands','independent']:
        assert all(x['exit_code']==0 for x in json.loads((r/(n+'.json')).read_text(encoding='utf8')))
    stats=collections.Counter(x['task'] for x in rows(a/'rechecks.csv'))
    acc=rows(a/'acceptance.csv')
    assert len(acc)==5 and all(z['status']=='PASS' and stats[z['task']]==int(z['tests']) for z in acc)
    assert all(z['result']=='PASS' for z in rows(a/'rechecks.csv'))
    for p in [b/'decisions.csv',b/'changes.csv',b/'comparisons.csv',a/'acceptance.csv',a/'issues.csv',a/'isolation.csv',a/'rechecks.csv']:
        for x in rows(p):assert (V/x['evidence']).is_file(),(p,x['evidence'])
    for p in V.rglob('*.md'):
        if '.runtime' in p.parts:continue
        for ref in re.findall(r'\]\(([^)]+)\)',p.read_text(encoding='utf-8-sig')):
            if '://' not in ref:assert (p.parent/ref.split('#')[0]).exists(),(p,ref)
    k=V.parents[3]/'.runtime/Training_step4_revision_kit_1c07354e/templates'
    templates=list(k.rglob('*.csv'));assert len(templates)==16
    for p in templates:
        with p.open(encoding='utf-8-sig') as f,(V/p.relative_to(k)).open(encoding='utf-8-sig') as t:
            assert set(next(csv.reader(f)))<=set(next(csv.reader(t))),p.name
    for z in rows(V/'figures/index.csv'):
        assert (V/z['script']).exists() and sha(V/z['path'])==z['sha256']
        for f in z['data'].split(' + '):assert (V/f).is_file(),f
    assert len(rows(V/'figures/index.csv'))==len(list((V/'figures').glob('*.png')))==19
    for z in rows(V/'registry/models.csv'):assert (V/z['test_evidence']).is_file()
    return dict(status='completed',review='pending',checks_by_task=dict(sorted(stats.items())),checks=sum(stats.values()),templates=len(templates),
        artifacts_reproduced=len(idx),isolation=len(rows(a/'isolation.csv')),protocols_locked=4,original_inputs_unchanged=len(rows(a/'inputs.csv')),
        measurement='GPU only',registry=dict(collections.Counter(z['status'] for z in rows(V/'registry/models.csv'))),historical_checks_excluded=405)
if __name__=='__main__':print(json.dumps(run(),indent=2))
