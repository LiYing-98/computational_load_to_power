"""Translate signed paired diagnostics into conditional research recommendations.
All numerical comparisons are taken from the saved folds. Interpretations require review.
"""
from common import *
def main():
    gains=read(O/'results/gains.csv');scores=read(O/'results/scores.csv');cov=read(O/'results/coverage.csv')
    verdict={(a['comparison'],a['group']):a for a in read(O/'audit/independent/verdicts.csv')}
    diag=[];answers=[];brief=[]
    def find(L,**kw):
        out=[z for z in L if all(z[k]==v for k,v in kw.items())]
        assert len(out)==1,kw
        return out[0]
    for c in cov:
        if c['period']!='q15' or c['method'] not in ('C0','C1','C2N','C3B300','C3P300'):continue
        for view in ('native','service'):
            z=find(scores,scheme=c['scheme'],comparison='single',method=c['method'],period='q15',support_set=view)
            brief.append(dict(scheme=c['scheme'],model=c['method'],view=view,requests=c['requests'],native=c['native'],fallback=c['fallback'],
                served=c['service'],unavailable=c['no_support'],n=z['paired_jobs'],windows=z['windows'],MAE_W=z['MAE_W'],MAPE_pct=z['MAPE_pct'],
                bias_W=z['bias_W'],duration_W=z['duration_MAE_W'],worst_job=z['worst_job'],worst_MAE_W=z['worst_MAE_W'],
                worst_window_W=z['worst_abs_W'],host_MAE_W=z['host_MAE_W'],net_group_kWh=z['group_net_kWh'],abs_group_kWh=z['group_abs_kWh']))
    def report(scope,question,m,minimum,compare,gain,cov,worst,app,grade,action,src,**kw):
        answers.append(dict(scope=scope,question=question,model=m,min_inputs=minimum,comparison=compare,incremental_gain=gain,
            coverage=cov,worst_case=worst,applicability=app,evidence_grade=grade,verdict=action,evidence=src,**kw))
    p=next(z for z in brief if z['scheme']=='prior' and z['model']=='C0' and z['view']=='native')
    base='平台、域、在运状态、物理节点占用，四卡参考配置'
    report('Kestrel S01','业务未知','C0',base,'先结束历史','基线',f"{p['n']}/{p['requests']}",p['worst_job'],
       '假定两类任务且组成近似历史。已知比例另列情景。','阶段性判断','可作平台粗估，保留正偏差','results/summary.csv, registry/mixture.csv')
    for (pair,b),r in verdict.items():
        a,m=pair.split('-vs-')
        choose=find(gains,scheme='prior',period='q15',comparison=pair,axis='business' if b!='all' else 'all',level=b,support_set='native')
        close(r['prior_gain_W'],choose['gain_W'])
        h=find(gains,scheme='prior_disjoint',period='q15',comparison=pair,axis='business' if b!='all' else 'all',level=b,support_set='native')
        close(r['disjoint_prior_gain_W'],h['gain_W'])
        inp={'C1':'业务类别','C2N':'业务类别、作业参与节点数','C3B300':'业务类别、可靠开工锚点','C3P300':'可靠开工锚点'}[m]
        action={'C1':dict(all='优先询问业务。新作业用同业务常值，首见先回退',LoRA='业务群体情景，先结束口径的增益不稳定',SD='业务常值优先，保留高位主机风险'),
           'C2N':dict.fromkeys(('all','LoRA','SD'),'不采用常规规模修正。覆盖受同档历史限制'),
           'C3B300':dict(all='不统一分段。作业等权改善与时长加权退化并存',LoRA='仅在开工已核实的条件下试算，需新样本验证',SD='维持业务常值，启动分段仅作对照'),
           'C3P300':dict.fromkeys(('all','LoRA','SD'),'缺业务时不默认分段。分业务行只作事后诊断')}[m][b]
        joint={s:find(gains,scheme=s,period='q15',comparison=pair,axis='business' if b!='all' else 'all',level=b,support_set='native')
               for s in ('leave','prior','disjoint','prior_disjoint')}
        lo=min(float(q['gain_W']) for q in joint.values());hi=max(float(q['gain_W']) for q in joint.values())
        close(lo,r['min_gain_W']);close(hi,r['max_gain_W'])
        stable=all(int(q['wins'])>int(q['losses']) for q in (choose,h))
        label=('no_consistent_improvement' if lo<=0 else 'consistent_improvement' if stable else 'split_across_jobs')
        matches=(label==r['diagnostic'] and choose['paired_jobs']==r['prior_n'] and h['paired_jobs']==r['disjoint_prior_n'])
        assert matches,(pair,b,label,r)
        diag.append(dict(comparison=pair,scope=b,main_diagnostic=label,independent=r['diagnostic'],direct_pair_W=r['prior_gain_W'],prior_disjoint_pair_W=r['disjoint_prior_gain_W'],
            decision=action,aligned=matches,reason='均值之外还受覆盖、分群、时长权重、锚点和产品可见性约束'))
        report(b,'增加'+inp,m,base+'、'+inp,pair,choose['gain_W'],f"{choose['paired_jobs']}/{choose['eligible_jobs']}",
           choose['worst_job'],'先结束共同支持，正值为改善，W/节点','阶段性判断',action,'results/gains.csv, audit/independent/verdicts.csv',
           worst_gain_W=choose['worst_gain_W'],prior_disjoint_gain_W=h['gain_W'],median_gain_W=choose['median_gain_W'],
           wins=choose['wins'],ties=choose['ties'],losses=choose['losses'],first_stage='no production freeze')
    for m,name,flag,action,e in [
        ('C2A','同机活跃卡数','无同任务同域多档','部分卡不估，不按卡数比例缩放','results/factors.csv, audit/external/vinnana.csv'),
        ('C2O','卸载设置','论文背景、无逐次开关','单独效应不可识别','audit/sources.csv'),
        ('C2L','加载与预处理','缺工作线程与 CPU 处理流水','不设置默认系数','audit/fields.csv'),
        ('idle+delta','空闲增量','缺同机同态同域对照','保留绝对值','audit/sources.csv'),
        ('mixed','同机混部','缺可靠混部计量','已知小计和未知节点小时分列','plans/balance.csv'),
        ('transfer','跨平台与推理共用','无第二个同域且有标签的平台','禁止外推','audit/inherited_catalog.csv'),
        ('availability','历史可读','无可读时间戳','不称为在线验证','audit/clock_check.csv')]:
        report('unsupported',name,m,name,flag,None,'0 eligible',None,'缺外部条件','未解决问题',action,e)
    put('results/summary.csv',brief);put('results/decisions.csv',answers);put('audit/decision_check.csv',diag)
    print('Review rulings',len(answers),'independently recalculated strata',len(diag))
if __name__=='__main__':main()
