"""One-way Confirmatory result views; all numerical evaluation must already exist."""
import json
from pathlib import Path
import pandas as pd
from .context import Context
from .sources import sha256,write_json
from .process_lock import ProcessLease
from .workbooks import write_view_workbook,preview_existing,cell_name


def concatenate_requests(frames,expected_roles):
    frame=pd.concat(frames,ignore_index=True)
    if frame.duplicated(['role','run_key']).any() or frame.duplicated(['role','paper_row_id']).any():
        raise ValueError('duplicate row/request identity in viewing export')
    if len(expected_roles)!=16 or len(set(expected_roles))!=16 or set(frame.role)!=set(expected_roles):
        raise ValueError('complete16-request coverage required for viewing export')
    return frame


def build_confirmatory_workbooks(ctx):
    source=ctx.output_path('08_confirmatory/evaluation_receipt.json')
    if not source.exists():
        raise ValueError('complete fixed evaluation required before viewing exports')
    with ProcessLease(ctx,'canonical Confirmatory viewing exports'):
        evaluation=json.loads(source.read_text(encoding='utf-8'))
        if evaluation['status']!='PASS' or evaluation['request_count']!=16:
            raise ValueError('incomplete evaluation')
        for name,digest in evaluation['outputs'].items():
            if sha256(ctx.output_path(name))!=digest:
                raise ValueError('evaluation output changed before viewing')
        from .confirmatory import verify_prediction_freeze
        frozen=verify_prediction_freeze(ctx)
        read=lambda name:pd.read_csv(ctx.output_path(name))
        summary={
            'six_level_metrics':read('08_confirmatory/metrics/six_level_metrics.csv'),
            'all_request_metrics':read('08_confirmatory/metrics/all_request_metrics.csv'),
            'per_model_metrics':read('08_confirmatory/metrics/per_model_metrics.csv'),
            'descriptive_slices':read('08_confirmatory/slices/descriptive_metrics.csv'),
            'matched_increments':read('08_confirmatory/matched_support/feature_increment_summary.csv'),
            'development_gap':read('09_final_evaluation/development_vs_confirmatory.csv'),
        }
        predictions=concatenate_requests([
            pd.read_parquet(ctx.output_path('08_confirmatory/evaluated_predictions/'+r['role'].replace('/','__')+'.parquet'))
            for r in frozen['records']],[r['role'] for r in frozen['records']])
        books=[('08_confirmatory/confirmatory_results.xlsx',summary),
               ('08_confirmatory/confirmatory_predictions.xlsx',{'all_evaluated_predictions':predictions})]
        records,previews=[],[]
        for workbook,frames in books:
            result=write_view_workbook(ctx,workbook,frames,render=True)
            records.append(dict(path=workbook,sha256=sha256(ctx.output_path(workbook)),**result))
            ranges=[]
            for name,frame in frames.items():
                ranges.append(dict(sheet=name,range='A1:H10',tag='entry'))
                for key,tag in [('mae_total_w','metrics'),('mae_total_w_lower','confidence'),
                                ('delta_mae_row_w','delta_ci'),('y_true_total','predictions')]:
                    if key in frame:
                        start=list(frame.columns).index(key)+1
                        end=min(len(frame.columns),start+10)
                        ranges.append(dict(sheet=name,range=cell_name(1,start)+':'+cell_name(10,end),tag=tag))
            previews.extend(preview_existing(ctx,workbook,ranges))
        receipt=dict(status='ALL_CELLS_PASS_VISUAL_REVIEW_PENDING',all_cells_verified=True,
                     visual_review_complete=False,workbook_count=len(records),workbooks=records,previews=previews,
                     cells_compared=sum(r['cells_compared'] for r in records),
                     evaluation_receipt_sha256=sha256(source),code_sha256=sha256(__file__),
                     xlsx_used_for_modeling=False)
        write_json(ctx.output_path('reports/confirmatory_workbook_export_receipt.json'),receipt)
        return receipt


if __name__=='__main__':
    root=Path(__file__).resolve().parents[2]
    result=build_confirmatory_workbooks(Context(root,root/'step8'))
    print(json.dumps({k:v for k,v in result.items() if k not in ('workbooks','previews')},indent=2))
