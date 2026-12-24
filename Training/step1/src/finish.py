"""Assemble the signed-off stage record after collecting local audit evidence; no acquisition."""
from merge import read,write
from seal import sha
from pathlib import Path
import json,datetime,re,collections,sys
root=Path.cwd()
def obj(p):return json.loads(Path(p).read_text(encoding='utf8'))
def save(p,data):Path(p).write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
text="""P01|141个上游文件前后复比，分支、HEAD及状态摘要相同|audit/end.json
P02|预登记原件指纹保持一致，复核改动与补充统计另记|audit/protocol.md
A01|依赖时序图及微批、累积、同步、真实更新说明|reports/mechanism.md
A02|S01九种规模核查，另分开S04样本计数与S15循环|nlr/paper_check.csv
A03|81个事前、条件推导、实绩与未知字段|data/dictionary.csv
B01|14条起点均回查，37条来源版本与尝试|sources/sources.csv
B02|46个编号，299个节点作业对，598个原始文件，41条聚合曲线|sources/nlr_map.csv
B03|四个实算分支，375行运行或调用，6081个窗口|audit/table_counts.csv
B04|回查公开提交、S15补件、MIT原始记录与X01至X05等候选|audit/search.md
B05|SMC 156个节点标识回连，统计与运行分表，分目标对账|CSV_GUIDE.md
M01|NLR发布986511点复算，CPU双顶层单列，原始独立复查|audit/review.md
M02|中央80%与60%、间隔与覆盖阈值均对照，另核S04阶段事件|nlr/sensitivity.csv
C01|同板21项任务对，按节点与作业等权和时长加权分列|results/power_stats.csv
C02|55个名义单卡条件进一步区分为64个限制与软件条件组，另列多机共同变化|boards/strict_groups.csv
C03|1218条对照；固定循环、原生单位、共同变化及不可比资格分列|results/contrasts.csv
C04|原生事件、1秒、60秒、900秒和观测跨度，禁止插值造峰|results/temporal.csv
D01|62个NLR主机代号，双顶层计量，0次完整封装确认|reports/final_research_report.md
D02|四档规模同任务重复、跨任务和三种时段口径的CPU代理比较；卸载不可归因|nlr/between.csv
E01|同机全卡与整机合格NG窗0；S02仅保留16行汇总|data/exclusions.csv|S01和S15无整机，S04无全卡，S02无共同有效时间掩码|无法核算同步B，最少补同机全部GPU及交流输入、时钟和有效掩码
E02|合格NGC窗0；已分开代理、整机、文献摘要|results/components.csv|未取得同机同次全卡、全CPU封装与整机共同有效窗|无法核算R，除NG还需封装域、拓扑、设备身份与同步时间
E03|8组论文差额方向审查，X-CLIP为反例，保留异常端口与负值测试|node/report.md
F01|6个研究问题及5个竞争假设均保留反例、限制和定位|results/verdicts.csv
F02|9个目标分别裁决最小补证及适用范围|results/readiness.csv
V01|6个图组加机制图、补充单板图，共8套PNG和SVG|figures/index.csv
V02|独立原始复核、权重与差额检查、22项规则测试|audit/review.md
V03|离线缓存独立新目录重建，124项指纹相同|reproducibility/rebuild.json
V04|离线核验含异常规则、输入输出、主键和执行包检查|reproducibility/tests.txt
V05|上游只读，完成脱敏与许可边界复查，无模型、推理重跑或发布|reproducibility/upstream.csv"""
end=obj('audit/end.json')
reb=obj('reproducibility/rebuild.json')
assert reb['files']==reb['matched']==124 and end['same_git_status'] and end['same_protocol'] and end['same_head']
for k,v in reb['checks'].items():assert sha(k)==v['sha256'],k
accept=read('Training_step1_kit/templates/audit/acceptance.csv')
for a,s in zip(accept,text.splitlines(),strict=True):
 key,observed,path,*other=s.split('|');assert a['check_id']==key
 a.update(status='BLOCKED' if other else 'PASS',observed=observed,evidence_path=path,reason=other[0] if other else '',impact=other[1] if other else '')
write(Path('audit/acceptance.csv'),accept)
scope=[
 ('固定量真实更新及有效Token电量','S01、S04、S15 对照发现在样本计数、跳更、掩码和起止方面均有缺件','保留标记循环、日志迭代和样本计数','同次成功更新及实际有效Token、作业起止'),
 ('卸载开关效应与CPU占比','NLR 有开启说明但无配对且无整机','双顶层代理与共同掩码','同机同量工作下开和关、整机与封装同步测量'),
 ('X04可用性','公开目录只有动态站点说明，未取得外部原始轨迹','保留X04版本与目录','可复核的公开导出、版本、许可与原作业键'),
 ('完整预训练、继续预训练及全参对照','S04为恢复段，S06只有吞吐，S05缺可训练范围','分任务与原单位呈现','同模型同平台各训练模式的工作量与计量日志'),
 ('作业阶段精确归因','NLR缺应用事件，S04部分评估段短于两次采样间隔','候选段、时域与时间箱阈值对照','同步事件、刷新周期和可覆盖的间隔')]
write(Path('audit/blocked_branches.csv'),[dict(item=i,status='BLOCKED',evidence=g,alternative=h,minimum=m) for i,g,h,m in scope])
r=obj('Training_step1_kit/templates/reproducibility/receipt.json')
r.update(executed_at=datetime.datetime.now().astimezone().isoformat(),git_head=end['head'],final_state='completed_with_blockers',source_coverage='14 seeds; 37 source/version/attempt rows; S15 + X01-X05; not exhaustive',counts_by_unit={'runs_or_invocations':375,'windows':6081,'literature_rows':167,'contrasts':1218,'nlr_jobs':46,'mlperf_attempts':148,'board_jobs':139,'MIT_sample':8,'node_only_processed':4,'NG':0,'NGC':0,'figures':8,'historical_inputs':141,'replayed_files':124},targets_with_evidence=['GPU','CPU proxy','reported node input','native work unit','timed events','window energy'],blocked_items=['E01','E02'],acceptance=dict(collections.Counter(a['status'] for a in accept)),open_questions=[x[0] for x in scope],independent_review='audit/review.md',tests_run=22,tests_passed=22,rebuild_command=r'& "..\..\step4\.venv\Scripts\python.exe" -B -u run.py rebuild',offline_check_command=r'& "..\..\step4\.venv\Scripts\python.exe" -B -u run.py verify',upstream_unchanged=True,models_fitted=False,hardware_experiments=False,inference_rerun=False,remote_publish=False,limitations=['仅本地数据及所查版本，非外部认证。','跨源不可拼接，窗口不代表完整作业。','异质配置未作因果识别；详见audit/blocked_branches.csv'])
save('reproducibility/receipt.json',r)
def files():
 for p in sorted(Path('.').iterdir()):
  if p.name in ['.runtime','Training_step1_kit','__pycache__']:continue
  for f in ([p] if p.is_file() else sorted(p.rglob('*'))):
   if f.is_file() and f.as_posix() not in ['reproducibility/outputs.csv','reproducibility/tests.txt'] and '__pycache__' not in f.parts:yield f
write(Path('reproducibility/outputs.csv'),[dict(path=f.as_posix(),bytes=f.stat().st_size,sha256=sha(f)) for f in files()])
bad=[];links=[];check=[]
for f in files():
 if f.suffix not in ['.md','.csv','.json','.txt']:continue
 s=f.read_text(encoding='utf-8-sig')
 for pat in [r'(?i)gh[pousr]_[0-9a-zA-Z]{30,}',r'(?i)\bBearer +\w{8,}',r'x\d{4}c\d+s\d+b\d+n\d+',r'(?i)GPU-[0-9a-f]{8}-[0-9a-f]{4}-',r'(?i)[a-z]:[\\/]Users[\\/]',r'(?i)X-Amz-Signature=']:
  if re.search(pat,s):check.append(f.as_posix())
 if f.suffix=='.md':
  for h in re.findall(r'\]\(([^)]+)\)',s):
   if h.startswith(('https:','http:','#')):continue
   v=(f.parent/h.split('#')[0]).resolve();links.append(h)
   if not v.is_file():bad.append([f.as_posix(),h])
print('markdown links',len(links),'broken',bad,'scan',check,flush=True)
assert not bad and not check
save('audit/links.json',dict(local_markdown_links=len(links),missing=bad,identified_sensitive_files=check,scope='Markdown CSV JSON TXT: common credential patterns, local home paths, Kestrel hostname, GPU UUID. Not a license audit.'))
write(Path('reproducibility/outputs.csv'),[dict(path=f.as_posix(),bytes=f.stat().st_size,sha256=sha(f)) for f in files()])
