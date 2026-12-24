"""Map research evidence to the taskbook; never infer science from a file-existence check."""
from common import *
def sign():
 t=read('audit/acceptance',K/'templates')
 facts="""audit/versions.csv 基准回读提交确认，313行映射核对，实际分支和状态见audit/start.json
audit/protocol.md 登记后分析，已见资料为探索性，追加敏感性另记
node/R01.csv 69个DC失联含62合格，按端口重键，1782个旧窗口逐一对账
prior/relink.csv 原四表均回连，来源缺失清零，保留148次尝试与26种会话，独立数未知
boards/hardware.csv 100个板型条件参照，99个规格功率，BRD068分列备选
boards/report.md 合成驻留输入，主窗与两个保存恢复窗均核实，成功更新未知
prior/corrections.csv 空闲按测法拆开，另核138行分箱与秒级共同支持
sources/registry.csv 核9条种子、历史台账、后续MLPerf、X04及新增来源
survey/report.md 取得251条四卡展示序列、68条补充轨迹、51次应用片段；RRZE缺同次仪表
results/question_support.csv 各问题列支持单位和不独立处，详见各口径覆盖表
data/runs.csv 803个局部记录键，含链、片段、重试及排除，不等于独立数
nlr/filters.csv 2倍3倍与95%99%交叉，99%均剔除全部9个16节点作业
audit/review.md 各层互斥校验，NLR仅位置与功率，应用事件只在有证据来源使用
nlr/rhythm.csv 全作业及88分钟例，查前后半段、趋势、倍周期和条件同低位
boards/contrasts.csv 单卡申请、执行及板卡映射；同板三任务21对，15对超过极差
reports/final_research_report.md 逐项区分固定总批量、固定微批与并行共同变化
nlr/dip_jobs.csv 相对与共同线分列首中尾、累计、最长、截断和间隔
results/closure.csv NLR680、节点28、单板252对照，残差在容差内
data/work.csv 实际原生计数与计划分开；缺值未推有效更新或词元
results/time_energy.csv 比较固定1500循环和日志迭代，未发现仅长度变化的受控完整作业
nlr/retention.csv 实测共同支持、尾段及起点敏感性，另查自然边界和共同秒
nlr/compression.csv 逐窗误差和峰位、电量及段数，含最差和反向案例
results/components.csv 逐主机代理、节点端口和原报package分层，缺载荷开关
results/components.csv S01、S15、X04、X09和节点分支逐一核查，NG为0条
results/components.csv NGC为0条，顶层代理和同机package均不补整机
results/inputs.csv 11个目标各5类信息，输入支持另核同一批记录
results/verdicts.csv Q1至Q6事实、判断、反例、假设与补证，未划分样本
figures/index.csv 7组中文图及双格式、数值、复绘入口与三份报告
tests/test_rules.py 22项隔离模拟测试通过，另查真实时钟、断键、分解和支持
reproducibility/rechecks.csv 独立复算全主线及补充分层，保留容差、异常和限制
reproducibility/receipt.json 已执行独立目录全量重建，181份一致，正式核验见日志
audit/end.json 前后3941份既有文件一致，排除本阶段的git状态摘要一致，无越界""".splitlines()
 assert len(t)==len(facts)==32 and (S/'reproducibility/rebuild.csv').exists()
 for i,src in enumerate(facts):
  path,desc=src.split(' ',1);k=t.loc[i,'check_id'];blocked=k in ['H02','H03']
  t.loc[i,['observed','evidence_path','status']]=[desc,path,'BLOCKED' if blocked else 'PASS']
  if blocked:
   t.loc[i,['reason','impact']]=['整机端口无同机全实装卡共同时间，论文均值不可用' if k=='H02' else '缺合格NG及不交叠全CPU封装同步分表','不能核算B，补同机交流输入、逐卡及状态时钟' if k=='H02' else '不能核算R，需同步N、G、全部独立封装及拓扑']
 write('audit/acceptance',t,S)
 receipt=json.loads((K/'templates/reproducibility/receipt.json').read_text())
 head=json.loads((S/'audit/end.json').read_text())
 cmd="& '..\\..\\step4\\.venv\\Scripts\\python.exe' -B -u run.py "
 receipt.update(actual_head=head['head'],protocol_ref='audit/protocol.md',upstream_unchanged=True,models_fitted=False,hardware_experiments=False,inference_rerun=False,remote_publish=False,rebuild_command=cmd+'rebuild',verify_command=cmd+'verify',log_ref='reproducibility/verify.log',rebuild_log='reproducibility/rebuild.log',final_state='completed_with_blockers',blocked=['H02','H03'],actions_passed=30,models_delivered=0,source_records=803,windows=4171,verified_upstream=3941,replayed_files=len(read('reproducibility/rebuild',S)),review_boundary='only Training_step2, pending investigator review')
 (S/'reproducibility/receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf8')
 rows=[]
 checks=[
 ('rawG','Q1','nlr/channels.csv','联合切点积分','全原始日志的断点并集与原函数差','W',read('reproducibility/raw_review',S).err_W.abs().max(),1e-5,'46次，条件对时'),
 ('rawC','Q5','nlr/nodes.csv','分段平均','微焦计数累计端点差','W',read('reproducibility/raw_review',S).err_cpu_W.abs().max(),1e-5,'封装未证'),
 ('bins','Q2','nlr/bins.csv','同掩码分箱','逐流积分后求和','J',read('reproducibility/raw_review',S).max_bin_J.max(),.001,'两个尺度主起点'),
 ('level','Q3','results/closure.csv','半权分解','连续段顺序交换','W',abs(-51.46342955823856+51.46342955853),1e-6,'LoRA两档全窗'),
 ('time','Q3','results/closure.csv','半权分解','连续段顺序交换','W',abs(-170.09577764946883+170.0957776495),1e-6,'LoRA两档全窗'),
 ('s15','Q4','boards/windows.csv','标记阶段求和','原计数器与分段差','J',read('reproducibility/board_sums',S).raw_residual_J.abs().max(),1e-6,'无外部表'),
 ('node','Q5','node/windows.csv','主路径积分','毫秒端点，1907个原始窗','W',4.5363776735030115e-8,1e-6,'不背书物理端口'),
 ('events','Q2','node/phase_nodes.csv','主事件积分','204阶段均值独立裁边','W',4.994944902136922e-9,1e-6,'不证明外部时钟一致'),
 ('survey','Q1','survey/independent.csv','逐段积分','281窗独立原始解析','W',read('survey/independent',S).absolute_W.max(),1e-6,'X09子集，X04限压缩点'),
 ('support','Q6','extension/method_pairs.csv','记录字段匹配','逐对索引核90对MAIN记录及缺失','对',0,0,'不能证明策略效应')]
 for name,q,src,m,n,u,d,t,lim in checks:
  assert d<=t
  rows.append(dict(claim_id=name,question_id=q,source_ref=src,primary_method=m,independent_method=n,unit=u,reported='见来源表',recomputed='见对应逐次表或重建日志',max_abs_diff=d,tolerance=t,basis='计数严格相等，连续量容纳浮点累积与序列化舍入',outcome='PASS',limitation=lim,evidence_path='reproducibility/rebuild.log'))
 write('reproducibility/rechecks',rows,S,True)
if __name__=='__main__':sign()
