"""Post-core source audit and immutable sensitivity contracts, before any new fit."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from .context import Context
from .sources import sha256,canonical_hash,resolve_source,write_json
from .supplementary import require_core_pass
from .supplementary_features import (text_statistics,gpqa_prompt,length_statistics,extended_static,old_physics)


CASE_BASE={'effective_workload':'L3','tokenizer_free':'L1','task_label':'L1','extended_static':'L2','old_physics':'L4'}


def prepare(ctx):
    require_core_pass(ctx)
    read=lambda n:json.loads(ctx.output_path(n).read_text(encoding='utf-8'))
    manifest=read('01_data/06_manifests/source_manifest.json')
    contract=read('02_feature_engineering/feature_contract.json')
    master=pd.read_parquet(ctx.output_path('01_data/02_master/paper_master_all_features.parquet'))
    dev=master.loc[master.split.eq('development')].copy()
    if len(dev)!=449 or dev.diag_model_id.nunique()!=21:raise ValueError('supplementary Development449/21 changed')
    forbidden=set(read('03_splits/confirmatory_models.json'))
    if set(dev.diag_model_id)&forbidden:raise ValueError('supplementary sees Confirmatory models')
    root=ctx.output_path('11_supplementary');root.mkdir(parents=True,exist_ok=True)
    sources={}
    def source(name):
        path=resolve_source(ctx,manifest,name);sources[name]=dict(path=str(path),sha256=sha256(path),registered_core_source=True)
        return path
    # These permitted Step1–6 implementation references are frozen by the
    # existing readonly baseline. They are read, not imported/executed.
    baseline={r['path']:r['sha256'] for r in read('12_reproducibility/readonly_baseline.json')['files']}
    for relative in ('step3/scripts/reconstruct_planned_workload.py','step3/scripts/build_effective_workload.py',
                     'step5/scripts/build_modeling_table.py'):
        path=ctx.source_path(relative,'raw_data')
        if relative not in baseline or sha256(path)!=baseline[relative]:raise ValueError('supplementary method differs from readonly baseline')
        sources[relative]=dict(path=str(path),sha256=sha256(path),registered_readonly_baseline=True,method_only=True)
    planned=pd.read_parquet(source('planned_features'))
    effective=pd.read_parquet(source('effective_features'))
    effective_provenance=json.loads(source('effective_provenance').read_text(encoding='utf-8-sig'))
    if planned.run_key.duplicated().any() or effective.run_key.duplicated().any():raise ValueError('supp source duplicate run keys')
    indexed=effective.set_index('run_key');profiles=[];effective_values={}
    pair_record={(r['task'],r['model_id']):r for r in effective_provenance['pair_records']}
    vectors={r['id']:r for r in manifest['sources'] if r['id'].startswith('effective_vector_')}
    for row in dev.itertuples(index=False):
        item=indexed.loc[row.run_key]
        sid='effective_vector_'+row.x_protocol_task+'--'+row.diag_model_id.replace('/','--')
        record=pair_record.get((row.x_protocol_task,row.diag_model_id),{})
        valid=item.effective_status=='available' and record.get('status')=='available' and sid in vectors
        reason=None
        if valid:
            path=source(sid);values=json.loads(path.read_text(encoding='utf-8'))
            if sha256(path)!=item.base_effective_lengths_sha256 or sha256(path)!=record['vector_sha256']:
                raise ValueError('effective length vector hash mismatch')
            if len(values)!=record['request_count']:raise ValueError('effective vector request grain mismatch')
            stats=length_statistics(values,'x_supp_effective_')
            for suffix in ('mean','p50','p90','p95','min','max','std'):
                if not np.isclose(stats['x_supp_effective_'+suffix],item['effective_input_tokens_'+suffix],rtol=1e-10,atol=1e-8):
                    raise ValueError('effective per-request statistics mismatch')
            effective_values[row.run_key]=stats
        else:reason=str(item.effective_missing_reason)
        profiles.append(dict(case='effective_workload',run_key=row.run_key,model_id=row.diag_model_id,
                             available=valid,reason=reason,source_vector=sid if valid else None))
    # Raw text proxies exclude completion and template markers, as registered
    # method policy. GPQA aggregate lengths are invariant to answer/order shuffle.
    requests={task:json.loads(source(sid).read_text(encoding='utf-8-sig')) for task,sid in
              (('lm-arena-chat','planned_chat_requests'),('sourcegraph-fim','planned_code_requests'))}
    for task,rows in requests.items():
        expected=set(planned.loc[planned.task.eq(task),'request_list_sha256'])
        if expected!={canonical_hash(rows)}:raise ValueError('raw planned request-list hash mismatch')
    gpqa=pd.read_csv(source('gpqa_diamond'))
    if len(gpqa)!=198:raise ValueError('GPQA population differs from planned198')
    requests['gpqa']=[dict(prompt=gpqa_prompt(row['Question'],[row['Incorrect Answer 1'],row['Incorrect Answer 2'],
                        row['Incorrect Answer 3'],row['Correct Answer']])) for row in gpqa.to_dict('records')]
    text={task:text_statistics(task,rows) for task,rows in requests.items()}
    configs={r['model_id']:json.loads(source(r['id']).read_text(encoding='utf-8-sig'))
             for r in manifest['sources'] if r['id'].startswith('config_') and r['model_id'] in set(dev.diag_model_id)}
    augmented={};specs={};cases=[]
    candidates={r['level']:r for r in read('06_candidate_lock/per_level_candidates.json')['candidates']}
    for case,base in CASE_BASE.items():
        rows=dev.loc[dev['eligible_'+base]].copy();features=[]
        for row in rows.to_dict('records'):
            if case=='effective_workload':extra=effective_values.get(row['run_key'])
            elif case=='tokenizer_free':extra=text.get(row['x_protocol_task'])
            elif case=='task_label':extra={'x_supp_task':row['x_protocol_task']}
            elif case=='extended_static':
                cfg=configs.get(row['diag_model_id'],{});cfg=cfg.get('text_config',cfg)
                extra=extended_static(cfg,row)
            else:extra=old_physics(row)
            if extra is not None:features.append(dict(run_key=row['run_key'],**extra))
        frame=pd.DataFrame(features)
        if frame.empty:
            cases.append(dict(case=case,status='NOT_APPLICABLE',reason='no legally reconstructed feature rows'));continue
        if case=='old_physics':frame=frame.loc[np.isfinite(frame.drop(columns='run_key').to_numpy(dtype=float)).all(axis=1)].copy()
        rows=rows.loc[rows.run_key.isin(frame.run_key)]
        if frame.run_key.duplicated().any():raise ValueError('supplementary features duplicate run key')
        original=contract['levels'][base]
        drop=[name for name in original['columns'] if case=='effective_workload' and name.startswith('x_workload_benchmark_')]
        columns=[name for name in original['columns'] if name not in drop]+list(frame.columns.drop('run_key'))
        if len(columns)!=len(set(columns)):raise ValueError('supplementary feature alias duplicates core field')
        cats=[n for n in columns if n in original['categorical'] or n=='x_supp_task' or n.endswith('_state') or n=='x_model_hybrid_pattern']
        spec=dict(columns=columns,categorical=cats,numeric=[n for n in columns if n not in cats])
        for name in frame.columns.drop('run_key'):
            frame[name]=frame[name].astype('string') if name in cats else pd.to_numeric(frame[name],errors='raise').astype(float)
        path=root/case/'features.parquet';path.parent.mkdir(parents=True,exist_ok=True)
        frame.sort_values('run_key').reset_index(drop=True).to_parquet(path,index=False)
        schema=dict(case=case,base_level=base,level_spec=spec,base_level_spec=original,removed_main_columns=drop,
                    source_features=path.relative_to(ctx.work_root).as_posix(),feature_sha256=sha256(path),
                    n_rows=len(rows),n_models=rows.diag_model_id.nunique(),keys=sorted(frame.run_key),
                    source_model_ids=sorted(rows.diag_model_id.unique()),known_before_execution=True,uses_actual_output=False,
                    unknown='canonical NaN retained, no zero by absent metadata; fold-local median+indicator',
                    structural_na='only explicit disabled sliding-window/shared-count0; state label retained',
                    units='tokens/request for effective; Unicode codepoints/UTF8bytes/request for text; raw static counts/patterns; B5-style seconds/request and dimensionless ratios',
                    gpqa_text_policy='all198frozenrows; choice/order invariant raw prompt lengths; no raw text redistribution or completion',
                    old_physics_policy='B5-style representation from canonical compact proxies/precision/MP, not exact historical Step7 reproduction',
                    conditional_effective='pinned vLLM0.11.1/chat template/system/kwargs reconstruction; not measured server tokens',
                    anchor_algorithm=candidates[base]['algorithm'],anchor_target=candidates[base]['target_strategy'],
                    anchor_selection='already frozen Development per-level candidate, no supplementary or Conf feedback',
                    original_candidate_budget=8,cv='independent nested5outerx3inner model_group',
                    paired_support='identical model IDs/rows/outerfolds both sides; target restored-total-W MAE')
        write_json(path.parent/'feature_contract.json',schema,immutable=True)
        cases.append(dict(case=case,status='READY' if schema['n_models']>=5 else 'NOT_APPLICABLE',
                          reason=None if schema['n_models']>=5 else 'fewer than5Developmentmodels',
                          contract=path.parent.relative_to(ctx.work_root).as_posix()+'/feature_contract.json',
                          contract_sha256=sha256(path.parent/'feature_contract.json')))
    pd.DataFrame(profiles).to_csv(root/'effective_source_availability.csv',index=False,lineterminator='\n')
    write_json(root/'source_audit.json',dict(status='PASS',sources=sources,development_rows=449,development_models=21,
        feature_grain='one row per run_key; no duplicate joins',cases=cases,actual_output_predictors_used=False,
        effective_available_dev_runs=len(effective_values),request_populations={k:len(v) for k,v in requests.items()},
        gpqa_restricted_policy='source only referenced; aggregate lengths, never raw redistributable text',
        code_sha256=sha256(__file__)),immutable=True)
    return cases


if __name__=='__main__':
    root=Path(__file__).resolve().parents[2]
    print(json.dumps(prepare(Context(root,root/'step8')),indent=2))
