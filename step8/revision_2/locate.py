"""Read-only full-fit search in the project, working copies and local publication backups."""
import os
from collections import Counter
import zipfile
from pathlib import Path
from .core import ROOT, REPO, HERE, FIT, F, D, EX, E, read, save, check, git, sha, utc
from step8.scripts.sources import canonical_hash

def search():
    target=E/'search.json'
    check(not target.exists(),'original search already preserved')
    roots=[REPO]+[p for p in REPO.parent.iterdir() if p.is_dir() and
                  (p.name.startswith('.tmp_') or p.name in ('.worktrees','.temp'))]
    exclusions={'.git','.venv','.packages','node_modules','__pycache__'}
    hits=[]; manifests=[]; archives=[]; counters=Counter(); binaries=[]; errors=[]
    def inspect(rel):
        low=rel.lower()
        if F.lower() in low or EX.lower() in low or ('/l3/' in low and 'random_forest' in low and
                'g-pergpu' in low and 'outer_fold' not in low and '05_development' not in low):
            hits.append(rel)
    for root in roots:
        for folder,dirs,files in os.walk(root,onerror=lambda err: errors.append(str(err))):
            base=Path(folder)
            dirs[:]=[d for d in dirs if d not in exclusions and base/d!=HERE and not d.endswith('.git')]
            for f in files:
                p=base/f; rel=p.relative_to(REPO.parent).as_posix()
                inspect(rel)
                if f.lower().endswith(('.joblib','.pkl','.pickle','.sav')):
                    binaries.append(rel)
                if f in ('final_fit_registry.json','final_fit_manifest.json','training_manifest.json','selected_parameters.json','experiment_manifest.json','fit_report.json'):
                    counters[f]+=1
                    if f=='fit_report.json' and any(v in rel for v in ['/outer_fold_','/inner/','/final_cv/']):
                        continue
                    raw=p.read_bytes()
                    if F.encode() in raw or EX.encode() in raw or (b'RandomForest' in raw and b'G-perGPU' in raw and D.encode() in raw and b'L3' in raw):
                        obj=read(p)
                        matches=[v for v in obj.get('fits',[obj.get('definition',obj)]) if isinstance(v,dict) and
                            (v.get('fit_id')==F or all(v.get(k)==x for k,x in
                            [('level','L3'),('algorithm','RandomForest'),('target_strategy','G-perGPU'),('support_id',D)]))]
                        manifests.append(dict(source=rel,sha256=sha(p),target_signature=bool(matches),
                            definition=[{k:v.get(k) for k in ('fit_id','experiment_id','stage','relative_dir')} for v in matches]))
                if f.lower().endswith('.zip') and zipfile.is_zipfile(p):
                    with zipfile.ZipFile(p) as z:
                        names=z.namelist()
                        relevant=[n for n in names if F in n or EX in n or n.endswith(('final_fit_manifest.json','training_manifest.json','model_pipeline.joblib'))]
                        for n in relevant: inspect(rel+'!'+n)
                        for n in relevant:
                            if n.endswith(('final_fit_manifest.json','training_manifest.json')) and F.encode() in z.read(n):
                                hits.append(rel+'!'+n)
                        archives.append(dict(name=rel,entries=len(names),relevant=len(relevant)))
    history=git('rev-list','--objects','--all','--','step8','step8_old').splitlines()
    git_matches=[line for line in history if F in line or EX in line or
            ('/random_forest/L3/G-perGPU/' in line and '/full_fit/' in line)]
    final=read(ROOT/'07_final_fit/final_fit_registry.json')
    original=read(ROOT/'05_development/random_forest/L3/G-perGPU/experiment_manifest.json')
    definition=original['definition']
    check(EX==definition['experiment_id'] and definition['stage']=='main','source')
    check('F_'+canonical_hash({k:definition[k] for k in ('level','algorithm','target_strategy','support_id')})[:24]==F,'signature')
    fits=[]
    for entry in final['fits']:
        directory=ROOT/entry['relative_dir']/'full_fit'
        training=read(directory/'training_manifest.json')
        fits.append(dict(entry=entry,n=training['n_rows'],models=training['n_models'],
            weight_sha256=sha(directory/'model_pipeline.joblib'),receipt_sha256=sha(directory/'completion_receipt.json'),
            exclusion=('wrong target T-total' if entry['level']=='L3' and entry['target_strategy']=='T-total'
                       else 'XGBoost comparator, different support' if entry['level']=='L3' else 'other level')))
    save(target,dict(at=utc(),search_roots=[p.name for p in roots],excluded=sorted(exclusions|{'*.git','step8/revision_2'}),
        failures=errors,source=original,signature=F,file_hits=hits,manifest_counts=counters,manifest_matches=manifests,
        model_files=binaries,archives=archives,git_objects=len(history),git_hits=git_matches,original_fits=fits,
        exclusions=['outer/inner fold: not fit on all 341 rows','sensitivity or other stage: distinct protocol',
                    'G-perGPU OOF predictions: no final CV/weights','B5: ratio model only']))
    print('models',len(binaries),'manifest hits',len(manifests),'names',len(hits),'archives',len(archives),'git',len(git_matches),'errors',len(errors))
    print([v['source'] for v in manifests if v['target_signature']][:10],hits[:4],git_matches[:3],errors[:2])

if __name__=='__main__':
    search()
