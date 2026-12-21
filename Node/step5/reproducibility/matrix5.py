"""Acceptance matrix is a reporting step after the independent gates in seal.py."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from common5 import *
def doc(p):return json.loads((R/p).read_bytes())
def matrix(receipt):
 b=doc('revision/tests/original/worktree.json')
 tables=doc('revision/tests/revised/table_checks.json')
 assert tables['status']=='PASS' and not tables['issues']
 assert doc('revision/tests/revised/recalculation.json')['status']=='ok'
 assert doc('revision/tests/original/legacy_cases.json')['统计']['已重现']==10
 assert len(read('revision/tests/original/manifest.csv'))==b['checked']==356
 assert len(read('revision/tests/approval.csv'))>=262
 assert sha('parameters/registry.json')==b['registry']
 for folder in ['original','revised']:
  for name in ['tools','checks']:
   checks=doc('revision/tests/'+folder+'/'+name+'.json')
   assert all(r['exit_code']==0 for r in checks)
   if name=='tools' and folder=='original':assert all(r['same_as_kit_original'] for r in checks)
   if name=='checks':assert len(checks)==4
 r=receipt['independent'];counts=r['relations']
 assert counts['recomputed']==12559 and counts['intensity_formulas']==16 and counts['reference_links']==12
 assert not any(yes(x['observed_event']) for x in read('evidence/pairs.csv'))
 assert sum(yes(x['applicable'])for x in read('validation/all_targets.csv'))==len(read('revision/tests/entry_consistency.csv'))
 assert doc('revision/tests/revised/replay_A.json')['identical'] and doc('revision/tests/revised/replay_B.json')['identical']
 for v in 'AB':
  log=read('revision/tests/revised/commands_'+v+'.csv')
  assert all(x['exit_code']=='0' for x in log)
  assert [x['command'] for x in log]==[x['command'] for x in read('reproducibility/commands.csv')]
 for p in ('gpu','actions','scaling'):
  assert all(yes(x['passed']) for x in read('revision/tests/account/'+p+'.csv'))
 assert all(x['status']=='pass' for x in read('revision/orfeo/mask/synthetic.csv'))
 notes="""A1-01|8 相邻和 12 非相邻，B 与 R 双向逐项一致|tests/revised/table_checks.json|逐端点
A1-02|20 绝对、160 有向、9 负控；回降 +31 与 −18 W|tests/bidirectional.csv|原报查询
A1-03|100/1000 台 0.000775/0.00775 MWh，五分量逐项重算|../results/scale.csv|条件情景
A2-01|16 条瓦数式，OR01 的 B 为 1703.01312 W|orfeo/rounding/inputs.csv|原文与两种单位
A2-02|F10 的 700 W 限模型；S02 的 12 个回查键一致，错配拒绝|../results/step6_interface.csv|逐行追溯
B1-01|P、K 均 0→1→0；同内容去重，同版冲突拒绝|tests/approval.csv|隔离合成四入口
B1-02|板型、电源、单位各单独重签仍被拒绝|tests/approval.csv|隔离合成四入口
B1-03|同机时间合格通过，反序、共享父窗或读数及跨机均拒绝|tests/approval.csv|隔离合成四入口
B1-04|未允许时不返回扩台总量；显式千台 324.12 MWh 仅情景|tests/approval.csv|隔离合成四入口
B1-05|直接、分项、双路均分列，缺 C 保留合格 B，缺端拒绝|tests/approval.csv|隔离合成四入口
B1-06|拒绝版本、目标、负荷及来源错配；4944 条适用原题跨入口一致|tests/entry_consistency.csv|隔离合成及全分母
B2-01|0.8 得 760/830 W，2 得 1360/1430 W|tests/account/gpu.csv|合成算术
B2-02|漏卡、负值、重复、跨机、错误类型及缺锚均拒绝|tests/account/gpu.csv|合成拒用
B2-03|AC/DC 冲突、重复基载、数量冲突拒绝，允许按物理机核算|tests/account/scaling.csv|合成及规模表
B3-01|20 W，0.27777778 Wh，未获保证资格|tests/account/actions.csv|离线合成
B3-02|错阶段、跨运行、错部署、缺里程碑和时间冲突均无伪事件|tests/account/actions.csv|离线合成
B3-03|缺封装保留 B；端点差不升级为事件|tests/account/actions.csv|离线合成
C1-01|20 个标定组合、160 条预测，原报和随包基准一致|blackwell/calibration_errors.csv|论文 X
C1-02|Qwen 与 gpt-oss 的 B 分别 14.5、31.5 W|blackwell/bounds.csv|已见档范围
C1-03|10 个运行点、8 个唯一相邻对，各 10 个模型，180 条独立复拟|blackwell/folds.csv|同机 X
C2a-01|Sum 完整、55 秒、全缺及偏差均不改变主窗|orfeo/mask/synthetic.csv|合成时序
C2a-02|C1 缺末 5 秒，NG 60 s、NGC 55 s，R 未过 95%|orfeo/mask/synthetic.csv|合成时序
C2a-03|10752 个时间格，4 行有效秒变动；正午原始支撑共享 21→0；70 组独立积分|orfeo/mask/comparison.csv|原始缓存与敏感性
C2b-01|416 个测试窗；90% 训练门反转；95% 机均 15.60926/14.26132 W|orfeo/routes/summary.csv|旧新复算
C2b-02|删除 gpu002 后 13.732/13.781 W；09:15 截断 15.518 W|orfeo/routes/leave_host.csv|同日 X
C2b-03|95% 新旧及隔离版同 416 个分钟键，99% 隔离后 413 个|orfeo/routes/effects.csv|共同及全可用集
C3-01|5 个换卡配置，ΔR 严格为正 1/4，舍入次序未证|orfeo/rounding/differences.csv|论文两种假设
D-01|原 9 项方法、42+110+32 例保留，新版共 24 个方法，四个命令全过|tests/revised/checks.json|原新回归
D-02|两轮 309 项字节一致，登记不变，94728 个历史文件未变|tests/revised/replay_B.json|重放与冻结
D-03|专项 8 页、主报告 20 页、摘要 2 页；无正式参数和实际事件|report.md|文件和结论审查"""
 checks={k:(v,e,l)for k,v,e,l in (x.split('|')for x in notes.splitlines())}
 rows=read('revision/tests/original/acceptance_template.csv')
 assert len(rows)==len(checks)==30
 routed={'A1':'src/blackwell5.py','A2':'src/bridge5.py','B1':'-m unittest discover -s tests -p test_admission5.py -v','B2':'-m unittest discover -s tests -p test_account5r.py -v','B3':'-m unittest discover -s tests -p test_account5r.py -v','C1':'src/papers5r.py','C2a':'src/orfeo5.py','C2b':'src/route5r.py','C3':'src/papers5r.py','D':'reproducibility/review.py'}
 meta=[]
 for x in rows:
  k=x['核对项ID'];actual,path,level=checks[k];f=R/'revision'/path
  assert f.is_file()
  x.update(实得=actual,状态='通过',证据路径=path,备注=level+'。仅审查范围，正式资格关闭。')
  cmd=routed[x['任务']]
  if k in ('A1-02','A1-03'):cmd=routed['B1'] if k.endswith('2') else 'src/bridge5.py'
  if k in ('C2a-01','C2a-02'):cmd='-m unittest discover -s tests -p test_mask5.py -v'
  if k=='D-02':cmd='run.py --replay'
  meta.append(dict(id=k,task=x['任务'],result=actual,level=level,status='通过',source=path,source_sha256=sha(f),command='python -B -X utf8 '+cmd,exit_code=0,table_rows=len(read(f)) if f.suffix=='.csv' else None,not_run_reason=None,allows_formal_transfer=False))
 out('revision/acceptance_matrix.csv',rows)
 save('revision/acceptance.json',dict(version='5.1',baseline=b['git_legacy'],inputs=b,checks=meta,passed=len(meta),command_logs=['tests/original/checks.json','tests/original/tools.json','tests/revised/tools.json','tests/revised/checks.json','tests/revised/commands_A.csv','tests/revised/commands_B.csv'],verification=receipt,failed_attempt='tests/revised/replay_diagnostic.json 记录早期收集器误计自身三份回执，修复后 A、B 均通过',official=False,reason='当前无审核通过的 P/K 参数，无已核实的真实动作，X 仅作原报诊断和情景复算。',scope_exclusions='不重训 GPU、不运行实机、不启动后续阶段、不推送。未做全新无缓存环境恢复。'))
