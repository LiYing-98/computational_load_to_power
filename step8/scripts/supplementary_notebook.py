"""Read-only companion to separately verified post-core supplementary outputs."""
from pathlib import Path
import json
import sys
from datetime import datetime,timezone
from .sources import sha256,write_json
from .context import Context


def build(ctx):
    verification=ctx.output_path('11_supplementary/verification_receipt.json')
    if not verification.exists():raise ValueError('real independently verified supplementary outputs required')
    result=json.loads(verification.read_text(encoding='utf-8'))
    if result['status']!='PASS':raise ValueError('supplementary verification not PASS')
    for name,digest in result['outputs'].items():
        if sha256(ctx.output_path('11_supplementary/'+name))!=digest:raise ValueError('supplementary report source changed')
    names=['sensitivity_summary.csv','stress_case_summary.csv','stress_group_summary.csv','summary.md',
           'verification_receipt.json','experiment_registry.json','source_audit.json']
    before={name:sha256(ctx.output_path('11_supplementary/'+name)) for name in names}
    import nbformat
    from nbclient import NotebookClient
    from nbconvert import HTMLExporter
    from jupyter_client import KernelManager
    from jupyter_client.kernelspec import KernelSpecManager
    md=nbformat.v4.new_markdown_cell;code=nbformat.v4.new_code_cell
    cells=[md('# Post-core GPU-power supplementary walkthrough\n\nRead-only source-backed companion. '
        'Core stays PASS; these Development-only post-hoc analyses never reselect main candidates or evaluate Confirmatory. '
        'The independent whole-branch review covered core; this extension has tests and independent numerical/source checks, not another review.'),
        code("from pathlib import Path\nimport json\nimport pandas as pd\nfrom IPython.display import display,Markdown\n"
             "ROOT=Path.cwd()/'11_supplementary'\n"
             "def csv(name):return pd.read_csv(ROOT/name)\n"
             "def doc(name):return json.loads((ROOT/name).read_text(encoding='utf-8'))\n"
             "display(doc('verification_receipt.json'))"),
        md('## Source and frozen protocol\nOne row/run_key; canonical unknown remains unknown. Effective lengths are conditional on pinned serving templates, '
           'not measured server input. Raw-text proxy excludes completion; GPQA lengths are choice-order invariant, raw licensed text not redistributed. '
           'Task labels appear only in their explicitly registered sensitivity predictor, never core. B5-style ratios are theoretical transforms, not measured time.\n\n'
           'Inspectable source code: `step8/scripts/prepare_supplementary.py`, `supplementary_features.py`, '
           '`run_supplementary.py` and `supplementary_report.py`. This Notebook only reads their saved canonical outputs.'),
        code("audit=doc('source_audit.json')\n"
             "display(pd.DataFrame(audit['cases']))\n"
             "display(Markdown('Frozen source records: '+str(len(audit['sources']))+'; no actual generated-output fields used.'))"),
        md('## Sensitivity comparisons\nAll five statuses remain visible. Negative B−A lowers MAE; 95%model-cluster intervals condition on fixed '
           'predictions/support/selection and do not include all search uncertainty. Alternative/deterministic representations are not necessarily additional information.'),
        code("s=csv('sensitivity_summary.csv')\n"
             "display(s[['case','status','algorithm','target_strategy','n_runs','n_models','reference_reused']])\n"
             "display(s[['case','reference_mae_w','branch_mae_w','delta_mae_w','ci_lower_w','ci_upper_w']].round(3))\n"
             "display(s[['case','delta_equal_mae_w','equal_ci_lower_w','equal_ci_upper_w']].round(3))"),
        md('## Generalization stress\nFixed core final parameters were selected using ALL Development labels, including the later diagnostic holdouts. '
           'No per-case tuning; held-out model IDs excluded from fit. These are post-hoc stress tests, NOT fresh blind/selection-independent OOD validation.'),
        code("display(csv('stress_group_summary.csv').round(3))\n"
             "display(Markdown('Descriptive median-of-case MAE is not a pooled new CV score; overlapping cases and small groups limit interpretation.'))"),
        md('## Predeclared N/A and failures\nN/A from insufficient training groups was frozen before scoring; failures are not converted to zero error or omitted.'),
        code("cases=csv('stress_case_summary.csv')\n"
             "display(cases[cases.status!='PASS'][['level','kind','value','status','train_models','test_models','reason']])\n"
             "display(Markdown('Complete per-case evidence: `11_supplementary/stress_case_summary.csv` and frozen registry membership lists.'))"),
        md('## Acceptance and limitations\nGPU-side stable high-load text LLM steady-state mean power only. Historical Confirmatory exposure, '
           'concrete-model/lineage dependence, task/hardware confounding and missing metadata limit extrapolation. No CPU/node/training/diffusion/raw timeline expansion. '
           'No automatic engineering champion or feedback to main choices. All key numbers are canonical CSV/JSON, not unique Notebook computation.'),
        code("display(Markdown((ROOT/'summary.md').read_text(encoding='utf-8')))"),
    ]
    notebook=nbformat.v4.new_notebook(cells=cells,metadata={'kernelspec':dict(name='step8_supp_readonly',display_name='Step8 supplementary read-only',language='python')})
    runtime=ctx.output_path('.runtime/supplementary_notebook');kernel=runtime/'kernels/step8_supp_readonly';kernel.mkdir(parents=True,exist_ok=True)
    write_json(kernel/'kernel.json',dict(argv=[sys.executable,'-m','ipykernel_launcher','-f','{connection_file}'],
        display_name='Step8 supplementary read-only',language='python',
        env=dict(PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8',IPYTHONDIR=str(runtime/'ipython'))))
    manager=KernelManager(kernel_name='step8_supp_readonly',connection_file=str(runtime/'connection.json'),
                         kernel_spec_manager=KernelSpecManager(kernel_dirs=[str(runtime/'kernels')]))
    NotebookClient(notebook,km=manager,timeout=180,resources={'metadata':{'path':str(ctx.work_root)}}).execute()
    if any(sha256(ctx.output_path('11_supplementary/'+n))!=digest for n,digest in before.items()):raise ValueError('read-only supplementary Notebook changed source')
    path=ctx.output_path('11_supplementary/notebooks/supplementary_walkthrough.ipynb');path.parent.mkdir(parents=True,exist_ok=True)
    nbformat.write(notebook,path)
    html,_=HTMLExporter().from_notebook_node(notebook);path.with_suffix('.html').write_text(html,encoding='utf-8',newline='\n')
    receipt=dict(status='EXECUTED_VISUAL_REVIEW_PENDING',code_cells=sum(c.cell_type=='code' for c in notebook.cells),
        new_fit_count=0,source_inputs_unchanged=True,inputs=before,
        outputs={p.relative_to(ctx.work_root).as_posix():sha256(p) for p in (path,path.with_suffix('.html'))},
        code_sha256=sha256(__file__),created_at_utc=datetime.now(timezone.utc).isoformat())
    write_json(ctx.output_path('11_supplementary/notebook_execution_receipt.json'),receipt)
    return receipt


if __name__=='__main__':
    root=Path(__file__).resolve().parents[2]
    print(json.dumps(build(Context(root,root/'step8')),indent=2))
