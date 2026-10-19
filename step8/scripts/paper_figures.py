"""Eight static paper figure families; input frames only, no fitting or selection."""
import argparse
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
import numpy as np
import pandas as pd
from .contract import LEVELS
from .sources import sha256,write_json
from .context import Context
from .paper_outputs import build_paper_data,verify_lineage

BLUE,ORANGE,GRAY='#245D80','#BC6F28','#5D6570'
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,
                     'axes.spines.right':False,'axes.titleweight':'bold','savefig.facecolor':'white'})


def _six_panel(title, height=8):
    figure,axes=plt.subplots(2,3,figsize=(15,height),layout='constrained')
    figure.suptitle(title,fontsize=15)
    return figure,axes.ravel()


def scatter_figure(frame):
    if set(frame.level)!=set(LEVELS):
        raise ValueError('scatter requires every locked level, no selective omission')
    figure,axes=_six_panel('Locked candidates: measured vs predicted GPU-side total mean power')
    low=min(0.,frame.y_pred_total.min(),frame.y_true_total.min())
    high=max(frame.y_pred_total.max(),frame.y_true_total.max())
    pad=max(1.,(high-low)*.04)
    for level,axis in zip(LEVELS,axes):
        part=frame.loc[frame.level.eq(level)]
        axis.scatter(part.y_true_total,part.y_pred_total,s=18,alpha=.65,color=BLUE,edgecolors='none')
        axis.plot([low-pad,high+pad],[low-pad,high+pad],color=GRAY,lw=1,ls='--')
        axis.set(xlim=(low-pad,high+pad),ylim=(low-pad,high+pad),xlabel='Measured total GPU power (W)',
                 ylabel='Predicted total GPU power (W)',title=f'{level}: {len(part)} runs / {part.model_id.nunique()} models')
        axis.set_aspect('equal',adjustable='box')
    return figure


def render_figures(data,candidates):
    figures={}
    fig,axis=plt.subplots(figsize=(13,4),layout='constrained');axis.axis('off')
    counts=data['pipeline']
    numbers=[f'{int(row.n_rows)} runs / {int(row.n_models)} models' for row in counts.itertuples()]
    if len(numbers)!=3:
        raise ValueError('pipeline source needs full/Development/Confirmatory populations')
    boxes=[(.02,.47,'Frozen GPU-side stable inference\n'+numbers[0]),
           (.29,.63,'Development: '+numbers[1]+'\nNested 5 x 3 GroupCV\nComplete main + matched cells'),
           (.57,.63,f'{len(candidates)} independent candidates\nFive fixed paired comparators\nFull-Development 3-fold tuning'),
           (.76,.12,'All final fits -> all predictions freeze\nFixed Confirmatory: '+numbers[2]+'\nHistorically exposed, not a new blind test')]
    for x,y,label in boxes:
        axis.text(x,y,label,transform=axis.transAxes,va='center',fontsize=10,
                  bbox=dict(boxstyle='round,pad=.6',facecolor='#EEF3F6',edgecolor=BLUE))
    for start,end in [((.23,.47),(.29,.63)),((.51,.63),(.57,.63)),((.78,.48),(.83,.28))]:
        axis.annotate('',xy=end,xytext=start,xycoords='axes fraction',arrowprops=dict(arrowstyle='->',color=GRAY,lw=1.5))
    axis.set_title('Canonical ex-ante modeling and fixed evaluation sequence',fontsize=15)
    figures['figure1']=fig
    # Main matrix only; matching-support extra cells are not extra main levels.
    from .engine import ALGORITHMS
    fig,axes=plt.subplots(1,2,figsize=(15,6),layout='constrained',sharey=True)
    maximum=float(data['development'].mae_total_w.max())
    for target,axis in zip(('T-total','G-perGPU'),axes):
        part=data['development'].loc[data['development'].target_strategy.eq(target)]
        matrix=part.pivot(index='algorithm',columns='level',values='mae_total_w').reindex(index=ALGORITHMS,columns=LEVELS)
        if matrix.isna().any().any():
            raise ValueError('incomplete main matrix cannot be plotted')
        plot=axis.imshow(matrix.to_numpy(),aspect='auto',cmap='Blues',vmin=0,vmax=maximum)
        axis.set_xticks(range(6),LEVELS);axis.set_yticks(range(8),ALGORITHMS)
        axis.set_title(target+' (restored total W)')
        for i in range(8):
            for j in range(6):
                value=matrix.iloc[i,j]
                axis.text(j,i,f'{value:.0f}',ha='center',va='center',color='white' if value>maximum*.55 else '#20262E')
    fig.colorbar(plot,ax=axes,label='Pooled Development OOF MAE (W)',shrink=.75)
    fig.suptitle('Algorithm-independent nested GroupCV; support differs across levels',fontsize=14)
    figures['figure2']=fig
    conf=data['confirmatory'].set_index('level').loc[list(LEVELS)].reset_index()
    fig,axis=plt.subplots(figsize=(12,6),layout='constrained')
    x=np.arange(6)
    for offset,key,color,label,marker in [(-.12,'mae_total_w',BLUE,'Row-weighted','o'),(.12,'mae_model_equal_w',ORANGE,'Model-equal','s')]:
        values=conf[key].to_numpy()
        positions=x+offset
        lower,upper=conf[key+'_lower'].to_numpy(),conf[key+'_upper'].to_numpy()
        if np.any(lower>upper):
            raise ValueError('reversed canonical confidence interval')
        axis.vlines(positions,lower,upper,color=color)
        axis.hlines(lower,positions-.035,positions+.035,color=color)
        axis.hlines(upper,positions-.035,positions+.035,color=color)
        axis.scatter(positions,values,marker=marker,color=color,label=label,s=28)
    axis.set_xticks(x,[f'{r.level}\n{int(r.n_rows)} runs / {int(r.n_models)} models' for r in conf.itertuples()])
    axis.set(ylabel='Confirmatory total-power MAE (W)',ylim=(0,None),title='Six locked candidates on their own supports (not a common-support ranking)')
    axis.legend()
    axis.set_title('Six locked candidates on their own supports (not a common-support ranking)\n95% model-cluster percentile CI; fixed historical split; L4: only 2 held-out models',fontsize=12)
    figures['figure3']=fig
    matched=data['matched']
    fig,axes=plt.subplots(2,2,figsize=(16,9),layout='constrained')
    for row,split in enumerate(('development','confirmatory')):
        for col,(metric,interval,label) in enumerate([('delta_mae_row_w','row','Row-weighted'),('delta_mae_model_equal_w','equal','Model-equal')]):
            axis=axes[row,col];v=matched[split+'_'+metric].to_numpy(); y=np.arange(len(matched))
            lo=matched[split+'_'+interval+'_ci_lower_w'].to_numpy();hi=matched[split+'_'+interval+'_ci_upper_w'].to_numpy()
            # Percentile intervals need not contain the observed point: plot bounds
            # directly instead of assuming nonnegative error-bar distances.
            axis.hlines(y,lo,hi,color=BLUE);axis.scatter(v,y,color=BLUE,s=26)
            labels=[r['transition'].replace('_to_',' -> ')+f"\n{int(r[split+'_n_rows'])} runs / {int(r[split+'_n_models'])} models" for r in matched.to_dict('records')]
            axis.axvline(0,color=GRAY,lw=1,ls='--');axis.set_yticks(y,labels,fontsize=9)
            axis.set(title=split.capitalize()+': '+label,xlabel='Paired MAE(B) - MAE(A) (W); negative improves')
    fig.suptitle('Five prelocked same-algorithm/target, same-support comparisons; 95% model-cluster CI',fontsize=13)
    figures['figure4']=fig
    fig,axes=_six_panel('Total vs per-GPU target by GPU count (Development; descriptive composition; common W scale)')
    gpu_maximum=0.
    for level,axis in zip(LEVELS,axes):
        algorithm=next(c['algorithm'] for c in candidates if c['level']==level)
        part=data['gpu'].loc[data['gpu'].level.eq(level)&data['gpu'].algorithm.eq(algorithm)]
        # GPU slices include matched-cell variants. Retain the main candidate's
        # support explicitly where the source includes a support identifier.
        candidate=next(c for c in candidates if c['level']==level)
        if 'support_id' in part and 'support_id' in candidate:
            part=part.loc[part.support_id.eq(candidate['support_id'])]
        for target,color,marker in [('T-total',BLUE,'o'),('G-perGPU',ORANGE,'s')]:
            p=part.loc[part.target_strategy.eq(target)].sort_values('num_gpus')
            if p.num_gpus.duplicated().any():
                raise ValueError('GPU-count figure mixed different supports')
            gpu_maximum=max(gpu_maximum,float(p.mae_total_w.max()))
            axis.plot(p.num_gpus,p.mae_total_w,marker=marker,color=color,label=target)
        axis.set(title=level+' / '+algorithm,xlabel='GPU count',ylabel='Restored total OOF MAE (W)',ylim=(0,None),xticks=[1,2,4,8])
        axis.legend(fontsize=8)
    for axis in axes:axis.set_ylim(0,max(1.,gpu_maximum*1.06))
    figures['figure5']=fig
    figures['figure6']=scatter_figure(data['predictions'])
    fig,grid=plt.subplots(3,2,figsize=(17,13),layout='constrained',sharex=True)
    axes=grid.ravel()
    fig.suptitle('Per-model error for each locked candidate (fixed historical Confirmatory; common W scale)',fontsize=14)
    main_models=data['models'].loc[data['models'].role.str.startswith('Candidate_')]
    maximum=float(main_models.mae_total_w.max())
    for level,axis in zip(LEVELS,axes):
        part=data['models'].loc[data['models'].role.eq('Candidate_'+level)].sort_values('model_id')
        labels=[m.split('/')[-1] for m in part.model_id]
        axis.barh(range(len(part)),part.mae_total_w,color=BLUE,height=.55)
        axis.set_yticks(range(len(part)),labels,fontsize=9)
        axis.set(title=level+f' / {len(part)} models',xlabel='Within-model MAE (W)',xlim=(0,max(1.,maximum*1.06)))
        axis.tick_params(labelbottom=True)
    figures['figure7']=fig
    gap=data['gap'].set_index('level').loc[list(LEVELS)].reset_index()
    fig,axis=plt.subplots(figsize=(12,6),layout='constrained')
    axis.plot(x,gap.development_oof_mae_w,'o-',color=BLUE,label='Development nested OOF')
    axis.plot(x,gap.confirmatory_mae_w,'s--',color=ORANGE,label='Locked final model / Confirmatory')
    axis.set_xticks(x,LEVELS);axis.set(ylabel='Total-power MAE (W)',ylim=(0,None),title='Procedure-to-final-model gap, not a same-population degradation estimate')
    axis.legend()
    figures['figure8']=fig
    return figures


def build_figures(ctx):
    source=build_paper_data(ctx)
    verify_lineage(ctx,source)
    mapping={'pipeline':'figure1_pipeline','development':'figure2_development','confirmatory':'figure3_confirmatory',
             'matched':'figure4_matched','gpu':'figure5_target_gpu','predictions':'figure6_predictions',
             'models':'figure7_per_model','gap':'figure8_gap'}
    data={key:pd.read_csv(ctx.output_path('10_paper_outputs/source_data/'+name+'.csv')) for key,name in mapping.items()}
    candidates=json.loads(ctx.output_path('06_candidate_lock/per_level_candidates.json').read_text(encoding='utf-8'))['candidates']
    root=ctx.output_path('10_paper_outputs/figures');root.mkdir(parents=True,exist_ok=True)
    figures=render_figures(data,candidates);outputs={}
    for name,figure in figures.items():
        for suffix in ('png','svg'):
            path=root/(name+'.'+suffix)
            figure.savefig(path,dpi=150)
            outputs[path.relative_to(ctx.work_root).as_posix()]=sha256(path)
        plt.close(figure)
    receipt=dict(status='RENDERED_VISUAL_REVIEW_PENDING',figure_families=8,outputs=outputs,
                 source_receipt_sha256=sha256(ctx.output_path('10_paper_outputs/paper_source_receipt.json')),
                 code_sha256=sha256(__file__),visual_review_complete=False)
    write_json(ctx.output_path('reports/paper_figures_export_receipt.json'),receipt)
    return receipt


if __name__=='__main__':
    root=Path(__file__).resolve().parents[2]
    print(json.dumps(build_figures(Context(root,root/'step8')),indent=2))
