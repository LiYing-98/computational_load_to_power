"""本地交付登记与结构检查，不写历史目录。"""
from pathlib import Path
import csv,json,hashlib,sys,subprocess,datetime,re,os,shutil
from urllib.parse import unquote
Z=Path(__file__).resolve().parents[1]; A=Z/'audit';B=Z/'reproducibility';K=Z/'Training_step3_kit'
def sha(f):
 with f.open('rb') as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def read(p):
 with p.open(encoding='utf-8-sig',newline='') as fp:return list(csv.DictReader(fp))
def put(p,data):
 with p.open('w',encoding='utf-8-sig',newline='') as fp:
  w=csv.DictWriter(fp,list(data[0]));w.writeheader();w.writerows(data)
def table(p,cols,data):
 t=[]
 for x in data.strip().splitlines():
  assert len(x.split('|'))==len(cols.split()),x
  t.append(dict(zip(cols.split(),x.split('|'))))
 put(Z/p,t)
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def path(p):return p.relative_to(Z).as_posix()
assert load(A/'start.json')['git']==load(A/'end.json')['git'] and load(A/'end.json')['changes']==[]
assert load(A/'preflight_public.json')['counts']=={'PUBLIC_MATCH':42}
(Z/'sources').mkdir(exist_ok=True)
shutil.copyfile(Z.parent/'step2/sources/NLR_NOTICE.md',Z/'sources/NLR_NOTICE.md')
v=load(A/'preflight.json')['files']
for x in v:
 x['meaning']={'reading_note':'仅发布版调查阅读说明不同','links':'修订报告发布链接不同，正文数值一致','field_masking':'原版保留核查字段，仅用去标识运行键连接','research_summary':'原秒表另含其他组，按 S15a 核心窗筛选'}.get(x['manifest_change'],'固定公开版与工作区相同')
 x['public_check']='PUBLIC_MATCH'
put(A/'versions.csv',v)
all_checks=[]
for k in sorted(A.glob('check_*.csv')):
 for i,r in enumerate(read(k),2):
  assert r['verdict']=='PASS'
  all_checks.append(dict(r,sheet=k.name,record=i))
assert len(all_checks)==28148
put(A/'rechecks.csv',all_checks)
table('audit/acceptance.csv','task status observation evidence limits minimum_next',"""P00|PASS|包23项。42项公开匹配，36项本地同版、6项已知差异。三版独立核验。主层168，另129份。|audit/versions.csv|额外原件仅本地|保留授权副本与时标
P01|PASS|核3篇论文指定图表、参考代码与11个假设，逐条列替代解释。|reports/mechanism.md|未证明参考启动参数等于实际部署|实际运行提交与启动配置
P02|PASS|全量297份诊断，主层8个连续链候选作业，分状态与短谷敏感性。|results/detection.csv|受导出抽点及未知刷新限制|同步逐卡原频率序列
P03|PASS|820条周期或未配对记录，309个含受限层的完整间隔。三态闭合、漏测、内外节律已复核。|results/cycles.csv|40分钟外层仅两间隔|延长同配置观测并保留阶段日志
P04|BLOCKED|43次应用、1122条端口记录及51次捕获完成可执行核对。S01及X04同次真实活动逐谷直接配对受阻。|reports/events.md|NLR归档无可辨应用锚点，X04主层122份无阶段点。只能给功率时标及其他来源的事件对照。|补同一运行的评估、保存、生成与成功更新时标和仪表对时记录
P05|PASS|核微批、更新、重叠、触发、两态关系与63次单板留一，X09可用68窗。|results/relations.csv|算力效率及未掩盖等待不可由功率独立识别|联合算子时间线及独立平台标定
P06|PASS|168份逐项核M0至M4。A共同刻钟1182个，B为451个。20次模拟及闭合核验完成。|results/paired_summary.csv|B仅同次前半顺推，主方波只覆盖8份，后段共同刻钟5份|独立同配置数据与工程容差
P07|PASS|核203项字典及55个原行，2012条依赖、84行决策和1456条删除或基准。|reports/inputs.md|两条严格路线无共同可算新作业|同域独立标定、完整配置、实际计划时点
P08|PASS|28148条复核通过，124个文件隔离重建逐字节相同。8张图及所有源表可查。|reproducibility/rebuild.csv|执行验收与科研批准分开|请负责人审查本地报告，研究未冻结""")
table('audit/issues.csv','key status scope checked impact minimum_next evidence',"""P00-1|PASS|历史版本与本地权限|固定公开目录和原始缓存|本地版另有秒表及权限限制|按声明保留本地|audit/preflight_public.json
P01-1|PASS|原程序版本与替代解释|三篇论文、官方v4.0与作者导出脚本|启动默认、论文措辞和运行版本有别|补启动记录|audit/up_mech.csv
P02-1|PASS|主样本及受限诊断|全量采样间隔、缺口和卡间抵消|不能认定外部同步|同钟独立仪表|results/channels.csv
P03-1|PASS|连续性与外层|60/120/180秒断组及过渡|两个外间隔只列假设|更长同配置时段|results/outer.csv
P04-1|PASS|ML61与S04|应用和端口原件、错位、同宽对照及尾段|不能替代GPU|同机全卡遥测|results/ev/response.csv
P04-2|PASS|X06活动|51捕获的微批与调用并集|无连续瓦数曲线|同时采集功率和成功更新|results/ev/x06_capture.csv
P04-3|BLOCKED|S01活动直接对齐|核NLR归档清单、参考程序、论文与谷时序|无法定位实际评估、生成、去噪和同步事件，不能计算命中率|N10742981及无链同规模对照的同钟日志|results/mech/search.csv
P04-4|BLOCKED|X04保存实际行为对齐|导出阶段列、作者程序与论文、同法反例|无法核实际执行间隔、阻塞和功率响应，未填虚构事件|083、025和无谷对照的逐卡时标与保存日志|results/export_check.csv
P05-1|PASS|关系退化检验|同板重复、联合功率与实测时标|阈值闭合不能验证计算等待映射|逐秩活动追踪|results/identities.csv
P06-1|PASS|各法逐作业可用性|按作业与参数层登记不适用及覆盖|无完整时段不补箱|足长同域测量|results/applicability.csv
P07-1|PASS|可计算性|按原始字段逐组删除及历史代理|未获得迁移精度|同版本独立作业和平台标定|results/cost/ablation.csv
H02|BLOCKED|原Step2遗留，非本阶段验收|继承原验收原文|不能确认实装全卡与整机输入同步|同机全卡和对应整机端口配对|audit/legacy.csv
H03|BLOCKED|原Step2遗留，非本阶段验收|继承原验收原文|不能分离完整CPU域与其余设备|完整CPU封装同步与输入计量|audit/legacy.csv""")
put(A/'legacy.csv',[r for r in read(Z.parent/'step2/revision/audit/original_acceptance.csv') if r['check_id'] in ['H02','H03']])
table('reports/index.csv','id type scope finding file filter weight counterexample limit',"""C00|已验证事实|基线|三版42项均有对应|audit/versions.csv|按repo_path|逐件|6项为本地变体|公开版不足全量重建
C01|科学假设|执行顺序|累积、通信、等待或保存可能分层重复|results/hypotheses.csv|按hypothesis|按机制|有活动无低功率|同版非同次
C02|已验证事实|S01两种任务|主规则3/46有链，均为扩散|results/profiles.csv|source=S01,chains>0|作业|LoRA有相关峰无长链|缺口即断
C03|已验证事实|X04|主层5/122有链|results/profiles.csv|quality=PASS_MAIN,chains>0|导出|X04_143有谷无链|仅导出尺度
C04|已验证事实|局部|N10742981有9起点间隔而严格8个|audit/history_notes.md|1190–1390s|逐谷|一个间隔缺测|探索性
C05|已验证事实|两态压缩|过渡错归会抬高均功率|results/states.csv|N10742981,nine|有效秒|归并重算自然闭合|相位另计
C06|科学假设|密集阶段|外层可能对应评估|results/groups.csv|N10742981,limit_s=60,n>1|同次分组|N10742992间隔31.168分|仅两间隔
C07|已验证事实|活动与响应|评估定期出现，瓦差可为正|results/ev/response.csv|ML61,interim|事件及尝试分列|末评尾段转负|原报节点
C08|已验证事实|S04|GPT-3交流下行|results/ev/phase_summary.csv|gpt3,ac|先端口再尝试|多数无严格低谷命中|不能把端口当GPU
C09|未解决问题|X04|保存是否实际触发|results/peers.csv|083和025|导出|019和005无长谷|无同钟日志
C10|已验证事实|参数闭合|D为两态代数结果|results/identities.csv|完整间隔|逐周期|重叠破坏活动映射|无活动意义证明
C11|阶段性判断|15分钟|首段修正应与常值配对审查|results/paired_summary.csv|layer=all,common,B,900,M1|先有效秒再作业中位|N10742994反向|仅同次
C12|阶段性判断|分钟|可辨链再考虑方波|results/pairwise.csv|native,B,60,M2|逐作业|M2L在X04多次变差|长链小样本
C13|阶段性判断|共享|三组共参局部近似|results/phase_rules.csv|N10742981,A|组内合格链|B回落失效|边界额外给定
C14|已验证事实|随机曲线|均线与单次误差不同|results/simulation.csv|X04_083,B,common,60|20次|最大一次超过M0|未选种子
C15|阶段性判断|输入代价|联合输入类型未减少|results/cost/joint_cost.csv|同场景分别去重|用户字段|名义批量可简化|非最少集
C16|未解决问题|新运行|严格双路线无可比外推误差|results/decisions.csv|同域同目标|独立运行|同板留一只是重复|待补标定
C17|已验证事实|低谷筛选|短谷与高谷底在固定主规则中漏掉|results/detection.csv|S01,local70|逐谷|部分短谷由分段与门槛决定|不指代具体活动
C18|已验证事实|首尾敏感性|忽略端点可显著影响首刻钟|results/edges.csv|S01,both,first900|逐作业|大跨度时全均值影响较小|非真实开停时间
C19|已验证事实|跨采样|导出中位间距与目录不同|results/export_check.csv|按run_id|逐导出|均值接近仍失去细节|无逐点恢复依据
C20|已验证事实|跨平台|单板重复与平台片段可比范围有限|results/mech/s15a_loo.csv|core|同板留一|不同平台功率差异|未证硬件迁移""")
table('figures/index.csv','figure topic data source redraw',"""F01|全体形态及不可判|figures/F01.csv|results/shape.csv|src/plot3.py
F02|全程与窗口放大|figures/F02.csv|results/zoom.csv、windows.csv、groups.csv|src/plot3.py
F03|密集段与反例|figures/F03.csv|results/cycles.csv、runs.csv|src/plot3.py
F04|活动及功率对齐|results/ev/alignment.csv|results/ev/alignment_runs.csv|src/events3.py
F05|后半分时配对|figures/F05.csv|results/pairwise.csv|src/plot3.py
F05A|同窗分时配对|figures/F05A.csv|results/pairwise.csv|src/plot3.py
F06|事前依赖和覆盖|figures/F06.csv|results/decisions.csv|src/inputs3.py
F07|跨时失效|figures/F07.csv|results/windows.csv|src/plot3.py""")
info=[]
for p in sorted((Z/'results').rglob('*.csv')):
 with p.open(encoding='utf-8-sig',newline='') as fp:
  reader=csv.reader(fp,strict=True);fields=next(reader);n=0;missing=[0]*len(fields)
  assert len(fields)==len(set(fields)) and all(fields),p
  for t in reader:
   n+=1;assert len(t)==len(fields),p
   for i,x in enumerate(t):
    if not x:missing[i]+=1
  assert n>0
  template=K/'templates/results'/p.name
  cols=template.read_text(encoding='utf-8-sig').strip().split(',') if template.is_file() else []
  info.append(dict(path=path(p),rows=n,columns=len(fields),fields='|'.join(fields),blank_counts='|'.join(k+'='+str(v) for k,v in zip(fields,missing) if v),template='保持并扩展' if cols and set(cols)<=set(fields) else '补充表' if not cols else '另映射 '+str(set(cols)-set(fields))))
put(Z/'reports/tables.csv',info)
print('tables',len(info),'special',[(i['path'],i['template']) for i in info if i['template'].startswith('另')])
assert all((Z/r['evidence']).is_file() for p in [A/'issues.csv',A/'acceptance.csv'] for r in read(p))
off=[]
for p in [Z/'README.md',*list((Z/'reports').glob('*.md')),*list(A.glob('*.md')),*list(B.glob('*.md'))]:
 for url in re.findall(r'\]\((.*?)\)',p.read_text(encoding='utf-8-sig')):
  if url.startswith(('http','#')):continue
  q=p.parent/unquote(url.split('#')[0])
  if not q.exists() and q.name not in ['outputs.csv','receipt.json']:off.append((p.name,url))
print('unresolved links',off);assert not off
t=subprocess.check_output([sys.executable,'-B',str(K/'tools/check.py'),'--handoff',str(Z)])
(A/'handoff.json').write_bytes(t)
print(t.decode())
assert json.loads(t)['declared_status']=='completed_with_blockers'
def formal():
 for n in Z.iterdir():
  if n.name not in ['audit','reports','figures','src','tests','reproducibility','sources','results','README.md','run.py']:continue
  for f in ([n] if n.is_file() else n.rglob('*')):
   if f.is_file() and f not in [B/'outputs.csv',B/'receipt.json'] and '__pycache__' not in f.parts:yield f
for r in read(B/'rebuild.csv'):assert r['identical']=='True' and sha(Z/r['path'])==r['rebuilt']
files=[dict(path=path(f),bytes=f.stat().st_size,sha256=sha(f)) for f in sorted(formal())]
put(B/'outputs.csv',files)
receipt=dict(stage='Training/step3',issued=datetime.datetime.now().astimezone().isoformat(),status='completed_with_blockers',tasks={r['task']:r['status'] for r in read(A/'acceptance.csv')},prior_holds=['H02','H03'],historical_state='unchanged',sources_index={'local':load(A/'preflight.json')['counts'],'public':load(A/'preflight_public.json')['counts']},main={'S01':46,'X04':122},limited={'X04':129},software=load(A/'start.json')['deps'],checks=len(all_checks),rebuild_byte_identical=len(read(B/'rebuild.csv')),figures=8,outputs=len(files),manifest_sha256=sha(B/'outputs.csv'),report_sha256=sha(Z/'reports/final_report.md'),training=False,predictor_fitted=False,online_inference=False,published=False,frozen=False,next_stage_started=False,scientific_approval='待科研负责人审查',verify='python -B run.py verify',rebuild='python -B run.py rebuild')
(B/'receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf8')
print(len(files),sum(r['bytes'] for r in files),receipt['manifest_sha256'])
