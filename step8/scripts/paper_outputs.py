"""Paper evidence joins: no training, tuning, or Confirmatory-driven selection."""
import pandas as pd
import json
from datetime import datetime, timezone
from .sources import sha256, write_json
from .contract import LEVELS

DELTA_FIELDS = ('delta_mae_row_w','delta_mae_model_equal_w','row_ci_lower_w','row_ci_upper_w',
                'equal_ci_lower_w','equal_ci_upper_w','n_rows','n_models')
INFORMATION = {
    'L0':'GPU/model coarse static metadata',
    'L0A':'L0 plus active-parameter metadata',
    'L1':'L0A plus deployment configuration and per-replica/per-GPU derived metadata',
    'L2':'L1 plus detailed architecture',
    'L3':'L2 plus planned per-request workload summaries',
    'L4':'L3 plus documented hardware/precision physics proxies',
}


def verify_lineage(ctx, manifest):
    for category in ('inputs','outputs'):
        for name,digest in manifest[category].items():
            if sha256(ctx.output_path(name))!=digest:
                raise ValueError('paper lineage hash changed: '+name)


def add_descriptive_lineage(master,taxonomy):
    result=master.copy()
    result['diag_parent_lineage']=result.diag_model_family.map(taxonomy['subfamily_to_parent_lineage'])
    if result.diag_parent_lineage.isna().any():
        raise ValueError('frozen taxonomy lacks a descriptive subfamily; do not guess lineage')
    return result


def matched_table(development, comparators, confirmatory):
    rows=[]
    for lock in comparators:
        def select(frame):
            values=frame.loc[frame.transition.eq(lock['transition']) & frame.algorithm.eq(lock['algorithm'])
                             & frame.target_strategy.eq(lock['target_strategy'])]
            if len(values)!=1:
                raise ValueError('locked matched comparator missing/duplicate')
            return values.iloc[0]
        dev,conf=select(development),select(confirmatory)
        if (dev.development!=lock['development'] or dev.confirmatory!=lock['confirmatory'] or
            conf.development_support!=lock['development'] or conf.confirmatory_support!=lock['confirmatory']):
            raise ValueError('matched comparison support differs from Development lock')
        row={key:lock[key] for key in ('transition','algorithm','target_strategy','development','confirmatory')}
        row.update({'development_'+key:dev[key] for key in DELTA_FIELDS})
        row.update({'confirmatory_'+key:conf[key] for key in DELTA_FIELDS})
        row['sign']='B minus A; negative improves; fixed algorithm/target and identical training/evaluation support'
        row['confirmatory_role']='secondary historically exposed fixed-split direction; no reselection'
        rows.append(row)
    return pd.DataFrame(rows)


def engineering_table(candidates, confirmatory, contract, matched=None):
    levels=[item['level'] for item in candidates]
    if confirmatory.level.duplicated().any() or set(confirmatory.level)!=set(levels) or len(levels)!=len(set(levels)):
        raise ValueError('complete six-level coverage required for tradeoff, no Conf filtering')
    rows=[]
    for candidate in candidates:
        level=candidate['level']; conf=confirmatory.loc[confirmatory.level.eq(level)].iloc[0]
        row=dict(level=level,algorithm=candidate['algorithm'],target_strategy=candidate['target_strategy'],
                         feature_count=len(contract['levels'][level]['columns']),information_requirement=INFORMATION[level],
                         input_availability_burden=INFORMATION[level]+'; observed eligible support is not random missingness',
                         development_rows=candidate.get('n_rows'),development_models=candidate.get('n_models'),
                         development_oof_mae_w=candidate['mae_total_w'],confirmatory_mae_w=conf.mae_total_w,
                         development_oof_mdape_pct=candidate.get('mdape_pct'),development_oof_r2=candidate.get('r2_total'),
                         confirmatory_mdape_pct=conf.get('mdape_pct'),confirmatory_r2=conf.get('r2_total'),
                         development_to_confirmatory_mae_gap_w=float(conf.mae_total_w)-candidate['mae_total_w'],
                         confirmatory_model_equal_mae_w=conf.mae_model_equal_w,
                         confirmatory_rows=int(conf.n_rows),confirmatory_models=int(conf.n_models),
                         confirmatory_coverage_fraction=float(conf.n_rows)/116,
                         limitations=f'{int(conf.n_models)} held-out models; different supports are not a feature-gain estimate; fixed set historically exposed',
                         decision='Choose by information availability and same-support evidence; no global winner registered')
        row.update(adjacent_transition='NOT_APPLICABLE: no preceding level' if level=='L0' else 'NOT_SUPPLIED: no comparator evidence',
                   adjacent_algorithm=None,adjacent_target_strategy=None,
                   adjacent_development_support=None,adjacent_confirmatory_support=None)
        for split in ('development','confirmatory'):
            for field in ('delta_mae','ci_lower','ci_upper'):row[f'adjacent_{split}_{field}_w']=None
        if level!='L0' and matched is not None:
            pair=matched.loc[matched.transition.str.endswith('_to_'+level)]
            if len(pair)!=1:raise ValueError('engineering adjacent locked comparator missing/duplicate: '+level)
            value=pair.iloc[0]
            row.update(adjacent_transition=value.transition,adjacent_algorithm=value.algorithm,
                       adjacent_target_strategy=value.target_strategy,
                       adjacent_development_support=value.development,adjacent_confirmatory_support=value.confirmatory)
            for split in ('development','confirmatory'):
                row[f'adjacent_{split}_delta_mae_w']=value[split+'_delta_mae_row_w']
                row[f'adjacent_{split}_ci_lower_w']=value[split+'_row_ci_lower_w']
                row[f'adjacent_{split}_ci_upper_w']=value[split+'_row_ci_upper_w']
        row['adjacent_interpretation']='B minus A from locked same-algorithm/target and identical D_AB/C_AB comparator; NOT difference of independent level candidates'
        rows.append(row)
    return pd.DataFrame(rows)


def build_paper_data(ctx):
    evaluation_path=ctx.output_path('08_confirmatory/evaluation_receipt.json')
    if not evaluation_path.exists():
        raise ValueError('complete fixed Confirmatory evaluation required before paper outputs')
    read_json=lambda name:json.loads(ctx.output_path(name).read_text(encoding='utf-8'))
    evaluation=read_json('08_confirmatory/evaluation_receipt.json')
    if evaluation['status']!='PASS' or evaluation['main_candidates']!=6 or evaluation['paired_transitions']!=5:
        raise ValueError('incomplete fixed evaluation')
    inputs=dict(evaluation['outputs'])
    comparison=read_json('reports/development_comparisons_receipt.json')
    inputs.update(comparison['outputs'])
    names=['08_confirmatory/evaluation_receipt.json','reports/development_comparisons_receipt.json',
           '06_candidate_lock/per_level_candidates.json','06_candidate_lock/transition_comparators.json',
           '06_candidate_lock/candidate_lock_receipt.json','02_feature_engineering/feature_contract.json',
           '03_splits/level_support_summary.csv','01_data/02_master/paper_master_all_features.parquet',
           '01_data/01_source_snapshot/step6/config/lineage_taxonomy.json']
    inputs.update({name:sha256(ctx.output_path(name)) for name in names})
    verify_lineage(ctx,dict(inputs=inputs,outputs={}))
    from .confirmatory import verify_prediction_freeze
    from .selection import verify_lock
    verify_prediction_freeze(ctx);verify_lock(ctx)
    existing=ctx.output_path('10_paper_outputs/paper_source_receipt.json')
    if existing.exists():
        prior=read_json('10_paper_outputs/paper_source_receipt.json')
        if prior['inputs']!=inputs or prior['code_sha256']!=sha256(__file__):
            raise ValueError('paper inputs/code changed; correction record required')
        verify_lineage(ctx,prior)
        return prior
    csv=lambda name:pd.read_csv(ctx.output_path(name))
    candidates=read_json('06_candidate_lock/per_level_candidates.json')['candidates']
    comparators=read_json('06_candidate_lock/transition_comparators.json')['comparators']
    contract=read_json('02_feature_engineering/feature_contract.json')
    master=pd.read_parquet(ctx.output_path('01_data/02_master/paper_master_all_features.parquet'))
    master=add_descriptive_lineage(master,read_json('01_data/01_source_snapshot/step6/config/lineage_taxonomy.json'))
    summary=csv('05_development/development_experiment_summary.csv')
    conf=csv('08_confirmatory/metrics/six_level_metrics.csv')
    if len(conf)!=6 or set(conf.level)!=set(LEVELS):
        raise ValueError('paper requires all six locked level outcomes')
    dataset=[]
    dimensions={'overall':None,'GPU model':'x_hardware_gpu_model','GPU count':'x_hardware_num_gpus',
                'architecture':'diag_architecture_class','task':'x_protocol_task',
                'subfamily (descriptive)':'diag_model_family',
                'parent lineage (frozen taxonomy, not proven independent weights)':'diag_parent_lineage'}
    for split,part in master.groupby('split',sort=True):
        for label,field in dimensions.items():
            groups=[('all',part)] if field is None else part.groupby(field,dropna=False,sort=True)
            for value,group in groups:
                dataset.append(dict(split=split,dimension=label,value=str(value),n_rows=len(group),
                                    n_models=group.diag_model_id.nunique(),model_ids_json=json.dumps(sorted(group.diag_model_id.unique()))))
    support=csv('03_splits/level_support_summary.csv')
    hierarchy=[]
    for level in LEVELS:
        row=dict(level=level,feature_count=len(contract['levels'][level]['columns']),
                 information_requirement=INFORMATION[level],columns_json=json.dumps(contract['levels'][level]['columns']))
        for split in ('development','confirmatory'):
            part=support.loc[support.level.eq(level)&support.split.eq(split)]
            if len(part)!=1:
                raise ValueError('hierarchy support missing/duplicate')
            row.update({split+'_rows':int(part.iloc[0].n_rows),split+'_models':int(part.iloc[0].n_models)})
        hierarchy.append(row)
    selected={row['experiment_id'] for row in candidates}
    development=summary.copy();development['locked_level_candidate']=development.experiment_id.isin(selected)
    matched=matched_table(csv('05_development/matched_support/feature_increment_summary.csv'),comparators,
                          csv('08_confirmatory/matched_support/feature_increment_summary.csv'))
    engineering=engineering_table(candidates,conf,contract,matched)
    artifacts={
        'tables/table1_dataset_split.csv':pd.DataFrame(dataset),
        'tables/table2_feature_hierarchy.csv':pd.DataFrame(hierarchy),
        'tables/table3_development_comparison.csv':development,
        'tables/table4_locked_confirmatory.csv':conf,
        'tables/table5_matched_increments.csv':matched,
        'tables/table6_total_pergpu.csv':csv('05_development/target_comparison/target_comparison_summary.csv'),
        'tables/table6_gpu_count_slices.csv':csv('05_development/target_comparison/gpu_count_slices.csv'),
        'tables/table7_engineering_tradeoff.csv':engineering,
        'source_data/figure1_pipeline.csv':pd.DataFrame([
            dict(stage='Frozen source stable runs',n_rows=565,n_models=27),
            dict(stage='Development nested GroupCV',n_rows=449,n_models=21),
            dict(stage='Fixed historically exposed Confirmatory',n_rows=116,n_models=6)]),
        'source_data/figure2_development.csv':development.loc[development.stage.eq('main')].copy(),
        'source_data/figure3_confirmatory.csv':conf.copy(),
        'source_data/figure4_matched.csv':matched.copy(),
        'source_data/figure5_target_gpu.csv':csv('05_development/target_comparison/gpu_count_slices.csv'),
        'source_data/figure7_per_model.csv':csv('08_confirmatory/metrics/per_model_metrics.csv'),
        'source_data/figure8_gap.csv':csv('09_final_evaluation/development_vs_confirmatory.csv'),
    }
    plots=[]
    for row in candidates:
        role='Candidate_'+row['level']
        frame=pd.read_parquet(ctx.output_path('08_confirmatory/evaluated_predictions/'+role+'.parquet'))
        if frame.role.nunique()!=1 or frame.role.iloc[0]!=role:
            raise ValueError('scatter source role mismatch')
        plots.append(frame)
    artifacts['source_data/figure6_predictions.csv']=pd.concat(plots,ignore_index=True)
    outputs={}
    for name,frame in artifacts.items():
        relative='10_paper_outputs/'+name
        path=ctx.output_path(relative);path.parent.mkdir(parents=True,exist_ok=True)
        frame.to_csv(path,index=False,lineterminator='\n')
        outputs[relative]=sha256(path)
    result=dict(status='SOURCE_DATA_READY_VISUALS_PENDING',inputs=inputs,outputs=outputs,
                code_sha256=sha256(__file__),created_at_utc=datetime.now(timezone.utc).isoformat(),
                table_families=7,figure_source_families=8,global_primary_level=None,
                historically_exposed_not_new_blind=True)
    write_json(existing,result,immutable=True)
    return result
