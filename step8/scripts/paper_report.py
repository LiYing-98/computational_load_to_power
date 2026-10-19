"""Source-backed six-RQ narrative and final evaluation tables; never chooses models."""
import json
import math
from pathlib import Path
import pandas as pd
from .context import Context
from .sources import sha256,write_json
from .paper_outputs import verify_lineage


def markdown_table(frame):
    def display(value):
        if isinstance(value,float):
            return f'{value:.4g}' if math.isfinite(value) else '未定义'
        return str(value).replace('|','\\|').replace('\n',' ')
    lines=['|'+'|'.join(frame.columns)+'|','|'+'|'.join(['---']*len(frame.columns))+'|']
    lines+=['|'+'|'.join(display(v) for v in row)+'|' for row in frame.itertuples(index=False,name=None)]
    return '\n'.join(lines)


def build_report(ctx):
    source_path=ctx.output_path('10_paper_outputs/paper_source_receipt.json')
    if not source_path.exists():
        raise ValueError('canonical paper source evidence required before narrative report')
    source=json.loads(source_path.read_text(encoding='utf-8'));verify_lineage(ctx,source)
    read=lambda name:pd.read_csv(ctx.output_path(name))
    conf=read('10_paper_outputs/tables/table4_locked_confirmatory.csv')
    hierarchy=read('10_paper_outputs/tables/table2_feature_hierarchy.csv')
    matched=read('10_paper_outputs/tables/table5_matched_increments.csv')
    targets=read('10_paper_outputs/tables/table6_total_pergpu.csv')
    engineering=read('10_paper_outputs/tables/table7_engineering_tradeoff.csv')
    gap=read('09_final_evaluation/development_vs_confirmatory.csv')
    models=read('08_confirmatory/metrics/per_model_metrics.csv')
    predictions=read('10_paper_outputs/source_data/figure6_predictions.csv')
    l0=conf.loc[conf.level.eq('L0')].iloc[0]
    nonbaseline=targets.loc[~targets.algorithm.eq('DummyMean')]
    intervals=dict(G_below_zero=int((nonbaseline.row_ci_upper_w<0).sum()),
                   G_above_zero=int((nonbaseline.row_ci_lower_w>0).sum()),
                   includes_zero=int(((nonbaseline.row_ci_lower_w<=0)&(nonbaseline.row_ci_upper_w>=0)).sum()))
    acceptance=ctx.output_path('reports/core_gate_report.json')
    state=json.loads(acceptance.read_text(encoding='utf-8')) if acceptance.exists() else {}
    core_pass=state.get('core_status')=='PASS'
    status='PASS（以reports/core_gate_report.json与独立审查回执为准）' if core_pass else 'PENDING：数值研究完成不等于14门禁和最终独立审查完成'
    support=hierarchy[['level','feature_count','development_rows','development_models','confirmatory_rows','confirmatory_models']]
    performance=conf[['level','algorithm','target_strategy','n_rows','n_models','mae_total_w','mae_model_equal_w','rmse_total_w','r2_total','mdape_pct','bias_total_w','mae_total_w_lower','mae_total_w_upper']]
    comparison=matched[['transition','algorithm','target_strategy','development_n_rows','development_n_models','development_delta_mae_row_w',
                         'development_row_ci_lower_w','development_row_ci_upper_w','development_delta_mae_model_equal_w',
                         'confirmatory_n_rows','confirmatory_n_models','confirmatory_delta_mae_row_w',
                         'confirmatory_row_ci_lower_w','confirmatory_row_ci_upper_w']]
    report='# Step8 Canonical：GPU事前稳态功率建模研究报告\n\n'
    report+='## A. 验收状态与研究边界\n\nCore status：'+status+'。\n\n'
    report+=('研究对象仅为GPU侧、stable高负载文本LLM inference的稳态窗口平均功率（W）。'
             'P_total来自上游GPU能量/窗口时长，不是CPU、节点剩余、整机或设施功率；不是任意负载P(lambda)。'
             '本轮不是训练LLM权重，而是用事前特征拟合功率预测器。没有下载全量raw timeline。\n\n'
             '固定Confirmatory在历史阶段已暴露，本轮的预先锁定/统一冻结阻断本轮反馈选模，不把历史集合重新称作新盲测。'
             '六层各自独立选候选，不预设Primary，也不按Confirmatory最低MAE选全局冠军。\n\n')
    report+='## B. Canonical数据集与信息覆盖\n\n'
    report+=('全体565runs/27models，Development449/21、Confirmatory116/6；永久按具体model_id隔离。'
             '每个run只出现一次。详细信息缺失会缩小support；未知不等于结构不存在。\n\n')
    report+=markdown_table(support)+'\n\n'
    report+=('L4仅34runs/2个Confirmatory模型；其误差及bootstrap区间不能代表全部六个模型或一般LLM总体。'
             '诊断族标签仅描述性使用，具体model_id隔离不保证base-weight/lineage隔离。\n\n'
             '两个per-layer参数字段统一billion parameters/layer；N/A/unknown与适用性在正式fit前已按源证据冻结。'
             '完整字段、来源、单位、公式及missing规则见02_feature_engineering/feature_contract.{json,csv}与feature_decision_log.csv。\n\n')
    report+='## C. 六层锁定候选及固定评价\n\n'+markdown_table(performance)+'\n\n'
    report+=('MAE/RMSE/bias单位W，bias=prediction−observation；MdAPE单位%。row-weighted与equal-model回答不同权重问题。'
             'G-perGPU是aggregate P_total除以GPU数量后的归一化训练目标，并非逐张卡独立测得的功率标签；预测后恢复总功率评分。'
             '95%CI是固定预测下按model_id重采样2000次的percentile区间，不包含整个搜索/重新训练的不确定性。'
             '没有删难模型、裁剪负预测或按Confirmatory重选。主候选逐行负预测数：'
             f'{int((predictions.y_pred_total<0).sum())}（全部保留）。\n\n')
    report+='## D. 六个研究问题\n\n'
    report+=('### RQ1：最低门槛事前信息是否有预测能力？\n\n'
             f'L0经Development独立选择{l0.algorithm}/{l0.target_strategy}，在{int(l0.n_rows)}runs/{int(l0.n_models)}个固定历史模型上，'
             f'总功率MAE={l0.mae_total_w:.3f}W，equal-model MAE={l0.mae_model_equal_w:.3f}W，R²={l0.r2_total:.4f}。'
             '这是所列已覆盖GPU/模型/负载生态下的条件性误差，不是对新硬件、低负载或未覆盖架构的保证。\n\n')
    report+=('### RQ2：激活参数与部署信息增量\n\n'
             'L0→L0A、L0A→L1的证据是下表相同support、algorithm和target的配对差，而不是两个独立winner的误差差。'
             '负Δ表示更深信息层改善，区间跨0时不能宣称方向稳健。\n\n')
    report+=markdown_table(comparison.iloc[:2])+'\n\n'
    for p in matched.iloc[:2].to_dict('records'):
        lo,hi=p['confirmatory_row_ci_lower_w'],p['confirmatory_row_ci_upper_w']
        direction='区间低于0，显示这个固定比较中的改善方向' if hi<0 else ('区间高于0，显示这个固定比较中的恶化方向' if lo>0 else '区间跨0，不能稳健断言改善或恶化')
        report+=f"{p['transition']}：固定历史Confirmatory配对ΔMAE={p['confirmatory_delta_mae_row_w']:.3f}W，95%CI[{lo:.3f},{hi:.3f}]W，{direction}。不把这一条件性区间当作总体或多重比较校正后的显著性结论。\n\n"
    report+=('### RQ3：详细结构、计划工作量与紧凑物理表征\n\n'
             'L1→L2→L3→L4分别条件于对应交集；两边都在同一D_AB独立调原8候选并最终拟合，在同一C_AB评价。'
             '物理proxy是确定性事前表征，不是实测utilization/FLOP/s。\n\n')
    report+=markdown_table(comparison.iloc[2:])+'\n\n'
    for p in matched.iloc[2:].to_dict('records'):
        lo,hi=p['confirmatory_row_ci_lower_w'],p['confirmatory_row_ci_upper_w']
        direction='该固定比较的区间低于0' if hi<0 else ('该固定比较的区间高于0' if lo>0 else '该固定比较的区间跨0')
        report+=f"{p['transition']}：在{int(p['confirmatory_n_rows'])}runs/{int(p['confirmatory_n_models'])}models交集上，配对ΔMAE={p['confirmatory_delta_mae_row_w']:.3f}W，95%CI[{lo:.3f},{hi:.3f}]W；{direction}。尤其不把2模型的L4结果外推到全体架构。\n\n"
    report+=('### RQ4：Total与Per-GPU目标表征\n\n'
             '所有选择均按恢复总功率后的pooled MAE，不以native perGPU MAE挑参数。'
             f'全部非baseline同算法/support配对共{len(nonbaseline)}组，G−T的row-weighted区间完全低于0有{intervals["G_below_zero"]}组、'
             f'完全高于0有{intervals["G_above_zero"]}组、包含0有{intervals["includes_zero"]}组。'
             '这些是多重、相关且条件性比较，不把未校正的区间计数解释为总体显著性检验。'
             'GPU-count切片混合硬件、模型、任务和配置，不是GPU数量的因果效应；完整组成见gpu_task_architecture_composition.csv。\n\n')
    report+=('### RQ5：固定Confirmatory与模型异质性\n\n'
             '上表逐层实际support与equal-model误差共同报告；逐模型结果见08_confirmatory/metrics/per_model_metrics.csv及Figure7。'
             'Development是nested选择程序，Confirmatory是锁定后full-Development拟合模型，样本总体不同，gap不等于同总体训练退化。\n\n')
    report+=markdown_table(gap[['level','development_oof_mae_w','confirmatory_mae_w','mae_gap_w']])+'\n\n'
    report+=('### RQ6：信息成本、coverage与工程取舍\n\n'
             '先以部署时真实可获得的信息确定可用层级，再同时审视覆盖、条件性同support增量和误差异质性。'
             '本研究没有注册单一工程冠军，不以L4小support上的分数覆盖其他层或缺元数据模型。\n\n')
    report+=markdown_table(engineering[['level','feature_count','information_requirement','confirmatory_rows','confirmatory_models','development_oof_mae_w','confirmatory_mae_w']])+'\n\n'
    report+=('## E. 交付与追溯\n\n'
             '- 10_paper_outputs/tables：七主表族（Table6含GPU-count切片）。\n'
             '- 10_paper_outputs/figures：八图族PNG/SVG；source_data为逐图CSV。\n'
             '- 05_development：96main+32matched的全部OOF/inner/outer记录；总14320次fit独立审计。\n'
             '- 06_candidate_lock：六candidate、五comparator及锁定回执；07_final_fit：唯一模型、全候选CV、参数与序列化证据。\n'
             '- 08_confirmatory：16份label-free冻结预测、统一评价、逐模型/切片/全部bootstrap draws。\n'
             '- notebooks/paper_pipeline_walkthrough.ipynb及HTML：只读学习界面；12_reproducibility：环境、回执和重现入口。\n\n'
             '所有关键数字由canonical文件生成；XLSX只是查看副本，禁止作为训练或统计输入。图表/Notebook/14core gates/独立审查是否完成，必须看各自实际验收回执。\n\n'
             '## F. 限制、未决与下一步\n\n'
             '历史Confirmatory暴露、仅27个具体模型、L4仅2个Confirmatory模型、同族权重相关性、硬件/任务/配置混杂、'
             '缺失静态信息造成的support选择、条件性bootstrap与多重比较均限制外推和因果解释。'
             '结果仅适用于已覆盖的stable高负载GPU侧稳态文本推理。正式core PASS前不运行补充敏感性或OOD压力测试；'
             '这些post-hoc结果不得反馈主候选。真实bug须留correction note并重建受影响链条，不静默改数。'
             '本任务不自动上传GitHub。\n')
    outputs={}
    for name,frame in [('09_final_evaluation/overall_summary.csv',conf),
                       ('09_final_evaluation/model_generalization_summary.csv',models),
                       ('09_final_evaluation/engineering_tradeoff.csv',engineering)]:
        path=ctx.output_path(name);path.parent.mkdir(parents=True,exist_ok=True)
        frame.to_csv(path,index=False,lineterminator='\n');outputs[name]=sha256(path)
    relative='09_final_evaluation/final_research_report.md'
    ctx.output_path(relative).write_text(report,encoding='utf-8',newline='\n');outputs[relative]=sha256(ctx.output_path(relative))
    result=dict(status='GENERATED_REVIEW_PENDING',outputs=outputs,core_status_displayed='PASS' if core_pass else 'PENDING',
                source_receipt_sha256=sha256(source_path),code_sha256=sha256(__file__),global_primary_level=None)
    write_json(ctx.output_path('reports/paper_report_generation_receipt.json'),result)
    return result


if __name__=='__main__':
    root=Path(__file__).resolve().parents[2]
    print(json.dumps(build_report(Context(root,root/'step8')),indent=2))
