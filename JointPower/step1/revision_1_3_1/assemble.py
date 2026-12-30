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
    assert len(repeat['commands'])==36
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
    log=(E/'logs/external_98.txt').read_text('utf8')
    cmp=json.loads(log[log.index('{'):log.rindex('}')+1])
    assert cmp['pass'] and not any(cmp['max_delta_by_group'].values())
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
     'R12':(combine(gate(98),a['A09'],a['A10'],a['A11']),'tests/joint_run.py | cases | results | independent.py | evidence/logs/external_98.txt | evidence/facility/check.json | evidence/joint/check.json | evidence/legacy/check.json','98 例与 A09～11。共同比对字段零差，最大差来自热平衡 kJ'),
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
    save(E/'regression_R.json',dict(status='PASS',scope='JointPower Step1 revision 1.3.1, short-term integration and regression only',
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
    assert read(E/'baseline/diagnosis.json')==read(N/'task/reference/baseline_diagnostic.json')
    assert all(x['status']=='PASS' and not x['not_run'] and not x['failed'] for x in rows+aa)
    store(E/'probe_matrix.csv',[dict(x,cause_checked=' | '.join(x['cause_checked'])) for x in probes])
    groups={**special['meter_extra']['by_scope'],**special['features_extra'],'S03':special['history_extra'],'S07':special['cache_extra']}
    score={'S01':gate(13+40+1),'S08':gate(len(aa)+len(rows)+98),
           'S09':combine(gate(7,4),gate(21,16),gate(7,1)),'S10':gate(repeat['compared']+len(repeat['commands'])+1)}
    for k,value in groups.items():
        subset=[v for v in probes if v['scope']==k]
        assert value['tested']==value['passed']
        delta=max([0]+[v for key,v in value.items() if key.startswith('max_') and 'abs' in key])
        score[k]=combine(gate(len(subset),sum(v['new']=='rejected' for v in subset)),
                         gate(value['tested'],value.get('expected_rejections',0),delta))
    assert special['order']['tested']==7 and special['content_faults']['tested']==21
    spec={
        'S01':('task/reference/baseline.json | baseline.py | evidence/baseline_mapping.json | evidence/baseline | evidence/before.json | evidence/preservation.json','13 件附件、40 个定位摘要、1 组旧版诊断。36 符合、26 未满足，符合复现目标。'),
        'S02':('src/schema.py | src/meter.py | tests/meter_extra.py | evidence/meter_extra.json | contracts/meter131.md','B 系列加主机路径专项。差值单位 W，拒绝按调用计。'),
        'S03':('src/checkpoint.py | src/backend.py | tests/history_extra.py | evidence/history_extra.json | evidence/state131 | contracts/state131.md','H01～H09、H12 加历史扩展。18 组有效整算和恢复逐段相等，单位 kWh。'),
        'S04':('src/schema.py | src/gpu.py | tests/meter_extra.py | evidence/meter_extra.json | evidence/boundary/observed/J24.json | evidence/state131/mixed','H10～H11、X 双入口及分摊扩展。含合法近单位权重，差值单位 W。故障未核定和显式拒绝分开。'),
        'S05':('src/features.py | src/catalog.py | tests/features_extra.py | evidence/features_extra.json | evidence/logs/external_resolution.txt','M 加选型扩展，23 例全表回归计入 R03。'),
        'S06':('src/features.py | tests/features_extra.py | evidence/features_extra.json | contracts/features131.md | evidence/logs/external_L4.txt','T、E 加统计与专家扩展。最大差为 token，FLOP 与 byte 单列。'),
        'S07':('src/gpu.py | tests/cache_extra.py | evidence/cache_extra.json | evidence/gpu/tests.json | evidence/paths | contracts/cache131.md','I01 加两级隔离专项。4 项工件故障返回未核定。冷、热拒绝和五入口另见 R13。'),
        'S08':('evidence/regression_R.csv | evidence/regression_A.csv | evidence/joint/check.json | evidence/logs/external_98.txt | results | cases','14 组 R、14 组 A 和 98 例，最大差列只计 98 例跨版本功率和电量。内部拒绝与各量纲差按分表。'),
        'S09':('tests/boundary_check.py | tests/history_check.py | tests/content_faults.py | tests/review131.py | evidence/delivery_trial.json | package.py','排序/ID 7 项，内容 21 项，3 个解压位置各 2 条命令和 1 项清单故障。Windows 实机，POSIX 排序模拟。'),
        'S10':('verify.py | assemble.py | evidence/repeat.json | evidence/preservation.json | package.py | README.md | report.md | handoff_to_step2.md','逐文件、命令和解压预验。最终 ZIP 需配合包外 package_receipt.json，保持未冻结。')}
    with (N/'task/acceptance_template.csv').open(encoding='utf-8-sig') as stream:
        sr=list(csv.DictReader(stream))
    assert set(score)==set(spec)=={r['id'] for r in sr}
    for x in sr:
        k=x['id']
        paths,note=spec[k]
        paths+=' | evidence/special_check.json'
        if k<'S08':paths+=' | evidence/probe_matrix.csv | evidence/after/observed.json'
        for path in paths.split(' | '): assert (N/path).exists(),path
        x.update(score[k],evidence_path=paths,notes=note)
    store(N/'acceptance_matrix.csv',sr)
    save(N/'acceptance.json',dict(status='PASS',scope='JointPower Step1 revision 1.3.1',frozen=False,rows=sr,
         probes={k:v for k,v in special['probes'].items() if k!='rows'},regression_A='evidence/regression_A.csv',
         regression_R='evidence/regression_R.csv',center=special['center'],full_repeat=repeat['compared'],
         delivery_gate='Also require package_receipt.json PASS for the distributed ZIP.',
         notes='计数为各表判据执行次数，内容可能重用。显式预期拒绝属于通过的子集。逻辑项零差表示未发现判定差异。'))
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
