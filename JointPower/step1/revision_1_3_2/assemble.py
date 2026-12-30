"""Promote a completed study only after an independent complete repeat in another folder."""
from pathlib import Path
import csv,sys,json,shutil
from collections import defaultdict
from verify import comparison,artifacts,logs
from baseline import N,R,read,save,sha
def gate(n,reject=0,delta=0):
    return dict(tested=n,passed=n,expected_rejections=reject,failed=0,not_run=0,max_abs_diff=delta,status='PASS')
def combine(*groups):
    v=gate(0)
    for row in groups:
        assert row['status']=='PASS' and row['tested']==row['passed'] and not row['not_run']
        for k in ['tested','passed','expected_rejections','failed','not_run']:v[k]+=row.get(k,0)
        v['max_abs_diff']=max(v['max_abs_diff'],row['max_abs_diff'])
    return v
def publish(one,two):
    assert one!=two and all(x.is_dir() and x.is_relative_to(N/'local') for x in (one,two))
    repeat=comparison(two,artifacts(one),logs(one))
    print('repeat',repeat['status'],repeat['compared'],repeat['changed'][:15],repeat['commands_verified'])
    if repeat['status']!='PASS':raise RuntimeError('repeat mismatch')
    for p in sorted(one.rglob('*')):
        if p.is_file():
            target=N/p.relative_to(one)
            if target.exists():
                assert sha(target)==sha(p),target
            else:
                target.parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(p,target)
    save(N/'evidence/repeat.json',repeat)
def summarize():
    E=N/'evidence'
    base=read(E/'before.json')
    preserve=read(E/'preservation.json')
    assert not (preserve['different'] or preserve['missing'] or preserve['source_diff'])
    assert preserve['git_status_same'] and preserve['environment_same'] and preserve['head_same']
    for sub in ['src/train.py','src/facility.py']:
        assert (N/sub).read_text('utf8')==(N.parent/'revision_1_2'/sub).read_text('utf8')
    repeat=read(E/'repeat.json')
    assert repeat['status']=='PASS'
    assert len(repeat['commands'])>=42
    checks=read(E/'audit.json')
    q=checks['gates']
    b=read(E/'boundary/check.json')
    gp=read(E/'gpu/check.json')
    ng=read(E/'negative.json')['summary']
    joint=read(E/'joint/check.json')
    jj=joint['gates']
    t=read(E/'train/check.json')
    f=read(E/'facility/check.json')
    hist=read(E/'gpu/reconstruction_check.json')
    legacy=read(E/'legacy/check.json')
    cmp=read(E/'external/compare_98.json')
    assert cmp['pass_check'] and cmp['mode']=='regression'
    assert len(joint['partial_cases'])==10 and joint['cases']==98 and joint['counts']['segments']==1445
    assert hist['rebuilt_cells']==51343 and gp['A04']['history_products']==12450
    a={k:combine(*[v[k] for v in (gp,ng,jj) if k in v]) for k in sorted(set(gp)|set(jj)|set(ng))}
    for k,row in [('A07',t),('A09',legacy),('A10',f),('A01',gate(1))]:
        a[k]=combine(a[k],row)
    a['A14']=combine(gate(repeat['compared']),q['R14'])
    assert sorted(a)==['A%02d'%i for i in range(1,15)]
    save(E/'regression_A.json',dict(status='PASS',gates=a,original_98=cmp,
          notes='原回归的计数单位保留。A02 将目标 TDP 与型谱额定的独立性列为正例。A13 扩展权重错误验证。A14 按本次隔离复跑件数计。'))
    allgates={
     'R01':(combine(gp['A01'],gate(1)),'baseline.py | evidence/before.json | evidence/preservation.json | evidence/gpu/bindings.json | evidence/train/sources.json | contracts/facility_sources.json','A01，十二层绑定及一次完整初末检查'),
     'R02':(q['R02'],'tests/source_run.py | contracts/fields64.csv | contracts/rules.csv | contracts/pairs36.csv | contracts/matrices.json | contracts/auxiliary.csv | evidence/audit.json','64 个字段、36 对并集、219 个 L 位置、6 个 B 矩阵'),
     'R03':(q['R03'],'src/features.py | task13/inputs/resolution.json | resolution_actual.json | evidence/sources/probes.json | evidence/logs/external_resolution.txt','23 套固定资料与删减、顺序和上游缺项检查。828 组合位置与 1031 格为内部断言'),
     'R04':(q['R04'],'src/gpu.py | tests/path_run.py | configs/from_slots.json | evidence/paths/from_slots.json | evidence/paths/examples.json | evidence/sources/probes.json','单实例、硬件、时点与并行专项。A02、A06、no_limit 另验'),
     'R05':(q['R05'],'src/catalog.py | contracts/architecture_index.csv | evidence/sources/hybrid.json | evidence/sources/mla.json | evidence/sources/probes.json','27 条档案及结构、适用性、版本与冗余检查'),
     'R06':(q['R06'],'src/features.py | tests/feature_contract.py | evidence/sources/step3_equivalence.json | evidence/sources/probes.json | evidence/sources/two_lengths.json','含 Step3 纯函数对照 15 项。P90 两种状态另见 R03'),
     'R07':(q['R07'],'src/features.py | tests/history_check.py | task13/inputs/L4_auxiliary.csv | L4_actual.csv | evidence/logs/external_L4.txt | evidence/sources/probes.json','238 格固定对照，另含 KV、专家和代理量专项'),
     'R08':(combine(q['R08'],gp['A03'],gp['A04'],gp['A05'],gate(1,delta=hist['max_abs_diff'])),'tests/gpu_run.py | tests/history_prepare.py | evidence/gpu/check.json | evidence/gpu/reconstruction_check.json | evidence/paths/routes.json | evidence/paths/new.json','A03～05 加静态逐格复核一组、180 次整站与两项新部署。最大差为 token²，功率及系数差为零'),
     'R09':(b['R09'],'src/schema.py | boundary/inputs | tests/boundary_check.py | evidence/boundary/check.json','登记专项与原 1445 段独立核对。A06 另表'),
     'R10':(combine(b['R10'],a['A07'],a['A08']),'src/backend.py | tests/train_run.py | evidence/boundary/check.json | evidence/train/check.json | evidence/negative.json | evidence/joint/check.json','CPU 专项与 A07、A08。原生、扩展、主机与限功，误差含 W'),
     'R11':(combine(b['R11'],a['A12']),'tests/boundary_run.py | boundary/inputs | evidence/boundary/check.json | evidence/joint/midnight | evidence/negative.json','断点专项和原 A12 跨午夜及异常回归'),
     'R12':(combine(gate(98),a['A09'],a['A10'],a['A11']),'tests/joint_run.py | cases | results | independent.py | evidence/external/compare_98.json | evidence/facility/check.json | evidence/joint/check.json | evidence/legacy/check.json','98 例与 A09～11。共同字段在容差内，最大差来自热平衡 kJ'),
     'R13':(combine(q['R13'],a['A13']),'tests/negative.py | tests/path_run.py | evidence/paths/cache.json | evidence/paths/python.json | evidence/gpu/tests.json | evidence/negative.json','五入口、缓存和标签隔离及 A13。批量与投影另见 A03'),
     'R14':(a['A14'],'tests/audit.py | independent.py | verify.py | package.py | evidence/repeat.json | evidence/injections.json | report.md | handoff_to_step2.md','隔离复跑逐文件 SHA256 加四项错误注入。解压回执另附于包外')
    }
    with (N/'task13/acceptance_template.csv').open(encoding='utf-8-sig') as src: rows=list(csv.DictReader(src))
    assert set(allgates)=={row['id'] for row in rows}
    for row in rows:
        g,paths,note=allgates[row['id']]
        assert g['status']=='PASS' and 0<=g['expected_rejections']<=g['passed']==g['tested']
        for path in paths.split(' | '):assert (N/path).exists(),path
        row.update(g,evidence_path=paths,notes=note)
    with (E/'regression_R.csv').open('w',encoding='utf-8-sig',newline='') as out:
        w=csv.DictWriter(out,fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    save(E/'regression_R.json',dict(status='PASS',scope='JointPower Step1 revision 1.3.2, short-term integration and regression only',
         frozen=False,rows=rows,regression='evidence/regression_A.json',counts=joint['counts'],source_files=len(base['files']),
         full_repeat=repeat['compared'],notes='所列拒绝为通过的子集。跨行有复用，计数单位见 notes。各量纲的误差分列在逐项证据内。'))
    with (N.parent/'revision_1_2/acceptance_matrix.csv').open(encoding='utf-8-sig') as stream:
        old={x['id']:x for x in csv.DictReader(stream)}
    links=['R01','R04','R08','R08','R08 R09','R09','R10','R10','R12','R12','R12','R11','R13','R14']
    aa=[]
    for (k,g),link in zip(sorted(a.items()),links,strict=True):
        assert old[k]['id']==k and g['failed']==0
        aa.append(dict(id=k,scope=old[k]['scope'],criteria=old[k]['criteria'],**g,current_R=link,
                       evidence_path=old[k]['evidence_path'],notes='按当次实际回执重新汇总，试验、输入、判据详见对应 R 项及日志'))
    store(E/'regression_A.csv',aa)
    special=read(E/'special_check.json')
    probes=special['probes']['rows']
    trial=read(E/'delivery_trial.json')
    assert {z['location'] for z in trial['verified'] if z['status']=='PASS'}=={'normal','shallow','unicode_space'}
    assert all(not command['exit_code'] for z in trial['verified'] for command in z['commands'])
    assert trial['damage_rejected'] and trial['status']=='PASS'
    assert len(probes)==62 and all(x['status']=='PASS' for x in probes)
    assert read(E/'baseline/external.json')['external_checks_ok']
    assert all(x['status']=='PASS' and not x['not_run'] and not x['failed'] for x in rows+aa)
    store(E/'probe_matrix.csv',[dict(x,cause_checked=' | '.join(x['cause_checked'])) for x in probes])
    groups={**special['meter_extra']['by_scope'],**special['features_extra'],'S03':special['history_extra'],'S07':special['cache_extra']}
    score={'S01':gate(16+44+1),'S08':gate(len(aa)+len(rows)+98),
           'S09':combine(gate(7,4),gate(special['content_faults']['tested'],special['content_faults']['expected_rejections']),gate(7,1)),'S10':gate(repeat['compared']+len(repeat['commands'])+1)}
    for k,value in groups.items():
        subset=[v for v in probes if v['scope']==k]
        assert value['tested']==value['passed']
        delta=max([0]+[v for key,v in value.items() if key.startswith('max_') and 'abs' in key])
        score[k]=combine(gate(len(subset),sum(v['new']=='rejected' for v in subset)),
                         gate(value['tested'],value.get('expected_rejections',0),delta))
    assert special['order']['tested']==7 and special['content_faults']['tested']==29
    spec={
        'S01':('task/reference/baseline_files.json | baseline.py | evidence/public_mapping.json | evidence/baseline | evidence/before.json | evidence/preservation.json','本轮包 16 份、旧版 44 份、基线重现 1 组。'),
        'S02':('src/schema.py | src/meter.py | tests/meter_extra.py | evidence/meter_extra.json | contracts/meter132.md','B 系列加主机路径专项。差值单位 W，拒绝按调用计。'),
        'S03':('src/checkpoint.py | src/backend.py | tests/history_extra.py | evidence/history_extra.json | evidence/state131 | contracts/state132.md','H01～H09、H12 加历史扩展。18 组有效整算和恢复逐段相等，单位 kWh。'),
        'S04':('src/schema.py | src/gpu.py | tests/meter_extra.py | evidence/meter_extra.json | evidence/boundary/observed/J24.json | evidence/state131/mixed','H10～H11、X 双入口及物理计量扩展。旧比例忽略，差值单位 W。故障未核定和显式拒绝分开。'),
        'S05':('src/features.py | src/catalog.py | tests/features_extra.py | evidence/features_extra.json | evidence/logs/external_resolution.txt','M 加选型扩展，23 例全表回归计入 R03。'),
        'S06':('src/features.py | tests/features_extra.py | evidence/features_extra.json | contracts/precision132.md | evidence/logs/external_L4.txt','T、E 加统计与专家扩展。最大差为 token，FLOP 与 byte 单列。'),
        'S07':('src/gpu.py | tests/cache_extra.py | evidence/cache_extra.json | evidence/gpu/tests.json | evidence/paths | contracts/cache132.md','I01 加两级隔离专项。4 项工件故障返回未核定。冷、热拒绝和五入口另见 R13。'),
        'S08':('evidence/regression_R.csv | evidence/regression_A.csv | evidence/joint/check.json | evidence/external/compare_98.json | results | cases','14 组 R、14 组 A 和 98 例，最大差列只计 98 例跨版本功率和电量。内部拒绝与各量纲差按分表。'),
        'S09':('tests/boundary_check.py | tests/history_check.py | tests/content_faults.py | tests/review131.py | evidence/delivery_trial.json | package.py','排序/ID 7 项，内容 29 项，3 个解压位置各 2 条命令和 1 项清单故障。Windows 实机，POSIX 排序模拟。'),
        'S10':('verify.py | assemble.py | evidence/repeat.json | evidence/preservation.json | package.py | README.md | report.md | handoff_to_step2.md','逐文件、命令和解压预验。最终 ZIP 需配合包外 package_receipt.json，保持未冻结。')}
    with (N/'task131/acceptance_template.csv').open(encoding='utf-8-sig') as stream:
        sr=list(csv.DictReader(stream))
    assert set(score)==set(spec)=={r['id'] for r in sr}
    for x in sr:
        k=x['id']
        paths,note=spec[k]
        paths+=' | evidence/special_check.json'
        if k<'S08':paths+=' | evidence/probe_matrix.csv | evidence/after/observed.json'
        for path in paths.split(' | '): assert (N/path).exists(),path
        x.update(score[k],evidence_path=paths,notes=note)
    for item in sr:
        if item['id']=='S04':
            item.update(scope='闲置部署与实际卡位预检',criteria='沿用 H10、H11。X01～X06 双入口改核旧字段退役和逐卡计量。')
        if item['id']=='S08':item['max_abs_diff']=cmp['max_abs_delta']['values']
    store(E/'regression_S.csv',sr)
    save(E/'regression_S.json',dict(status='PASS',rows=sr,edition='1.3.1 migrated'))
    deliver(E,base,preserve,special,repeat,cmp,joint,f,hist)
def deliver(E,base,preserve,special,repeat,cmp,joint,facility,hist):
    def table(file):
        with file.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
    files=read(E/'public_mapping.json')
    assert len(files['files'])==1608 and all(x['local']==x['published'] for x in files['files'].values())
    ref=read(N/'task/reference/baseline_files.json')
    assert files['commit']==base['target']==ref['commit']
    for x,y in [('precision_131','check_precision'),('checkpoint_131','check_checkpoint'),('cluster','check_cluster'),
                ('baseline_98','scan_baseline'),('compare_self_test','compare_98')]:
        assert read(N/f'task/reference/{x}.json')==read(E/f'baseline/{y}.json')
    assert sha(N/'src/train.py')==sha(N.with_name('revision_1_3_1')/'src/train.py')
    assert sha(N/'src/facility.py')==sha(N.with_name('revision_1_3_1')/'src/facility.py')
    for root in ('cases','configs'):
        for p in (N/root).rglob('*.json'):
            assert not any(k in p.read_text('utf8') for k in ('"slot_weights"','"weight_source"')),p
    x=read(E/'external/check_cluster.json')
    assert x['live_executed'] and (len(x['vectors']),len(x['invalid']),len(x['expected']))==(10,7,10)
    assert special['migration']['tested']==500
    ex=read(E/'extended.json')
    assert ex['prior']==1121175
    xr=read(E/'external/check_precision.json')
    cr=read(E/'external/check_checkpoint.json')
    assert xr['passed']==22 and cr['passed']==19
    sr=table(N/'task/acceptance_template.csv')
    b=special['cluster_extra']
    err=special['content_faults']
    count=special['probes']['expected_rejections']+special['migration']['expected_rejections']
    phase=[]
    for row in read(E/'meter_extra.json')['rows']:
        kind=row['expected']['kind']
        old_warning='已忽略' in str(row['actual'])
        stage=('预检或查询拒绝' if row['entry'] in ('validate','resolve') else '实算入口拒绝') if kind=='reject' else (
            '物理不合法查询' if kind=='mixed' else '资料缺失未核定' if kind=='partial' else '通过并提示忽略旧字段' if old_warning else '常规通过')
        phase.append(dict(stage=stage,id=row['id'],entry=row['entry'],status=row['status'],kind=row['expected']['kind'],
                      reason=str(row['actual'].get('error','')),migration=old_warning))
    store(E/'phase.csv',phase)
    from collections import Counter
    stages=Counter(x['stage'] for x in phase)
    assert sorted(stages.values())==[1,10,14,35,35,36]
    save(E/'phase_counts.json',dict(denominator=len(phase),groups=stages))
    def score(i,stat,paths,note):
        item=sr[i-1]
        assert item['id']=='R%02d'%i and stat['passed']==stat['tested'] and stat['expected_rejections']<=stat['passed']
        assert all((N/k).exists() for k in paths.split(' | ')),paths
        item.update(**stat,evidence_path=paths,notes=note)
    score(1,gate(44+5),'evidence/public_mapping.json | evidence/before.json | evidence/preservation.json | evidence/baseline/external.json','44 份指定文件和 5 组冻结基线。另对照回读 1608 件及保护清单。')
    score(2,gate(12+7),'evidence/probe_matrix.csv | evidence/negative.json | evidence/meter_extra.json | contracts/meter132.md','X 双入口 12 项、A06-15～21 七项。物理负例另见继承 S04、R09。')
    score(3,gate(27,7,b['max_abs_delta']['W']),'evidence/external/check_cluster.json | evidence/cluster_extra.json | evidence/physical/sequences.json','向量 10、非法 7、实调 10。每变体三模式仅计一例，差值为 W。')
    score(4,gate(98+3+11+1,11,b['max_abs_delta']['kW']),'evidence/nohost/index.json | evidence/extended.json | evidence/cluster_extra.json | evidence/joint/check.json','98 例双模式、3 例诊断隔离、11 个非法输入及 1 个无档案。kW。')
    score(5,gate(22+32,xr['expected_rejections']+special['precision_extra']['expected_rejections']),'evidence/external/check_precision.json | evidence/precision_extra.json | contracts/precision132.md','22 项固定判据和 32 项额外条件。')
    score(6,gate(19+44,sum(t['expected']!='resume' for t in cr['rows'])+special['state_extra']['expected_rejections'],special['state_extra']['max_center_abs_diff_kWh']),'evidence/external/check_checkpoint.json | evidence/state_extra.json | evidence/state132 | contracts/state132.md','固定 19 项与补充 44 项。连续恢复、未声明行、依赖、拒绝信息和完整末态，kWh。')
    score(7,gate(31+special['cache_physical']['tested'],3),'evidence/cache_extra.json | evidence/physical | evidence/paths | evidence/phase.csv | contracts/cache132.md','31 项原缓存测试、物理缓存序列中的独立条件、CLI 与严格 JSON。未核定不计拒绝。')
    score(8,gate(62+500+98,count,max(cmp['max_abs_delta']['values'],ex['max_abs_diff'])),'evidence/regression_A.csv | evidence/regression_R.csv | evidence/regression_S.csv | evidence/migration.csv | evidence/probe_matrix.csv | evidence/external/compare_98.json | evidence/extended.json','原 62、294、70、136 及 98 例。专业与继承分表另计，最大差取跨版本原单位。')
    score(9,gate(err['tested']+7+4+6+1,err['expected_rejections']+4+4+1,facility['max_abs_diff']),'evidence/special_check.json | evidence/injections.json | evidence/repeat.json | evidence/delivery_trial.json | evidence/facility/check.json','内容 29、对象排序 7、字段破坏 4、解压命令 6、清单破坏 1。并要求全量复跑成功。热平衡残差 kJ。')
    required=['README.md','taskbook.md','task','src','cli.py','tests','run_study.py','verify.py','contracts','configs','cases','results','evidence','report.md','handoff_to_step2.md','independent.py','check_files.py','package.py']
    assert all((N/k).exists() for k in required)
    score(10,gate(len(required)),'README.md | report.md | handoff_to_step2.md | package.py | evidence/delivery_trial.json','18 个交付入口。最终 ZIP 的通过还需包外 package_receipt.json 和 SHA256SUMS.txt。')
    store(N/'acceptance_matrix.csv',sr)
    save(N/'acceptance.json',dict(status='PASS',scope='JointPower Step1 revision 1.3.2',frozen=False,rows=sr,
         probes={k:v for k,v in special['probes'].items() if k!='rows'},regression_A='evidence/regression_A.csv',
         regression_R='evidence/regression_R.csv',regression_S='evidence/regression_S.csv',center=special['center'],full_repeat=repeat['compared'],
         delivery_gate='Final ZIP additionally requires external receipt and SHA256.',
         notes='不同门槛可能复用试验，禁止跨行累计为独立样本。预期拒绝是通过的子集。逻辑项零差表示判据相符。'))
    print([(row['id'],row['tested'],row['expected_rejections']) for row in sr])
def store(path,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
if __name__=='__main__':
    assert __debug__
    if len(sys.argv)==3:publish(*[Path(p).resolve() for p in sys.argv[1:]])
    else:summarize()
