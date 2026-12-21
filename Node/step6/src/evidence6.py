from base6 import *
from collections import Counter

def build(out):
    p=out/'results'
    runs={x['paper_row_id']:x for x in rows(p/'gpu_runs.csv')}
    a=rows(p/'artifact_absolute.csv')
    pairs=rows(p/'gpu_pairs.csv')
    scores=[];raw=[]
    for level in ('L0','L0A','L1','L2','L3','L4'):
        part=[x for x in a if x['level']==level]
        d={}
        for x in part:
            k=x['paper_row_id'];r=runs[k];y=float(r['P_total_W']);hat=float(x['frozen_W'])
            assert k not in d and y>0
            d[k]=dict(level=level,paper_row_id=k,model_id=r['model_id'],actual_W=y,pred_W=hat,error_W=hat-y,info_mode='X',formal=False)
            raw.append(d[k])
        for sub,key in [('all_runs',None),('offline_ref','g_comb_offline_W'),('supported_ref','g_comb_supported_W')]:
            ids=sorted(d) if key is None else sorted({x['ref_paper_row_id']for x in pairs if x['level']==level and x[key]})
            n=len(ids);groups=Counter(d[k]['model_id']for k in ids)
            e=[d[k]['error_W']for k in ids]
            for unit in ['run','model']:
                w=[1/n for k in ids]if unit=='run'else[1/(len(groups)*groups[d[k]['model_id']])for k in ids]
                avg=lambda v:math.fsum(a*b for a,b in zip(w,v))
                assert abs(math.fsum(w)-1)<1e-9
                z=0
                for q,b in sorted(zip(map(abs,e),w)):
                    z+=b
                    if z>=.9-1e-12:break
                scores.append(dict(level=level,support=sub,weighting=unit,n=n,n_models=len(groups),mae_W=avg(map(abs,e)),bias_W=avg(e),
                  rmse_W=math.sqrt(avg(x*x for x in e)),p90_abs_W=q,max_abs_W=max(map(abs,e)),mape_pct=100*avg(abs(d[k]['error_W'])/d[k]['actual_W']for k in ids),info_mode='X',formal=False))
    write(p/'absolute_scores.csv',scores);write(p/'absolute_runs.csv',raw)
    plan=[
    ('1a','固定部署改变外部到达率，扫描比值能否迁移',
     '同版本模型、权重、引擎、策略、并行与并发上限，给定请求清单及计划时间，实到、接纳、拒绝、失败、完成、起末在途、积压、批量、输入输出 token、首字/端到端分位时延、分卡 UUID 与功率、全路 N、同步时标及校时误差',
     '指定请求充分供应点，保持任务分布，用定时注入做低中高负荷与重复回升，另跑并发扫描。分别记计划、接纳、完成的请求/s，事前锁定 Qr 来源，评估饱和和队列增长',
     '服务器、会话、请求序列和共享参考及双父整体隔离','检验固定部署的 k 和 Q 容量假设，区分排队与真实响应','一机结果不能证明未知硬件有效，稳态点不能证明可调节'),
    ('1b','无实测锚点时满载模型在新机上的偏差',
     '在 1a 同窗，记录板型与功限、所有物理卡、参与关系、并发、并行、精度、模型结构与事前请求长度分布、版本、温度和背景负荷',
     '优先复核 H100 八卡大偏差与 B200 回升案例，先存无标签预测，后解封实测 G。按卡型和部署分别报锚点与比值误差',
     '训练来源族、机器、模型、会话与双父，整批未见','区分参考误差与曲线偏差并测共同项','不能单凭 GPU 对照证明整机误差'),
    ('2','事前 B 能否跨机，整机总误差多大',
     '多台物理主机身份、插卡及电源路清单、带时间戳的每路 AC 输入、全卡 G、各卡 S0/S1/S2、服务器配置、散热策略和部署、原始积分窗和有效掩码、仪表精度及功率边界',
     '同机对照两部署多档并跨独立机器复现。先按机器划开发与未见测试，冻结 B 规则与授权再解封整机。NG 交集覆盖至少 95%，记录负差秒数和时钟漂移',
     '来源族、整机、会话、共享参考、原窗、双父。K 须独立更早同机同策略','得 B 实测，评价 P 外推与 eG、eB 交叉项，按窗/机器/有效时长报告','有 NG 不等于有分项标签或自动授权，原报 IPMI 不替代 AC'),
    ('3','分项动态是否值得额外测量',
     '在 2 上加全部插槽映射、CPU package 计量域、计数器回卷、独立 DRAM 归属和风扇通信存储状态，NGC 公共掩码',
     '同一 NGC 支持重算两条路线，门槛 95%，留单档和相邻双端，同代价对照常量与动态，保留缺失和反向',
     '同上并隔离插槽映射和共享基准','检查 eC、eR 抵消，确定分项收益、阈值与仪表成本','残差不能自动分配到各子部件，也不证明动作'),
    ('4','调档和停发能否实现有时限的削减',
     '同机同步采集发令、执行、排空、恢复、卸载、所有电源路与卡级功率序列、峰值、质量和排队，保留原生时间戳及仪表死区',
     'S0 裸空闲至 S1 载入、S1 至 S2 请求、S2 双向调档、停发排空回 S1、卸载回 S0，对照无动作与重复试验，预定义达稳、峰值、积分和服务约束',
     '动作批次、主机、会话、共同基线、训练策略','可评实际响应时延、净削减、反弹和过渡能量','个例不构成保证值，尚需独立覆盖及不利工况检验')]
    write(p/'measurement_plan.csv',[dict(zip('priority question minimum_fields control isolation unlock still_unproven'.split(),x))for x in plan])
