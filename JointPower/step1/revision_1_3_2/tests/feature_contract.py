"""Export the operative rule graph, source dictionary and pure-function equivalence checks."""
import ast
import csv
import json
from pathlib import Path
import numpy as np
from ..src import features as f
from ..src.catalog import MANIFESTS, SOURCES, proof, registry, EXPERT_BASIS, raw
from ..src.schema import save

AUX = [
('features','直接给定向量','规范字段字典','可给部分或全部，按 rules.csv 规定的口径，禁用功率标签'),
('reuse','已核对的部署事实','规范字段字典','来自主机登记和单实例占用，限 1、6，与明示值检查一致'),
('cards','单实例卡数','张','正整数，按分配而非整机或机群'),
('gpu_profile_id','参考 GPU 型谱','版本键','指定型号并精确选键，额定功率不可回填实物限值'),
('L / B','层选择','枚举','可分别查询，实际预测必须同时明确指定，无自动降级'),
('context.model_profile.model_id','模型标识','模型库完整名称','与 config_revision 联合唯一，不以简称或参数量猜测'),
('context.model_profile.config_revision','配置修订','修订键','与快照一致，受限不补结构'),
('context.model_profile.adopt_benchmark','采用档案基准','布尔','默认关闭，显式开启时须说明依据，仅映射 2、3、7、16'),
('context.model_profile.basis','基准映射依据','文本','采用档案基准时必填，说明同版本与部署一致性'),
('context.planned_lengths','事前基础请求长度','token 列表','非空正整数序列，保留原有重复值，不接收历史输出长度'),
('context.length_summary_basis','摘要可比性','类别','exact 为同总体精确值；approximate 或 different_population 需补充同口径资料'),
('context.repeat_count','统一重复次数','次','正整数，未指定按列表一次计量，只放大总量'),
('context.length_unit','长度单位','token','仅 token，可省略即规范单位'),
('context.std_ddof','总体标准差自由度修正','0','规范统计为总体，无从确认者不能当作总体填写'),
('context.units','逐字段单位声明','字典','若声明须逐项等于 rules.csv 的规范单位，错误单位拒绝'),
('context.scope','资料范围','instance','单实例，按同一部署逐一解析'),
('context.as_of','资料形成时点','ISO 8601','若声明须带时区，与 prediction_time 成对且不得晚于后者'),
('context.prediction_time','预测时点','ISO 8601','与 as_of 成对，未声明时仅沿用事前资料约定，不能核实时间'),
('context.deployment_dtype.kv-cache-dtype','缓存精度','枚举','第一顺位，指定部署记录中缺该键按 auto'),
('context.deployment_dtype.dtype','运行精度','枚举','第二顺位，auto 再读精确版本配置，不按权重位数推算'),
('context.static_deployment','受信部署原件','文件名','仅接收冻结清单中匹配型号与模型的文件，解析两个精度标量'),
('context.model_type','具体模型类型','类别','档案或上游已核定资料，区别于架构大类'),
('context.moe_intermediate_size','专家中间层宽度','维','MoE 需正整数，纯 Dense 无此要求'),
('context.active_expert_count','每 token 激活专家数','个','MoE 需正整数，不可由 FLOP 反推'),
('context.shared_absence_basis','无共享专家贡献依据','证据键','仅认可与 qwen3_moe 对应的 '+EXPERT_BASIS),
('auxiliary.weight_precision','权重解析依据','只读对象','保留 F3 原始类别、用于比对的格式、F8 期望值、F14 型谱键及 F1/3/7/8/9/14 来源'),
('auxiliary.kv_bytes','KV 元素字节','字节/元素','内部结果，映射 1、2 或 4，不接受手填'),
('auxiliary.length_stats','列表统计','统计对象','总体口径，基础条数与统一重复后的总量分开'),
('auxiliary.physics_derived','七列独立生成','布尔','核对全部条件后由 compact_physics 生成，与外部提供分开标记'),
('auxiliary.physics_provided','外部七列','布尔','明确提供全部七列，与专业校验是否通过分开记录'),
]


def _csv(p,items):
    with p.open('w',encoding='utf-8-sig',newline='') as h:
        w=csv.DictWriter(h,fieldnames=list(items[0]))
        w.writeheader()
        w.writerows(items)


def _equivalence():
    # Isolate the pinned pure function, not its dataset/tokenizer imports or main.
    path='step3/scripts/reconstruct_planned_workload.py'
    digest='16a6dae4a307770b2f7a8c54bd454567ee4781592fac727f41c5ae9ade5df4c8'
    code=f.ref.verified(f.ROOT/path,digest)
    fn,=[n for n in ast.parse(code).body if isinstance(n,ast.FunctionDef) and n.name=='aggregate_planned_lengths']
    scope={'np':np}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),path,'exec'),scope)
    tests=[]
    for lengths in ([100,300],[27],[128,128,128],[100,100,300],[9,23,57,24,32,1,128,128]):
        for repeat in (1,3,7):
            ref=scope[fn.name](lengths,repeat)
            got=f.aggregate_lengths(lengths,repeat)
            if any(got[k]!=v for k,v in ref.items()):
                raise ValueError('Step3 aggregate_planned_lengths mismatch')
            tests.append(dict(lengths=lengths,repeat_count=repeat,reference=ref,actual=got,matched=True))
    return dict(source=path,sha256=digest,symbol=fn.name,line=fn.lineno,tests=tests)


def _row(i,k):
    if i==64:
        return dict(id=i,key=k,name_zh='实际执行比例',unit='fraction',route='运行时',
            depends='rho_online_exec|rho_batch_exec',condition='统一单位后在闭区间 [0,1]，B0 同样校验',
            alternative='显式百分数或小数比例',formula='rho_online_exec + rho_batch_exec',
            origin='src/schema.py ratio',missing='无有效执行量不得调用',structural_na='无')
    spec=f.DICT[k]
    origin='step8/scripts/master.py build_master'
    parents=[f.F[j] for j in f.DAG.get(i,())]
    route='业务与设备原始资料'
    if i in f.HW:
        route='指定参考型谱'
        parents+=['gpu_profile_id']
        origin='step8 snapshot gpu_specs'
    elif i in f.STRUCT:
        route='规范结构或精确版本'
        origin='step8 snapshot architecture + model_field_mapping'
        parents=['context.model_profile（查询时）']
    elif i in range(47,54):
        route='摘要或事前明细'
        parents=['context.planned_lengths（列表时）']
        origin='step3/scripts/reconstruct_planned_workload.py aggregate_planned_lengths'
    elif i in f.ARCH:
        route='条件派生'
        origin='step8/scripts/features.py derive_static'
        if i in (41,42,43):
            parents+=['混合块改用注意力类型与已核定的模型类型']
        if i==39:
            parents+=['非 GQA 分支仅以注意力类型判定']
    elif i in f.ARITH:
        route='确定性推导'
        if i==54:
            parents+=['或长度平方和与总条数']
    elif i>=57:
        route='条件派生'
        origin='step8/scripts/features.py compact_physics'
        parents+=['auxiliary.kv_bytes','MoE 另需专家宽度、激活数及无共享贡献依据']
    # The original Step8 formulas remain unmodified in fields64.csv.
    formula=spec['formula']
    if i==8:
        origin='JointPower src/features.py precision_name + BITS'
        formula=f.JOINT_FORMULA[i]
    if i==14:
        origin='JointPower src/catalog.py PEAK_KEYS + Step8 snapshot gpu_specs'
        formula=f.JOINT_FORMULA[i]
    return dict(id=i,key=k,name_zh=f.NAMES[i],unit=spec['canonical_unit'],route=route,
        depends='|'.join(parents),condition=f.condition(i),alternative=f.alternative(i),
        formula=formula,origin=origin,missing=spec['unknown_rule'],structural_na=spec['structural_na_rule'])


def export(out):
    c=Path(out)/'contracts'
    c.mkdir(parents=True,exist_ok=True)
    _csv(c/'rules.csv',[_row(i,k) for i,k in {**f.F,64:'rho_request'}.items()])
    _csv(c/'auxiliary.csv',[dict(key=k,name_zh=n,unit=u,condition=d) for k,n,u,d in AUX])
    profiles,_=registry()
    _csv(c/'architecture_index.csv',[dict(model_id=m,config_revision=r,status=row['config_status'],
        config_sha256=row['config_sha256'] if row['config_status']=='available' else '')
        for (m,r),row in sorted(profiles.items())])
    save(c/'rule_sources.json',dict(rule_version=f.RULE_VERSION,manifests=MANIFESTS,
        precision=dict(bits=f.BITS,aliases=f.ALIASES,peak_keys=f.PEAK_KEYS),
        DAG={f.F[k]:[f.F[i] for i in v] for k,v in f.DAG.items()},order=[f.F[k] for k in f.ORDER],
        contracts=dict(reference=f.ref.CONTRACT_SHA,ratio=raw.PROTOCOL,lock=raw.LOCK),
        evidence=[proof(SOURCES[k]) for k in ('gpu_specs','architecture','model_field_mapping',EXPERT_BASIS)]))
    save(Path(out)/'evidence/sources/step3_equivalence.json',_equivalence())
    (c/'rulebook.md').write_text(RULEBOOK,encoding='utf8')


RULEBOOK="""# 单实例参数解析规则

按 rules.csv 的单位提供规范键，辅助信息见 auxiliary.csv。每条实际回执的 values 是生效的唯一静态向量，ledger 保存原始候选值、数据来源、直接依赖、公式、单位和采用状态。模型用到的列按 matrices.json 的有序子集投影。物理信息只复用同一部署的卡型和单实例卡数，不把实设上限写成模型的标称功率。动态需求在执行段内独立校验。

## 权重口径

静态规则采用 JP1.3.2/static.3。fields64.csv 保存冻结的专业契约。rules.csv、rule_sources.json 与 [精度说明](precision132.md) 记录本轮联合层对 F8、F14 的细化要求。依次核对权重精度 F3 和位数 F8、推导总字节 F9，并按型号与已核实的权重格式查询同口径 F14。FP32 可直接取得 32 位，现有 H100、B200 参考型谱均缺对应峰值。既不能用其他 32 位类别的依据，也不能把 16 位峰值套给 FP32。仅缺 F14 时，补充相同口径的值或在核实未知、契约允许时显式填 null。F3 原始类别保留到模型输入。部署计算精度和 KV 缓存精度依次按各自的资料核定。

## 选层与补录

available_pairs 仅反映静态条件。levels 逐层列出缺失的专业键 missing、校验原因 issue、L4 适用条件 blockers。combinations 对两侧缺项求并集，missing_inputs 回溯至可供的原始资料。选定层时顶层 missing_inputs 只列所选组合需要的原始补项。all_missing_inputs 列出所有候选层，levels 列标记各自的受影响范围。同一档案可同时补齐数项，直接填写与按档案获取是二选一。硬件资料不完整时可由显式型谱键代替 direct_fields 列出的剩余字段。无适用的 GQA 结构不能靠补一个 KV 字段开启 L4。权重就绪、比例有效、可限功及整站完整性须分别由实调和整站回执确认。

## 可信原件与派生

1. 仅使用冻结契约、带摘要的 Step8 清单、结构档案、型号表、配置、部署和方法证据。architecture_index.csv 列出版本与访问状态。精确模型及修订号缺一不可。受限或未知档案不补结构，可手填可信规范值。模型档案默认只提供结构和对应辅助字段。只有显式采用并写明依据时才复用基准大类、权重精度、总量和激活量。原始键、值和转换说明见 auxiliary.model_profile.raw_fields。禁止从模型名解析参数量。
2. 先核验显式输入及适用范围，再查档、取得统一重复前的请求分布。rule_sources.json 记录静态依赖图，拓扑排序检查循环。每个确定性节点在所有父项已知后求值。专业结构与物理函数按此后序计算。结构性零、已知普通零、明确未知、未给键分别保留。资料相互冲突时返回包含候选值的错误，不能借优先级消除矛盾。相等冗余只记一次，保留第一份输入精度和后续复核记录。
3. derive_static 按注意力变体区分分组查询与 MLA、混合编码，未知注意力不可填零。已核定 nemotron_h 保留原始层数空缺，先算纯 Transformer 构成不适用，再把两种层数编码为零。合法的外部混合编码保留为外部，不推定原始模型类型。head_dim 和最大上下文来自规范档案，不用隐藏宽度除头数或部署服务上限替代。
4. 请求明细基于 NumPy linear 分位数及总体标准差。统一重复不改变分位数。总长和平方和采用整数累积。独立检验从固定摘要的 Step3 文件只取纯聚合函数，对 15 组列表及次数比较，见 evidence/sources/step3_equivalence.json。摘要回算二阶矩并核对范围、方差上界、中位数必要条件和精确端点分位。通过这些必要条件不能证明原分布或唯一性。B5 独立走 standard.validate，允许显式未知的项目仍须提供键。
5. KV 按部署缓存精度、运行精度、原配置 torch_dtype 或嵌套 text_config.torch_dtype 顺序解析。仅明确部署默认语义下允许 auto。前两级支持 fp8、fp8_e4m3、fp8_e5m2 为 1 字节，half、float16、bfloat16 为 2 字节，float32 为 4 字节。最后一级仅认可 bfloat16、float16。显式不支持值不向下回落。空部署资料不能由权重位数推断。仅从白名单部署原件读取两个标量，不执行模型配置和远程代码。
6. L4 所有列共享 compact_physics 的适用条件，rules.csv 列举完整函数入口，具体公式见 formula。MoE 目前只核定 qwen3_moe 的 frozen transformers 4.57.1 Qwen3MoeSparseMoeBlock，路由 top-k 后按选中专家累加，无额外共享分支。缺少共享字段本身不构成证据。Dense 不要求专家资料。辅助信息不足而已直接提供完整向量时须通过原专业校验，不能宣称完成七列独立重建。已知 KV 精度时逐一核对外部 KV 字节。已核准路由专家结构时校核外部 MLP 预填充值。两项独立一致性检查仅复核已给值，不生成缺列，遵循派生量 rtol=1e−10、atol=1e−12。结构尚待核定时暂缓提示条件性辅助资料。

## 边界

事前资料默认按规范单位与单实例语义提供。若额外声明时点，资料时点和预测时点须成对，可比较并符合前后关系。未提供来源时点的历史输入仅能检查内容一致性，无法证明真实资料形成时点。型号近似、未核定的功率和现场精度均不在静态选择范围。对冲突请纠正原始资料并重新解析，禁止将缺失值批量改为 null。
"""


