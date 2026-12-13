"""CPU_step1 acceptance, including independent raw-channel arithmetic and scoring.
No analysis, fit, figure, workbook or notebook producer is imported.
"""
from pathlib import Path
from datetime import datetime, timezone
from importlib.metadata import version
import argparse
import base64
import io
import json
import os
import platform
import re
import subprocess
import sys
import zipfile
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd
from PIL import Image
from history import ROOT, REPO, REP, read, save, sha, sources

A = ROOT/'01_data'
B = ROOT/'02_cpu_contribution'
C = ROOT/'03_cpu_gpu_association'
M = ROOT/'04_mapping_modeling'
E = ROOT/'05_evaluation'
MAN = REP/'artifact_manifest.json'
if not __debug__:
    raise RuntimeError('Assertions must be enabled.')


def files():
    for path, dirs, names in os.walk(ROOT):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d != '__pycache__')
        for name in sorted(names):
            p = Path(path)/name
            if p != MAN and not name.endswith('.inspect.ndjson') and not name.startswith(('~$','.')):
                yield p


def measurement():
    master = pd.read_parquet(A/'paired_run_master.parquet')
    gate = read(A/'measurement_gate.json')
    assert gate['branch']=='P' and gate['proxy_status']=='proxy_only' and gate['n_verified']==0
    assert len(master)==694 and master.is_stable.sum()==565
    assert not master.eligible_verified.any() and master.run_id.is_unique
    assert master.timestamp_status.eq('not_in_lightweight_header').all()
    errors = dict(gpu_W=0.,proxy_W=0.,ratio=0.,share=0.)
    pairs, missing, records = 0, 0, []
    for r in master.itertuples():
        raw = read(REPO/r.metadata_path)
        assert sha(REPO/r.metadata_path)==r.metadata_sha256
        for key, prefix, col in [('steady_state_measurement','steady_', ''), ('entire_benchmark_measurement','entire_','entire_')]:
            win = raw[key]
            t = win['time']
            assert 0 < t == getattr(r,prefix+'duration_s')
            g = sum(win['gpu_energy'].values())
            assert len(win['gpu_energy']) == r.num_gpus and g > 0
            errors['gpu_W']=max(errors['gpu_W'],abs(g/t-getattr(r,col+'P_GPU_W')))
            z = win['cpu_energy']
            if z is None:
                assert r.gpu_model=='B200' and not win['dram_energy'] and pd.isna(getattr(r,col+'P_proxy_W'))
                missing+=1
                continue
            assert r.gpu_model=='H100' and set(z)=={'0','1','2'} and set(win['dram_energy'])=={'0','2'}
            for i, v in z.items():
                assert getattr(r,prefix+'zone'+i+'_J')==v and np.isfinite(v) and v>0
            pairs+=1
            e=z['0']+z['2']
            errors['proxy_W']=max(errors['proxy_W'],abs(e/t-getattr(r,col+'P_proxy_W')))
            if not col:
                errors['ratio']=max(errors['ratio'],abs(e/g-r.proxy_to_gpu))
                errors['share']=max(errors['share'],abs(e/(e+g)-r.proxy_share))
                if len(records)<3:
                    records.append(dict(run_id=r.run_id,steady_s=t,cpu_J=z,gpu_J=g,
                                       proxy_W=e/t,gpu_W=g/t,ratio=e/g,share=e/(e+g)))
    assert pairs==746 and missing==642 and max(errors.values())<1e-9
    non=master.loc[master.supplemental_proxy]
    assert len(non)==99 and non.unstable_reason.nunique()==99
    assert len(pd.read_csv(B/'supplemental_summary.csv'))==90
    d=master.loc[master.eligible_proxy].copy()
    assert (len(d),d.model_id.nunique(),d.scan_group_id.nunique())==(274,22,36)
    cols=['P_GPU_W','P_proxy_W']
    keep=[k for k,f in d.groupby('scan_group_id') if f.max_num_seqs.nunique()>=4 and
          np.ptp(f.P_GPU_W.values)>=max(1,0.01*f.P_GPU_W.median())]
    w=d[d.scan_group_id.isin(keep)]
    assert (len(keep),len(w),w.model_id.nunique())==(31,260,21)
    by=w.groupby('scan_group_id')[cols]
    corr=lambda z:float(np.corrcoef(z[cols].to_numpy().T)[0,1])
    assoc={'matched_pooled':corr(w),'between':corr(by.mean()),'within':corr(w[cols]-by.transform('mean'))}
    t=pd.read_csv(C/'within_between_association.csv')
    t=t[(t.split=='all')&(t.dimension=='overall')&(t.predictor=='P_GPU_W')].set_index('level')
    for k, v in assoc.items():
        assert abs(v-t.loc[k,'pearson'])<1e-12
    return dict(headers=len(master), windows=2*len(master), paired_windows=pairs,
                missing_windows=missing,max_difference=errors,examples=records,primary_scan_r=assoc,
                all_stable_proxy_r=corr(d),proxy_median_W=d.P_proxy_W.median(),
                stable_to_gpu_median=d.proxy_to_gpu.median(),stable_share_median=d.proxy_share.median())


def score():
    lock=read(M/'candidate_lock.json')
    protocol=read(ROOT/'00_protocol/model_protocol.json')
    pre=read(M/'confirmatory_prediction_receipt.json')
    post=read(E/'scoring_receipt.json')
    assert protocol['frozen_utc']<lock['frozen_utc']==pre['lock_utc']<pre['frozen_utc']<post['frozen_utc']
    assert not lock['holdout_used_for_selection'] and lock['lowest_oof']=='M4a'
    assert pre['lock_sha256']==sha(M/'candidate_lock.json')
    assert all(sha(M/k)==v for k,v in lock['development_files'].items())
    assert all(sha(M/'final_fit'/k)==v for k,v in pre['parameter_files'].items())
    assert sha(M/pre['file'])==pre['sha256'] and not pre['target_included']
    assert post['source_sha256']==sha(A/'paired_run_master.parquet') and post['metrics_sha256']==sha(E/'metrics.csv')
    pred=pd.read_parquet(M/pre['file'])
    assert len(pred)==336 and 'P_proxy_W' not in pred
    d=pd.read_parquet(E/'scored_predictions.parquet')
    assert len(d)==1644 and d.label_status.eq('proxy_only').all() and d.common_scored.all()
    assert set(lock['candidates'])==set(d.candidate) and d.groupby('run_id').candidate.nunique().eq(6).all()
    assert d.groupby('model_id').split.nunique().eq(1).all() and d.groupby('scan_group_id').split.nunique().eq(1).all()
    assert d[d.split=='development'].groupby('model_id').fold.nunique().eq(1).all()
    keys=['run_id','candidate']
    for raw in [pred,pd.read_parquet(M/'development_predictions.parquet')]:
        original=raw.set_index(keys).prediction_W
        np.testing.assert_array_equal(original,d.set_index(keys).loc[original.index,'prediction_W'])
    ref=pd.read_parquet(A/'paired_run_master.parquet').set_index('run_id').loc[d.run_id]
    err=d.prediction_W.to_numpy()-ref.P_proxy_W.to_numpy()
    delta=np.abs(err)/(ref.P_proxy_W+ref.P_GPU_W).to_numpy()
    d=d.assign(err=err,abs_err=np.abs(err),squared=err*err,contribution=delta)
    for x,y in [('err','error_W'),('abs_err','abs_error_W'),('contribution','delta')]:
        np.testing.assert_allclose(d[x],d[y],atol=1e-11,rtol=0)
    group={'run':'run_id','model':'model_id','scan':'scan_group_id'}
    def aggregate(x, s, key):
        return float(s.groupby(x[group[key]]).mean().mean())
    checks=[]
    for file,cohort in [('metrics.csv',d),('strict_metrics.csv',d[d.common_in_range])]:
        table=pd.read_csv(E/file)
        assert len(table)==36
        for r in table.itertuples():
            x=cohort[(cohort.split==r.split)&(cohort.candidate==r.candidate)]
            assert len(x)==r.n_runs and x.model_id.nunique()==r.n_models
            avg=lambda val:aggregate(x,val,r.weighting)
            recomputed=[avg(x.abs_err),avg(x.err),avg(x.squared)**.5,avg(x.contribution)]
            published=[r.mae_W,r.bias_W,r.rmse_W,r.delta_mean]
            np.testing.assert_allclose(recomputed,published,atol=1e-10,rtol=0)
            checks.append(dict(file=file,split=r.split,candidate=r.candidate,weighting=r.weighting,n=r.n_runs,
                               mae_W=recomputed[0],bias_W=recomputed[1],rmse_W=recomputed[2],delta_mean=recomputed[3]))
    coverage=[]
    table=pd.read_csv(E/'error_contribution_thresholds.csv')
    assert len(table)==144
    for r in table.itertuples():
        x=d[(d.split==r.split)&(d.candidate==r.candidate)]
        ok=x.contribution.le(r.threshold)
        fraction=aggregate(x,ok,r.weighting)
        assert int(ok.sum())==r.n_pass and len(x)==r.n_runs and abs(fraction-r.fraction)<1e-12
        coverage.append(dict(split=r.split,candidate=r.candidate,weighting=r.weighting,
                             threshold=r.threshold,fraction=fraction,n_pass=r.n_pass,n_runs=r.n_runs))
    return dict(rows=len(d),holdout_pre_score=len(pred), protocol=protocol['frozen_utc'], selection=lock['frozen_utc'],
                frozen=pre['frozen_utc'],scored=post['frozen_utc'],metrics=checks,threshold_coverage=coverage)


def inspect_views(pending=False):
    workbook_files=sorted(REP.glob('*_verification.json'))
    assert len(workbook_files)==4
    n_values=n_sheets=0
    for path in workbook_files:
        info=read(path)
        xlsx=ROOT/info['file']
        assert sha(xlsx)==info['sha256'] and info['filters'] and info['frozen']=='C6'
        with zipfile.ZipFile(xlsx) as wb:
            assert wb.testzip() is None
            xml=ET.fromstring(wb.read('xl/workbook.xml'))
            assert [n.attrib['name'] for n in xml.findall('.//{*}sheet')]==list(info['sheets'])
        n_values+=info['checked_values']
        n_sheets+=len(info['sheets'])
    figures={}
    for folder,n in (('figures',35),('figures/development',3)):
        g=ROOT/folder
        fx=pd.read_csv(g/'figure_index.csv').fillna('')
        assert len(fx)==n and fx.figure.is_unique
        for row in fx.itertuples():
            for src in (row.source,row.run_identity,row.script,row.png,row.svg,row.summary_source):
                if src:
                    assert (g/src).is_file() and (g/src).stat().st_size, (folder,src)
            with Image.open(g/row.png) as im:
                assert im.format=='PNG'
                im.verify()
            assert ET.parse(g/row.svg).getroot().tag.endswith('svg')
        figures[folder]=n
    notes=read(REP/'notebook_checks.json')
    assert len(notes)==2
    for entry in notes:
        nb=ROOT/'notebooks'/entry['name']
        cells=[c for c in read(nb.with_suffix('.ipynb'))['cells'] if c['cell_type']=='code']
        assert all(c['execution_count'] is not None for c in cells) and len(cells)==entry['executed_cells']
        assert not any(o['output_type']=='error' for c in cells for o in c['outputs'])
        html=nb.with_suffix('.html')
        assert html.stat().st_size==entry['html_bytes']
        images=re.findall(r'src="data:image/png;base64,([^"]+)"',html.read_text(encoding='utf8'))
        assert len(images)==entry['embedded_png']>0
        for data in images:
            with Image.open(io.BytesIO(base64.b64decode(data))) as im:
                im.verify()
    links=0
    for path in files():
        if path.suffix!='.md' or path.name.startswith('Codex_'):
            continue
        for url in re.findall(r'\[[^\]\n]+\]\(([^)\n]+)\)',path.read_text(encoding='utf-8-sig')):
            if url.startswith(('http://','https://','#')):
                continue
            dest=(path.parent/url.split('#')[0]).resolve()
            final_files={REP/n for n in ['independent_review.json','environment.txt','test_log.txt',
                                         'acceptance_receipt.json','artifact_manifest.json']}
            assert dest.is_relative_to(ROOT) and (dest.exists() or (pending and dest in final_files)), (path,url)
            links+=1
    return dict(xlsx=4, sheets=n_sheets, verified_cells=n_values, png_svg_pairs=figures,
                notebook_html_pairs=notes, markdown_links=links)


def environment():
    packages='numpy pandas pyarrow scipy pillow matplotlib nbformat nbclient nbconvert ipykernel jupyter-client jinja2'.split()
    deps=Path(os.environ.get('CODEX_RUNTIME_ROOT', Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies'))
    def output(*cmd):
        return subprocess.check_output(cmd, text=True, encoding='utf-8').strip()
    return '\n'.join([platform.platform(), sys.version, output('git','--version'),
                      *[f'{p}=={version(p)}' for p in packages],
                      'Node '+output(deps/'node/bin/node.exe','--version'),
                      '@oai/artifact-tool '+read(deps/'node/node_modules/@oai/artifact-tool/package.json')['version'],
                      'Workbook utilities / '+output(deps/'python/python.exe','--version'),
                      'Codex spreadsheets 26.1210.11222 container_tools (set_default_font, check_formulas, check_style)',
                      'Chinese plotting font: Microsoft YaHei (alternatives in scripts/figures.py)',
                      'Seeds: B/C bootstrap=20261213; D bootstrap=20261213. Both use 2000 replicates.',
                      'UTF-8; reproducibility/run.py uses python -B -X utf8.', ''])


def inspect_history():
    before,after=[read(REP/f'history_{s}.json') for s in ['before','after']]
    assert all(before[k]==after[k] for k in ['head','status','tree']) and all(after['matches'].values())
    src=sources()
    assert src==read(A/'source_manifest.json')['files']
    assert not any(x['previous_hash_match'] is False or x['snapshot_comparison']=='different' for x in src.values())
    return dict(matches=after['matches'],head=before['head'],snapshots=[before['time'],after['time']],
                historical_files=sum(x['files'] for x in before['tree']),source_fingerprints=len(src),
                preexisting_status_entries=len(before['status']),new_stage_only='CPU_step1/',
                exclusions=['.git','.venv','__pycache__','node_modules'])


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--seal',action='store_true')
    seal=cli.parse_args().seal
    if seal and MAN.exists():
        raise FileExistsError('Do not overwrite a sealed release.')
    if not seal:
        track=read(MAN)['files']
        for name,item in track.items():
            path=ROOT/name
            assert path.stat().st_size==item['bytes'] and sha(path)==item['sha256'], name
    tested=subprocess.run([sys.executable,'-B','-X','utf8','-m','unittest','discover','-s','tests','-v'],
                          cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf8')
    if tested.returncode:
        raise RuntimeError(tested.stdout)
    ntests=int(re.search(r'Ran (\d+) tests',tested.stdout)[1])
    assert ntests==22 and tested.stdout.strip().endswith('OK')
    review=dict(method='Independent raw JSON and prediction arithmetic. No calls to estimation or scoring routines.',
                measurement=measurement(), evaluation=score())
    history=inspect_history()
    views=inspect_views(pending=seal)
    verdict=read(E/'scientific_verdict.json')
    assert verdict['status']=='proxy_evidence_only' and not verdict['engineering_approval']
    replay=read(REP/'replay_receipt.json')
    assert replay['status']=='completed' and all(replay['byte_identical'].values())
    outcome=dict(status='completed',scientific_conclusion=verdict['status'],scientific_verdict=verdict,
        tasks=dict(T0='completed',T1='completed',T2='proxy_only',T3='proxy_only',T4='proxy_only',T5='completed',T6='completed'),
        branches=dict(V=dict(status='blocked',n=0,reason='physical names, topology, full coverage and overlap unresolved'),
                      P=dict(status='proxy_only',stable=274,nonstable_descriptive=99,models=22,groups=36),
                      B200=dict(status='data_insufficient',missing_cpu_dram=321),
                      holdout_4_gpu='not_applicable',historical_confirmatory='previously inspected; 56 runs, 5 models; no 4 GPU or FIM',
                      node_and_facility='not_applicable',gpu_predictor='not_used',engineering_approval=False),
        tests=dict(status='completed',passed=ntests,log='test_log.txt'),
        history=history,raw_record_checks='independent_review.json',window_checks=review['measurement']['windows'],
        mapping=dict(status='proxy_only',model_id_isolation=True,folds=5,candidates=6,dev_runs=218,holdout_runs=56,
                     holdout_labels_in_frozen_prediction=False,lock_before_scoring=True,all_predictions_rechecked=1644,
                     full_and_strict_error_rows=len(review['evaluation']['metrics']),
                     threshold_rows=len(review['evaluation']['threshold_coverage'])),
        replay=dict(receipt='replay_receipt.json',byte_identical=replay['n_byte_identical'],views_rebuilt=replay['views_rebuilt']),
        deliverables=views,correction='reports/correction_notes/supplemental_reason.md')
    if seal:
        save(REP/'independent_review.json',review)
        (REP/'environment.txt').write_text(environment(),encoding='utf-8')
        (REP/'test_log.txt').write_text(tested.stdout,encoding='utf-8')
        save(REP/'acceptance_receipt.json',dict(outcome,utc=datetime.now(timezone.utc).isoformat()))
        track={p.relative_to(ROOT).as_posix():dict(bytes=p.stat().st_size,sha256=sha(p)) for p in files()}
        save(MAN,dict(stage='CPU_step1',algorithm='SHA-256',excludes='manifest itself, cache, inspection and temp files',
                      n_files=len(track),bytes=sum(x['bytes'] for x in track.values()),files=track))
        assert inspect_views()==views
    else:
        assert read(REP/'independent_review.json')==review
        receipt=read(REP/'acceptance_receipt.json')
        assert all(receipt[k]==v for k,v in outcome.items())
    print(json.dumps(dict(science=verdict['status'],files=len(track),tests=ntests,history=history,
                          views=views,isolated_replay=outcome['replay']),ensure_ascii=False))


if __name__=='__main__':
    main()
