"""python -B site_ledger.py /path/to/repository creates site_fields.csv next to script."""
import csv,json,sys
from pathlib import Path
root=Path(sys.argv[1]).resolve()/'JointPower/step2/configs'
here=Path(__file__).parent
checks=json.loads((here/'site_checks.json').read_bytes())['tests']
def flatten(x,p=''):
    if type(x) in (list,dict):
        for k,v in (x.items() if type(x)==dict else enumerate(x)):
            yield from flatten(v,(p+'.'+str(k)).lstrip('.'))
    else: yield p,json.dumps(x,ensure_ascii=False)
data=[dict(flatten(json.loads((root/f'site_{c}.json').read_bytes()))) for c in 'ABCD']
assert len(data[0])==110 and all(d.keys()==data[0].keys() for d in data)
def rule(k):
    if k in ('site_id','facility_id','layout_version','n_cards','n_hosts','thermal_id','spec.case_id','spec.site_id'):return '绑定一致性','实装量和身份必须对应上游业务与热模型。','bridge.py:39-50；facility.py:118-125'
    if k in ('evidence','spec.evidence','spec.parameter_role','spec.template_note'):return '来源说明','用于说明参数来源和适用口径，不直接计算功率。','facility.py:118-128；settings21.py:185-200'
    if k in ('formal','spec.formal','spec.it_boundary','conditioned_zones','spec.room.it_heat_fraction'):return '模型边界','单区、IT 交流输入、全部 IT 转为区内热量，仅研究情景。','facility.py:118-129；settings21.py:190-193'
    if k in ('timezone','spec.timezone'):return '接口边界','当前 ISO 时间显式要求 +08:00，与业务端统一。','facility.py:108-122；plant.py:59-62'
    if k=='legacy':return '兼容分支','旧版样例映射标记，非通用情景参数。','facility.py:136-148'
    if k in ('eta_IT','eta_nonIT'):return '可配置','显式送入双支路供电损耗计算，专业函数默认值被实际参数覆盖。','facility.py:126-127,206-212；psd.py:38-61'
    if k=='aux_kW':return '可配置','固定辅助功率可改，且须覆盖照明和其他显热。原辅助模块面积法未接至该入口。','facility.py:130-132,204；auxiliary.py:37-50'
    if k.startswith('initial.'):return '可配置','四项共同决定首次热态；恢复时读断点。无初态时不自动冷启动。','facility.py:136-148,197-202；engine.py:109'
    if k.startswith('plan.groups.'):
        if k.endswith('.id'):return '绑定一致性','物理组标识须唯一。','external.py:165-169'
        return '可配置','按数量及型号目录计入，也可同时去除型号并改填单台瓦数，或整组功率。','external.py:165-217,220-260'
    if k in ('spec.control.initial_C','spec.control.q_initial'):return '校验后被覆盖','配置通过范围校验。JP2 实际初态由顶层 initial 给定，二者冲突未拒绝。','settings21.py:254-257；facility.py:136-148,197-202'
    if k=='spec.control_mode':return '年度未接入','年度动作恒为空，实际标签 A。标签本身不能替代限电、设温、可用冷量动作，也不同于设备切换策略。','bridge.py:71；engine.py:40,91；cooling21.py:256-258,290-300'
    if k=='spec.weather_source':return '年度固定来源','改字段不会切换气象，实际锁定 2026 合成逐时数据及 SHA-256。','plant.py:13-15,32-51,62-84；engine.py:65'
    if k=='spec.start':return '业务起点覆盖','读取时校验时间格式，实际取业务报告起点，建议检查冲突。','plant.py:25；engine.py:109；facility.py:128'
    if k in ('spec.control.hold_s','spec.control.recovery_tol_K','spec.control.recovery_tol_kWe'):return '未参与当前求解','原控制模板携带，当前 JP2 所接专业求解未读取，修改会改变配置身份。','settings21.py:226,244-257；cooling21.py:248-364'
    if k=='spec.control.refine_dt_s':return '仅校验','仅校验不超稳定步长，主路径实际步长为 dt_s。','settings21.py:245-251；cooling21.py:305-364'
    if k=='spec.initial_preference':return '条件生效','冷启动双冷源均不足且试算同量时的偏好，与实际 initial.mode 有别。','settings21.py:227-228；cooling21.py:63-69'
    if k.startswith('spec.control.scenario_band_C.'):return '评价参数','判定室温越带，非直接改目标温度。','settings21.py:252；cooling21.py:305-364'
    if k.startswith('spec.control.'):return '可配置','恢复时间、爬坡限制、实际控制步长、常规目标温度由原求解器读取。','settings21.py:244-253；cooling21.py:135-150,290-350'
    if k.startswith('spec.room.'):return '可配置','几何、传热、渗透、日照、内热与热容量输入。显式有效体积、暴露面积不会随尺寸自动同比重算，需校验。','settings21.py:259-281；facility.py:130-132'
    if k.startswith('spec.mass.'):return '条件生效','C0 为空气，C1 使用 k_C，C2 使用 components，三者互斥。','settings21.py:281-294'
    if k in ('spec.dx.auxiliary_included','spec.dx.part_load_factor','spec.dx.kind','spec.fc.kind','spec.fc.parameter_source'):return '模型边界','原专业算法要求的 DX 净显热且含辅机、PLF=1，以及干式间接自然冷却物理参数口径。','settings21.py:67-71,312-314,341-344'
    if k=='spec.dx.cop_min_outdoor_C':return '可覆盖默认值','显式优先，省略读取 compatibility.json 的 15℃。不等同于可运行室外温度下限。','settings21.py:304-306,348-349'
    if k=='spec.dx.n_enabled':return '容量校验','启用台数限制可用冷量上限；不自动重算 available_cooling_kW。','settings21.py:318-321'
    if k.startswith('spec.dx.'):return '条件生效','额定冷量、电功率和温差计算 DX 性能，室内外温域及可用能力限制运行。','settings21.py:296-332'
    if k.startswith('spec.fc.'):return '条件生效','FC 启用及工况满足时使用。总风量与台数乘单机风量同时提供时校验一致。','settings21.py:67-108,146-180,333-346'
    if k=='spec.shared_capacity_kWth':return '可配置','共享冷量热功率限制。','settings21.py:296-297；cooling21.py:27-32'
    if k=='strategy':return '可配置','顶层 fixed 或 capacity 切换策略。','facility.py:128；settings21.py:186-190；cooling21.py:42-55'
    if k.endswith('.cap_reentry_fraction'):return '可覆盖默认值','按生效策略读取，省略时兼容默认 0.005，用于自然冷却复入。','settings21.py:217-225'
    if k.startswith('spec.strategies.'):return '条件生效','按顶层切换策略取温度门槛、迟滞宽度和进入温差裕量。','settings21.py:204-229；cooling21.py:42-55'
    raise KeyError(k)
with (here/'site_fields.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow('path A B C D status effective evidence probe'.split())
    for k in data[0]:
        probe={'initial.Q_prev_kW':'initial_Q','strategy':'mild_capacity','spec.dx.p_rated_per_unit_kW':'warm_dx_power'}.get(k,k if k in checks else '')
        w.writerow([k,*[d[k]for d in data],*rule(k),probe])
