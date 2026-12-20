"""Rebuild the navigation, field dictionary, offline HTML and input/output checksums after analysis."""
from common4 import *
import mistune
def dictionary():
 notes='''reference_id 上游67条原ID，仅upstream填写
cpu_record_id 观测窗口ID，配对为后窗，非空时连evidence/windows
pair_id 候选对照ID，连evidence/pairs
source_id 来源键，见evidence/sources；Node3/前缀通过reference_id连上游原表
platform 平台名称，不能充当主机唯一键
host_id 主机、单处理器或来源内关联簇，空白不可配对
cpu_model 保留型号后缀，平台参考须另核
sockets 实装CPU颗数，未以插槽上限或逻辑线程代替
deployment_id 观测或后态部署，未披露时不能证明不变
from_state 参考窗状态，独立单态留空
to_state 观测窗或目标窗状态，reported及candidate不确认为S0或S1
window_ids 空格分隔，成对为前窗及后窗
meter_class 计量边界质量，独立于状态
CPU_port 原始计量路径或技术
CPU_scope CPU覆盖及插槽核查说明
DRAM_scope 内存边界，未额外累加
statistic 观测窗或后窗统计口径
pair_grade 结构等级，B含两阶段候选，C为同部署调档，E为缺证或复合对照
state_quality 状态证据独立评级
value_type 原报、代理、估算、无效或候选对照，见分列
unit 展示单位取自计量范围。W/通道和W/颗不得直接作全机值，W/台仍须区分代理与获准值
meter_scope_key 单通道one_channel、每颗per_chip、全包all_packages、来源级估算node_proxy或原报node_report，未知范围不填展示单位
from_unit 配对前窗换算后的功率单位，须与后窗兼容
to_unit 当前或配对后窗换算后的功率单位
boundary_gap 配对缺主机、范围、测点或换算依据时记录拒用原因，差值留空
reported_W 原报或原表推得的功率，成对时为原报均值之差
proxy_W 探索性功率，成对时为代理之差
scenario_W 仅条件试算，不得写回实测列
CPU_before_W 证据合格前窗绝对功率，不保证对照合格
CPU_after_W 证据合格的单态或后窗绝对功率，应用还需核资格
N_port 整机测点，壁端与组件侧不能混同
N_b_W 历史明示直接整机参考，仅在匹配并验证后接入
G_b_W 历史直接全卡参考线索，使用前确认实装范围与同步
B_b_W 正式非卡基载N减G，仅同窗兼容才开放
R_b_W 正式余项B减C，含DRAM一次
eligible_cpu 只许在本机本状态和本口径使用，不自动允许迁移
eligible_node 是否可做本项目正式节点核算
eligible_residual 是否可给动态余项研究提供完整基准
reason CPU使用范围或拒答理由
next_field 优先补证
node_gap 节点限制
R_gap 余项限制
row_type upstream历史参考，observation单态，candidate_pair对照
row_id 唯一行键，严禁将所有行相加
source_url 历史证据网址，其他按来源表回连
physical_config 历史配置名或主机表证据键
estimated_W 反折、近似或图读，配对时为估算差
N_origin 上游明确标注直接测量与否
upstream_N_W 保留历史整机原列，可能为估算
upstream_G_W 保留历史加速器列，需核对兼容性
N_est_W 上游标记的非直接或静态整机参考
G_est_W 历史模型全卡估算
G_port 加速器测点
policy 窗口记录策略，主机级另见hosts
gpu_model 设备型号
gpu_installed 实装卡数，不等于运行卡数
duration_s 观测名义或实际持续秒数，汇总为单窗
effective_s 有效覆盖秒数
source_window 目标窗索引
raw_unit 原始分母和单位，禁直接相加
raw_value 原始或源表派生量，可能为J或过滤后零
host_scope 实体身份确定程度
other_limit 状态取证说明
mode 服务方式或后验标签，验证的P/K/X另见预测表
rate_after 后态计划请求每秒，不是完成吞吐
baseline_relation 原始参考关联，不由同型号推断
scenario_unit 假设值单位
scenario_condition 应用条件
pair_kind 配对方式，明确运行、非LLM、策略或静置候选
baseline_id 复用基线标识
dependency_group 依赖簇，不能当独立主机
valid_controls 对照条件是否可支持该比较，单独为真仍需核查状态与测量
rate_before 前态计划请求每秒
from_deployment_id 前态部署
stat_before 前态统计口径
duration_before_s 前态持续秒数'''
 d=dict(s.split(' ',1)for s in notes.splitlines())
 for j,m in [('01','常驻'),('12','请求'),('02','总增量'),('22','同部署调档')]:
  d['can_dC'+j]=m+'正式差值资格';d['dC'+j+'_W']=m+'正式差值，后减前，空白不等于0'
 for k,s in [('reported','原报'),('estimated','估算'),('proxy','代理')]:
  for b,t in [('before','前态'),('after','后态'),('delta','后减前')]:d[k+'_'+b+'_W']=s+t+'，仅相应证据层'
 cols=list(read('results/step5_interface.csv')[0]);assert set(cols)==set(d)
 out('results/field_dictionary.csv',[dict(field=k,definition=d[k],missing='未提供、不适用或不准入；不补零')for k in cols])
def upstream():
 fs={x['path'] for x in read('audit/upstream.csv')}|{x['matched_archive']for x in read('audit/upstream.csv')}
 fs.update(x['relative_repo_path'] for x in read('kestrel/inputs.csv'))
 fs.update((R/x['path']).resolve().relative_to(REPO).as_posix()for x in read('audit/page_checks.csv'))
 fs.update('Node/step3/evidence/raw/'+x['seed_id']for x in read('evidence/seed_audit.csv')if x['sha256'])
 fs.update('''step8/README.md step8/02_feature_engineering/feature_contract.json step8_exp_1/README.md step8_exp_1_2/reports/prediction_api.md CPU/step1/01_data/paired_run_master.parquet CPU/step3/01_sources/raw/S01/snapshot.zip CPU/step3/02_data_audit/tokenpowerbench_run_audit.csv Node/step3/evidence/seed_review.csv Node/step3/evidence/sources.csv Node/step3/scope/scope_v1.csv'''.split())
 out('reproducibility/input_manifest.csv',[dict(repo_path=f,bytes=(REPO/f).stat().st_size,sha256=sha(REPO/f)) for f in sorted(fs)])
def docs():
 md=mistune.create_markdown(plugins=['table'])
 css="""body{margin:auto;max-width:1030px;font:16px/1.8 'Microsoft YaHei',sans-serif;color:#153349;background:#fff;padding:28px 5vw 80px}h1{font-size:32px;line-height:1.36}h2{font-size:23px;margin-top:1.8em;border-top:2px solid #168980;padding-top:.65em}h3{margin-top:1.6em}a{color:#1463aa;text-decoration:none}strong{color:#006b65}table{width:100%;font-size:.9em;border-collapse:collapse;line-height:1.6}td,th{padding:.54em;border-bottom:1px solid #d2e2e9}th{background:#e5eff6}th:first-child,td:first-child{text-align:left}tr:nth-child(even){background:#f6f9fa}img{display:block;width:100%;max-height:90vh;object-fit:contain;margin:auto}header{color:#08786e;border-bottom:1px solid #bfd2dc;font-size:14px;letter-spacing:.04em;padding-bottom:14px}pre{white-space:pre-wrap;background:#f1f6fa;padding:14px}code{font-size:.88em}p,td{overflow-wrap:anywhere}@page{size:A4;margin:16mm 16mm} @media print{header{display:none}body{padding:0;font-size:10pt;line-height:1.54}h1{font-size:19pt}h2{font-size:14pt;margin-top:1em}h3{font-size:12pt}a{color:#15475f}h1,h2,h3{break-after:avoid}tr,img{break-inside:avoid}hr{break-after:page;border:0}}"""
 for name in ['report','decision','revision/report','revision/supplement']:
  text=(R/(name+'.md')).read_text(encoding='utf8')
  body=md(text).replace('href="decision.md"','href="decision.html"').replace('href="report.md"','href="report.html"')
  body=body.replace('href="revision/report.md"','href="revision/report.html"').replace('href="supplement.md"','href="supplement.html"')
  prefix="../" if "/" in name else ""
  save(name+'.html','<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+text.splitlines()[0].strip('# ')+'</title><style>'+css+'</style><header>NODE 04　 /　CPU 封装功率　　 <a href="'+prefix+'decision.html">决策摘要</a>　　 <a href="'+prefix+'report.html">完整报告</a>　　 <a href="'+prefix+'results/step5_interface.csv">数据接口</a></header>'+body+'</html>')
def manifest():
 paths=[]
 for a,dirs,files in os.walk(R):
  dirs[:]=[k for k in dirs if k not in ('.runtime','__pycache__','.pytest_cache')]
  for k in files:
   f=Path(a)/k;s=f.relative_to(R).as_posix()
   if s!='reproducibility/files.csv':paths.append(s)
 out('reproducibility/files.csv',[dict(path=k,bytes=(R/k).stat().st_size,sha256=sha(k))for k in sorted(paths)])
 print(len(paths),'files excluding local cache and manifest')
if __name__=='__main__':
 dictionary();upstream();docs();manifest()
