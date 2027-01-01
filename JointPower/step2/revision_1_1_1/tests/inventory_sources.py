"""Versioned census of the checked production surface. Do not update the lock at verification."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
from pathlib import Path
import ast,json,hashlib,collections,re,sys,gzip
N=Path(__file__).resolve().parents[1]; R=N.parent.parent.parent
A=N/'audit/inventory'; K=N/'JointPower_step2_revision_执行包'
def need(ok,msg):
    if not ok:raise ValueError(msg)
def read(f):return json.loads(f.read_bytes())
def sha(f):
    with f.open('rb') as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def save(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    stable111.save_text(p,json.dumps(data,indent=1,ensure_ascii=False,allow_nan=False),encoding='utf8')
def runtime(base):
    return [base/name for name in ('__init__.py','run.py','migrate.py')]+sorted((base/'src').rglob('*.py'))
def pythonfiles(base):
    for p in base.iterdir():
        if p.name in ('local','__pycache__','results','audit','logs','.git'):continue
        if p.suffix=='.py':yield p
        elif p.is_dir():yield from (s for s in p.rglob('*.py') if '__pycache__' not in s.parts)
def parse(path):
    root=ast.parse(path.read_bytes())
    lines=[];defs=[];references=[]
    signature={}
    for node in ast.walk(root):
        hint=None
        if isinstance(node,ast.FunctionDef):
            defs.append(node.name)
            args=node.args
            if node.name in ('inspect_inputs','resolve_bindings','resume_annual','simulate_annual','query_window') or (node.name=='migrate' and path.name=='migrate.py'):
                allargs=[*args.posonlyargs,*args.args,*args.kwonlyargs]
                used={x.id for x in ast.walk(node) if isinstance(x,ast.Name) and isinstance(x.ctx,ast.Load)}
                for k in allargs:need(k.arg in used,'unused runtime parameter '+k.arg)
                signature[node.name]=[k.arg for k in allargs]
            for value in args.defaults+args.kw_defaults:
                if value is not None:lines.append((value.lineno,'default '+node.name,ast.unparse(value)[:160]))
        if isinstance(node,ast.Call):
            if isinstance(node.func,ast.Attribute):
                if node.func.attr in ('get','setdefault') and len(node.args)>=2:hint='fallback'
                if node.func.attr in ('add_argument','getenv','read_json','read_parquet','glob','dependencies','read'):hint='registration'
        if isinstance(node,(ast.Assign,ast.AnnAssign)) and node.col_offset==0:hint='module constant or alias'
        if isinstance(node,ast.BoolOp) and isinstance(node.op,ast.Or):hint='truth fallback or logical test'
        if isinstance(node,ast.IfExp):hint='condition'
        if isinstance(node,ast.Constant):
            v=node.value
            if isinstance(v,str):
                if v in ('hold_s','recovery_tol_K','recovery_tol_kWe') or any(v.endswith('.'+k) for k in ('hold_s','recovery_tol_K','recovery_tol_kWe')):
                    references.append((node.lineno,v))
                if len(v)<160 and re.search(r'(?i)synthetic|planning|2026-|B200|H100|pending_|P0399|P001[06]|^B[0-5]$|^L[0-4]A?$|^A$|^DX$|^fixed$|^scenario$|ratio|^keep$|\\.json$|^JP|power_key|^artifact$|^annual|^stress',v):
                    hint='route or strategy'
            elif type(v) in (int,float) and v not in (0,1):hint='number'
        if hint: lines.append((node.lineno,hint,ast.unparse(node)[:160]))
    return dict(candidates=sorted(lines),definitions=defs,api=signature,retired=references)
PURPOSE={
    'telemetry.py':'按检查点、进程和部署组实际执行量验证调用计数、计时承诺与缺失边界',
    'recovery.py':'核查断点链、字节区段、末态重算、原子提交和封存身份',
    'paramledger.py':'逐消费者核对来源、采用值、互斥分支和模型投影，非采用字段保留原值',
    '__init__.py':'五个入口按需导入新版模块，外部模型身份不随加载顺序改变',
    'run.py':'参数解析及进程线程数。CLI 选项进入对应函数，不接入设备物理常数',
    'migrate.py':'单次转换旧模板及字段来源，独立审核迁移策略，不进入年度计算路径',
    'bridge.py':'关联业务身份、显式主机/站点、分组选型和档案版本。源文件和摘要固定为输入契约',
    'business.py':'续7协议窗口和整小时时钟、紧凑槽位编码、状态枚举、模型路径和余卡映射',
    'hosts.py':'同质限值、TDP、状态、训练迁移、特征投影和显式压力设计。上界读取训练表',
    'profiles.py':'专业 L/B 端点与逐卡计量、超档压力和统计分组。W·s 到 kWh 除以 3600000',
    'plant.py':'气象锁定、整时映射、状态初值和续4调用。策略由档案选，动作仅支持 A',
    'guard.py':'身份、试验隔离、已采用参数出处、静态及增量完整性约束',
    'engine.py':'按事件积分，小时天气、900秒窗口、自动检查点与单位换算；无外部动作请求',
    'windows.py':'时间粒度与单位换算，分项及窗口核算',
    'partial.py':'各类有效前缀、已知子项、首缺原因和完整秒合并',
    'trace.py':'按运行身份校验、时间与槽位筛选、原始分段追溯'
}
def snapshot(base):
    detail={}
    for p in runtime(base):
        need(p.name in PURPOSE,'new runtime module: register purpose '+p.name)
        record=parse(p)
        detail[p.relative_to(base).as_posix()]=dict(sha256=sha(p),policy=PURPOSE[p.name],**record)
    return detail
def census():
    records=read(K/'prior/pa_core/sources.json')
    history={r['file']:r for r in records}
    need(len(history)==89 and sum(k.startswith('JointPower/step2/') for k in history)==49,'historical source census')
    paths=set(history)
    expanded={}
    for f in sorted((N/'audit/biz/expand').glob('*/imported.json')):
        for row in read(f):
            file=row['path']
            need(sha(R/file)==row['sha256'],'imported path changed '+file)
            expanded.setdefault(file,set()).add(f.parent.name)
    need(expanded,'no actual expansion import evidence')
    binding=read(N/'results/C/compat750/binding.json')
    deps=binding['dependencies']
    for file,h in deps.items():need(sha(R/file)==h,'registered dependency drift '+file)
    paths.update(expanded);paths.update(f for f in deps if f.endswith('.py'))
    paths.update(p.relative_to(R).as_posix() for p in pythonfiles(N))
    paths.update(p.relative_to(R).as_posix() for p in N.parent.rglob('*.py') if not p.is_relative_to(N) and not p.is_relative_to(N.parent/'local') and not p.is_relative_to(N.parent/'revision'/'local') and not p.is_relative_to(N.parent/'revision_1_1'/'local'))
    primary={p.relative_to(R).as_posix() for p in runtime(N)}
    findings=[]
    for loc in sorted(paths):
        p=R/loc; prior=history.get(loc)
        live=loc in primary
        if live: role='旧模板迁移' if p.name=='migrate.py' else '年度入口、绑定与求解';reason=PURPOSE[p.name]
        elif p.is_relative_to(K):role='历史审查与控制程序';reason='执行包对照，不进入预测路径'
        elif p.is_relative_to(N):role='新核验、试验、模板或报告';reason='隔离调用、对照或展示，不作为生产模块'
        elif p.is_relative_to(N.parent):role=(prior or {}).get('role','旧增补程序');reason='历史原件，仅包初始化或对照复演，不调用旧模拟引擎'
        elif loc in expanded:role='专业或库模块';reason='逐卡展开实测导入。导入不等同每个函数均被执行'
        elif loc in deps:role='冻结依赖';reason='年度依赖登记，有条件加载或仅校验。不据此认定实调'
        else:role='关联研究与专业分支';reason='扫描原始依赖范围，非本批样本实测导入'
        digest=sha(p)
        if prior:need(prior['sha256']==digest,'old file drift '+loc)
        detail=parse(p) if '.packages' not in loc and not live else None
        findings.append(dict(file=loc,sha256=digest,prior=bool(prior),prior_sha256=prior['sha256'] if prior else None,
            registered=loc in deps,expanded_imports=sorted(expanded.get(loc,[])),role=role,reason=reason,
            source='runtime.json' if live else 'sources.json.gz',lines=len(p.read_bytes().splitlines()),
            candidates=detail['candidates'] if detail else None))
    return dict(files=findings,old=49,related=40,reviewed=len(findings),actual_expansion_imports=len(expanded),
         annual_registered=len(deps),dependencies=deps,code_only=len(primary),scope='按基准提交与本地实测计算，不枚举解释器和第三方环境全库')
if __name__=='__main__':
    data=census()
    detail=snapshot(N)
    save(A/'runtime.json',detail)
    with (A/'sources.json.gz').open('wb') as stream,gzip.GzipFile(fileobj=stream,mode='wb',mtime=0) as g:
        g.write(json.dumps(data,ensure_ascii=False,separators=(',',':')).encode())
    save(A/'sources_summary.json',dict({k:v for k,v in data.items() if k not in ('files','dependencies')},
         sha256=sha(A/'sources.json.gz'),runtime_sha256=sha(A/'runtime.json'),
         modules=[{k:v for k,v in row.items() if k!='candidates'} for row in data['files']]))
    print('recorded',data['reviewed'],'files',len(detail),'production modules')

