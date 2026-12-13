"""Export GitHub reading copies from the three frozen Parquet tables without fitting."""
from pathlib import Path
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]


def table(stem):
    p=ROOT/stem
    d=pd.read_parquet(p.with_suffix('.parquet'))
    d.to_csv(p.with_suffix('.csv'),index=False,encoding='utf-8',lineterminator='\n')
    return d


def export():
    ledger=table('01_data/paired_run_master')
    scored=table('05_evaluation/scored_predictions')
    s=pd.read_csv(ROOT/'03_cpu_gpu_association/per_scan_group_association.csv')
    tier=s.set_index('scan_group_id').tier
    cols=('run_id paper_row_id split fold model_id task architecture gpu_model num_gpus '
          'scan_group_id max_num_seqs num_request_repeats Q Q_tok steady_duration_s '
          'P_GPU_W P_proxy_W proxy_to_gpu proxy_share').split()
    a=ledger.loc[ledger.eligible_proxy,cols].set_index('run_id')
    assert a.index.is_unique and len(a)==274
    a['scan_tier']=a.scan_group_id.map(tier)
    assert a.scan_tier.notna().all()
    assert scored.groupby('run_id').support_status.nunique().eq(1).all()
    a['label_status']='proxy_only'
    a['support_status']=scored[scored.candidate=='M4a'].set_index('run_id').support_status
    a=a.join(scored.pivot(index='run_id',columns='candidate',values='prediction_W').add_suffix('_W'),validate='one_to_one')
    assert a[['M0_W','M1_W','M2_W','M3_W','M4a_W','M4b_W']].notna().all().all()
    a.sort_values(['split','model_id','scan_group_id','max_num_seqs','num_request_repeats']).to_csv(
        ROOT/'analysis_runs.csv',encoding='utf-8',lineterminator='\n')


if __name__=='__main__':
    export()
