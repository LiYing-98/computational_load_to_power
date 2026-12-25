"""P07. Offline evidence, explicit condition sets and leave-one-out reference checks."""
from pathlib import Path
import argparse, hashlib, csv, os, re, statistics as st
from collections import defaultdict,Counter
from itertools import product

ap=argparse.ArgumentParser()
ap.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[3])
ap.add_argument('--out',type=Path,default=Path(__file__).resolve().parents[1])
args=ap.parse_args()
R=args.repo.resolve()
O=args.out.resolve()
T=R/'Training'
evidence={}
def load(path):
    p=T/path
    evidence[path]=dict(path='Training/'+path,bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest())
    if p.suffix=='.csv':
        with p.open(encoding='utf-8-sig',newline='') as f:
            return list(csv.DictReader(f))
    return p.read_text(encoding='utf-8-sig')
def data(name):
    return load('step2/'+name+'.csv')
def emit(path,rows):
    p=O/path
    p.parent.mkdir(exist_ok=True,parents=True)
    assert rows,path
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(rows[0].keys()),lineterminator='\n')
        w.writeheader()
        for r in rows:
            w.writerow({k:format(v,'.13g') if isinstance(v,float) else v for k,v in r.items()})
def cost(name,rows):
    emit('results/cost/'+name+'.csv',rows)
def byid(rows):
    out={r['run_id']:r for r in rows}
    assert len(out)==len(rows)
    return out
def groups(rows,k):
    buckets=defaultdict(list)
    for r in rows:buckets[k(r)].append(r)
    return buckets
def js(a):return '|'.join(sorted(set(a)))
def num(x):return int(float(x))
def known(x):return str(x).lower() not in ('','none','unknown','not reported','no','未知')
def keys(row,names):return tuple(row[k] for k in names.split())
def stat(x,func=st.mean):return func(x) if x else None

src=data('revision/results/inputs')
maps=data('revision/results/input_map')
original=data('results/inputs')
mapping=groups(maps,lambda r:r['input_id'])
assert {r['input_id'] for r in src}==set(mapping)
assert set(range(2,len(original)+2))=={int(r['source_row']) for r in maps}
load('step2/boards/report.md')
load('step1/reports/mechanism.md')
load('step2/revision/results/z35/report.md')
load('step2/nlr/metadata.csv')
load('step2/src/nlr.py')
jobs=data('nlr/jobs')
whole=byid([r for r in jobs if r['window_kind']=='full'])
nmap=byid(load('step1/nlr/runs.csv'))
assert set(whole)==set(nmap)
Q=byid(data('extension/quality'))
X=byid(data('revision/results/z35/settings'))
raw=byid(data('survey/x04_runs'))
assert set(X)==set(raw)==set(Q)
B=byid([r for r in data('boards/runs') if r['source_version_id']=='S15a'])
BP=byid([r for r in data('boards/points') if r['source_version_id']=='S15a'])
BH={r['hardware_id']:r for r in data('boards/hardware') if r['source_version_id']=='S15a'}
assert set(BP)==set(B)
data('boards/windows')
data('boards/work')
BS=data('boards/sources')
BHrefs={r['name']:r for r in BS}
load('step2/boards/protocol_check.csv')
CORE={k:r for k,r in B.items() if r['phase']=='core'}

# Per-record configuration fields, with no power observations in the matching keys.
match=[]
strictx={}
allx={}
main=[k for k,r in X.items() if r['quality_status']=='PASS_MAIN']
for k,x in X.items():
    assert x['quality_status']==Q[k]['quality']==raw[k]['quality_status']
    assert all(x[f]==raw[k][f] for f in ['model','method','gpu_type','parallelism','precision','microbatch_size','grad_accum_steps','sequence_length'])
    m=re.search(r'DP=(\d+), TP=(\d+), PP=(\d+)',x['parallelism'])
    dp,tp,pp=map(int,m.groups()) if m else ('','','')
    mb,ga=num(x['microbatch_size']),num(x['grad_accum_steps'])
    gb=mb*ga*dp if dp else ''
    if gb and x['global_batch_size']: assert gb==num(x['global_batch_size'])
    q=raw[k]
    allx[k]=dict(task='LLM',model=x['model'],method=x['method'],sku=x['gpu_type'],cards=q['gpu_count'],prec=x['precision'],mb=mb,acc=ga,seq=x['sequence_length'],dp=dp,tp=tp,pp=pp,save=x['save'])
def different(a,b):
    if a==b or raw[a]['duplicate_of'] or raw[b]['duplicate_of']:return False
    return all(raw[a][f] and raw[b][f] and raw[a][f]!=raw[b][f] for f in ('source_run_sha256','watts_sha256','trace_sha256'))
for k,x in X.items():
    p=allx[k]
    missing=js(f for f,v in p.items() if not known(v))
    pool=[j for j in X if X[j]['quality_status']==x['quality_status'] and different(k,j)]
    ids=[j for j in pool if all(allx[j][f]==p[f] for f in ('model','method','sku'))]
    duplicates=[j for j in ids if allx[j]==p]
    refs=duplicates if not missing else []
    strictx[k]=refs
    match.append(dict(run_id=k,quality=x['quality_status'],**p,declared_gb=x['global_batch_size'],derived_gb=p['mb']*p['acc']*p['dp'] if p['dp'] else '',
                      trigger_semantics=x['save_semantics'],missing_keys=missing,source_distinct_candidates=len(pool),same_model_method_gpu=len(ids),
                      observed_collision=len(duplicates),strict_other_n=len(refs),strict_other=js(refs),role='主层' if k in main else '受限层单列'))
cost('x04_match',match)
cross=[]
for (q,g,mb,ac,dp,tag),z in sorted(groups(match,lambda r:keys(r,'quality sku mb acc dp save')).items(),key=lambda e:str(e[0])):
    cross.append(dict(quality=q,gpu=g,microbatch=mb,accumulation=ac,dp=dp,save_label=tag,records=len(z),
        model_count=len(set(r['model'] for r in z)),nominal_batch=z[0]['derived_gb'],models=js(r['model'] for r in z),runs=js(r['run_id'] for r in z)))
cost('x04_joint',cross)
models={s:{X[k]['model'] for k in main if X[k]['gpu_type']=='H200' and X[k]['save']==s} for s in ['4','20','']}
combos=[]
for mb,ac in product([1,8],[4,32]):
    sel=[k for k in main if allx[k]['mb']==mb and allx[k]['acc']==ac and allx[k]['dp']==1]
    combos.append(dict(mb=mb,acc=ac,dp=1,nominal_gb=mb*ac,n_main=len(sel),status='有观测配置' if sel else '仅算术对照，无功率推断'))
cost('x04_batch',combos)

# Keep the versions visible at measurement separate from any future request.
versions=[]
for (phase,sku,driver,torch,tr),z in sorted(groups(list(B.values()),lambda r:keys(r,'phase gpu_sku driver torch transformers')).items()):
    boards={r['hardware_id'] for r in z}
    versions.append(dict(phase=phase,gpu_sku=sku,driver=driver,torch=torch,transformers=tr,calls=len(z),boards=len(boards),
                         sessions=len({r['session_id'] for r in z}),board_keys=js(boards),runs=js(r['run_id'] for r in z),
                         available='历史运行表' if driver and torch and tr else '缺项',future='由计划另给，完整包依赖、实际部署和独占未证'))
cost('s15_versions',versions)
specs=[]
for h in sorted({r['hardware_id'] for r in CORE.values()}):
    b=BH[h]
    specs.append(dict(board=h,**{k:b[k] for k in 'sku form_factor memory_GB memory_bandwidth_GB_s dense_compute_TFLOP_s precision spec_power_kind spec_power_W default_limit_W spec_refs spec_boundary'.split()},
                      source='Training/step2/boards/hardware.csv#'+h,source_lookup='Training/step2/boards/sources.csv#name',restriction='仅规格。没有以 TDP 指定高态、低态或均值'))
cost('board_specs',specs)
refnames={s for r in specs for s in re.split(r'[|,; ]+',r['spec_refs']) if s}
refrows=[{k:r[k] for k in 'name url access result sha256'.split()} for r in BS if r['name'] in refnames]
if refrows:cost('board_refs',refrows)

# We only use other jobs for the forecast value. Observations of the excluded target are appended for scoring.
pairs=[]
def trial(group,k,domain,method,refs,actual,pred,mechanical=None,support=1,independent=None,session=None,key=''):
    assert k not in refs and len(set(refs))==len(refs)
    ae=abs(pred-actual) if pred is not None and actual is not None else None
    am=abs(mechanical-actual) if mechanical is not None and actual is not None else None
    pairs.append(dict(scenario=group,run_id=k,domain=domain,window=method,config=key,other_n=len(refs),other_ids=js(refs),
        other_board_n=independent,other_session_n=session,weight=support,observed_W=actual,ref_W=pred,ref_abs_W=ae,ref_ape_pct=100*ae/actual if ae is not None and actual else None,
        ratio_W=mechanical,ratio_abs_W=am,ratio_ape_pct=100*am/actual if am is not None and actual else None,
        improvement_W=ae-am if am is not None else None,
        scope='同板重复调用，独立性有限' if group.startswith('S15a') else '同规模参考，完整同配未核实'))
brules='hardware_id workload model training_method gpu_sku precision sequence_length microbatch accumulation data_parallel other_parallel optimizer seed batch_pool input_kind driver torch transformers'
for k,b in CORE.items():
    peers=[j for j,r in CORE.items() if j!=k and keys(r,brules)==keys(b,brules)]
    offboard=[j for j,r in CORE.items() if j!=k and r['hardware_id']!=b['hardware_id'] and keys(r,brules.partition(' ')[2])==keys(b,brules.partition(' ')[2])]
    sessions=[j for j in peers if CORE[j]['session_id']!=b['session_id']]
    assert all(BP[j]['unit']==BP[k]['unit'] for j in peers)
    p=stat([float(BP[j]['mean_W']) for j in peers])
    m=st.mean(float(BP[j]['J_per_unit']) for j in peers)/st.mean(float(BP[j]['seconds_per_unit']) for j in peers) if peers else None
    trial('S15a-'+b['workload'],k,'单板','core',peers,float(BP[k]['mean_W']),p,m,independent=len(offboard),session=len(sessions),key=b['config_id'])
indices={(r['run_id'],r['window_kind']):r for r in jobs}
binrows=[r for r in data('nlr/bins') if r['representation']=='whole' and float(r['origin_s'])==0 and float(r['scale_s']) in (60,900)]
bybin=groups(binrows,lambda r:r['run_id'])
support=[]
npeers={}
for k,j in whole.items():
    config=j['config_id']
    nm=nmap[k]
    assert int(j['n'])*4==int(nm['gpus_active']) and config==nm['config_id']
    refs=[a for a,v in whole.items() if a!=k and keys(j,'task n')==keys(v,'task n') and nm['gpu_sku']==nmap[a]['gpu_sku']]
    npeers[k]=refs
    group='S01-'+j['task']
    for variant in ('inner60','inner80','full'):
        values=[float(indices[a,variant]['mean_W']) for a in refs if indices[a,variant]['eligible']=='True']
        assert len(values)==len(refs)
        pred=stat(values)
        trial(group,k,'每节点四卡',variant,refs,float(indices[k,variant]['mean_W']),pred,key=config)
    slots={int(round(float(s['bin_start_s']))):s for s in bybin[k] if float(s['scale_s'])==60 and s['is_tail']=='False' and float(s['valid_s'])>=57-1e-8}
    common={t:r for t,r in slots.items() if all(q in slots for q in range(900*(t//900),900*(t//900)+900,60))}
    for scale in (60,900):
        selected=groups(list(common.values()),lambda r:int(float(r['bin_start_s'])//scale)*scale)
        diffs=[]
        for t,z in sorted(selected.items()):
            secs=sum(float(r['valid_s']) for r in z)
            actual=sum(float(r['actual_W'])*float(r['valid_s']) for r in z)/secs
            assert len(z)==scale//60
            diffs.append((abs(pred-actual),secs,actual))
        weights=sum(w for _,w,__ in diffs)
        support.append(dict(scenario=group,run_id=k,config=config,domain='每节点四卡',scale_s=scale,bin_n=len(selected),valid_s=weights,
                            firsts='|'.join(str(t) for t in sorted(selected)),ref_W=pred,other_ids=js(refs),
                            MAE_W=sum(d*w for d,w,a in diffs)/weights if weights else None,
                            MAPE_pct=100*sum(d*w/a for d,w,a in diffs)/weights if weights and all(a>0 for d,w,a in diffs) else None,
                            caveat='仅在评分时读本次完整分钟及所在刻钟，未预测起止'))
cost('peer_checks',pairs)
cost('scale_checks',support)
summary=[]
for group in ['S01-LoRA','S01-SD','S15a-W3','S15a-W4','S15a-W5','S15a','S01']:
    filt=lambda r:r['scenario']==group or r['scenario'].startswith(group+'-')
    for w in ['core','full','inner80','inner60','60','900']:
        byscale=w in ('60','900')
        sel=[r for r in (support if byscale else pairs) if filt(r) and str(r['scale_s'] if byscale else r['window'])==w]
        if not sel:continue
        a=[r['MAE_W' if byscale else 'ref_abs_W'] for r in sel if r['MAE_W' if byscale else 'ref_abs_W'] is not None]
        aa=[r['MAPE_pct' if byscale else 'ref_ape_pct'] for r in sel if r['MAPE_pct' if byscale else 'ref_ape_pct'] is not None]
        b=[r['ratio_abs_W'] for r in sel if r.get('ratio_abs_W') is not None]
        bb=[r['ratio_ape_pct'] for r in sel if r.get('ratio_ape_pct') is not None]
        d=[r['improvement_W'] for r in sel if r.get('improvement_W') is not None]
        summary.append(dict(scenario=group,window=w,n=len(sel),support=sum(r['bin_n'] for r in sel) if byscale else len(a),n_direct=len(a),n_ratio=len(b),n_paired=len(d),
                            MAE_W=stat(a),median_abs_W=stat(a,st.median),MAPE_pct=stat(aa),ratio_MAE_W=stat(b),ratio_median_abs_W=stat(b,st.median),ratio_MAPE_pct=stat(bb),
                            median_improvement_W=stat(d,st.median),better=sum(v>1e-5 for v in d) if d else None,tie=sum(abs(v)<=1e-5 for v in d) if d else None,worse=sum(v< -1e-5 for v in d) if d else None))
cost('peer_summary',summary)

# Atomic dependencies. 'required' counts apply to this narrowly defined calculation, not universal minima.
fields={}
def declare(items,kind,remove,unit,meaning,role='必填'):
    for part in items.split():
        k,d=part.split(':')
        assert k not in fields
        fields[k]=(d,kind,remove,unit,meaning,role)
declare('task:训练业务类别 model:模型标识 method:训练方法','user','业务','类别或版本','仅用计划，不依据负荷反推')
declare('sku:加速器型号 meter:计量端口','user','设备','类别','由硬件计划及本题功率域指定')
declare('cards:参与卡数','user','设备','卡','不能以实装卡数替代')
declare('nodes:节点数','user','设备','节点','固定每节点四卡时仅作推导量，不再作为用户字段')
declare('mb:每副本微批','user','微批','样本/微批','计划值')
declare('acc:梯度累积次数','user','累积','微批/调用','计划值')
declare('dp:数据并行度','user','数据并行','副本','按数据并行组计')
declare('tp:张量并行度 pp:流水并行度','user','并行布局','路','本比较覆盖多卡并行组合','条件必填')
declare('seq:序列长度','user','形状','位置','语言任务','条件必填')
declare('resolution:图像分辨率','user','形状','像素×像素','图像任务','条件必填')
declare('prec:训练精度','user','精度','类型','不能用量化位宽顶替')
declare('save:保存配置标签','user','触发','原标签','仅用于 X04 配置相同核查，不证明执行','条件必填')
declare('schedule:阶段类型序列','user','阶段计划','类别序列','依业务声明各段及交替顺序')
declare('period_k:事件触发间隔','user','触发','日志步','只限按步串行触发','条件必填')
declare('offset:距上次触发已过步数','user','触发','日志步','续跑须对应同一原生计数器','条件必填')
declare('phase_start:阶段相对起点','user','阶段计划','s','计划给每次起点','条件必填')
declare('phase_span:各阶段时长','user','阶段计划','s','计划给每次长度','条件必填')
declare('start:绝对启动锚点','user','日历','本地时刻','结算时间曲线需要','条件必填')
declare('plan:计划占用长度','user','日历','s','截断与交叠积分的时间边界')
declare('declared:计划名义总批量','user','批量声明','样本/更新','对照，直接读取用户声明')
declare('driver:驱动版本 torch:PyTorch版本 transformers:Transformers版本','user','软件','版本','未来固定复刻原协议时需确认，历史实装值不能替代计划','条件必填')
declare('board_id:指定物理板','user','同板','板代号','仅既有平台同板重复，先确认调度可指定','条件必填')
declare('seed:随机种子','user','业务','整数','复刻协议条件','条件必填')
declare('optimizer:优化器 supply_kind:供数方式','user','业务','类别','复刻合成协议条件','条件必填')
declare('batch_pool:轮换批次数','user','业务','批','复刻合成协议条件','条件必填')
declare('zone:结算时区 anchor:结算起点','lookup','结算定义','IANA 时区或时刻','结算约定，历史相对秒不能给出')
declare('unit:工作量定义','lookup','原生计数','原单位','J 与秒严格共用同一原生计数口径')
declare('sem:触发与日志步定义','lookup','程序版本','事件定义','要求运行级软件和配置对齐')
declare('F:一次活动运算量','lookup','模型规格','FLOP','版本、形状与精度固定的执行图')
declare('V:一次活动显存流量','lookup','模型规格','B','访存模型，不能以参数量代替')
declare('dense:对应精度峰值算力','lookup','硬件规格','FLOP/s','按板型和精度查库，规格与实效分开')
declare('bw:额定显存带宽','lookup','硬件规格','B/s','板型相关，不能以通信速率替代')
declare('alpha:有效算力占比 beta:有效带宽占比','cal','效率','比例','独立同配标定，禁止用目标功率回推')
declare('wait_s:未掩盖等待','cal','重叠与等待','s/周期','独立活动日志中的通信与其他互斥等待，需扣除重叠')
declare('step_s:参考步时','cal','定时标定','s/日志步','独立完成的同版同配标定')
declare('eval_s:参考事件占用','cal','定时标定','s/事件','独立完成的阻塞段计时')
declare('body_W:参考主体均值 high_W:参考高态功率 low_W:参考低态功率','cal','功率标定','W','其他运行同配同域标定，时窗和状态规则一致')
declare('J:单位工作量参考能耗','cal','能耗标定','J/原单位','独立同配置运行计量')
declare('seconds:单位工作量参考时长','cal','定时标定','s/原单位','独立同配置运行计时')
declare('T:独立周期 phi:相对高态起点','cal','周期标定','s','固定同配参考表，需相同锚点')
declare('D:独立高态占比','cal','周期标定','比例','同配参考表')
declare('repeatable:独立配置可重复','condition','适用条件','条件','跨次标定可用于同条件参考，待验证')
declare('toggle:计算与等待互斥且各自映射高低态 overlap:计算与访存充分重叠 serial:事件串行且无其他停顿 stable:固定周期可延续同一阶段 reset:每次进入周期段按相同相位重置 one:仅一状态持续占用','condition','适用条件','条件','不自动成立，需独立验证')
declare('equal:等批且无跳步','condition','批量条件','条件','只算名义批量，不推断成功更新')
declare('sameboard:同板同会话且同口径','condition','适用条件','条件','仅同板诊断')
declare('sameclass:仅把任务与规模作为分组','condition','适用条件','条件','仅同规模代理')
declare('preset:固定业务脚本与数据方案','lookup','程序版本','协议','相同合成负载与固定版本方案，源码逐调用绑定未证')
declare('range:用户外给阶段功率范围','optional','情景','W','仅可设定情景，不替代验证误差','可选')
declare('cap:规格功率限值','optional','硬件规格','W','背景核对，不代入高态或低态','可选')

# Two formula families by target. Every dependency is expanded to the atomic leaves once per target.
forms={
 'body':('主体功率','主体窗 W','主体均值',1,'body_W','J seconds unit','查同配均值','单位能量 / 单位时间'),
 'square':('双态四参','单周期','M2参数',4,'high_W low_W T D stable','high_W low_W F V dense bw alpha beta wait_s stable toggle overlap','同配独立四参','tc=max(F/(αC),V/(βB))，T=tc+tw，D=tc/T'),
 'stage':('阶段时序','阶段 s','串行重复',2,'schedule phase_start phase_span','schedule period_k offset sem step_s eval_s serial','每次给起点和时长','首段(K−offset)×步时，后续间隔K×步时+事件时长'),
}
for scale in [60,900]:
    for curve in ('M0','M4'):
        a=forms['body' if curve=='M0' else 'square']
        b=forms['stage']
        def leaf(z):
            return a[z]+' start plan anchor zone '+('one' if curve=='M0' else b[z]+' phi reset body_W')
        forms[f'{curve}_{scale}']=(f'{scale}秒{curve}',f'{scale} s',curve,3 if curve=='M0' else 10,
                                    leaf(4),leaf(5),a[6]+'，按日历交叠积分',a[7]+'，按日历交叠积分')
forms['batch']=('名义总批量','样本/更新','算术对照',1,'declared','mb acc dp equal','读声明','微批×累积×DP')
forms['peer']=('同板重复','核心窗 W','同板留一',1,'body_W','J seconds unit','其余调用均值','其余调用平均单位能量 / 平均单位时间')
forms['proxy']=('同规模代理','全程 W','同规模留一',1,'body_W','', '其余作业均值','缺独立计数')

def request(src_name,k):
    if src_name=='S01':
        r=nmap[k]
        return dict(task=r['workload'],model=r['model_id'],method=r['training_method'],sku=r['gpu_sku'],cards=r['gpus_active'],meter='每节点四卡',
                    mb=r['microbatch'],acc=r['grad_accum'],dp=r['dp'],tp=r['tp'],pp=r['pp'])
    if src_name=='X04':
        return dict(**allx[k],meter='四卡导出',declared=X[k]['global_batch_size'])
    r=B[k]
    return dict(task=r['workload'],model=r['model'],method=r['training_method'],sku=r['gpu_sku'],cards=r['gpu_participating'],meter='单板',
                prec=r['precision'],mb=r['microbatch'],acc=r['accumulation'],dp=r['data_parallel'],seq=r['sequence_length'],resolution='224×224' if r['workload']=='W4' else '',
                driver=r['driver'],torch=r['torch'],transformers=r['transformers'],board_id=r['hardware_id'],seed=r['seed'],optimizer=r['optimizer'],supply_kind=r['input_kind'],batch_pool=r['batch_pool'])
def leaves(src_name,scenario,goal,route):
    start='task model method sku cards meter mb acc dp prec'
    if goal=='batch':start=''
    elif goal=='peer':
        start+=' preset driver torch transformers board_id optimizer seed batch_pool supply_kind sameboard '+('resolution' if scenario.endswith('W4') else 'seq')
    elif goal=='proxy':start='task sku cards meter sameclass'
    else:
        start+=' tp pp repeatable '+('resolution' if scenario.endswith('SD') else 'seq')+(' save' if src_name=='X04' else '')
    return set((start+' '+forms[goal][4+route]).split())
def evidence_keys(src_name):
    return {'S01':'Training/step1/nlr/runs.csv | Training/step2/nlr/jobs.csv','X04':'Training/step2/revision/results/z35/settings.csv | results/cost/x04_match.csv','S15a':'Training/step2/boards/runs.csv | Training/step2/boards/points.csv'}[src_name]
def idxmap(k):
    if k in ('driver','transformers','torch'):k='stack'
    if k in ('declared',):k='gb'
    if k in ('range',):k='assumed_w'
    return js(r['input_id'] for r in src if r['feature_key']==k and r['input_id'][:3] in ('T01','T02','T03','T04','T05','T06','T07'))
route_ids=['直接','机理辅助']
by_pair=byid([r for r in pairs if r['window'] in ('core','full')])
cases=[]
for group in ['LoRA','SD']:
    ids=[k for k,j in whole.items() if j['task']==group]
    cases.append(('S01','S01-'+group,ids,['body','square','stage','M0_60','M4_60','M0_900','M4_900','proxy']))
for group in sorted({X[k]['method'] for k in main}):
    ids=[k for k in main if X[k]['method']==group]
    cases.append(('X04','X04-'+group,ids,['body','square','stage','M0_60','M4_60','M0_900','M4_900','batch']))
for group in ('W3','W4','W5'):
    cases.append(('S15a','S15a-'+group,[k for k,r in CORE.items() if r['workload']==group],['peer']))
edges=[]
decision=[]
feas=[]
drops=[]
union=[]
def known_leaves(src_name,k,goal):
    have={f for f,v in request(src_name,k).items() if known(v)}
    if goal=='peer':
        have.update(['preset','unit','sameboard'])
        if by_pair[k]['other_n']:have.update(['body_W','J','seconds'])
    if goal=='proxy':
        have.add('sameclass')
        if npeers[k]:have.add('body_W')
    if goal=='batch':have.add('equal')
    return have
def count_req(keys_):
    return Counter(fields[f][1] for f in keys_)
def group_miss(keys_,kind):
    return {f for f in keys_ if fields[f][1]==kind}
def nudge(goal):
    if goal=='batch':return '仅限名义值','按已知组合列范围','核跳步和有效样本'
    if goal=='peer':return '同板重复，不验证跨板','同板历史范围','新板与新会话'
    if goal=='proxy':return '仅同任务同规模参照','列同规模历史范围','完整配置和事件清单'
    if goal=='body':return '主体有条件查表','同类作业范围，标端口','业务边界、同配独立功率与工作量'
    if goal=='square':return '须另证双态映射','仅列分位和持续时间','同配同步活动、功率和重叠记录'
    if goal=='stage':return '按步串行仅为特例','列计划阶段顺序和跨度范围','计数定义、触发时戳与独立步时'
    if goal.startswith('M0'):return '先核分时误差和前后段稳定性','无锚点只作负荷水平情景','给定启停计划、结算时标及同域标定'
    return '先证切换与相位可迁移','M0 规划情景，另报峰谷范围','另补阶段重置、独立波形和事件'
# Strict donor eligibility must precede any calibration. Do not promote a scale-only peer.
strict_pool={}
strict_rows=[]
for source,sc,ids,goals in cases:
    if 'body' not in goals:continue
    probe=group_miss(leaves(source,sc,'body',0),'user')
    plans={k:request(source,k) for k in ids}
    valid={k for k in ids if all(known(plans[k].get(f,'')) for f in probe)}
    for k in ids:
        cand=strictx[k] if source=='X04' else npeers[k]
        matches=[j for j in cand if j in valid and k in valid and j!=k and all(plans[j][x]==plans[k][x] for x in probe)]
        strict_pool[k]=matches
        strict_rows.append(dict(scenario=sc,run_id=k,match_keys=js(probe),incomplete_keys=js(f for f in probe if not known(plans[k].get(f,''))),
                 other_ids=js(matches),other_n=len(matches),basis='按协议排除同源后逐字段核对，空值不匹配',scope='计划可见性上限，同配置仍须另核标定有效性'))
cost('strict_donors',strict_rows)
if any(strict_pool.values()):
    raise ValueError('发现新的可比同配资料，应另核供数、时钟和独立标定，不能沿用原缺证判读')
for source,sc,ids,goals in cases:
    domain={'S01':'每节点四卡','X04':'四卡导出','S15a':'单板'}[source]
    joint=[set(),set()]
    for goal in goals:
        desc,scale,rep,np_,a,b,fa,fb=forms[goal]
        routes=[0] if goal=='proxy' else [0,1]
        tier='结构对照' if goal=='batch' else ('重复诊断' if goal=='peer' else ('同规模诊断' if goal=='proxy' else '严格条件'))
        keysets={i:leaves(source,sc,goal,i) for i in routes}
        given={k:known_leaves(source,k,goal) for k in ids}
        missing={i:{k:fs-given[k] for k in ids} for i,fs in keysets.items()}
        ok={i:{k for k in ids if not missing[i][k]} for i in routes}
        shared=ok[0]&ok[1] if len(routes)==2 else set()
        for i in routes:
            route=route_ids[i]
            want=keysets[i]
            if tier=='严格条件':joint[i]|=want
            counts=count_req(want)
            user=group_miss(want,'user')
            opts={'range','cap'} if tier=='严格条件' and goal!='stage' else set()
            note,fallback,need=nudge(goal)
            formula=forms[goal][6+i]
            for f in sorted(want|opts):
                name,kind,removed,unit,explain,role=fields[f]
                edges.append(dict(target=desc,scope=sc,route=route,input_key=f,parent_key=goal,definition=name,unit=unit,timing={'user':'计划项','lookup':'查库','condition':'成立条件','cal':'独立标定','optional':'可选'}[kind],
                   required_when=role,derivation=explain,calibration_needed=int(kind=='cal'),raw_user_field=f if kind=='user' else '',
                   missing_effect='不计成本，不改变主判定' if f in opts else '本条件路线不能给定值',fallback=fallback,evidence=evidence_keys(source),
                   source=source,domain=domain,group=removed,kind=kind,revision_id=idxmap(f),formula=formula,n_available=sum(f in given[k] for k in ids),n_total=len(ids),tier=tier))
            unavailable=set()
            for k in ids:
                miss=missing[i][k]
                unavailable|=miss
                ref=by_pair.get(k)
                val=ae=None
                if not miss:
                    if goal=='batch':
                        p=allx[k]
                        val=num(X[k]['global_batch_size']) if i==0 else p['mb']*p['acc']*p['dp']
                        ae=abs(val-num(X[k]['global_batch_size']))
                    elif goal in ('peer','proxy'):
                        val=ref['ratio_W' if i else 'ref_W']
                        ae=ref['ratio_abs_W' if i else 'ref_abs_W']
                feas.append(dict(scenario=sc,source=source,domain=domain,run_id=k,goal=goal,target=desc,scale=scale,tier=tier,route=route,
                       usable=int(k in ok[i]),paired=int(k in shared) if len(routes)==2 else '',missing_fields=js(miss),missing_n=len(miss),
                       missing_user=js(group_miss(miss,'user')),missing_lookup=js(group_miss(miss,'lookup')),missing_calibration=js(group_miss(miss,'cal')),
                       unverified_conditions=js(group_miss(miss,'condition')),available=js(want-miss),value=val,abs_difference=ae,
                       unit='样本/更新' if goal=='batch' else 'W' if goal in ('peer','proxy','body') else '见目标',
                       ref_ids=ref['other_ids'] if goal in ('peer','proxy') else '',target_power_as_input=0))
            # No relaxation when a required field disappears, including when routes use different leaves.
            allgroups=sorted({fields[f][2] for u in keysets.values() for f in u}|{fields[f][2] for f in opts})
            for cut in ['保留全部']+allgroups:
                omit={f for f in want if fields[f][2]==cut}
                post={t:set() if any(fields[f][2]==cut for f in keysets[t]) else ok[t] for t in routes}
                userok=sum(not (group_miss(missing[i][k]|omit,'user')) for k in ids)
                drops.append(dict(scenario=sc,goal=goal,tier=tier,route=route,removed_group=cut,removed_required=js(omit),n_total=len(ids),
                        user_complete_n=userok,usable_n=len(post[i]),joint_n=len(post[0]&post[1]) if 1 in post else '',
                        lost_n=len(ok[i]-post[i]),remaining_user_n=len(user-omit),effect='失去条件结果' if ok[i]-post[i] else '原已缺项' if not ok[i] else '未依赖该组必填项'))
            metric=[r['abs_difference'] for r in feas if r['scenario']==sc and r['goal']==goal and r['route']==route and r['abs_difference'] is not None]
            nm='声明差（样本）' if goal=='batch' else 'MAE W'
            main_metric=(nm+f' {st.mean(metric):.6g}') if metric else '无可核误差'
            decision.append(dict(scenario=sc,domain=domain,scale=scale,route=route,representation=rep,n_total=len(ids),n_usable=len(ok[i]),n_paired=len(shared) if 1 in routes else '',
                user_fields_n=len(user),lookup_n=counts['lookup'],assumptions_n=counts['condition'],calibration_n=counts['cal'],unavailable_n=len(unavailable),
                main_metric=main_metric,stability=note,evidence_level=tier,tradeoff=formula,fallback=fallback,next_evidence=need,evidence='results/cost/availability.csv',
                target=desc,goal=goal,n_parameters=np_,user_fields=js(user),must_n=sum(fields[f][5]=='必填' for f in user),conditional_n=sum(fields[f][5]=='条件必填' for f in user),
                optional=js(opts),lookup_keys=js(group_miss(want,'lookup')),calibration_keys=js(group_miss(want,'cal')),conditions=js(group_miss(want,'condition')),
                unavailable_keys=js(unavailable),n_user_complete=sum(not group_miss(missing[i][k],'user') for k in ids),n_calibration_complete=sum(not group_miss(missing[i][k],'cal') for k in ids)))
    for i,z in enumerate(joint):
        if not z:continue
        us=group_miss(z,'user')
        union.append(dict(scenario=sc,route=route_ids[i],n_user=len(us),user_fields=js(us),n_lookup=len(group_miss(z,'lookup')),lookup=js(group_miss(z,'lookup')),
             n_cal=len(group_miss(z,'cal')),calibration=js(group_miss(z,'cal')),n_conditions=len(group_miss(z,'condition')),conditions=js(group_miss(z,'condition')),
             n_user_counted_repeatedly=sum(r['user_fields_n'] for r in decision if r['scenario']==sc and r['route']==route_ids[i] and r['evidence_level']=='严格条件')))
emit('results/inputs.csv',edges)
emit('results/decisions.csv',decision)
cost('availability',feas)
cost('ablation',drops)
cost('joint_cost',union)
lineage=[]
for r in src:
    idx=r['input_id']
    source_rows={int(q['source_row']) for q in mapping[idx]}
    used={e['input_key'] for e in edges if idx in e['revision_id'].split('|')}
    if idx.startswith(('T08','T09','T10','T11')):status='非本阶段目标，保留原证据'
    elif idx=='T01_stack':status='拆分驱动与两个软件包，历史已知，未来需计划'
    elif r['availability']=='运行后才知':status='禁止直接用于事前，允许其他独立运行标定'
    elif used:status='候选依赖，按方案和场景选取'
    else:status='原目标或其他分支保留，未纳入本次固定规则'
    lineage.append(dict(input_id=idx,target=r['target'],feature=r['feature'],source_key=r['feature_key'],role=r['role'],original_timing=r['availability'],
                        old_rows=js(map(str,source_rows)),old_feature=js(original[i-2]['feature'] for i in source_rows),p07_keys=js(used),treatment=status))
cost('lineage',lineage)
emit('audit/up_cost.csv',[evidence[k] for k in sorted(evidence)])

# Figure data from the decision table, never sums counts across repeated targets.
plotrows=[]
for s,g,label in [('S01','body','S01　主体功率'),('S01','square','S01　双态四参'),('S01','stage','S01　阶段时序'),
                  ('S01','M0_900','S01　刻钟 M0'),('S01','M4_900','S01　刻钟 M4'),('X04','M4_900','X04　刻钟 M4'),
                  ('S15a','peer','S15a　同板复核'),('X04','batch','X04　名义批量')]:
    for tag in route_ids:
        sub=[r for r in decision if r['scenario'].split('-')[0]==s and r['goal']==g and r['route']==tag]
        u,l,c=keys(sub[0],'user_fields_n lookup_n calibration_n')
        assert all(keys(r,'user_fields_n lookup_n calibration_n')==(u,l,c) for r in sub)
        plotrows.append(dict(scenario=label,goal=g,route=tag,user=u,lookup=l,cal=c,usable=sum(r['n_usable'] for r in sub),
                            denominator=sum(r['n_total'] for r in sub),tier=sub[0]['evidence_level'],data='results/decisions.csv'))
emit('figures/F06.csv',plotrows)
def draw():
    from PIL import Image, ImageDraw, ImageFont
    dims=(1900,1350)
    image=Image.new('RGB',dims,'white')
    canvas=ImageDraw.Draw(image)
    navy='#152D42'
    colors=['#24658A','#5A9A94','#C15A2D']
    dim='#496274'
    reg=os.environ.get('STEP3_FONT',r'C:\Windows\Fonts\msyh.ttc')
    bold=os.environ.get('STEP3_FONT_BOLD',r'C:\Windows\Fonts\msyhbd.ttc')
    def label(x,y,s,size=27,color=navy,strong=False,anchor='lm'):
        font=ImageFont.truetype(bold if strong else reg,size)
        canvas.text((x,y),s,font=font,fill=color,anchor=anchor)
    label(70,69,'同一目标下，机理路线还需要哪些输入？',48,strong=True)
    label(1825,68,'P07   /   F06',27,dim,True,'rm')
    label(72,137,'条长表示去重后的字段类型数。两条路线使用相同候选信息，右列单独核算可算记录。',29,dim)
    for j,(title,x) in enumerate([('用户指定',70),('版本与规格查库',335),('独立标定',675)]):
        canvas.rectangle((x,186,x+28,214),fill=colors[j])
        label(x+43,199,title,27)
    label(1825,199,'可算记录 / 同组总数',27,navy,True,'rm')
    w=32
    for g in range(8):
        y=247+112*g
        canvas.rectangle((60,y,1840,y+106),fill=('#F1F6F9' if g%2==0 else '#FAFBFC') if g<6 else '#FEF6EC')
        label(84,y+52,plotrows[2*g]['scenario'],29,navy,True)
        for j in (0,1):
            r=plotrows[2*g+j]
            cy=y+29+j*48
            label(459,cy,r['route'],24,dim,False,'rm')
            xx=489
            for key,col in zip(['user','lookup','cal'],colors):
                n=r[key]
                if not n:continue
                canvas.rectangle((xx,cy-17,xx+n*w-2,cy+17),fill=col)
                label(xx+n*w//2,cy,str(n),22,'white',True,'mm')
                xx+=n*w
            label(1737,cy,f"{r['usable']} / {r['denominator']}",26,navy,True,'mm')
    label(72,1189,'上六组为严格条件，缺少独立同配资料或业务时标。后两组只检查同板重复和批量恒等式。',28,navy,True)
    label(72,1240,'S01 每节点均摊四卡，共 4–64 卡。X04 主层为四卡压缩导出。S15a 单板核心窗，重复调用共享会话。',25,dim)
    label(72,1288,'来源为配置与依赖清单，非逐点功率图。未将空缺填零。分钟与刻钟字段相同，假设条件及可选项另列。',25,dim)
    image.save(O/'figures/F06.png',format='PNG',compress_level=8)
draw()

# Keep calculations grounded in the exported records.
def fetch(group,kind):
    return next(r for r in summary if r['scenario']==group and r['window']==kind)
def vals(group,kind):
    r=fetch(group,kind)
    return f"{r['MAE_W']:.2f} W / {r['MAPE_pct']:.2f}%"
ex=next(r for r in pairs if r['run_id']=='N10742981' and r['window']=='full')
other=[float(whole[k]['mean_W']) for k in ex['other_ids'].split('|')]
s=fetch('S15a','core')
bad=max([r for r in pairs if r['window']=='core'],key=lambda r:r['ref_abs_W'])
usrcomplete=sum(not r['missing_keys'] and r['quality']=='PASS_MAIN' for r in match)
bad_prec=sum(not known(X[k]['precision']) for k in main)
def nd(scope,goal,tag,col):
    return sum(r[col] for r in decision if r['scenario'].startswith(scope) and r['goal']==goal and r['route']==tag)
s1tot=len(whole)
s15tot=len(CORE)
exx=next(r for r in match if r['run_id']=='X04_083')
show=[r for r in decision if r['scenario']=='S01-LoRA' and r['evidence_level']=='严格条件' and not r['goal'].endswith('_60')]
lines=[]
for i in range(0,len(show),2):
    direct,mechanical=show[i:i+2]
    assert direct['goal']==mechanical['goal']
    def columns(r):return ' / '.join(str(r[k]) for k in ('user_fields_n','lookup_n','calibration_n','assumptions_n'))
    lines.append('| '+direct['target']+' | '+columns(direct)+' | '+columns(mechanical)+' |')
rows_md='\n'.join(lines)
md=f"""# P07　事前输入、独立标定与覆盖范围

现有资料只支持条件性简化。微批、累积及数据并行度均有计划时，可少填一个名义总批量。主体瓦数、双态四参、阶段时序和分时曲线均没有足以比较两条路线事前准确度的严格同配样本。不能据此认为训练业务不可预测，也不能把同作业的前段参数当作已知计划。

[场景建议](../results/decisions.csv) · [原生字段与依赖](../results/inputs.csv) · [匹配明细](../results/cost/strict_donors.csv) · [逐作业可算性](../results/cost/availability.csv) · [逐组删除](../results/cost/ablation.csv) · [跨目标去重](../results/cost/joint_cost.csv)

![输入数与可算覆盖](../figures/F06.png)

## 1　同一目标的两条路线

本节比较具备指定边界的业务请求，先问给定字段后能否计算，再问是否可验证。配置库必须来自目标作业外的匹配记录。查库字段须有适用于所测实例的版本与定义。严格条件中把日志里的静态配置当作可由用户事先指定的候选上限，未证实当时确实提前取得。实际结束时刻、目标实测功率、传感器极值、利用率、观测步时及后验谷位均禁入。作业间没有可核实的完整独立标定时，不把同组均值补成库。研究比较采用以下指定路线，不能从这些计数推出最小必要输入。

| S01 目标 | 直接路线的用户 / 查库 / 标定 / 条件 | 机理辅助的用户 / 查库 / 标定 / 条件 |
|---|---:|---:|
{rows_md}

计数按原生字段类型，非表中行数、录入字数或实际独立自由度。S01 扩散用图像分辨率替代序列长度。X04 为核对保存标签，各行多一类用户字段。分钟与刻钟输入集合相同，箱宽由目标给出。共同样本在同域、同尺度、同一记录、同一可见资料内取交集。严格门槛两路线均为 S01 0/{s1tot}、X04 0/{len(main)}，共同误差空缺。X04 主体最基本的用户匹配键也只有 {usrcomplete}/{len(main)} 完整。即使不给任何未核假设设置门槛，仍缺同配置独立标定或各阶段计划。单板重复与名义批量另列，不能加入这个分母。S01 逐作业的来源键取自 Step1 nlr/runs.csv。有些参数只见于论文，未据此填入逐运行的精度和形状。Step2 nlr/metadata.csv 未覆盖 SD-01 的 5 个作业键，仍沿用 Step1 和 Step2 共同保留的 46 次作业，不依不完整元数据另作删样。

- **主体。** 直接取独立同配主体均值。机理辅助取同种原生单位的独立 J / 单位与秒 / 单位之比。须统一完整工作和同一功率域。按工作量核算只是改写信息，不能免去独立标定。
- **双态。** 直接取其他同配记录的高低态功率、周期与占空比。机理辅助仍要独立高低态功率，另需算量 F、显存字节 V、对应精度峰值 C、显存带宽 B、独立算力效率 α、带宽效率 β 和未掩盖等待时长。充分重叠时令计算时长近似 max(F/(αC), V/(βB))。计算与等待互斥且各自对应一态时，二者相加给周期，计算时长占比给 D。额定规格不能确定效率或实测瓦数。未核逐步活动和重叠时仅列关系。
- **阶段。** 此处比较有序串行重复段。直接按计划提供各起点和各长度。按日志步触发的辅助路线以每 K 步、初始偏移、同版本标记和其他运行步时及事件阻塞时间顺推。首事件等待约为 (K−偏移)×步时，此后起点间隔约为 K×步时+阻塞时间。样本触发、异步或其他停顿需要另定时标。按段给长度与按步给规则虽都占两类字段，L 次重复的直接明细可多达 2L 个标量。
- **分时。** M0 在单一占用状态下用一功率、计划起点和长度。M4 用常值与一个可复用周期阶段交替，还需阶段排布、相位和重置依据。每个日历箱按交叠秒积分，结算起点及时区须外给。阶段覆盖不足时只给相对曲线或负荷范围。`n_parameters` 为代表性输出参数个数，阶段两项按每段计。M4 的 10 项为一常值、四个方波量、相位、阶段起点及长度、任务起点及长度。多段另加每段位置与非共享参数。输出参数个数不能替代字段计数。
- **共同依赖。** 若同时准备 7 种目标与表示，S01 每条路线按目标累加为 {union[0]['n_user_counted_repeatedly']} 个用户字段出现次数，合并后各为 {union[0]['n_user']} 类，X04 各为 {union[-1]['n_user']} 类。辅助路线在此方案中把阶段起点和长度换成触发步距与偏移。两路线全部目标的查库类型从 {union[0]['n_lookup']} 到 {union[1]['n_lookup']}，标定类型从 {union[0]['n_cal']} 到 {union[1]['n_cal']}。这是备选方案的资料并集，不要求单次请求同时满足互斥的单态和周期假设。
- **移除。** 依赖图上逐组删除用户项、规格、计数定义、校准或适用条件，不把空值解释为匹配，也不重新选方案。严格路线本已不可算，删除后仍为零，不支持判定任何字段可删。X04 删除精度，主体用户匹配键完整记录从 {usrcomplete} 降至 0。名义批量删除直接声明后可由三项重得，缺任一因子时不能沿该推导计算。同板复刻若删除历史软件版本或独立标定，两条路线均失去相应支持。仅删独立单位时间时，直接查均值仍保留 {s15tot} 次，辅助路线为 0。可选功率上限和情景范围不参与判定。删除规格不能改变不存在的共同误差。
  
## 2　作业间的固定规则互查

[逐对统计](../results/cost/peer_checks.csv) · [逐作业分时](../results/cost/scale_checks.csv) · [汇总](../results/cost/peer_summary.csv) · [软件版本](../results/cost/s15_versions.csv)

同组留一不构成时间前推盲测，参考库可包含晚于本次的记录。S01 保持任务、型号、参与卡数与每节点均摊四卡口径，排除目标作业后对其余作业等权取均值。全程、按各次跨度中央 80%、中央 60% 分别互查，中央比例仅是窗口敏感性。另用全程参考功率不变，只在评分端读目标作业完整共同刻钟与其 15 个均覆盖至少 95% 的有效分钟。尺度内按有效秒加权，再按作业等权。每个绝对相对误差的分母为同箱或同窗实测 W。差值没有因时长截断而改变参考值。

| 任务 | 全程 MAE / MAPE | 中央 80% | 中央 60% | 分钟 | 刻钟 |
|---|---:|---:|---:|---:|---:|
| LoRA，{fetch('S01-LoRA','full')['n']} 次 | {' | '.join(vals('S01-LoRA',w) for w in ('full','inner80','inner60','60','900'))} |
| 扩散，{fetch('S01-SD','full')['n']} 次 | {' | '.join(vals('S01-SD',w) for w in ('full','inner80','inner60','60','900'))} |

共 {fetch('S01','60')['support']} 分钟和 {fetch('S01','900')['support']} 刻钟。LoRA 的全程均值差较小，仍会遗漏短时跌落。扩散 N10742981 的其余同规模作业均值区间为 {min(other):.2f}–{max(other):.2f} W，按其均值 {ex['ref_W']:.2f} W 互查，本次仅 {ex['observed_W']:.2f} W，差 {ex['ref_abs_W']:.2f} W，落在参考区间之外。区间只是历史描述。

S15a 在同板、同任务、同精度、同软件与合成协议的两次其余调用中取参考。W3、W5 用记录迭代，W4 用图像，不用成功更新。共 {s15tot} 次核心窗、{len(specs)} 块板，跨板且同配置、跨会话且同板均无可比参考。功率直接均值与单位能量比单位时间的 MAE 为 {s['MAE_W']:.4f}、{s['ratio_MAE_W']:.4f} W，MAPE 为 {s['MAPE_pct']:.4f}%、{s['ratio_MAPE_pct']:.4f}%。逐调用配对的改善中位数 {s['median_improvement_W']:.3g} W，±1e−5 W 内视作计算持平，改善 / 持平 / 变差为 {s['better']} / {s['tie']} / {s['worse']}。直接路线误差最大的是 {bad['run_id']}，由 {bad['ref_abs_W']:.2f} W 变为 {bad['ratio_abs_W']:.2f} W。平均 J/单位除以平均秒/单位恰为按单位秒数加权的功率，不能把小差别解释为识别了物理效率。

全部 {len(B)} 次 S15a 调用均有驱动、PyTorch 和 Transformers 字段。核心窗中 B200 为 2.7.1+cu128 与 4.55.2，其余为 2.5.1+cu124 与 4.46.3。T4 驱动为 620.70.06，其余核心板 610.57.04。不同板型与软件并非独立变化。历史字段已知、未来具体部署及完整依赖仍待确认。[规格及精度](../results/cost/board_specs.csv)与[来源及快照](../results/cost/board_refs.csv)只对照 Step2 已核记录，未据此推定 S01 或 X04 板型细节，未用目标实测功率上限。来源见 Step2 的 `boards/report.md`。

## 3　配置联动与可填示例

[X04 匹配](../results/cost/x04_match.csv) · [联合分组](../results/cost/x04_joint.csv) · [批量反事实](../results/cost/x04_batch.csv)

X04 主层 {len(main)} 份中 {bad_prec} 份未报训练精度。以模型、方法和卡型三项分组已无另一份同组主层记录。受限层的 {len(X)-len(main)} 份不能冒充重复。H200 保存标签 4 与 20 各有 {sum(X[k]['save']=='4' and X[k]['gpu_type']=='H200' for k in main)}、{sum(X[k]['save']=='20' and X[k]['gpu_type']=='H200' for k in main)} 份，分别覆盖 {len(models['4'])} 和 {len(models['20'])} 种模型，交集 {len(models['4']&models['20'])} 种，前者绑定 8×4、后者 1×32。另有 {sum(not X[k]['save'] and X[k]['gpu_type']=='H200' for k in main)} 份 H200 标签未报，不能当作未保存。DP=1 且等批无跳步时两组名义总批量均为 32，交叉改为 1×4 或 8×32 则变为 4 或 256，不能归因于保存或微批的单独作用。

**简版请求。** 拟按 {exx['model']} 做 {exx['method'].upper().replace('QLORA','QLoRA')}，四张 {exx['sku']}，关心四卡 GPU 在每 15 分钟的用电。现有 X04_083 可作历史参照，未找到独立重复。不能由配置名给未来逐箱电量，只能逐项展示已观测范围或要求给出情景上下界。

**详版请求。** 补入微批 {exx['mb']}、累积 {exx['acc']}、DP={exx['dp']}、TP={exx['tp']}、PP={exx['pp']}、序列长度 {exx['seq']}，可算名义总批量 {exx['derived_gb']}。保存标签 {exx['save']} 不能定位每次阻塞，也不能代替训练精度。还需确认实际精度、模型版本与软件环境，提供计划启动时刻、时区、占用时长、阶段及独立同配功率。若只给定规划场景功率区间 [L,H]，某刻钟占用 s 秒可列 [Ls,Hs]/3,600,000 kWh，范围仅到四卡占用时段。给定结算锚点、阶段功率与时长才能生成相应的定时曲线。若采用周期段，还需独立确定四参、相位、切换与重置。所有这些都不由待测作业后验填回。

## 4　查阅及复算

[修订逐行追踪](../results/cost/lineage.csv)保留 {len(src)} 条候选、修订前 {len(original)} 行及取舍。同一字段在不同目标内可能反复出现。`inputs.csv` 以 scope、parent_key、route、input_key 为键，`availability.csv` 以 run_id、goal、route 查缺口。`decisions.csv` 的 unavailable_n 为该组任一记录缺失的字段类型并集，含未证假设。user_fields_n 包括本场景实际需要的条件项。`usable` 在批量与同板支路分别表示算术成立和留一可执行。代理路线缺第二条时配对数留空。`ablation.csv` 每次移除一组，移除必需项后仍按原要求判缺。`peer_checks.csv` 和 `scale_checks.csv` 的空值为无相应路线、无共同有效箱或不能同比。输入哈希在 [清单](../audit/up_cost.csv)，复核见 [独立抽查](../audit/check_cost.csv)。

从 Step3 目录依次执行 `python -B src/inputs3.py --repo ../.. --out .` 和 `python -B tests/inputs3.py --repo ../.. --out .`。图 F06 的[源表](../figures/F06.csv)取自场景建议表。用 Pillow 和微软雅黑重绘。输入许可及引用沿用上游声明。
"""
(O/'reports').mkdir(parents=True,exist_ok=True)
(O/'reports/inputs.md').write_text(md,encoding='utf-8',newline='\n')
print('P07',len(edges),'dependencies',len(decision),'decisions',len(feas),'record conditions',len(drops),'removals incl. baselines')
