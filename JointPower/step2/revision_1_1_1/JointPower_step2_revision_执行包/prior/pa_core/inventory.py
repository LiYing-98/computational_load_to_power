"""Audit the pinned checkout. python -B inventory.py REPO
Rebuilds JSON evidence alongside this program. Uses the facility sub-audit next to pa_core/.
"""
import ast,csv,json,sys,hashlib,re
from pathlib import Path
if not __debug__:raise ValueError('assertions required')
root=Path(sys.argv[1]).resolve()
p=root/'JointPower/step2'
out=Path(__file__).resolve().parent
site={r['path']:r for r in csv.DictReader((out.parent/'pa_site/site_fields.csv').open(encoding='utf-8-sig'))}
def dump(f,x): (out/f).write_text(json.dumps(x,ensure_ascii=False,indent=1),encoding='utf8')
def flatten(o,path=''):
    if isinstance(o,(list,dict)):
        for k,v in (o.items() if isinstance(o,dict) else enumerate(o)):yield from flatten(v,(path+'.'+str(k)).strip('.'))
    else:yield path,o
def classify(f,k,v):
    if f.startswith('site_'):
        r=site[k]
        assert json.loads(r[f[5]])==v
        return r['status'],r['effective'],r['evidence'],r['probe']
    if f=='precision.json':
        if k in ['version','source']:return '来源说明','精度表版本及来源。实际取词表和别名，不据来源文本自动载入。','bridge.py 35–38',''
        return '专业词表','仓库全局精度词表。必须符合专业工件编码。别名先小写查表，未命中时返回原拼写。','bridge.py 35–38','binding_checks'
    if f=='stress.json':
        if k=='method':return '未参与当前求解','仅登记设计。设置 disabled 也不会关闭上调。','engine.py 60–74','stress'
        if k=='only_above':return '模型边界','须等于 64，统计分组另写有 64。应核对训练档案上界，避免换版本后脱节。','engine.py 63 / profiles.py 44–64','stress'
        return '全局试验值','按 run 取倍率，仅作用于超档借用，缺键时回退 1。基准路径也读取同一文件。','engine.py 60–74','stress_replay'
    if f.startswith('hosts_'):
        ref='hosts.py 22–61 / 78–127'
        if k in ('version','source','formal'):return '接口边界','当前限定 JP2-host-1 合成规划。','hosts.py 24–26',''
        if k=='scenario':return '来源说明','场景标签未用于交叉验证，绑定以业务版本与硬件事实为准。',ref,'wrong_scenario_label'
        if k in ('states_source','inference.source','residual.difference','training.basis','hardware_source','limit_basis'):return '来源说明','需记录依据。更换数值后原说明可能不再适用，不能代替数值校验。',ref,''
        if k in ('power_profile_id','platform','cpu_model','hardware_id','cooling'):return '绑定一致性','绑定主机身份或平台。单改标签不会自动选择新功率表、冷源或 CPU 参数。',ref,'cpu_name_only' if k=='cpu_model' else ''
        if k in ('gpu_model','cards','business_version','sockets_placeholder'):return '绑定一致性','须与库存及业务版本一致。GPU 型号还需与推理硬件档案一致。',ref,''
        if k=='limit_W':return '可配置','实际限值按统一标量填写。显式 null 回退至额定功率，省略键被拒绝。','hosts.py 27–44 / schema.py 65–69','null_cap / missing_cap_key / cap_650'
        if k=='gpu_tdp_W':return '条件生效','用于训练迁移和实际限值未知时的限功。推理参考档案的额定特征独立。','hosts.py 38–40 / train.py 138–206','gpu_tdp_900 / actual_tdp'
        if k.startswith('cpu_tdps_W.'):return '条件生效','目标 CPU 的额定功率列表。ratio 按总和迁移，keep 沿用原值。与插槽数核对。',ref,'cpu_ratio_2x300 / cpu_keep_2x300'
        if k.startswith('states_W.'):return '条件生效','idle、standby、off 按整机。bare、inactive 按活动机相应槽位。须命中该状态。','engine.py 23–36',k.split('.')[-1]+'_plus_10'
        if k.startswith('inference.'):return '可配置','推理每台运行主机计一次。R_W 还会作为训练每台主机的 Rp_W，改动同时影响两池。','engine.py 33–35 / hosts.py 80–106','C_W_plus_50' if k.endswith('C_W') else 'R_W_plus_100'
        if k=='residual.donor':return '年度路径受限','只允许 inference，训练没有独立 Rp 输入。','hosts.py 48–50,86–98','unsupported_Rp_mode'
        if k=='training.template':return '年度路径受限','年度只接缺类别的 B0+C0；SD/LoRA 不能在此快速路径年算。','engine.py 70 / hosts.py 143–176','unsupported_trained_template'
        if k in ('training.cpu_policy','training.gpu_policy'):return '可配置','两者分别可选 keep、ratio，作用于训练功率。',ref,'cpu_keep_2x300' if 'cpu' in k else 'gpu_keep'
        if k.startswith('training.source_'):return '条件生效','训练源平台额定值，ratio 用作分母。keep 仍要求提供。源 CPU 约定两路。','hosts.py 54–61 / train.py 128–172','cpu_source_2x400' if 'cpu' in k else 'gpu_source_800'
        raise KeyError((f,k))
    if k in ('business_version','layout_version','scenario_id'):return '绑定一致性','对应续7场景，不能手改后覆写排程。','bridge.py 39–51',''
    if k in ('site','hardware'):return '可配置','相对于情景文件目录的独立站点或主机配置文件。','bridge.py 39–45','C_original'
    if k in ('version','basis'):return '来源说明','版本或工程口径。配置变更时需要独立记录。','bridge.py 59–62 / profiles.py 66–81',''
    if k in ('source','sha256'):return '来源校验有限','校验引用文件摘要，未逐一验证手工改写后的特征与原行相符。','bridge.py 49 / profiles.py 74–78','profile_change'
    if k.startswith('groups.'):
        if k.endswith(('.L','.B')):return '可配置','组级显式选择。输入是否满足、权重是否存在分别判断。','bridge.py 51–61 / profiles.py 15–27','group_explicit / levels_L0_B0'
        if k.endswith('.profile'):return '可配置','选择配置内档案，共用同一档案的组将同步变化。','bridge.py 51–61','override_feature'
        return '绑定一致性','需与上游推理组身份及共池模式一致。','bridge.py 53–55 / profiles.py 6–12','binding_conflict_control'
    if k.startswith('profiles.'):
        if k.endswith('.gpu_profile_id'):return '专业档案','匹配专业档案以提供静态特征。与物理单卡限值分开核对。','catalog.py 66–80 / features.py 610–632','actual_tdp'
        if k.endswith('.cards'):return '绑定一致性','每个实例的卡数。与业务分配一致。','bridge.py 57 / gpu.py 62–97',''
        if '.features.' in k:
            if k.endswith('weight_precision'):return '年度路径受限','年度提前要求显式精度，即使原专业模型可以经授权从版本档案推导。','bridge.py 58 / catalog.py 105–155','Qwen_auto_precision'
            return '条件生效','按所选 L/B 的特征投影和派生依赖读取，不能从单次功率不变判断被忽略。手工覆盖需单列来源。','bridge.py 56–61 / profiles.py 15–26','override_feature' if k.endswith('max_num_seqs')else 'source_originals'
    raise KeyError((f,k))
reg=[]
for f in sorted((p/'configs').glob('*.json')):
    for k,v in flatten(json.loads(f.read_bytes())):
        state,rule,ref,test=classify(f.name,k,v)
        reg.append(dict(file=f.name,path=k,value=v,state=state,rule=rule,ref=ref,evidence=test))
assert len(reg)==763 and len(set((i['file'],i['path'])for i in reg))==763
dump('fields.json',reg)
def inspect_file(f,role):
    raw=f.read_bytes();tree=ast.parse(raw)
    scopes=[]
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr in ('get','setdefault')and len(node.args)>1:
            scopes.append((node.lineno,'fallback',ast.unparse(node)[:190]))
        elif isinstance(node,ast.IfExp):scopes.append((node.lineno,'condition',ast.unparse(node)[:190]))
        elif isinstance(node,ast.Constant) and type(node.value) in (int,float) and node.value not in (0,1):
            scopes.append((node.lineno,'numeric',repr(node.value)))
        elif isinstance(node,ast.Constant) and type(node.value)==str and len(node.value)<135 and re.search(r'(?i)synthetic|trial_default|2026|B200|H100|pending_training|P0399|P001[06]|C_winter|^B0$|^B3$|^A$|^DX$|^fixed$|^scenario$|^inference$|^(?:site|hosts)_[A-D]|engineering_estimate|^ratio$|^keep$',node.value):
            scopes.append((node.lineno,'marker',node.value))
    return dict(file=f.relative_to(root).as_posix(),role=role,sha256=hashlib.sha256(raw).hexdigest(),lines=len(raw.splitlines()),review_candidates=sorted(scopes))
scan=[]
for f in sorted(p.rglob('*.py')):
    path=f.relative_to(p).as_posix()
    group=('年度入口与运行' if path.startswith('src/')or path in ('__init__.py','run.py') else '生成模板' if path in ('configs/build.py','tests/plant_specs.py') else '实验、核验、报告与封装')
    scan.append(inspect_file(f,group))
for folder in ['JointPower/step1/revision_1_3_2/src','External/Cooling/step2/revision_3/src','External/IT/step1','External/PSD/step1','External/Auxiliary/step1','step8/revision','step8/revision_2','step8/scripts','step8_exp_1_2/revision_2','step8_exp_1_2/scripts','Training/step7/revision/prototype']:
    for f in sorted((root/folder).glob('*.py')):scan.append(inspect_file(f,'相关专业实现和依赖，含非年度分支'))
scan.append(inspect_file(root/'step3/scripts/reconstruct_planned_workload.py','规划特征来源依赖'))
dump('sources.json',scan)
print('configuration entries',len(reg),'Step2 Python files',len(list(p.rglob('*.py'))),'plus dependency files',len(scan)-len(list(p.rglob('*.py'))))

