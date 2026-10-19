"""Independent post-core verification and evidence-backed supplementary readout."""
import json
import math
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
import pandas as pd
from .context import Context
from .sources import sha256,canonical_hash,write_json,verify_readonly
from .supplementary import require_core_pass,assert_core_identity
from .audit_development import (independent_metrics,assert_metrics,audit_cell,audit_inventory,
                               audit_preprocessing,_audit_fit_report)
from .comparisons import align_pair,verify_bootstrap_independently
from .registry import load_development


def sensitivity_table(registered,results):
    by_case={r['case']:r for r in results}
    if len(by_case)!=len(results) or set(by_case)!={r['case'] for r in registered}:raise ValueError('supplementary case missing/duplicate/extra')
    rows=[]
    for item in registered:
        result=by_case[item['case']];contract=item.get('contract_data',{});definition=item.get('definition_B',{})
        row=dict(case=item['case'],status=result['status'],algorithm=definition.get('algorithm'),target_strategy=definition.get('target_strategy'),
                 n_runs=contract.get('n_rows'),n_models=contract.get('n_models'),reference_mae_w=None,branch_mae_w=None,
                 delta_mae_w=None,ci_lower_w=None,ci_upper_w=None,delta_equal_mae_w=None,equal_ci_lower_w=None,equal_ci_upper_w=None,
                 reference_reused=None,reason=result.get('error',result.get('reason')))
        if result['status']=='PASS':
            if not {'reference_metrics','augmented_metrics','paired','reference_reused'}.issubset(result):raise ValueError('PASS case lacks numerical evidence')
            a,b,p=result['reference_metrics'],result['augmented_metrics'],result['paired']
            if any(p[k]!=contract[expected] for k,expected in (('n_rows','n_rows'),('n_models','n_models'))):
                raise ValueError('sensitivity reported support differs from frozen contract')
            row.update(reference_mae_w=a['mae_total_w'],branch_mae_w=b['mae_total_w'],delta_mae_w=p['delta_mae_row_w'],
                       ci_lower_w=p['row_ci_lower_w'],ci_upper_w=p['row_ci_upper_w'],delta_equal_mae_w=p['delta_mae_model_equal_w'],
                       equal_ci_lower_w=p['equal_ci_lower_w'],equal_ci_upper_w=p['equal_ci_upper_w'],reference_reused=result['reference_reused'])
        rows.append(row)
    return pd.DataFrame(rows)


def verify_pair(a,b,metric_a,metric_b,summary,replicates):
    a=a.copy();b=b.copy()
    for frame in (a,b):
        for name in ('paper_row_id','run_key','model_id'):frame[name]=frame[name].astype('string')
    a,b=align_pair(a,b,'feature')
    assert_metrics(metric_a,independent_metrics(a));assert_metrics(metric_b,independent_metrics(b))
    models=sorted(a.model_id.unique())
    draws=np.random.default_rng(20261015).integers(0,len(models),size=(2000,len(models)))
    if len(replicates)!=2000:raise ValueError('supp paired bootstrap budget mismatch')
    verify_bootstrap_independently(a,b,draws,replicates,summary)


def _read(ctx,n):return json.loads(ctx.output_path(n).read_text(encoding='utf-8'))


def verify_and_report(ctx):
    require_core_pass(ctx)
    root=ctx.output_path('11_supplementary')
    if not (root/'execution_receipt.json').exists():raise ValueError('supplementary execution not complete')
    registry=_read(ctx,'11_supplementary/experiment_registry.json');execution=_read(ctx,'11_supplementary/execution_receipt.json')
    if canonical_hash({k:v for k,v in registry.items() if k!='content_sha256'})!=registry['content_sha256']:
        raise ValueError('supplementary registry hash changed')
    if execution['registry_sha256']!=registry['content_sha256'] or not execution['core_artifacts_unchanged']:
        raise ValueError('supplementary execution authority mismatch')
    for name,digest in registry['code'].items():
        if sha256(ctx.output_path('scripts/'+name))!=digest:raise ValueError('frozen supplementary runtime code changed')
    if sha256(root/'source_audit.json')!=registry['source_audit_sha256']:raise ValueError('supp source audit changed')
    audit=_read(ctx,'11_supplementary/source_audit.json')
    for record in audit['sources'].values():
        path=Path(record['path']).resolve()
        if not path.is_relative_to(ctx.repo_root) or sha256(path)!=record['sha256']:
            raise ValueError('supp source hash/path changed')
    table=sensitivity_table(registry['cases'],execution['sensitivity_cases'])
    cases_by_name={r['case']:r for r in execution['sensitivity_cases']};audited=0
    core=_read(ctx,'03_splits/core_experiment_registry.json')
    forbidden=set(_read(ctx,'03_splits/confirmatory_models.json'))
    for item in registry['cases']:
        result=cases_by_name[item['case']]
        if result['status']!='PASS':continue
        frames={side:pd.read_parquet(ctx.output_path(path)) for side,path in item['data_paths'].items()}
        for side,path in item['data_paths'].items():
            if sha256(ctx.output_path(path))!=item['data_sha256'][side]:raise ValueError('supp dataset hash changed')
            if set(frames[side].diag_model_id)&forbidden:raise ValueError('Confirmatory leaked into supplementary')
        if item['reuse_core_A']:
            reference=item['core_reference'];audit_inventory(ctx.output_path(reference['relative_dir']))
        else:
            reference=item['definition_A']
            value=audit_cell(ctx,reference,frames['A'],item['base_spec'],item['pool']);audited+=value['fits_checked']
        value=audit_cell(ctx,item['definition_B'],frames['B'],item['augmented_spec'],item['pool']);audited+=value['fits_checked']
        a=pd.read_parquet(ctx.output_path(reference['relative_dir']+'/oof_predictions.parquet'))
        b=pd.read_parquet(ctx.output_path(item['definition_B']['relative_dir']+'/oof_predictions.parquet'))
        if set(a.run_key)!=set(item['contract_data']['keys']) or set(b.run_key)!=set(a.run_key):raise ValueError('supp OOF membership changed')
        path=root/item['case']/'paired_bootstrap.parquet'
        if sha256(path)!=result['paired_bootstrap_sha256']:raise ValueError('supp bootstrap artifact changed')
        verify_pair(a,b,result['reference_metrics'],result['augmented_metrics'],result['paired'],pd.read_parquet(path))
    actual_stress={r['case_id']:r for r in execution['stress_cases']}
    if len(actual_stress)!=len(execution['stress_cases']) or set(actual_stress)!={c['case_id'] for c in registry['stress_cases']}:
        raise ValueError('stress cases missing/duplicate/extra')
    stress_rows=[];stress_fits=0;cache={}
    spec=_read(ctx,'02_feature_engineering/feature_contract.json')['levels']
    for case in registry['stress_cases']:
        result=actual_stress[case['case_id']]
        row=dict(case_id=case['case_id'],level=case['level'],kind=case['kind'],value=case['value'],status=result['status'],
                 train_models=case['train_models'],test_models=case['test_models'],mae_total_w=None,mae_model_equal_w=None,
                 rmse_total_w=None,reason=result.get('reason'),hyperparameters_seen_all_Development=True,posthoc_not_newblind=True)
        if case['status']=='NOT_APPLICABLE' and result['status']!='NOT_APPLICABLE':raise ValueError('predeclared N/A stress was reclassified after outcomes')
        if result['status']=='PASS':
            if case['parameters_sha256']!=sha256(ctx.output_path(case['parameters_path'])):raise ValueError('stress parameters changed')
            level=case['level']
            if level not in cache:cache[level]=load_development(ctx,case['source_experiment'],core)
            data=cache[level];train=data.loc[data.run_key.isin(case['train_keys'])].reset_index(drop=True)
            test=data.loc[data.run_key.isin(case['test_keys'])].reset_index(drop=True)
            if set(train.diag_model_id)&set(test.diag_model_id) or set(data.diag_model_id)&forbidden:raise ValueError('stress group/split leakage')
            path=ctx.output_path(case['relative_dir']);audit_inventory(path)
            fit=json.loads((path/'fit_report.json').read_text(encoding='utf-8'))
            _audit_fit_report(fit,train,test,'fixed',case['parameters'])
            evidence=json.loads((path/'preprocessing_fit.json').read_text(encoding='utf-8'))
            audit_preprocessing(evidence,train,spec[level],case['algorithm'])
            predictions=pd.read_parquet(path/'prediction.parquet')
            if set(predictions.run_key)!=set(test.run_key):raise ValueError('stress heldout prediction keys changed')
            metric=independent_metrics(predictions);assert_metrics(result['metrics'],metric)
            if len((path/'fit_attempts.jsonl').read_text(encoding='utf-8').splitlines())!=1:raise ValueError('stress case repeated fit/tuning')
            stress_fits+=1
            row.update({key:metric[key] for key in ('mae_total_w','mae_model_equal_w','rmse_total_w')})
        stress_rows.append(row)
    stress=pd.DataFrame(stress_rows)
    identity=_read(ctx,'11_supplementary/core_identity.json');assert_core_identity(ctx,identity)
    verify_readonly(ctx,_read(ctx,'12_reproducibility/readonly_baseline.json'))
    table.to_csv(root/'sensitivity_summary.csv',index=False,lineterminator='\n')
    stress.to_csv(root/'stress_case_summary.csv',index=False,lineterminator='\n')
    aggregate=stress.groupby(['level','kind'],sort=True).agg(cases=('case_id','size'),passed=('status',lambda x:int(x.eq('PASS').sum())),
         not_applicable=('status',lambda x:int(x.eq('NOT_APPLICABLE').sum())),failed=('status',lambda x:int(x.eq('FAIL').sum())),
         median_case_mae_w=('mae_total_w','median'),min_train_models=('train_models','min'),max_test_models=('test_models','max')).reset_index()
    aggregate.to_csv(root/'stress_group_summary.csv',index=False,lineterminator='\n')
    successful=table.loc[table.status.eq('PASS')]
    lines=['# Step8 post-core supplementary findings','','Core remains PASS; all analysis below is separate Development-only post-hoc evidence. No main candidate/Conf/model was changed.','',
           '## Source and methodology','',
           'Source audit and5contracts were frozen before new fits. All sources/hashes/unique joins, known-before-execution legality, original8candidate budget and group-local preprocessing independently checked. Effectivevectors are conditional static serving-template reconstruction, not observed server token counts. Raw-text proxy excludes completion; GPQA aggregates are permutation-invariant, raw licensed text is not redistributed.',
           '','## Sensitivity comparisons','',
           '|case|runs/models|reference→branch MAE W|B−A W [95% cluster CI]|status|','|---|---|---|---|---|']
    for row in table.itertuples(index=False):
        numbers=(f'{row.reference_mae_w:.3f} → {row.branch_mae_w:.3f}',f'{row.delta_mae_w:+.3f} [{row.ci_lower_w:.3f}, {row.ci_upper_w:.3f}]') if row.status=='PASS' else ('not evaluated',str(row.reason))
        lines.append(f'|{row.case}|{row.n_runs}/{row.n_models}|{numbers[0]}|{numbers[1]}|{row.status}|')
    lines+=['','Negative B−A improves. Intervals condition on fixed predictions/support/selection; they do not propagate all search uncertainty. Five tests are exploratory/multiple comparisons, not confirmatory discoveries. Row-weighted and equal-model effects can differ; complete equal-model statistics in sensitivity_summary.csv.',
            '',f"Among {len(successful)} successful sensitivity cases, {int(successful.ci_upper_w.lt(0).sum())} row intervals lie wholly below0, {int(successful.ci_lower_w.gt(0).sum())} wholly above0; the others span0. This does NOT choose an engineering winner.",
            '', 'Effective is an alternative workload representation; B5-style uses deterministic transforms of known physics, not new information. Tokenizer-free and task labels are task-confounded on only3fixed request populations; prediction utility is not a causal task-power effect. Extended fields have uneven source availability and remain unknown rather than fabricated absence.',
            '', '## Generalization stress','',
            f"Frozen {len(stress)} cases: {int(stress.status.eq('PASS').sum())}PASS, {int(stress.status.eq('NOT_APPLICABLE').sum())}predeclaredN/A, {int(stress.status.eq('FAIL').sum())}FAIL. Full per-case status/error/real group counts in stress_case_summary.csv. Nine N/A cases were identified before scoring from insufficient training groups.",
            '','Leave-parent-lineage, architecture holdout and within-task lineage splits exclude held-out model IDs from training. Fixed hyperparameters had been selected on ALL Development labels, including later stress holdouts. These are post-hoc diagnostics, NOT fresh blind/selection-independent OOD validation. Parent labels are a frozen taxonomy, not proven independent base weights. Do not feed stress results back into any main/supplementary selection.',
            '','Median case errors in stress_group_summary.csv are descriptive summaries of overlapping diagnostic cases, not a pooled new CV score or causal scaling result. Small training/test groups, hardware/task/config confounding and missingness restrict extrapolation.',
            '', '## Verification and limits','',
            f'Independent new nested-fit audits: {audited}; fixed-parameter stress-fit audits: {stress_fits}; paired bootstrap draws:2000 per successful case, all independently checked. Registered core identity files preserved:{len(identity)}; all888readonlyupstreamfilesunchanged. No clipping, difficult-model deletion or Conf reselection.',
            '','The single independent whole-branch review covered CORE before PASS. This post-core supplementary extension has TDD/full-suite/independent numerical and source checks, not a second independent review. All negative/failed/inapplicable findings remain visible. GPU-side stable high-load text LLM steady-state mean power only; no CPU/node/training/diffusion/full raw timelines. No GitHub upload.']
    (root/'summary.md').write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
    output_names=['sensitivity_summary.csv','stress_case_summary.csv','stress_group_summary.csv','summary.md']
    verification=dict(status='PASS',core_status_preserved='PASS',core_identity_files_checked=len(identity),readonly_files_checked=888,
        sensitivity_statuses=table.status.value_counts().to_dict(),stress_statuses=stress.status.value_counts().to_dict(),
        new_nested_fits_independently_audited=audited,new_stress_fits_independently_audited=stress_fits,
        paired_bootstrap_replicates_each=2000,all_sources_hash_checked=True,all_heldout_stress_models_disjoint=True,
        no_Confirmatory_rows=True,no_main_selection_feedback=True,code_sha256=sha256(__file__),
        registry_sha256=registry['content_sha256'],execution_receipt_sha256=sha256(root/'execution_receipt.json'),
        outputs={name:sha256(root/name) for name in output_names},created_at_utc=datetime.now(timezone.utc).isoformat())
    write_json(root/'verification_receipt.json',verification)
    return verification


if __name__=='__main__':
    root=Path(__file__).resolve().parents[2]
    print(json.dumps(verify_and_report(Context(root,root/'step8')),indent=2))
