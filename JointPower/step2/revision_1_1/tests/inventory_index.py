"""Render traceable semantic controls. Each test ID resolves to an observed receipt."""
from pathlib import Path
import sys,json,collections,re,csv
sys.path.insert(0,str(Path(__file__).resolve().parent))
from inventory_terms import *
from inventory_sources import N,R,A,K,read,save,sha,need
MODES=('baseline','change','omitted','invalid')
def probes(stem,suffix=MODES):
    return dict(zip(MODES,[stem+'.'+v for v in suffix]))
def flatten(raw,path=''):
    if type(raw) in (dict,list) and raw:
        for k,v in (raw.items() if isinstance(raw,dict) else enumerate(raw)):
            k=str(k)
            need('#' not in k and '.' not in k,'ambiguous key '+k)
            yield from flatten(v,path+'.'+k if path else k)
    else:yield path,raw
def category(filename,key):
    base=Path(filename).name
    if base.startswith('hosts_') or base=='device.json':return 'hardware.'+key
    if base.startswith('site_') or base=='plant.json':return 'site.'+key
    if base in ('precision.json','stress.json'):return Path(base).stem+'.'+key
    toks=key.split('.')
    if toks[0] in ('groups','profiles'):return '.'.join((toks[0],*toks[2:]))
    if toks[0]=='notes':return 'binding.notes'
    return 'binding.'+key
def mapping():
    old=read(K/'prior/pa_core/fields.json')
    original={row['file']+'#'+row['path']:row for row in old}
    groups=collections.defaultdict(lambda:dict(before=[],after=[],types=set(),legacy=[]))
    for loc,entry in original.items():
        ident=category(entry['file'],entry['path'])
        r=groups[ident];r['before'].append(loc)
        note={k:entry[k] for k in ('state','rule','ref')}
        if note not in r['legacy']:r['legacy'].append(note)
    for root in (N.parent,N):
        current=set()
        for f in sorted((root/'configs').rglob('*.json')):
            key=f.relative_to(root/'configs').as_posix()
            for k,v in flatten(read(f)):
                loc=key+'#'+k
                need(loc not in current,'duplicate leaf '+loc)
                current.add(loc)
                if root==N.parent:
                    need(loc in original and original[loc]['value']==v,'old configuration drift '+loc);continue
                r=groups[category(key,k)];r['after'].append(loc)
                r['types'].add(type(v).__name__)
        if root==N.parent:need(current==set(original),'missing historical leaves')
    return groups
def semantics():
    site=read(N/'audit/site/register.json')
    host={r['id']:r for r in read(N/'audit/host/check.json')['cases']}
    opt=read(N/'audit/biz/optional.json')
    rules={}
    def add(id,title,kind,owner,unit,consumer,policy,ref=None,*,tests=None,domain=None,default=None,
            deps=(),conflict=None,source=None,datatype=None,scope=None,entry=None,origin=None,aliases=()):
        need(id not in rules,'repeated parameter '+id)
        if not ref:ref=tests['change']
        rules[id]=dict(id=id,title=title,kind=kind,owner=owner,unit=unit,consumer=consumer,policy=policy,
            test_ref=ref,tests=tests or {},domain=domain or policy,default_source=default or '无隐式回退，按契约提供或核对',
            dependencies=deps,conflict=conflict or '冲突在绑定或专业校验阶段拒绝',source=source,
            type=datatype,scope=scope or '本次情景及其整个运行时段',entry=entry or 'JSON → resolve_bindings / simulate_annual / resume_annual / query_window',
            non_file=origin or '可选档案或规范派生项，见 '+id,aliases=aliases)
    sr={r['id']:r for r in read(N/'audit/site/check.json')['tests']}
    for k,d in site.items():
        pre=next((v for t,v in PREFIX.items() if k.startswith(t+'.')),'')
        name=field_name(k,SITES)
        if pre and pre not in name:name=pre+name
        unit=d['unit']
        if k.endswith(('available_cooling_kW','q_rated_per_unit_kW','other_sensible_kW','Q_prev_kW','q_initial')):unit='kWth'
        if k.endswith(('.count','.n_enabled')) or k=='n_hosts':unit='台'
        if k=='n_cards':unit='卡'
        if k.endswith('extra_optics_W'):unit='W'
        if k=='spec.control.recovery_tol_kWe':unit='kWe'
        defaults=SITE_DEFAULTS.get(k)
        deps=[];dom=d['policy'];role=d['kind'];typ=None
        if d['tests']:
            miss=sr[d['tests']['omitted']]
            default='此分支必填，省略拒绝' if miss['negative'] else '条件可省，按当前组合保留未知或由其他路径取得，见省略实测'
            if not defaults:defaults=default
            baseline=sr[d['tests']['baseline']]['raw'].get('value')
            if baseline is not None:typ=type(baseline).__name__
        if role=='retired':defaults='旧模板迁移时删除，运行配置中禁止出现';typ='历史 numeric，现禁填'
        if typ in ('float','int') and not (k.endswith(('.n_enabled','.count')) or k in ('n_hosts','n_cards','conditioned_zones')):typ='numeric'
        if k.endswith('.count'):typ='int | null'
        if k=='spec.mass.components':typ='list[object] | null'
        if k.endswith(('initial_C','q_initial')):typ='派生 numeric，运行时禁填'
        if k in ('plan.groups.storage','plan.groups.network','plan.groups.rack_it'):typ='numeric | list[object] | null'
        if k.endswith('cap_reentry_fraction'):defaults='0.005，compatibility.json'
        if k.endswith('eta_IT') or k=='eta_nonIT':dom='支路效率，0 < η ≤ 1'
        if k=='strategy':dom='fixed 或 capacity，动作接口只接 A'
        if k.startswith('spec.control.') and k.endswith(('dt_s','refine_dt_s')):
            dom='正微秒整数对应的秒数，≤min(30, 恢复时间常数, 热容/导热系数)'
        if k.endswith('.count'):dom='非负整数，空值或省略保留不确定性；0 表示明确不投运'
        if k.startswith('plan.groups.') and k.endswith('.id'):
            d=dict(d,consumer='external.estimate identity',policy='仅作为设备登记和来源追溯标识，单耗由 device 或手工单耗确定')
            dom='组内设备标识，要求非空'
        if k=='spec.fc.profile':
            defaults='本次仅登记 dry_plate_3x34，显式字段优先，压差等可在未显式指定时由该档案给出'
        if k=='spec.mass.mode':dom='C0 空气、C1 倍率、C2 逐个构件。按模式互斥'
        if k in ('spec.room.wall_exposed_m2','spec.room.roof_exposed_m2','spec.room.air_volume_m3'):
            deps=['spec.room.length_m','spec.room.width_m','spec.room.height_m']
        if k.startswith('spec.strategies.'):deps.append('strategy')
        if k.startswith('spec.fc.'):deps.append('spec.fc.enabled' if k!='spec.fc.enabled' else 'strategy')
        if k.startswith('plan.'):deps=['plan.total_kW 或 plan.groups','共享 IT 专业设备表或手录单耗']
        alias={'initial.T_C':['spec.control.initial_C'],'initial.Q_prev_kW':['spec.control.q_initial']}.get(k,[])
        add('site.'+k,name,role,'站点与续4',unit,d['consumer'],d['policy'],d['test_ref'],tests=d['tests'],
            domain=dom,default=defaults,deps=deps,source='audit/site/check.json',datatype=typ,aliases=alias)
    for k,meta in opt['fields'].items():
        id='profiles.features.'+k
        owner='Step1 解析与续1'
        idx=meta['id'];auto=('H4.'+id+'.base') not in host
        refs={} if auto else probes('H4.'+id,['base','change','omit','invalid'])
        kind='input' if not auto else ('model' if idx in [1,6,10,12,13,14,15] else 'derived')
        ref=f'feature.F{idx}.conflict' if auto else refs['change']
        target='features.resolve_source → '+', '.join(meta['consumers'])
        rule=('业务复用、专业档案或父量派生。显式重复必须一致。' if auto else '以源列为对照；可按场景覆盖。按 L/B 的必要性和冻结解析器判定缺项。')
        default=('若未显式提供，则由 '+meta['source']+' 给出，仍缺时按目标层级判断。')
        add(id,meta['name'],kind,owner,meta['unit'] or '1',target,rule,ref,tests=refs,
            domain=meta['kind']+'；'+meta['formula'],deps=meta['deps'],default=default,datatype=meta['kind'],
            source='audit/biz/optional.json' if auto else 'audit/host/check.json',scope='每个引用该档案的部署实例，本次运行全期')
        rules[id]['F']=idx
        if auto:rules[id]['consistency_ref']=f'feature.F{idx}.explicit'
    for name,(title,policy) in CONTEXT.items():
        stem='feature.context.'+name
        fixed=name in ('std_ddof','length_unit','scope')
        refs={} if fixed else probes(stem)
        add('profiles.context.'+name,title,'contract' if fixed else 'input','Step1 解析与续1',
            'token' if name=='planned_lengths' else '1','features.resolve_source / catalog.resolve_dtype / check_experts',
            policy,stem+'.guard' if fixed else refs['change'],tests=refs,default=policy,
            source='audit/biz/optional.json',origin='冻结特征接口的 context 对象；按档案传给 Step1',
            datatype=('list[int]' if name=='planned_lengths' else 'object' if name=='units' else 'int' if name in
              ('moe_intermediate_size','active_expert_count','repeat_count','std_ddof') else 'str'))
    for tag in sorted(k for k in host if k.startswith('H4.') and k.endswith('.base')):
        id=tag[3:-5]
        if id in rules:continue
        category,k=id.split('.',1)
        tests=probes('H4.'+id,['base','change','omit','invalid'])
        if id in ('profiles.context.model_profile.model_id','profiles.context.model_profile.config_revision'):
            tests['change']='joint.'+id.rsplit('.',1)[-1]+'.change'
        default='按档案显式给定'
        if category=='hardware':
            owner='主机与续5';title=field_name(k,HOST_LABELS);u='W' if '_W' in k else '1'
            kind='contract';consumer='hosts.bind / schema.profile';rule='与业务库存逐项核实，已知值不允许被占位覆盖'
            if k in ('scenario','states_source','hardware_source','training.basis','inference.source','residual.difference','limit_basis'):
                kind='metadata';consumer='hosts.normalize / binding.json';rule='仅记录依据，不触发设备或业务切换'
            if k in ('business_version','sockets_placeholder','cards'):kind='upstream'
            if k=='cards':u='卡'
            if k in ('gpu_tdp_W','limit_W') or k.startswith(('cpu_tdps_W.','training.source_')):
                kind='input';consumer='schema.limit / train.predict';rule='正数；训练 ratio 需要对应源及目标额定，keep 不按功率比迁移'
                if k=='limit_W':rule='正标量，省略或 null 回退到目标单卡额定值。逐卡截顶，异构向量拒绝。'
            if k.startswith(('states_W.','inference.')) and k!='inference.source':
                kind='input';consumer='schema.profile / engine.dispatch';rule='非负 W，每台运行主机分项计一次；余卡按相应卡数计量；闲、备、关为整机。'
                if k=='inference.R_W':rule+='同型训练路径同时作为 Rp 供体。'
            if k.endswith('_policy'):kind='input';consumer='train.predict';rule='keep 保持或 ratio 按源目标额定比迁移，CPU 按插槽总和。'
            if k=='training.template':rule='缺类别 B0 + C0，不能在年度入口改为多类别'
            if k=='residual.donor':rule='仅 inference；独立 Rp 未接入。要求功率计量边界一致并说明差异'
            if k=='limit_W':default='目标 gpu_tdp_W；两者均未知拒绝'
            if k=='limit_basis':default='可省，按实际限值来源生成说明'
            if k.startswith('training.source_'):default='对应 ratio 分支必需，keep 可省'
            if k=='gpu_tdp_W':default='缺实际限值或训练 GPU 使用 ratio 时必需'
        elif category=='stress':
            owner='独立压力试验';title=TOP[k];u='卡' if k=='only_above' else '1'
            kind='experiment' if k in ('low','high') else 'contract'
            consumer='guard.options / hosts.stress / profiles.train_profile';default='非试验完全不读，试验中均必填'
            rule=dict(version='JP2-stress-1',only_above='与冻结训练表最高档相等',method='upper only，迁移后、逐卡截顶前且确实高借档',
                      low='0 < 低档倍率 < 1',high='1 < 高档倍率 < 2')[k]
        elif category=='profiles':
            owner='推理档案与续1';title=TOP[k.split('.')[-1]];u='1';kind='input';consumer='hosts.deployment / catalog.resolve_profile'
            rule={'cards':'须与部署单实例卡数相同','gpu_profile_id':'按 GPU 型号核查专业参考档案编号',
                  'source_row':'原始表 paper_row_id，不能指向不存在的行','hardware_mode':'reference_proxy 或 same_rated，后者要求额定一致'}.get(k,
                  '须在受信模型表中精确匹配版本，授权采用基准值时必须同时说明依据')
            if k in ('cards','gpu_profile_id'):kind='upstream' if k=='cards' else 'model'
            default={'source_row':'以档案键为源行号','hardware_mode':'reference_proxy'}.get(k,
                  'context.model_profile 整体可省；缺授权时不采用基准字段' if k.startswith('context') else '必填')
        else:raise ValueError('unexpected host test '+id)
        typ={'source_row':'str','hardware_mode':'str','context.model_profile.adopt_benchmark':'bool'}.get(k)
        if not typ and k.startswith('context.model_profile.'):typ='str'
        if u=='W':typ='numeric | null' if k in ('limit_W','gpu_tdp_W') else 'numeric'
        if k in ('low','high'):typ='numeric'
        if k=='inference.source':title='推理处理器及剩余功率出处'
        if k=='context.model_profile.basis':
            title='授权采用基准资料的依据'
            rule='如填写则须为非空文本，授权为真时必填，未授权仅记录，不作为限值或模型特征'
            default='授权时不得省略，未授权可省'
        if k=='context.model_profile.adopt_benchmark':
            rule='仅接受布尔值，授权且档案、说明均有效后才采用基准特征'
            default='缺省为 false，不倒推权重精度'
        if k in ('context.model_profile.model_id','context.model_profile.config_revision'):
            rule='模型名与版本须在登记档案中成对匹配，联动切换，拒绝单项错配'
            default='档案整体可省，选择档案后须完整指定二者'
        add(id,title,kind,owner,u,consumer,rule,tests=tests,source='audit/host/check.json',default=default,datatype=typ)
    for k in ('profile','L','B','features_key','ref_id','deployment_id','service_id','pool_mode'):
        selectable=k in ('profile','L','B')
        rule={'profile':'引用当前 profiles 中已登记档案；共享组联动，独立组可另复制并登记原表行号',
              'L':'L0、L0A、L1、L2、L3、L4，要求特征与模型工件可用','B':'B0 至 B5，要求特征与原始变负荷工件可用'}.get(k,
               '必须与续7上游一致，仅关联和验证' if k!='pool_mode' else '同续7，shared 合并，online_only 与 batch_only 限制对侧为零')
        add('groups.'+k,TOP[k],'input' if selectable else 'upstream','业务和推理','1',
             'business.validate_groups / bridge.view'+(' / profiles.estimate' if selectable or k=='pool_mode' else ''),
             rule,None if selectable else 'biz.'+k+'.conflict',tests=probes('biz.groups.'+k) if selectable else None,
             source='audit/biz/binding.json',scope='按业务版本、部署号和组号绑定，覆盖组内驻留实例')
    for k in ('scenario_id','business_version','layout_version','version','basis','site','hardware','notes','source','sha256'):
        kind='upstream' if k in ('scenario_id','business_version','layout_version') else 'input' if k in ('site','hardware') else 'metadata' if k in ('basis','notes') else 'contract'
        ref=({'upstream':'biz.foreign.'+k,'metadata':'biz.business_identity','contract':'biz.locked.'+k}).get(kind)
        tests=probes('biz.'+k) if k in ('site','hardware','notes') else {}
        policy={'input':'相对配置目录解析；引用实际存在的相容 JSON','metadata':'说明性文本，notes 仅接受文本值字典',
             'contract':'按受信接口固定版本、原表路径及摘要核对','upstream':'同续7锁定业务身份，换场景须全套同步核对'}[kind]
        add('binding.'+k,TOP[k],kind,'场景绑定','1','bridge.opt / bridge.view',policy,ref,tests=tests,source='audit/biz/binding.json',
             default='可省' if k=='notes' else '顶层必填',datatype='dict[str,str]' if k=='notes' else 'str')
    for k in ('version','source','vocabulary.0','vocabulary.1','vocabulary.2','aliases.bf16','aliases.bfloat16'):
        add('precision.'+k,TOP[k.split('.')[0]]+' '+k,'model','专业精度词表','1','hosts.deployment / features.resolve_source',
            '锁定工件词表和两条 BF16 等价输入。仅按明示精度或获授权的档案解析','H4.profiles.features.x_model_benchmark_weight_precision.base',source='audit/host/check.json')
    for k,(title,u,rule,target) in API.items():
        binding=k in ('source','config','out','start','checkpoint')
        add('api.'+k,title,'contract' if binding else 'input','后端调用',u,target,rule,'public.inspect' if binding else None,
            tests=None if binding else probes('api.'+k,['base','valid','omitted','invalid']),default=rule,
            entry='API 与 run.py --'+k.replace('_','-'),origin='入口函数形参与命令行',source='audit/core/check.json',
            datatype='Path' if u=='Path' else 'list[int]' if k=='cuts' else 'int' if k in ('hours','seconds','stop','slot') else
                     'bool' if k in ('emit_host_power','diagnostic') else 'str | int' if k=='start' else 'str')
    add('api.resume','恢复凭据内部转发','contract','后端调用','Path','engine.resume_annual → engine.simulate_annual',
          '同 checkpoint，不能用运行名或压力档代替恢复','api.stop.valid',source='audit/core/check.json',aliases=['api.checkpoint'],
          datatype='Path',origin='engine.simulate_annual 内部参数',entry='resume_annual → simulate_annual')
    for k,label in {'source':'数据类型','path':'来源路径','sha256':'来源摘要','source_year':'基准年','timezone':'时区','calendar':'日历映射','leap':'闰日均值'}.items():
        add('weather_policy.'+k,'合成气象'+label,'contract','续4气象','1','plant.WEATHER_POLICY / mapping',
            '固定 2026 合成逐时、北京时间、闰日相邻两日同小时均值。年度不开放换源','site.weather.mapping',
            source='audit/site/check.json',origin='src/plant.py WEATHER_POLICY，只读',datatype='int' if k=='source_year' else 'str')
    for k,title in [('adjacent','邻室换热'),('zone_shares','多区份额'),('solar_in_boundary','边界已含太阳得热')]:
        add('site.spec.room.'+k,title,'contract','续4专业扩展','1','plant.normalize 拒绝',
            '底层可见，本年度单区接口未接入。显式设置必须拒绝','feature.unsupported.'+k,source='audit/biz/optional.json',datatype='禁填')
    for k,title,policy,tag in (
      ('source','转换源模板','原版 Step2 场景 JSON，保留原件，配套主机与站点来自同一目录','migrate.reject.missing.rated'),
      ('out','转换输出目录','新目录下生成转换后的三份档案及字段对照；拒绝覆盖现有文件','migrate.reject.existing.preserve'),
      ('policy','旧限值迁移策略','必选 preserve（保留真实来源）或 rated（改用目标额定），不得自动决定','migrate.reject.policy.auto')):
        add('migration.'+k,title,'contract','历史迁移工具','1' if k=='policy' else 'Path','migrate.migrate',policy,
            tag,source='audit/migration.json',origin='迁移工具，独立于运行入口',entry='migrate.py --'+k,
            datatype='str' if k=='policy' else 'Path',scope='一次模板转换，不直接改变计算结果')
    return rules


def upstream(rules):
    import ast
    constants={n.targets[0].id:ast.literal_eval(n.value) for n in ast.parse((N/'src/business.py').read_bytes()).body
        if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ('HEAD','INVENTORY','INDEX')}
    h=dict(constants['HEAD'],**{'inventory.csv':constants['INVENTORY'],'business_index.csv':constants['INDEX'],'files.csv':'file,bytes,sha256'})
    labels=dict(host_id='主机编号',hardware_id='硬件编号',gpu_model='卡型号',installed_gpus='装卡数',cpu_model='处理器型号',sockets='插槽数',cooling='主机散热方式',
         power_profile_id='功率档案编号',pool='物理资源池',start='开始时刻',end='结束时刻',state='状态',source='来源',job_id='作业号',template_id='训练模板',
         template_source='模板来源',submit='提交时刻',allocated_gpus='作业实际卡数',source_nodes='源布局台数',source_gpus_per_node='源布局每台卡数',
         sampled_duration_s='承诺时长',slot='物理卡槽',group_id='推理组号',deployment_id='部署号',service_id='服务号',pool_mode='执行类型',
         model_path='模型路径策略',ref_id='参考键',features_key='特征键',instances='实例数量',cards_per_instance='单实例卡数',instance_id='实例号',
         duration_s='保持时长',rho_online_exec='在线实际执行比例',rho_batch_exec='批量实际执行比例',rho_exec='合计实际执行比例',
         power_key='余卡电耗来源键',file='原始表号',rows='数据行数',bytes='字节长度',sha256='文件摘要',business_version='业务版本',
         timezone='时区',mode='模式',policy_version='比例协议',window_s='报表窗口',resolution_note='分辨率约定',schema_version='协议版本',
         facility_id='设施号',layout_version='布局版本',scenario_id='场景号',site_id='站点号',profiles='机型档案集合',station='站点说明',training='训练说明',
         status='绑定状态',sockets_placeholder='路数占位标记')
    b=read(N/'audit/biz/C_crossday/input.json')
    h['manifest.json']=','.join(b['manifest'])
    h['binding.json']=','.join(k for k in b['binding'] if k!='groups')
    h['binding.groups']=','.join(b['binding']['groups'][0])
    for table,fields in h.items():
        for k in fields.split(','):
            semantic='upstream.'+table+'.'+k
            role={'model_path':'仅 artifact，业务与 binding 同步校验，转入冻结 L/B 调用',
                  'power_key':'pending_bare、pending_inactive 须与 state 相符，分别取 states_W.bare / inactive',
                  'template_id':'年度只接 pending_training_<实际 N>，训练固定 B0+C0',
                  'template_source':'限 scenario',
                  'sockets_placeholder':'业务路数为占位才可映射，须与硬件档案同意',
                  'source_nodes':'只核源布局乘积，目标台数由实际槽位确定',
                  'source_gpus_per_node':'只核源布局乘积，目标卡数由实际槽位确定',
                  'rho_exec':'每实例执行比，十进制和必须精确相等，0 至 1，非功率占比',
                  'slot':'从零起，同一物理时段互斥',
                  'host_id':'以原表主机号连接库存、状态和槽位',
                  'group_id':'业务版本及部署范围内查组映射，不跨场景复用名称',
                  'start':'左闭，不能重排或补造',
                  'end':'右开，不向上取整',
                  'state':'整机状态和活动机余卡互斥',
                  'instance_id':'同一实例单机固定卡组，全期驻留'}.get(k,'作为上游事实绑定和一致性检查，不能用场景参数改写')
            if (k in ('station','training') or (k=='source' and table=='host_states.csv')):
                role='来源与待办说明，保留原文，不参与功率选型'
            unit='s' if k.endswith('_s') else 'ISO+08' if k in ('start','end','submit') else '1'
            numeric=k in ('sockets','slot','allocated_gpus','installed_gpus','source_nodes','source_gpus_per_node','instances','cards_per_instance','rows','bytes')
            target={'training_slots.csv':'Business.build / train.predict','host_states.csv':'Business.build / engine.dispatch',
                    'card_states.csv':'Business.build / engine.dispatch','training_jobs.csv':'Business.__init__ / profiles.train_statistics',
                    'inference_slots.csv':'Business.__init__ / profiles.estimate','inference_load.csv':'schema.ratio / profiles.estimate',
                    'inference_groups.csv':'business.validate_groups / profiles.estimate','inventory.csv':'Business.__init__ / hosts.bind',
                    'hosts.csv':'Business.__init__ / hosts.bind'}.get(table,'business.identify / Business.__init__')
            test={'model_path':'biz.model_path.both','power_key':'biz.power_key.both','template_id':'biz.template.unknown',
                   'template_source':'biz.template.wrong_origin','sockets_placeholder':'biz.sockets_placeholder',
                   'group_id':'biz.cross_G01'}.get(k,'biz.business_identity')
            typ='int' if numeric or unit=='s' else 'decimal string' if k.startswith('rho_') else 'str'
            if k=='sockets_placeholder':typ='bool'
            if k=='profiles':typ='list[str]'
            rules[semantic]=dict(id=semantic,title='业务原件 · '+labels[k],kind='upstream',owner='续7 → 业务适配',unit=unit,consumer=target,policy=role,
                 test_ref=test,tests={},domain=role,default_source='上游已排定原件，非用户参数',dependencies=['business_version','business_index.csv'],
                 conflict='文件校验或业务语义不一致时拒绝',source='audit/biz/binding.json',type=typ,
                 scope='业务原定时段；仅实际交叠秒计入电量',entry='inspect_inputs / business.load',
                 non_file='Workload/step2/results/<scenario> → '+table+'#'+k,aliases=[])
def generate():
    table=mapping()
    rules=semantics()
    upstream(rules)
    # Some template controls are optional, but every observed leaf must map to a registered semantic item.
    need(not table.keys()-rules.keys(),'unregistered scenario keys '+str(table.keys()-rules.keys()))
    count=collections.Counter();evidence={}
    for key,r in rules.items():
        info=table[key]
        r.update(before=info['before'],after=info['after'],legacy=info['legacy'])
        if r['before'] or r['after']:r.pop('non_file')
        if not r.get('type'):r['type']=' | '.join(sorted(info['types'])) or '按输入契约'
        if r['source']=='audit/core/check.json':r['source']='audit/core/api_cases.json'
        if r['source'] not in evidence:
            p=N/r['source']; q=read(p)
            rows=q if type(q)==list else q.get('cases',q.get('tests'))
            need(rows and (type(q)==list or q['status']=='PASS'),'empty evidence '+str(p.name))
            idx={z['id']:z for z in rows}
            need(len(idx)==len(rows),'duplicate IDs '+str(p.name))
            evidence[r['source']]=dict(index=idx,sha256=sha(p))
        index=evidence[r['source']]['index']
        r['evidence_sha256']=evidence[r['source']]['sha256']
        for tag in [r['test_ref'],*r['tests'].values()]:
            need(tag in index and index[tag]['status']=='PASS' and 'actual' in index[tag],'missing proof '+tag)
        count[key.split('.')[0]]+=len(r['before'])
        if r['kind'] in ('input','recommended'):
            need(set(r['tests'])==set(MODES),'incomplete four cases '+key)
        if r['kind']=='retired':need(not r['after'],'template still contains '+key)
    need(count['hardware']==148 and count['site']==440 and count['stress']+count['precision']==11 and
         count['binding']+count['groups']+count['profiles']==164,'historical allocation')
    data=sorted(rules.values(),key=lambda x:x['id'])
    save(N/'audit/parameter_index.json',data)
    headers=['id','title','kind','owner','type','unit','scope','domain','default_source','dependencies','conflict','consumer','policy','entry','test_ref','tests','source','before','after','non_file','aliases']
    with (N/'audit/parameter_index.csv').open('w',encoding='utf-8-sig',newline='') as f:
        csvout=csv.writer(f)
        csvout.writerow('规范标识 中文名称 参数类别 责任接口 数据类型 单位 适用对象和时段 取值和条件 缺省与出处 依赖 冲突规则 消费者 规则 入口 证据编号 对照记录 回执位置 历史路径 修订路径 非模板来源 旧别名'.split())
        for row in data:
            fields=[row.get(h,'') for h in headers];csvout.writerow(v if type(v)==str else json.dumps(v,ensure_ascii=False) for v in fields)
    print('semantic controls',len(data),'old leaves',dict(count),'new',sum(len(x['after']) for x in data))
if __name__=='__main__':generate()
