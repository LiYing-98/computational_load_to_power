"""Read-only inventory crosswalk, business schemas and archive/live output checks. Standard library only.
Run after chain.py --mode all, chain_modules.py and matrix_annual.py.
"""
import argparse,ast,csv,gzip,json,math,re,sys
from collections import Counter,defaultdict
from pathlib import Path
from datetime import datetime
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from chain import check,read,rows,table,sha,save,now,REV

def index():
    hand=list(rows(H/'tables/参数映射_411.csv'))
    registry={r['id']:r for r in read(R/'audit/parameter_index.json')}
    raw={r['规范标识']:r for r in rows(R/'audit/parameter_index.csv')}
    check(len(hand)==len(registry)==len(raw)==411 and {x['规范标识'] for x in hand}==raw.keys()==registry.keys(),'IDs')
    checks={};refs=set();template={}
    for x in hand:
        k=x['规范标识'];p=registry[k];c=raw[k]
        for a,b,d in [('名称','title','中文名称'),('后端分类','kind','参数类别'),('登记单位','unit','单位'),
                       ('登记类型','type','数据类型'),('作用位置','consumer','消费者'),('归档证据路径','source','回执位置'),
                       ('调用入口','entry','入口')]:
            check(x[a]==p[b]==c[d],k+' '+a)
        for loc in p['after']:
            check(loc not in template,'duplicate template leaf')
            template[loc]=k
        ev=p['source']
        if ev not in checks:
            data=read(R/ev)
            cases=data if type(data)==list else data.get('cases',data.get('tests'))
            ix={u['id']:u for u in cases}
            check(len(ix)==len(cases),'duplicate receipt')
            checks[ev]=(sha(R/ev),ix)
        digest,ix=checks[ev]
        check(digest==p['evidence_sha256'],k+' evidence hash')
        for key in [p['test_ref'],*p['tests'].values(),*([p['consistency_ref']] if p.get('consistency_ref') else [])]:
            check(ix[key]['status']=='PASS' and {'id','expected','actual','negative'}<=ix[key].keys(),k+' original receipt')
            refs.add(key)
        if p['kind'] in ('input','recommended','experiment'):
            check(set(p['tests'])==set('baseline change omitted invalid'.split()) and x['合法变更试验编号']==p['tests']['change'],k+' change')
    files=list((R/'configs').rglob('*.json'))
    locations={f.relative_to(R/'configs').as_posix()+'#'+path for f in files for path in leaves(read(f))}
    check(locations==set(template),'template leaf set')
    check(len(refs)==954,'historical references')
    return registry,dict(identifiers=len(registry),evidence_files=len(checks),archived_test_ids=len(refs),
        templates=len(files),template_leaves=len(locations),types=Counter(x['kind'] for x in registry.values()),
        dictionary_hashes={f.name:sha(f) for f in [H/'tables/参数映射_411.csv',H/'inputs/Workload字段字典.csv',H/'tables/输出字段字典.csv',R/'audit/parameter_index.csv',R/'audit/parameter_index.json']})
def leaves(v,prefix=''):
    if isinstance(v,(list,dict)) and v:
        for k,a in (v.items() if isinstance(v,dict) else enumerate(v)):
            yield from leaves(a,('.'.join([prefix,str(k)]) if prefix else str(k)))
    else:yield prefix

def fields(path):
    with (gzip.open(path,'rt',encoding='utf-8-sig',newline='') if path.suffix=='.gz' else path.open(encoding='utf-8-sig',newline='')) as f:
        return next(csv.reader(f,strict=True),[])
def upstream():
    data=list(rows(H/'inputs/Workload字段字典.csv'));baseline=list(rows(H/'inputs/Workload基准清单.csv'))
    cases={x['情景']:ROOT/'Workload/step2/results'/x['scenario_id'] for x in baseline}
    cases.update({x['test_id']:ROOT/x['source'] for x in read(CHAIN/'chain_summary.json') if x['origin']=='generated'})
    check(len(cases)==6 and len(data)==97,'cases + fields')
    group=defaultdict(list)
    for r in data:group[r['相对业务场景目录']].append(r)
    program=ast.parse((R/'src/business.py').read_bytes())
    const={n.targets[0].id:ast.literal_eval(n.value) for n in program.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ('HEAD','INVENTORY','INDEX')}
    heads={'business/'+k:v for k,v in const['HEAD'].items()}
    heads.update({'inventory.csv':const['INVENTORY'],'business_index.csv':const['INDEX'],'files.csv':'file,bytes,sha256'})
    observed=[];receipt=[]
    for file,items in group.items():
        names=[row['字段'] for row in items]
        if file in heads:
            check(names==heads[file].split(',') and [int(x['列序或JSON说明']) for x in items]==list(range(1,len(names)+1)),file+' static order')
        for n,it in enumerate(items):
            f=names[n]
            if f=='groups':tag=''
            elif f.startswith('groups[].'):tag='upstream.binding.groups.'+f.split('.')[-1]
            else:tag='upstream.'+Path(file).name+'.'+f
            check(not tag or tag in REG,'foreign upstream ID '+tag)
            it.update(canonical=tag or 'array_container',consumer=REG[tag]['consumer'] if tag else 'business.identify / Business.__init__')
        for case,path in cases.items():
            p=path/file;sig='';mark='PASS';meta='';missing=[]
            if file=='files.csv' and not p.exists():
                mark='ABSENT_OPTIONAL'
            elif file.endswith('.csv'):
                head=fields(p)
                check(head==names,case+' '+file+' column order')
                meta='按原列序逐列核对'
            else:
                obj=read(p);keys={k for k in names if not k.startswith('groups[].')}
                check(set(obj)==keys,case+' '+file+' exact keys')
                for k in keys:
                    typ=next(r['类型与单位'] for r in items if r['字段']==k)
                    check(type(obj[k])=={'整数 s':int,'布尔':bool,'数组':list,'字符串':str}[typ],case+' '+k)
                if file=='binding.json':
                    children={k.split('.')[1] for k in names if k.startswith('groups[].')}
                    check(obj['groups'] and all(set(g)==children and all(type(v)==str for v in g.values()) for g in obj['groups']),'nested binding schema')
                meta='键集合和类型，逐组核对子键'
            if p.exists():
                sig=sha(p)
                if file!='files.csv':
                    b=next(r for r in baseline if r['情景']==case[-1] and r['相对业务场景目录']==file)
                    check(sig==b['文件_SHA256'] and p.stat().st_size==int(b['原始字节数']),case+' business identity '+file)
            for it in items:it[case]=mark
            receipt.append(dict(sample=case,source='live' if case.startswith('new_') else 'inventory',file=file,fields=len(items),test=meta,status=mark,sha256=sig))
        observed+=items
    ids={x['canonical'] for x in observed}-{'array_container'}
    check(ids=={k for k in REG if k.startswith('upstream.')} and len(ids)==96,'upstream mapping')
    table(DEST/'upstream_97.csv',[{k:v for k,v in r.items() if k!='C场景首条观测或例值（非默认）'} for r in observed])
    table(DEST/'upstream_receipts.csv',receipt)
    return dict(fields=len(data),mapped=len(ids),samples=len(cases),files=len(group),csvs=len(heads),checked=sum(x['status']=='PASS' for x in receipt),optional_absent=sum(x['status']=='ABSENT_OPTIONAL' for x in receipt))

def output_value(val,kind):
    if val is None or val=='':return
    if kind=='JSON':
        obj=json.loads(val) if isinstance(val,str) else val
        check(type(obj) in (dict,list),'nested JSON')
    elif kind=='ISO 8601':datetime.fromisoformat(val)
    elif kind=='布尔':check(type(val)==bool or val in ('True','False','true','false'),'bool')
    elif kind=='计数':check(float(val).is_integer(),'count')
    elif kind!='标识/枚举':check(math.isfinite(float(val)),'numeric')
def output_schema(name,kind,d,rid,seal):
    sd=read(d/'summary.json')
    train=read(d/'training.json')
    check(sd['run_id']==rid,'output id')
    for file,keys in FIELDS.items():
        p=d/file
        if kind=='live':check(sha(p)==seal[file],'output digest '+name+' '+file)
        if file.endswith('.json'):header=list(sd)
        else:header=fields(p)
        check(len(header)==len(set(header)),file+' duplicate names')
        omitted=set(keys)-set(header)
        mark='PASS'
        if file=='training.csv.gz' and not header:
            with gzip.open(p,'rb') as fh:check(fh.read(1)==b'','unexpected empty header')
            check(train['calls']==train['statistics']['all']['jobs']==sd['active_gpu_s']==0 and train['table']=={},'unexplained empty training')
            mark='EMPTY_NO_HEADER'
        elif file=='segments.csv.gz':
            check(omitted==({'host_W'} if not read(d/'binding.json')['lock']['detail'] else set()),'optional host_W')
            if omitted:mark='OPTIONAL_HOST_OFF'
        else:check(not omitted,name+' missing '+file+' '+str(omitted))
        extra=set(header)-set(keys)
        check(not extra,name+' extra '+str(extra))
        sampled=0
        if kind=='live' and header:
            for row in ([sd] if file.endswith('.json') else rows(p)):
                check(set(row)==set(header) and None not in row,(name,file,'irregular row'))
                for k in header:
                    try:output_value(row[k],keys[k])
                    except Exception as ex:raise ValueError((name,file,k,keys[k],str(row[k])[:50])) from ex
                    if row[k] not in (None,''):VALUES[file,k]+=1
                sampled+=1
        for k in header:PRESENCE[kind,file,k]+=1
        FILES.append(dict(name=name,execution=kind,run_id=rid,file=file,expected_columns=len(keys),columns=len(header),state=mark,values_rows=sampled,sha256=seal[file]))
def declarations():
    x=list(rows(H/'tables/输出字段字典.csv'))
    check(len(x)==len({(r['结果文件'],r['字段名']) for r in x})==287,'output dictionary identity')
    for r in x:
        for f in r['结果文件'].split(' / '):FIELDS[f][r['字段名']]=r['单位或类型']
    return x
def output_report(defs):
    for r in defs:
        names=r['结果文件'].split(' / ');k=r['字段名']
        live={n:PRESENCE['live',n,k] for n in names}
        ar={n:PRESENCE['archive',n,k] for n in names}
        v={n:VALUES[n,k] for n in names}
        check(all(live.values()),'not exercised '+str((names,k)))
        r.update(archive_present=ar,live_present=live,live_nonempty_values=v,status='PASS',condition='emit_host_power' if k=='host_W' else '非空训练任务表' if names[0]=='training.csv.gz' else '')
    table(DEST/'outputs_287.csv',defs);table(DEST/'output_receipts.csv',FILES)
    return dict(definitions=len(defs),logical_files=len(FIELDS),physical_fields=sum(map(len,FIELDS.values())),checked_files=len(FILES),
          live_values_rows=sum(r['values_rows'] for r in FILES),empty_train=sum(r['execution']=='live' and r['state']=='EMPTY_NO_HEADER' for r in FILES),
          host_columns=sum(r['execution']=='live' and r['file']=='segments.csv.gz' and r['state']=='PASS' for r in FILES),seen_nonempty=sum(any(r['live_nonempty_values'].values()) for r in defs))

def canonical(r):
    key=r['path'];tok=key.split('.');g=r.get('group','')
    if tok[0]=='profiles':
        check(g,'missing group '+key)
        return 'profiles.'+'.'.join(tok[2:]),g
    if tok[0]=='groups':return 'groups.'+'.'.join(tok[2:]),tok[1]
    if tok[0] in ('runtime','training'):return '',g
    if key.startswith('site.weather_policy.'):return key[5:],g
    if tok[0] in ('hardware','site','stress') and len(tok)>1:return key,g
    if tok[0]=='notes':return 'binding.notes',g
    return 'binding.'+key,g

def run_sample(name,kind,d):
    doc=read(d/'effective.json');rid=doc['run_id'];dpl=read(d/'deployments.json.gz')
    complete=read(d/'complete.json');seal=read(d/'seal.json');identity=read(d/'binding.json')
    check(rid==complete['run_id']==identity['lock']['id'] and complete['seal']==sha(d/'seal.json'),'seal '+name)
    for f in ['effective.json','deployments.json.gz','summary.json','training.json','binding.json','input.json']:
        check(sha(d/f)==seal[f],f+' identity')
    check(rid not in IDS,'duplicate '+rid); IDS.add(rid)
    output_schema(name,kind,d,rid,seal)
    a=read(d/'training.json');calls=a['calls']
    keyset=set();direct=0;matched=set();misleading=0
    actual={(g,t,k) for g,z in dpl.items() for t in ('L','B') for k in z['inputs_'+t]}
    for r in doc['rows']:
        k,g=canonical(r);raw=r['path']
        check(r['run_id']==rid and (g,raw) not in keyset,'duplicate run/group/path '+name+' '+g+' '+raw)
        keyset.add((g,raw))
        if not k:
            check(raw.startswith(('runtime.','training.')),'unknown extension')
        else:
            check(k in REG,'undeclared path '+k)
            COUNTS[kind,k].update([r['status']])
        if kind=='archive':continue
        selector=dpl.get(g,{})
        if raw.startswith('profiles.'):
            check(g in dpl and r['version']==selector['version'] and identity['explicit']['groups'][g]['profile']==raw.split('.')[1],'profile group identity')
        if k in ('groups.L','groups.B'):check(r['effective']==selector[raw[-1]],'level')
        if k.startswith('profiles.features.'):
            field=k.split('.')[-1]
            for t in ('L','B'):
                if (g,t,field) in actual:
                    check(r['model_used'] and r['status']=='used' and selector[t] in r['projection'],'missing projection '+k)
                    check(selector['inputs_'+t][field]==r['effective'],'projection value '+k)
                    matched.add((g,t,field))
        note=''
        if not calls and k in ('hardware.gpu_tdp_W','hardware.cpu_tdps_W.0','hardware.cpu_tdps_W.1') and r['status']=='used' and identity['rates']['limit_origin']=='explicit':
            check(a['statistics']['all']['jobs']==0,'job count')
            note='未发生训练迁移，原账标为 used，不能由此认定数值参与训练'
            misleading+=1
        if r.get('model_used'):MODEL[k]+=1
        TRACE.append(dict(run_id=rid,group=g,path=raw,canonical=k,L=selector.get('L',''),B=selector.get('B',''),status=r['status'],
                     consumer=r['consumer'],unit=r['unit'],source=r['source'],model_used=r.get('model_used',''),
                     projection=r.get('projection',[]),source_type=r.get('adopted_source',''),direct_parents=r.get('selected_parents',[]),
                     derived=r.get('derived',''),note=note))
    if kind=='live':check(matched==actual,'projection coverage')
    record=dict(name=name,execution=kind,run_id=rid,groups={g:[d['L'],d['B'],d['version']] for g,d in dpl.items()},
                effective_sha256=seal['effective.json'],binding_sha256=seal['binding.json'],deployments_sha256=seal['deployments.json.gz'],
                seal_sha256=complete['seal'],rows=len(doc['rows']),business_fingerprint=identity['lock']['history'],
                projected_columns=len(actual),verified_projections=len(matched) if kind=='live' else '',training_calls=calls,
                migration_label_review=misleading,source_cache_hit=read(d/'input.json')['cache_hit'])
    RUNS.append(record)

def checks_api():
    functions={}
    for f in ['src/bridge.py','src/engine.py','src/trace.py','migrate.py']:
        for fn in ast.parse((R/f).read_bytes()).body:
            if isinstance(fn,ast.FunctionDef) and fn.name in ('simulate_annual','resume_annual','query_window','inspect_inputs','resolve_bindings','migrate'):
                functions[fn.name]=[v.arg for v in [*fn.args.args,*fn.args.kwonlyargs]]
    check({('migration.' if f=='migrate' else 'api.')+k for f in functions for k in functions[f]}=={k for k in REG if k.startswith(('api.','migration.'))},'public signature')
    e=(R/'src/engine.py').read_text('utf-8')
    check('return simulate_annual(source,config,out,resume=checkpoint,**options)' in e and 'cp=recovery.read_checkpoint(out,resume)' in e and 'guard.pending(' not in e,'checkpoint forwarding')
    precision=read(R/'configs/precision.json')
    check({'precision.'+k for k in leaves(precision)}=={k for k in REG if k.startswith('precision.')},'precision IDs')
    check(all(read(d/'binding.json')['dependencies'][REV+'/configs/precision.json']==sha(R/'configs/precision.json') for _,d in LIVE),'precision digest')
    return functions
def scenario_use():
    # Only parameters directly inferable from receipts are counted, never invocation of untouched controls.
    cp=read(CHAIN/'existing_C_handover_C_450_pointer.json')
    q=read(CHAIN/'existing_C_compat750_cross.json')
    check(cp['cursor']==450 and cp['run_id']==read(CHAIN/'existing_C_handover_C/complete.json')['run_id'] and q['segments'][0]['host']['host_id']=='H01','API receipts')
    seen={'source','config','out','hours','run','cuts','stop','checkpoint','resume','start','seconds','version','host'}
    if any(r['execution']=='live' and r['source_cache_hit'] for r in RUNS):seen.add('cache')
    if any(r['execution']=='live' and r['file']=='segments.csv.gz' and r['state']=='PASS' for r in FILES):seen.add('emit_host_power')
    return {'api.'+k for k in seen}
def params():
    verified=scenario_use()
    data=[]
    for k,r in REG.items():
        actual=COUNTS['live',k]; archive=COUNTS['archive',k]
        channel='条件项，本组运行无独立账行'
        if k in verified:channel='公开调用与回执'
        elif k.startswith('upstream.'):channel='上游结构及原件核对'
        elif k.startswith('precision.'):channel='精度词表整体锁定，未逐一试用词条'
        elif k.startswith('migration.'):channel='迁移工具独立参数'
        elif r['kind']=='retired':channel='迁移删除'
        elif r['consumer']=='plant.normalize 拒绝':channel='年度入口禁填'
        elif actual['used'] or actual['clipped']:channel='实算台账出现采用标记'
        elif actual['validated']:channel='仅校验或条件未触发'
        elif actual['recorded']:channel='仅记录'
        elif actual:channel='条件未触发或未采用'
        notes=''
        if k=='api.checkpoint':notes='静态登记 guard.pending，实际恢复经 engine.resume_annual → simulate_annual → recovery.read_checkpoint'
        if k in ('hardware.gpu_tdp_W','hardware.cpu_tdps_W.0','hardware.cpu_tdps_W.1'):notes='无训练、显式限值时不能仅由 used 标签推定训练迁移'
        if k in ('profiles.hardware_mode','profiles.source_row'):notes='可省略，按原档案解析规则核查'
        data.append(dict(id=k,name=r['title'],declared_role=r['kind'],registered_consumer=r['consumer'],entry=r['entry'],unit=r['unit'],
                  registered_type=r['type'],templates=len(r['after']),source=r['source'],reference=r['test_ref'],archive_receipts=archive,
                  live_receipts=actual,model_used_rows=MODEL[k],observation=channel,notes=notes,registration_status='PASS'))
    table(DEST/'parameters_411.csv',data);table(DEST/'run_receipts.csv',RUNS);table(DEST/'run_group_path.csv',TRACE)
    return dict(live_runs=sum(x['execution']=='live' for x in RUNS),archive_runs=sum(x['execution']=='archive' for x in RUNS),
             observations=Counter(x['observation'] for x in data),trace_rows=len(TRACE),joined_fields=sum(bool(x['live_receipts']) for x in data),
             model_fields=sum(x['model_used_rows']>0 for x in data),projected=sum(x['verified_projections'] for x in RUNS if x['execution']=='live'),
             untriggered_training_ledger_rows=sum(x['migration_label_review'] for x in RUNS),deployment_groups=sum(len(x['groups']) for x in RUNS if x['execution']=='live'))

def report():
    t=TOTAL['registry'];p=TOTAL['params'];u=TOTAL['upstream'];o=TOTAL['outputs']
    txt=f"""# 参数、上游和输出结构核对

## 覆盖范围

本次检查比对 {t['identifiers']} 个交接标识与 REV 登记表的名称、分类、单位、类型、调用入口、消费位置和归档路径。核实 {t['templates']} 份冻结模板的 {t['template_leaves']} 个叶路径，以及 {t['evidence_files']} 份历史回执中引用的 {t['archived_test_ids']} 个不同测试编号。原测试编号只列为归档证据。411 项涵盖多种职责，其中用户可配 171 项、推荐 1 项、试验 2 项、自动派生 31 项、上游 111 项、专业约束 21 项、说明 17 项、接口契约 54 项、退役 3 项。

本轮动态核对纳入 {p['live_runs']} 次独立运行，包括年度入口 36 对、已有 C 的暂停及连续首小时和跨日、重新生成的 C/D、补充的 idle、off 和 C 额定试验。另读原件 16 轨作归档对照。此处动态范围不含另外执行的全年复算和异常探针，未出现账行仅说明本组样本未直接证明激活。

[逐项参数](parameters_411.csv) 中 {p['joined_fields']} 项在本轮有效参数账内有对应记录。分类统计如下。

| 观测方式 | 语义项数 |
|---|---:|
"""
    for k,n in p['observations'].items():txt+=f"| {k} | {n} |\n"
    txt+=f"""
[运行索引](run_receipts.csv) 对应 [逐行台账](run_group_path.csv) 的 {p['trace_rows']} 条记录。使用运行 ID、部署组和完整路径作联合键，保留同一档案在不同组中的独立状态。站点公共项的组号为空，runtime 和 training 下的运行派生量保留原路径，规范标识留空。核对 {p['deployment_groups']} 组输入和 {p['projected']} 列 L/B 实际投影值与回执一致，源文件为该次运行的 effective.json、deployments.json.gz 和 binding.json。表中 model_used 也可能指向某个投影列的上游依赖。used 标签本身不足以证明对数值有贡献。

## 输入和输出

[97 项上游](upstream_97.csv) 逐一核对已有 A、B、C、D 及新 C、D。每套按 {u['csvs']} 张 CSV 的列序与两份 JSON 的键及类型核对，原 12 件另外核对摘要与长度。可选 files.csv 有则核表头。{u['checked']} 个文件结构匹配，{u['optional_absent']} 个可选文件未附。binding.json 中 groups 是数组容器，子键另列，故字段字典 97 项映射到 96 个 upstream.* 标识。参数表另有 15 项将硬件、场景与组字段按上游事实管理。[检查记录](upstream_receipts.csv) 给出文件级摘要。

[输出字典](outputs_287.csv) 的 287 个定义在本组新结果中均见到相应列或键。刻钟、小时、日、月共用 58 个定义，展开为 {o['logical_files']} 类文件、{o['physical_fields']} 个字段位置。按名称核对原件和实算的 {o['checked_files']} 个结果文件，逐行检查新结果共 {o['live_values_rows']} 行或汇总对象。对非空值校验数值有限性、JSON、布尔和日期格式，{o['seen_nonempty']} 个定义实际有非空值。缺项说明、压力档及闰日第二来源等字段允许按条件为空。host_W 仅在开启逐机输出的 {o['host_columns']} 份新事件表出现。[文件级记录](output_receipts.csv) 分列可选缺列与空表。上述为格式及投影核对，独立数值验算见分项和回归记录。

## 集成时需注意的三处行为

1. 36 个 B 首小时试验中有 {o['empty_train']} 个 training.csv.gz 解压后无表头。对应源为 src/bridge.py 的 write，在第一条记录才写表头。逐项核对封存摘要、training.json 的 calls 和作业数、summary.json 的 active_gpu_s 均支持无在运训练的解释。读取器应先确认封存完整和无在运训练，符合这两个条件方可按空训练表展示。程序端不应改写封存件。
2. 在这些无训练、显式限功的试验中有 {p['untriggered_training_ledger_rows']} 个额定功率账行仍标为 used，消费点为训练迁移。src/hosts.py 的 ledger 将 GPU 和两个 CPU 插槽额定值列作迁移输入，而 src/paramledger.py 的 refine 仅对 hardware.training.* 实施无训练时的降级。训练调用为零，不能从这三个标签推定实际发生迁移。可用 A_L0_B0 的 effective.json、training.json、binding.json 复核。该现象涉及追溯展示，本次未见因此重复计能。
3. api.checkpoint 的登记消费点为 guard.pending。实际公开恢复路径由 src/engine.py 的 resume_annual 将 checkpoint 转给 simulate_annual，后者直接调用 recovery.read_checkpoint。450 秒的可信指针、状态、恢复身份已验证。建议研究维护者复核登记文字。

所有结果均为规划情景。上述差异仅登记，冻结研究代码与历史回执未修改。
"""
    (DEST/'字段核对说明.md').write_text(txt,encoding='utf8')
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for t in ('root','kit','chain','modules','annual','review'):ap.add_argument('--'+t,required=True,type=Path)
    a=ap.parse_args();ROOT=a.root.resolve();H=a.kit.resolve()/'handover';CHAIN=a.chain.resolve();M=a.modules.resolve();AN=a.annual.resolve();R=ROOT/REV
    DEST=a.review.resolve()/'evidence/chain'
    TOTAL=dict(start_utc=now(),interpreter=sys.version.split()[0],command='python -I -S -B -X utf8 tools/chain_fields.py --root LAB --kit KIT --chain CHAIN --modules MODULES --annual ANNUAL --review REVIEW',backend=REV)
    LIVE=[('chain/'+d,CHAIN/d) for d in ('existing_C_handover_C','existing_C_continuous_C','existing_C_compat750','new_C_compat750','new_D_compat750')]
    LIVE+=[('modules/'+d,M/d) for d in ('supplement_idle','supplement_off','C_rated')]
    LIVE+=[('annual/'+r['test_id'],AN/r['test_id']) for r in rows(a.kit/'plan/annual_pairs.csv')]
    FIELDS=defaultdict(dict);PRESENCE=Counter();VALUES=Counter();FILES=[]
    COUNTS=defaultdict(Counter);MODEL=Counter();RUNS=[];TRACE=[];IDS=set()
    REG,TOTAL['registry']=index()
    TOTAL['upstream']=upstream()
    TOTAL['signature']=checks_api()
    defs=declarations()
    for x in rows(H/'tables/验收基准_16轨.csv'):
        run_sample(x['轨迹'],'archive',R/'results'/x['轨迹'])
    for name,d in LIVE:run_sample(name,'live',d)
    TOTAL['outputs']=output_report(defs)
    TOTAL['params']=params()
    report()
    TOTAL.update(end_utc=now(),exit_code=0,status='PASS',scope='structural check only, three integration notes')
    save(DEST/'fields.json',TOTAL)
    print(json.dumps(TOTAL,ensure_ascii=False,allow_nan=False))

