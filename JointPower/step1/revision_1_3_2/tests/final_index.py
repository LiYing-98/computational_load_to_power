"""Check published indices against their underlying evidence, outside the compute pipeline."""
import json,hashlib,csv
from pathlib import Path
from collections import Counter
def read(p):return json.loads(p.read_bytes())
def verify(n):
    e=n/'evidence'
    def sha(p):
        with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    def table(p):
        with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
    import runpy
    trace=read(e/'stage_trace_run.json')
    assert trace['same'] and trace['exit_codes']==[0,0] and sha(e/'stage_trace.json')==trace['sha256']
    assert runpy.run_path(str(n/'tests/stage_trace.py'))['review'](e/'stage_trace.json')==[0,1,1,1]
    s=read(n/'acceptance.json')
    assert s['status']=='PASS' and s['frozen'] is False
    data=read(e/'special_check.json')
    assert s['center']==data['center']
    for dir in ('task','task13','task131'):
        for line in (n/dir/'SHA256SUMS.txt').read_text('utf-8-sig').splitlines():
            h,f=line.split('  ',1)
            assert sha(n/dir/f)==h,f
    assert sha(n/'taskbook.md')==sha(next((n/'task').glob('Codex*.md')))
    mapping=read(e/'public_mapping.json')
    before=read(e/'before.json')
    end=read(e/'preservation.json')
    assert end['compared']==len(before['files']) and not end['different'] and not end['missing']
    assert all(end[k] for k in ('environment_same','head_same','git_status_same'))
    assert mapping['commit']==before['target']==read(n/'task/reference/baseline_files.json')['commit']
    assert len(mapping['files'])==1608 and all(a['local']==a['published'] for a in mapping['files'].values())
    assert read(e/'migration.json') and data['migration']['tested']==500 and len(table(e/'migration.csv'))==500
    assert len(data['probes']['rows'])==62 and len(table(e/'phase.csv'))==131
    for f,h in read(e/'origins.json')['dependencies'].items():
        pref='JointPower/step1/revision_1_3_2/'
        if f.startswith(pref):assert sha(n/f[len(pref):])==h,f
        else:assert before['files'][f]==h,f
    for key,item in read(e/'origins.json')['imports'].items():
        if key.startswith('src.') or key=='cli':
            assert sha(n/(key.replace('.','/')+'.py'))==item['sha256'],key
        else:assert before['files'][item['path']]==item['sha256']
    repeat=read(e/'repeat.json')
    assert repeat['status']=='PASS' and not repeat['changed'] and repeat['commands_verified']
    assert repeat['compared']==len(repeat['hashes'])==s['full_repeat']
    for k,h in repeat['hashes'].items():assert sha(n/k)==h,k
    for k,line in repeat['commands'].items():
        log=(e/'logs'/k).read_text('utf8').splitlines()
        assert log[0]==line and log[-1]=='exit 0'
    q=table(e/'probe_matrix.csv')
    assert len(q)==62 and [row['id'] for row in q]==[r['id'] for r in data['probes']['rows']]
    for row,raw in zip(q,data['probes']['rows']):
        assert all(row[k]==(' | '.join(v) if k=='cause_checked' else str(v)) for k,v in raw.items())
    count=Counter(x['scope'] for x in q)
    rejected=Counter(x['scope'] for x in q if x['new']=='rejected')
    for k,p,rows in [('R',n/'acceptance_matrix.csv',s['rows']),('S',e/'regression_S.csv',read(e/'regression_S.json')['rows']),('R',e/'regression_R.csv',read(e/'regression_R.json')['rows']),
                     ('A',e/'regression_A.csv',list(dict(v,id=k) for k,v in read(e/'regression_A.json')['gates'].items()))]:
        items=table(p)
        assert len(items)==len(rows)==(10 if k=='S' or p.name=='acceptance_matrix.csv' else 14)
        assert [x['id'] for x in items]==[k+format(i+1,'02d') for i in range(len(items))]
        for row,t in zip(items,rows,strict=True):
            assert row['status']=='PASS' and int(row['tested'])==int(row['passed'])>0
            assert int(row['failed'])==int(row['not_run'])==0
            assert all(row[a]==str(b) for a,b in t.items()),row['id']
            assert all((n/f).exists() for f in row['evidence_path'].split(' | '))
    for key,entry in {**data['meter_extra']['by_scope'],**data['features_extra'],'S03':data['history_extra'],'S07':data['cache_extra']}.items():
        item,=[r for r in read(e/'regression_S.json')['rows'] if r['id']==key]
        assert item['tested']==entry['tested']+count[key]
        assert item['expected_rejections']==entry.get('expected_rejections',0)+rejected[key]
    print('Verified JP132 R01-R10, migrated S01-S10, R01-R14, A01-A14, 62 probe IDs, original pack and full repeat.')
if __name__=='__main__':verify(Path(__file__).absolute().parents[1])

