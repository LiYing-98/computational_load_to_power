"""Generate/execute a read-only walkthrough; canonical artifacts remain unchanged."""
import json
import os
import sys
from pathlib import Path
from datetime import datetime,timezone
from .context import Context
from .sources import sha256,write_json
from .paper_outputs import verify_lineage


def engineering_view_columns():
    return {
        'Support and information burden':['level','feature_count','development_rows','development_models','confirmatory_rows','confirmatory_models'],
        'Independent level-candidate metrics':['level','development_oof_mae_w','development_oof_mdape_pct','development_oof_r2',
                     'confirmatory_mae_w','confirmatory_mdape_pct','confirmatory_r2','confirmatory_model_equal_mae_w','development_to_confirmatory_mae_gap_w'],
        **{split.capitalize()+' adjacent locked-comparator evidence':['level','adjacent_transition','adjacent_algorithm','adjacent_target_strategy',
                       f'adjacent_{split}_delta_mae_w',f'adjacent_{split}_ci_lower_w',f'adjacent_{split}_ci_upper_w']
           for split in ('development','confirmatory')}}


def build_notebook(ctx):
    paper=ctx.output_path('10_paper_outputs/paper_source_receipt.json')
    figures=ctx.output_path('reports/paper_figures_export_receipt.json')
    if not paper.exists() or not figures.exists():
        raise ValueError('complete paper sources and rendered figures required before notebook')
    import nbformat
    from nbclient import NotebookClient
    from nbconvert import HTMLExporter
    from jupyter_client import KernelManager
    from jupyter_client.kernelspec import KernelSpecManager
    receipt=json.loads(paper.read_text(encoding='utf-8')); verify_lineage(ctx,receipt)
    rendered=json.loads(figures.read_text(encoding='utf-8'))
    for name,digest in rendered['outputs'].items():
        if sha256(ctx.output_path(name))!=digest:
            raise ValueError('paper figure changed before notebook')
    registry=json.loads(ctx.output_path('03_splits/core_experiment_registry.json').read_text(encoding='utf-8'))
    example=next(d for d in registry['experiments'] if d['stage']=='main' and d['level']=='L1' and d['algorithm']=='XGBoost' and d['target_strategy']=='G-perGPU')
    example_dir=example['relative_dir']+'/outer_fold_0'
    dependencies=set(receipt['inputs'])|set(receipt['outputs'])|set(rendered['outputs'])
    dependencies.update(['01_data/06_manifests/source_manifest.json','02_feature_engineering/feature_contract.csv',
                         '03_splits/split_summary.csv','03_splits/level_support_summary.csv',
                         example_dir+'/inner_cv_results.csv',example_dir+'/candidate_summary.csv',
                         example_dir+'/selected_candidate.json',example_dir+'/outer_train_models.csv',
                         example_dir+'/outer_test_models.csv',example_dir+'/outer_test_predictions.parquet'])
    before={name:sha256(ctx.output_path(name)) for name in sorted(dependencies)}
    cells=[]
    def md(text):cells.append(nbformat.v4.new_markdown_cell(text))
    def code(text):cells.append(nbformat.v4.new_code_cell(text))
    md('# Canonical GPU-side ex-ante power modeling — paper walkthrough\n\n'
       'This is a read-only learning/review interface, not a hidden modeling entry point. '
       'All tables and figures come from already generated canonical artifacts. Six levels are independent; no global Primary. '
       'Fixed Confirmatory has been viewed historically and is not a new blind test. L4 has only two Confirmatory models.\n\n'
       'Target: aggregate GPU steady-state mean power (W), from upstream GPU energy/window duration; '
       'not CPU, node, facility power or arbitrary load-response P(lambda).')
    code("from pathlib import Path\nimport json\nimport pandas as pd\nfrom IPython.display import display, Image, Markdown\n"
         "WORK = Path.cwd()\nassert WORK.name == 'step8'\npd.set_option('display.max_columns', 18)\npd.set_option('display.max_rows', 150)\n"
         "def table(name):\n    return pd.read_csv(WORK/name)\ndef document(name):\n    return json.loads((WORK/name).read_text(encoding='utf-8'))")
    md('## 1. Frozen source manifest\nHashes and explicit roles define authority. No old Step8 results or Step7 saved models are inputs.')
    code("source = document('01_data/06_manifests/source_manifest.json')\ndisplay(pd.DataFrame(source['sources'])[['id','role','sha256']])")
    md('## 2. Canonical master\nOne row is one stable run; 565 runs / 27 concrete models. Metadata IDs are for grouping and audit, not predictors.')
    code("master = pd.read_parquet(WORK/'01_data/02_master/paper_master_all_features.parquet')\n"
         "assert len(master)==565 and master.run_key.nunique()==565 and master.diag_model_id.nunique()==27\n"
         "display(master[['paper_row_id','diag_model_id','split','x_hardware_gpu_model','x_hardware_num_gpus','P_total']].head(12))")
    md('## 3. Ex-ante feature contract\nCanonical units, unknown vs structural N/A, formulas and applicability were frozen before training. Unknown metadata never proves absence.')
    code("contract = table('02_feature_engineering/feature_contract.csv')\ndisplay(contract[['feature_name','level','canonical_unit','structural_na_rule','unknown_rule']])")
    md('## 4. Level supports\nDifferent information requirements change eligible populations; raw differences between main levels are not same-support feature gains.')
    code("display(table('03_splits/level_support_summary.csv'))\ndisplay(table('10_paper_outputs/tables/table2_feature_hierarchy.csv').drop(columns='columns_json'))")
    md('## 5. Permanent model-isolated split\nDevelopment 449/21; fixed Confirmatory 116/6. Model-ID isolation does not prove independent base weights or lineage.')
    code("display(table('03_splits/split_summary.csv'))\n"
         "assert set(master.loc[master.split=='development','diag_model_id']).isdisjoint(master.loc[master.split=='confirmatory','diag_model_id'])")
    md('## 6. One complete outer/inner example\nL1 / XGBoost / G-perGPU / outer fold 0. '
       'Every original candidate and inner fold is shown; selection uses pooled restored-total-W MAE. '
       'The saved outer validation is separate from inner selection.')
    code(f"EXAMPLE = {example_dir!r}\ndisplay(table(EXAMPLE+'/outer_train_models.csv'))\ndisplay(table(EXAMPLE+'/outer_test_models.csv'))")
    code("display(table(EXAMPLE+'/inner_cv_results.csv'))\ndisplay(table(EXAMPLE+'/candidate_summary.csv'))\ndisplay(document(EXAMPLE+'/selected_candidate.json'))")
    code("display(pd.read_parquet(WORK/EXAMPLE/'outer_test_predictions.parquet'))")
    md('## 7. Main Development matrix\nEight algorithms, two targets and six levels; each algorithm independently nested. Dummy is a baseline, never a winning candidate.')
    code("development = table('10_paper_outputs/tables/table3_development_comparison.csv')\n"
         "display(development.loc[development.stage=='main',['level','algorithm','target_strategy','n_rows','n_models','mae_total_w','mae_model_equal_w','locked_level_candidate']])")
    md('## 8. Six locked candidates and five comparators\nAll choices use Development only. Each transition uses one B-optimal algorithm/target and identical D_AB training support for both A and B.')
    code("locks = document('06_candidate_lock/per_level_candidates.json')['candidates']\n"
         "display(pd.DataFrame(locks)[['level','algorithm','target_strategy','mae_total_w','support_id']])\n"
         "display(pd.DataFrame(document('06_candidate_lock/transition_comparators.json')['comparators'])[['transition','algorithm','target_strategy','development','confirmatory']])")
    md('## 9. Fixed Confirmatory predictions\nAll 16 label-free prediction requests were frozen after every final fit and before unified evaluation. Negative predictions and all eligible rows are retained.')
    code("frozen = document('08_confirmatory/predictions_frozen_receipt.json')\n"
         "assert frozen['prediction_count']==16 and frozen['actual_y_read'] is False\n"
         "display(table('10_paper_outputs/tables/table4_locked_confirmatory.csv')[['level','algorithm','target_strategy','n_rows','n_models','mae_total_w','mae_model_equal_w','mae_total_w_lower','mae_total_w_upper']])\n"
         "prediction_view = table('10_paper_outputs/source_data/figure6_predictions.csv')\n"
         "display(prediction_view[['paper_row_id','model_id','num_gpus','y_pred_native_target','y_pred_total','y_true_total','residual']].head(12).round(3))\n"
         "display(Markdown('Complete identity keys and all values: `10_paper_outputs/source_data/figure6_predictions.csv`; two identity examples below.'))\n"
         "display(prediction_view[['paper_row_id','run_key']].head(2))")
    md('## 10. Matched-support analysis\nDelta = MAE(B) - MAE(A), negative improves. 2,000 model-cluster resamples, 95% percentile bounds; conditional on fixed predictions/support/selection, not full algorithm-selection uncertainty. Confirmatory direction is secondary.')
    code("matched = table('10_paper_outputs/tables/table5_matched_increments.csv')\n"
         "for split in ('development','confirmatory'):\n"
         "    display(Markdown('### '+split.capitalize()+' matched support (W)'))\n"
         "    metrics = ['n_rows','n_models','delta_mae_row_w','row_ci_lower_w','row_ci_upper_w','delta_mae_model_equal_w','equal_ci_lower_w','equal_ci_upper_w']\n"
         "    names = ['runs','models','row_delta_W','row_low95_W','row_high95_W','equal_delta_W','equal_low95_W','equal_high95_W']\n"
         "    selected = ['transition','algorithm','target_strategy'] + [split+'_'+m for m in metrics]\n"
         "    display(matched[selected].rename(columns=dict(zip(selected,['transition','algorithm','target']+names))).round(3))")
    md('## 11. Paper tables, figures and engineering trade-off\nCoverage and information availability matter alongside error. No Confirmatory-driven global winner is assigned. GPU-count slices are confounded descriptive comparisons, not causal GPU scaling.')
    code("engineering = table('10_paper_outputs/tables/table7_engineering_tradeoff.csv')\n"
         f"for title, columns in {engineering_view_columns()!r}.items():\n"
         "    display(Markdown('### '+title))\n"
         "    names = [c.replace('development_oof_','Dev_').replace('confirmatory_','Conf_').replace('development_','Dev_').replace('adjacent_','pair_') for c in columns]\n"
         "    display(engineering[columns].rename(columns=dict(zip(columns,names))).round(3))\n"
         "for row in engineering.itertuples(index=False):\n"
         "    display(Markdown('**'+row.level+' information:** '+row.information_requirement+'; '+row.limitations))\n"
         "display(Markdown('Full 33-column engineering decision evidence: `10_paper_outputs/tables/table7_engineering_tradeoff.csv`; independent candidate gaps are not paired gains.'))\n"
         "display(table('10_paper_outputs/tables/table6_total_pergpu.csv').head(12))")
    for i in range(1,9):
        md(f'### Figure {i}\nCanonical PNG shown below; editable rendering lives in `scripts/paper_figures.py` and exact values in `10_paper_outputs/source_data/`.')
        code(f"display(Image(filename=str(WORK/'10_paper_outputs/figures/figure{i}.png')))")
    md('## Acceptance status and limitations\nThe displayed state is read from the independently produced gate report, not inferred from successful notebook execution. '
       'Only GPU-side stable high-load text LLM inference is covered. Fixed historical Confirmatory, small model count (especially L4), selection/multiple comparisons, hardware/workload confounding and unknown metadata limit extrapolation.')
    code("gate = WORK/'reports/core_gate_report.json'\n"
         "if gate.exists():\n    display(document('reports/core_gate_report.json'))\n"
         "else:\n    display(Markdown('Core acceptance: **PENDING** — final validation/review not yet recorded.'))")
    notebook=nbformat.v4.new_notebook(cells=cells,metadata={'kernelspec':{'display_name':'Step8 read-only Python','language':'python','name':'step8_readonly'}})
    nbformat.validate(notebook)
    runtime=ctx.output_path('.runtime/notebook');runtime.mkdir(parents=True,exist_ok=True)
    kernels=runtime/'kernels';kernel=kernels/'step8_readonly';kernel.mkdir(parents=True,exist_ok=True)
    write_json(kernel/'kernel.json',dict(argv=[sys.executable,'-m','ipykernel_launcher','-f','{connection_file}'],
                                       display_name='Step8 read-only Python',language='python',
                                       env={'PYTHONDONTWRITEBYTECODE':'1','PYTHONIOENCODING':'utf-8','IPYTHONDIR':str(runtime/'ipython')}))
    km=KernelManager(kernel_name='step8_readonly',connection_file=str(runtime/'connection.json'),
                     kernel_spec_manager=KernelSpecManager(kernel_dirs=[str(kernels)]))
    NotebookClient(notebook,km=km,timeout=180,resources={'metadata':{'path':str(ctx.work_root)}}).execute()
    for name,digest in before.items():
        if sha256(ctx.output_path(name))!=digest:
            raise ValueError('Notebook changed a canonical input: '+name)
    output=ctx.output_path('notebooks/paper_pipeline_walkthrough.ipynb');output.parent.mkdir(parents=True,exist_ok=True)
    nbformat.write(notebook,output)
    html,_=HTMLExporter().from_notebook_node(notebook)
    html_path=output.with_suffix('.html');html_path.write_text(html,encoding='utf-8')
    result=dict(status='EXECUTED_HTML_VISUAL_REVIEW_PENDING',created_at_utc=datetime.now(timezone.utc).isoformat(),
                code_cells=sum(c.cell_type=='code' for c in notebook.cells),canonical_inputs_unchanged=True,
                inputs=before,outputs={p.relative_to(ctx.work_root).as_posix():sha256(p) for p in (output,html_path)},
                code_sha256=sha256(__file__),new_fit_count=0,visual_review_complete=False)
    write_json(ctx.output_path('reports/notebook_execution_receipt.json'),result)
    return result


if __name__=='__main__':
    root=Path(__file__).resolve().parents[2]
    result=build_notebook(Context(root,root/'step8'))
    print(json.dumps({k:v for k,v in result.items() if k!='inputs'},indent=2))
