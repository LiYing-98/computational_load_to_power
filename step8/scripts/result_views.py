"""One-way result workbooks, full saved-cell equality, explicit manual visual gate."""
import argparse
import json
from pathlib import Path
import pandas as pd
from .context import Context
from .sources import sha256,write_json
from .registry import verify_stage
from .prepare_algorithms import FOLDERS
from .comparisons import read_oof
from .workbooks import write_view_workbook,preview_existing
from .process_lock import ProcessLease


def validate_summary_coverage(registry,summary,features,targets):
    for frame,key,expected in [(summary,'experiment_id',{row['experiment_id'] for row in registry['experiments']}),
                               (features,'pair_id',{row['pair_id'] for row in registry['feature_pairs']}),
                               (targets,'pair_id',{row['pair_id'] for row in registry['target_pairs']})]:
        if len(frame)!=len(expected) or frame[key].duplicated().any() or set(frame[key])!=expected:
            raise ValueError('result viewing table missing/extra/duplicate registered rows')


def _read_verified_csv(ctx,root,name,receipt):
    path=root/name
    if sha256(path)!=receipt['files'][name]:
        raise ValueError('result workbook source changed')
    return pd.read_csv(path)


def append_previews(target,ctx,workbook,ranges):
    previews=preview_existing(ctx,workbook,ranges)
    if not isinstance(previews,list):
        raise ValueError('scoped preview must return a list of complete source-bound entries')
    target.extend(previews)


def build_development_workbooks(ctx):
    with ProcessLease(ctx,'canonical Development viewing exports'):
        registry,stage=verify_stage(ctx)
        comparison=json.loads(ctx.output_path('reports/development_comparisons_receipt.json').read_text(encoding='utf-8'))
        if comparison['status']!='PASS':
            raise ValueError('Development numerical comparisons must complete before result viewing')
        for name,digest in comparison['outputs'].items():
            if sha256(ctx.output_path(name))!=digest:
                raise ValueError('comparison source hash changed before viewing')
        summary=pd.read_csv(ctx.output_path('05_development/development_experiment_summary.csv'))
        features=pd.read_csv(ctx.output_path('05_development/matched_support/feature_increment_summary.csv'))
        targets=pd.read_csv(ctx.output_path('05_development/target_comparison/target_comparison_summary.csv'))
        gpu=pd.read_csv(ctx.output_path('05_development/target_comparison/gpu_count_slices.csv'))
        validate_summary_coverage(registry,summary,features,targets)
        metadata=pd.read_parquet(ctx.output_path('01_data/02_master/paper_master_all_features.parquet'),
                                 columns=['run_key','x_protocol_task','diag_architecture_class','split'])
        metadata=metadata.loc[metadata.split.eq('development')].drop(columns='split')
        records,preview_manifest=[],[]
        evidence_index=pd.DataFrame([dict(algorithm=algorithm,
            workbook=f'05_development/reports/{folder}_evidence.xlsx',
            grain='OOF: experiment_id/run_key; inner: experiment_id/outer/candidate/inner; no row omission')
            for algorithm,folder in FOLDERS.items()])
        workbook='05_development/development_results.xlsx'
        frames={'all_experiments':summary,'feature_increment':features,'target_comparison':targets,
                'gpu_count_slices':gpu,'evidence_workbooks':evidence_index}
        result=write_view_workbook(ctx,workbook,frames,render=True)
        records.append(dict(path=workbook,sha256=sha256(ctx.output_path(workbook)),**result))
        ranges=[]
        for name in frames:
            ranges.append(dict(sheet=name,range='A1:H10',tag='entry'))
        ranges.extend([dict(sheet='all_experiments',range='I1:P10',tag='metrics'),
                       dict(sheet='feature_increment',range='I1:T10',tag='delta_ci'),
                       dict(sheet='target_comparison',range='G1:R10',tag='delta_ci'),
                       dict(sheet='gpu_count_slices',range='I1:U10',tag='gpu_metrics')])
        append_previews(preview_manifest,ctx,workbook,ranges)
        composition=[]
        for algorithm,folder in FOLDERS.items():
            all_oof,all_inner,all_outer=[],[],[]
            for definition in registry['experiments']:
                if definition['algorithm']!=algorithm:
                    continue
                eid=definition['experiment_id']
                root=ctx.output_path(definition['relative_dir'])
                receipt=json.loads((root/'completion_receipt.json').read_text(encoding='utf-8'))
                oof=read_oof(ctx,definition)
                oof.insert(0,'experiment_id',eid)
                oof['support_id']=definition['support_id']
                all_oof.append(oof)
                for fold in range(5):
                    name=f'outer_fold_{fold}/inner_cv_results.csv'
                    inner=_read_verified_csv(ctx,root,name,receipt)
                    inner.insert(0,'experiment_id',eid)
                    inner.insert(1,'level',definition['level'])
                    inner.insert(2,'target_strategy',definition['target_strategy'])
                    all_inner.append(inner)
                outer=_read_verified_csv(ctx,root,'outer_fold_metrics.csv',receipt)
                outer.insert(0,'experiment_id',eid)
                all_outer.append(outer)
                descriptive=oof.merge(metadata,on='run_key',how='left',validate='many_to_one')
                if len(descriptive)!=len(oof) or descriptive[['x_protocol_task','diag_architecture_class']].isna().any().any():
                    raise ValueError('descriptive composition metadata incomplete')
                for keys,rows in descriptive.groupby(['num_gpus','x_protocol_task','diag_architecture_class'],dropna=False,sort=True):
                    composition.append(dict(experiment_id=eid,num_gpus=keys[0],task=keys[1],architecture=keys[2],
                                            n_rows=len(rows),n_models=rows.model_id.nunique(),
                                            model_ids_json=json.dumps(sorted(rows.model_id.unique()))))
            frames={'experiments':summary.loc[summary.algorithm.eq(algorithm)].reset_index(drop=True),
                    'oof_predictions':pd.concat(all_oof,ignore_index=True),
                    'inner_cv_results':pd.concat(all_inner,ignore_index=True),
                    'outer_fold_metrics':pd.concat(all_outer,ignore_index=True)}
            workbook=f'05_development/reports/{folder}_evidence.xlsx'
            result=write_view_workbook(ctx,workbook,frames,render=True)
            records.append(dict(path=workbook,sha256=sha256(ctx.output_path(workbook)),**result))
            requests=[dict(sheet=name,range='A1:H10',tag='entry') for name in frames]
            requests.extend([dict(sheet='oof_predictions',range='J1:U10',tag='predictions'),
                             dict(sheet='inner_cv_results',range='J1:U10',tag='inner_metrics')])
            append_previews(preview_manifest,ctx,workbook,requests)
        path=ctx.output_path('05_development/target_comparison/gpu_task_architecture_composition.csv')
        data=pd.DataFrame(composition).to_csv(index=False,lineterminator='\n')
        if path.exists() and path.read_text(encoding='utf-8')!=data:
            raise ValueError('composition table changed')
        if not path.exists():
            path.write_text(data,encoding='utf-8',newline='\n')
        receipt=dict(status='ALL_CELLS_PASS_VISUAL_REVIEW_PENDING',workbooks=records,
                     workbook_count=len(records),cells_compared=sum(item['cells_compared'] for item in records),
                     comparison_receipt_sha256=sha256(ctx.output_path('reports/development_comparisons_receipt.json')),
                     composition_sha256=sha256(path),code_sha256=sha256(Path(__file__)),
                     all_cells_verified=True,visual_review_complete=False,previews=preview_manifest,
                     xlsx_used_for_modeling=False)
        write_json(ctx.output_path('reports/development_workbook_export_receipt.json'),receipt)
        return receipt


if __name__=='__main__':
    root=Path(__file__).resolve().parents[2]
    result=build_development_workbooks(Context(root,root/'step8'))
    print(json.dumps({key:value for key,value in result.items() if key not in ('workbooks','previews')},indent=2))
