"""Local sign-off: independent verdict checks + trace evidence and SHA-256 manifest. No model changes."""
from common import *
from importlib import metadata
import sys,platform,re
from functools import lru_cache
from zipfile import ZipFile
digest=lru_cache(None)(sha)
def path(p):return p.relative_to(R).as_posix()
def project():
    for p in sorted(R.rglob('*')):
        if {'.runtime','.mplcache','__pycache__','.ipynb_checkpoints'}.intersection(p.relative_to(R).parts) or not p.is_file():continue
        if p.name!='artifact_manifest.json':yield p
def check():
    assert sys.flags.optimize==0
    doc=read(E/'scientific_verdict.json')
    gate=read(A/'measurement_gate.json');ac=read(A/'acquisition_receipt.json')
    before=read(REP/'history_before.json');after=read(REP/'history_after.json')
    assert all(after['matches'].values()) and all(before[k]==after[k] for k in after['matches'])
    assert not doc['engineering_approval'] and not doc['verified_full_cpu']
    assert doc['measurement_status']==gate['status']=='proxy_only'
    assert digest(P/'Codex_CPU_step2_研究任务书.md')=='5adcae3c58679efe8f8592872eb86aaed4dbec75a25932d3cc6b0f9905c0c848'
    assert ac['archive_bytes']==ac['total']==ac['received_bytes']<=1300000000 and ac['known_payload_bytes']<ac['budget_bytes']
    assert ac['sha256']==digest(ZIP) and ac['crc']=='passed'
    locks=[gate]+[read(E/k) for k in ['candidate_lock.json','prediction_receipt.json','scoring_receipt.json']]
    for x in locks:
        for k,v in x['sha256'].items():assert digest(R/k)==v,k
    assert locks[1]['frozen_utc']<locks[2]['frozen_utc']<locks[3]['frozen_utc'] and not locks[2]['target_included']
    frozen=pd.read_parquet(E/'holdout_predictions_frozen.parquet')
    assert set(frozen).isdisjoint(['cpu_W','error_W','abs_error_W','delta','ape']) and len(frozen)==locks[2]['n_rows']
    assert not frozen.loc[frozen.evaluation!='forward','repeated_condition_in_training'].any()
    roles=pd.read_csv(E/'splits/assignment.csv')
    for (mode,f),z in roles.groupby(['evaluation','family']):
        train=z[z.role=='development'];held=z[z.role=='holdout']
        assert set(train.run_id).isdisjoint(held.run_id)
        if mode=='forward':
            assert train.end_s.max()<=held.start_s.min()
            assert set(z.run_id)<=set(roles.query('evaluation=="condition" and role=="development"').run_id)
    ab=read(REP/'independent_abc.json');de=read(REP/'independent_de.json')
    assert ab['status']==de['status']=='passed' and digest(R/de['script'])==de['script_sha256']
    w=pd.read_parquet(A/'window_power.parquet')
    cohort=w[w.is_primary&w.eligible_pair]
    lab=read(A/'cohort_manifest.json')
    assert set(cohort.run_id)==set(lab['P']) and not lab['V']
    assert len(cohort)==gate['P'] and len(lab['B'])==gate['B']
    assert not cohort.run_id.duplicated().any() and cohort.coverage.ge(.95).all()
    assert {r['family']:r['eligible'] for r in gate['sessions']}==cohort.family.value_counts().to_dict()
    for i in range(1,7):
        row=doc['RQ'+str(i)]
        assert row['status'] in ['supported','partially_supported','unsupported','inconclusive','not_applicable']
        assert all((R/p).is_file() for p in row['artifacts'])
    test=pd.read_parquet(E/'predictions.parquet').query('evaluation=="condition" and candidate=="M0"')
    assign=pd.read_csv(E/'splits/assignment.csv').query('evaluation=="condition"')
    y=cohort.set_index('run_id')
    def same(x,z):np.testing.assert_allclose(float(x),float(z),rtol=1e-9,atol=1e-8)
    for row in doc['RQ6']['key_numbers']:
        f=row['family'];p=test[test.family==f]
        d=assign[(assign.family==f)&(assign.role=='development')]
        assert set(p.run_id).isdisjoint(d.run_id) and set(p.level).isdisjoint(d.level)
        b=sorted(y.loc[d.run_id].cpu_W)
        v=b[(len(b)-1)//2];same(v,row['constant_W'])
        observed=y.loc[p.run_id].cpu_W.to_numpy()
        err=np.abs(observed-v)
        same(err.mean(),row['mae_W']);same(np.sqrt(np.mean(err**2)),row['rmse_W'])
        same(np.mean(err/observed),row['mape']);same(len(p),row['n']);same((err<=5).sum(),row['within_5W'])
        same(err.max(),row['max_abs_W'])
        order_index=(95*len(err)+99)//100-1
        same(sorted(err)[order_index],row['abs_p95_W'])
        same(sorted(err/(observed+y.loc[p.run_id].gpu_W.to_numpy()))[order_index],row['delta_p95'])
        same(cohort[cohort.family==f].cpu_W.median(),next(i['cpu_median_W'] for i in doc['RQ2']['key_numbers']['primary'] if i['family']==f))
        same(next(v['within_r'] for v in doc['RQ4']['key_numbers'] if v['family']==f),next(v['within_r'] for v in ab['by_family'] if v['family']==f))
        gpu=frozen[(frozen.evaluation=='condition')&(frozen.candidate=='M3')&(frozen.family==f)].set_index('run_id').loc[p.run_id]
        same(np.mean(abs(gpu.prediction_W.to_numpy()-observed))-np.mean(err),doc['gpu_mapping_increment'][f])
    assert len(test)==doc['RQ6']['n']==495
    assert test.loc[test.abs_error_W.idxmax()].run_id==doc['RQ5']['key_numbers']['failure']=='offline_000076'
    gr=pd.read_csv(C/'demand_response_summary.csv')
    for k,sub in gr.groupby('segment'):
        for cut in [3,5,10]:same((sub.cpu_range_pct<=cut).sum(),doc['demand_response_evidence'][k]['under'+str(cut)])
    energy=pd.read_csv(D/'energy_consistency.csv')
    maxdiff=energy[['abs_error_all_J','abs_error_used_J']].max().max()
    assert maxdiff<1e-6
    metrics=pd.read_parquet(D/'temporal_metrics.parquet')
    for key,block in doc['shape_structure_by_timescale'].items():
        for item in block['primary']:
            r=metrics[metrics.is_primary&(metrics.scale==key)&(metrics.family==item['family'])&(metrics.stream=='cpu')].cv.dropna()
            same(len(r),item['n_runs'])
            if len(r):same(sorted(r)[(len(r)-1)//2],item['cv_p50'])
            else:assert item['cv_p50'] is None
    im=pd.read_csv(R/'figures/figure_index.csv')
    rc=pd.read_csv(R/'figures/source/render_checks.csv').set_index('figure_id')
    for x in im.itertuples():
        assert digest(R/x.png)==rc.loc[x.figure_id].png_sha256 and digest(R/x.svg)==rc.loc[x.figure_id].svg_sha256
        assert digest(R/x.script)==x.script_sha256
        for k,v in zip(x.source.split(';'),x.source_sha256.split(';'),strict=True):assert digest(R/k)==v
    assert len(im)==len(rc)==97
    work=read(REP/'workbook_checks.json');books=read(REP/'notebook_checks.json')
    assert work['status']=='passed' and len(work['workbooks'])==5 and len(books)==4
    for it in work['workbooks']:
        assert digest(R/it['file'])==it['sha256']
        with ZipFile(R/it['file']) as z:assert z.testzip() is None
    for it in books:
        assert it['offline'] and not it['errors']
        for ext in ['ipynb','html']:assert it[ext+'_sha256']==digest(R/'notebooks'/(it['name']+'.'+ext))
        assert all(c['execution_count'] is not None and not any(x['output_type']=='error' for x in c['outputs']) for c in read(R/'notebooks'/(it['name']+'.ipynb'))['cells'] if c['cell_type']=='code')
    log=(REP/'test_log.txt').read_text(encoding='utf-8-sig')
    ntests=int(re.search(r'Ran (\d+) tests',log)[1])
    assert ntests>=40 and log.strip().endswith('OK')
    replays=[]
    for receipt in ['replay_receipt.json','replay_ce.json']:
        b=read(REP/receipt)['checks']
        for k,r in b.items():
            assert r['original']==digest(R/k) and r['match'] in ['byte','semantic']
            if r['match']=='byte':assert r['original']==r['rebuilt']
        replays.append(dict(file=receipt,compared=len(b),identical=sum(r['match']=='byte' for r in b.values()),semantic=[k for k,v in b.items() if v['match']=='semantic']))
    review=dict(utc=now(),status='passed',independent_inputs=['independent_abc.json','independent_de.json'],raw_text_intersections=len(ab['raw_windows']),
        representative_windows=len(de['D']['windows']),verified_fits=de['E']['verified_fits'],predictions=de['E']['replayed_predictions'],scales=de['E']['scale_checks'],
        verdict_recheck='Verified RQ counts, state medians, scan fractions, within associations, temporal CV and n, per-session lower median, absolute, squared and relative holdout errors, P95 delta, M3 increment and worst case against source tables.',
        acceptance_scope='internal independent implementation checks on shared data; no external replication or instrument calibration',replays=replays)
    save(REP/'independent_review.json',review)
    phases={f'T{j}':dict(status='completed',scope=s) for j,s in enumerate(['history, inventory, v2 public archive','P branch, V unresolved','observed events, no idle/stress','22 partially matched groups','native to 60 s support; main 60 s insufficient','conditional evaluation, no physical scaling','internal replication, figures, Excel and notebook review'])}
    rec=dict(utc=now(),status='completed_on_proxy_branch',phases=phases,engineering_approval=False,
        download=dict(archive_bytes=ac['archive_bytes'],known_payload_bytes=ac['known_payload_bytes'],budget_bytes=ac['budget_bytes'],note=ac['transfer_scope']),
        branches={k:gate[k] for k in 'VPB'},sessions=gate['sessions'],n_windows=len(w),primary_full_coverage=int(cohort.coverage_100.sum()),state_evidence=doc['state_anchor_status'],state_anchors='02_state_power/state_anchor_registry.csv',
        timescales=doc['shape_structure_by_timescale'],energy_rows=len(energy),maximum_absolute_energy_difference_J=maxdiff,
        independent_evaluation=False,conditional_runs=len(test),tests_passed=ntests,
        figures=dict(pairs=len(im),review='all hashes, PNG decode, pixel variance, SVG XML, all contact sheets and selected expanded displays including D10, D16, D21 and multiscale comparison'),
        workbooks={k:work[k] for k in ['method','n_workbooks','n_sheets','checked_values','checked_blanks']},
        notebooks=dict(pairs=len(books),cells=sum(k['executed_cells'] for k in books),embedded_png=sum(k['embedded_png'] for k in books),tables=sum(k['tables'] for k in books),errors=0,review='executed, local HTML checked for offline resources, structure and image bytes. No browser visual run.'),
        replays=replays,independent_review='reproducibility/independent_review.json',history=after['matches'],protected_dependencies=len(after['source_sha256']),original_status_entries=len(before['status_without_new_stage']),
        conclusions={k:doc[k]['status'] for k in ['RQ1','RQ2','RQ3','RQ4','RQ5','RQ6']},scientific_verdict='05_simplification/scientific_verdict.json',
        remaining=['topology, parent/child meter names and version','idle, loaded idle, stress, drain','actual external arrival schedule','same-condition repeated hosts, second SKU','60 s primary shape','node meter and application tolerance'],next_step=doc['next_stage_recommendation'])
    links=0
    for p in project():
        if p.suffix!='.md' or '任务书' in p.name or '01_sources' in p.parts:continue
        for url in re.findall(r'\]\(([^)]+)\)',p.read_text(encoding='utf-8-sig')):
            if url.startswith(('http:','https:','#')):continue
            dest=(p.parent/url.split('#')[0]).resolve()
            assert dest==REP/'acceptance_receipt.json' or dest==REP/'artifact_manifest.json' or dest.is_file(),(p,url)
            links+=1
    rec['local_markdown_references_checked']=links
    save(REP/'acceptance_receipt.json',rec)
    print('acceptance',rec['status'],links,'references',ntests,'tests',flush=True)
def environment():
    pkgs=sorted(set(dist.metadata['Name']+'=='+dist.version for dist in metadata.distributions()))
    (REP/'environment.txt').write_text('\n'.join(['Python '+sys.version,platform.platform(),'Python packages (existing step4 virtual environment)','Random seed 20261214; deterministic splits. Microsoft YaHei + DejaVu Sans.','Workbook export uses local Codex Node Artifact Tool, spreadsheets/26.1213.11034 and bundled Python.','',*pkgs])+'\n',encoding='utf8')
def issue():
    environment();check()
    allfiles={path(p):dict(bytes=p.stat().st_size,sha256=digest(p)) for p in project()}
    save(REP/'artifact_manifest.json',dict(utc=now(),scope='All CPU/step2 files excluding this manifest, disposable .runtime, .mplcache, __pycache__, notebook checkpoints. Local use only.',files=allfiles))
    print(len(allfiles),sum(v['bytes'] for v in allfiles.values()))
if __name__=='__main__':issue()
