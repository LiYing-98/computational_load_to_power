"""B1 lifecycle regression. Baseline mode uses a private, read-only copy of b4a9213."""
import csv,json,sys,hashlib,shutil,tempfile
from pathlib import Path
R=Path(__file__).resolve().parents[1]
def write(path,rows,fields=()):
    path.parent.mkdir(exist_ok=True,parents=True)
    names=list(dict.fromkeys([*fields,*(k for row in rows for k in row)]))
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=names,lineterminator='\n');w.writeheader();w.writerows(rows)
def before():
    # Import the original sources from the independent snapshot. Replace data reads
    # only in memory; block writes from coverage() in case the baseline changed.
    base=R/'.runtime/revision_before/public'
    sys.path[:0]=[str(base),str(base/'src')]
    import lookup as api
    import common4 as sources
    for name in ['lookup.py','src/interface4.py']:
        actual=hashlib.sha256((base/name).read_bytes()).hexdigest()
        recorded=next(x['public_sha256']for x in api.read(R/'revision/baseline/files.csv')if x['path']==name)
        assert actual==recorded
    data={k:api.read(k)for k in ['idle/anchors.csv','idle/windows.csv','idle/hosts.csv','idle/socket_readings.csv']}
    api.read=lambda k:data[k]
    def accepted(identifier):
        return api.query(dict(record_id=identifier,target='C0',mode='P'))[0]['accepted']
    clone='B1_LOCAL_ONLY';original='IJAVA_0'
    for k,field in [('idle/anchors.csv','case_id'),('idle/windows.csv','window_id'),('idle/socket_readings.csv','window_id')]:
        data[k]+=[dict(r,**{field:clone})for r in data[k]if r[field]==original]
    data['approval/reviews.csv']=[dict(record_id=clone,scope='original',state='approved')]
    entries=[]
    def add(test,description,expected,actual):
        entries.append(dict(test=test,baseline='b4a9213',change=description,expected=expected,actual=actual,problem=expected!=actual))
    add('B1a','仅在内存复制并改名，新增原机批准清单但旧接口仍硬编码唯一 ID',True,accepted(clone))
    add('B1b','清单未授权旧 ID，旧查询仍将其读作原机批准',False,accepted(original))
    data['idle/anchors.csv']=[x for x in data['idle/anchors.csv']if x['case_id']!=original]
    add('B1c','撤下旧锚点后不重启同一 Python 进程，缓存仍返回旧值',False,accepted(original))
    api.database.cache_clear()
    add('B1d','清除缓存后重查撤下的锚点',False,accepted(original))
    sys.modules['evidence4']=sources
    import interface4 as original_module
    def reject_write(*a,**kw):raise RuntimeError('baseline read-only')
    original_module.out=reject_write
    original_module.W[clone]=dict(original_module.W[original],window_id=clone)
    try:original_module.coverage()
    except AssertionError:result='AssertionError'
    else:result='ok'
    add('B1e','仅在内存插入第二条带有 CPU_mean_W 的证据窗，原覆盖流程因快照断言停止','ok',result)
    assert [x['problem']for x in entries]==[True,True,True,False,True]
    write(R/'revision/b1_before.csv',entries)
    print(entries)
if __name__=='__main__'and '--before'in sys.argv:
    if not __debug__:raise RuntimeError('assertions required')
    before();sys.exit(0)


def after():
    import importlib.util
    sys.path[:0] = [str(R), str(R/'src')]
    import lookup as api
    import common4
    from approval4 import load_register, TABLES, SCOPES, DELTAS
    captured = []

    def check(name, expected, actual):
        passed = expected == actual
        captured.append(dict(test='B1_%02d' % (1+len(captured)), check=name,
                             expected=json.dumps(expected, ensure_ascii=False),
                             actual=json.dumps(actual, ensure_ascii=False), passed=passed))
        if not passed:
            raise AssertionError((name, expected, actual))

    live = load_register(R)
    check('真实审核五项权限，依次为原机、事前、增量、整机、余项', [1, 0, 0, 0, 0],
          [len(live.grants[k]) for k in SCOPES])
    check('真实快照仅原机 IJAVA', ['IJAVA_0'], list(live.grants['original']))
    check('真实原机单项 W/台', 20.85, api.query(dict(record_id='IJAVA_0',mode='P',target='C0'))[0]['value_W'])
    check('真实策略未披露', ['', ''], [live.hosts['IJAVA'][k] for k in ('bios_policy', 'governor')])
    check('真实证据非空正式功率键', ['IJAVA_0'], [k for k,w in live.windows.items() if w['CPU_mean_W']])
    check('真实候选无正式增量', 0,
          sum(r['can_'+k] == 'True' for r in live.pairs.values() for k in DELTAS))
    targets = list(live.targets.values())
    check('真实目标组、项、适用项、命中项', [104, 728, 659, 0],
          [len({t['target_id'][:4] for t in targets}), len(targets),
           sum(t['applicability'] == 'server' for t in targets), sum(bool(live.hits(t)) for t in targets)])
    # The production coverage function needs only the published data, not the
    # repository's raw upstream imports. Redirect its output to in-memory tables.
    spec = importlib.util.spec_from_file_location('_b1_interface', R/'src/interface4.py')
    interface = importlib.util.module_from_spec(spec)
    old = sys.modules.get('evidence4')
    sys.modules['evidence4'] = common4
    try:
        spec.loader.exec_module(interface)
    finally:
        if old is None:
            del sys.modules['evidence4']
        else:
            sys.modules['evidence4'] = old
    rendered = {}
    interface.out = lambda name, rows, *columns: rendered.update({name:list(rows)})
    interface.targets = targets
    interface.coverage()
    for path in ('parameters/coverage.csv', 'parameters/coverage_counts.csv'):
        check('真实覆盖重算与已发布 '+path+' 一致', True,
              [{k:str(v) for k,v in row.items()} for row in rendered[path]] == api.read(path))
    tmp = R/'.runtime'
    tmp.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=tmp, prefix='b1_') as name:
        root = Path(name)
        api.ROOT = root
        interface.R = root
        # A synthetic server and its two packages. No test data reach production.
        t = live.targets['D098_C0']
        source = dict(source_id='test-only', version='1', url='urn:b1:test', locator='隔离测试')
        host = dict(host_id='unit-only', source_id=source['source_id'], host_id_quality='已核实单机',
                    platform=t['platform'], node_unit='server', cpu_model=t['cpu_model'],
                    sockets_installed=t['sockets'], bios_policy=t['policy'], gpu_installed='4',
                    host_evidence_id='isolated')
        window = dict(window_id='new', source_id=source['source_id'], host_id=host['host_id'],
                      state='S0', status='formal_observed', state_quality='已确认', mode='idle',
                      deployment_id=t['deployment_id'], policy=t['policy'], state_proof='隔离空机日志',
                      background='固定', stat='同步均值', duration_s='300', CPU_port='test packages',
                      CPU_scope='双封装合计', DRAM_scope='排除', meter_class='已核实全机封装',
                      raw_unit='W', display_unit='W/台', meter_scope_key='all_packages',
                      cpu_raw_value='110', CPU_mean_W='110')
        readings = [dict(row_id='pkg'+k, domain='package', window_id='new', socket_id=k,
                         read_status='已核实', meter_port=window['CPU_port'], unit='W', value=p)
                    for k,p in [('1','50'), ('2','60')]]
        original = api.read(R/'approval/reviews.csv')[0]
        prior = dict(live.windows['IJAVA_0'], window_id='renamed')
        clone = [dict(r, window_id='renamed') for r in live.readings['IJAVA_0']]
        topology = dict(host_id=host['host_id'], domain='package', verified=True,
                        installed_ids=['1','2'], aliases={'1':'1', '2':'2', 'socket-1':'1'})
        review = dict(source_id=source['source_id'], source_version='1', host_id=host['host_id'],
                      review_id='original1', scope='original', target_id='', target='C0',
                      record_id='new', revision='1', state='approved', reviewed_on='2026-12-20',
                      reviewer='isolated', topology=json.dumps(topology), topology_proof='隔离拓扑',
                      basis='隔离记录', transfer_basis='', evidence_sha256='')
        planning = dict(review, scope='planning', review_id='planning1',
                        target_id=t['target_id'], transfer_basis='隔离兼容性复核')
        q = dict(target='C0', mode='P', host_id=host['host_id'], record_id='new')
        plan = dict(target=t['target'], mode='P', target_id=t['target_id'], platform=t['platform'],
                    cpu_model=t['cpu_model'], sockets=t['sockets'], policy=t['policy'],
                    deployment=t['deployment_id'])
        reg = lambda: load_register(root)

        def query(request):
            return api.query(request)[0]

        def hit_count():
            return sum(bool(registry.hits(x)) for registry in [reg()] for x in targets)

        def observed(w):
            return dict(w, row_type='observation', cpu_record_id=w['window_id'], unit='W/台',
                        to_state=w['state'], CPU_after_W=w['CPU_mean_W'])

        def state_permissions(**changes):
            row = dict(observed(window), **changes)
            reg().apply(row)
            return [row['eligible_'+k] for k in ('cpu','node','residual')]

        def coverage():
            registry = reg()
            interface.W, interface.H = registry.windows, registry.hosts
            interface.P = list(registry.pairs.values())
            interface.coverage()
            return [sum(row['formal_available'] for row in rendered['parameters/coverage.csv']),
                    sum(row['admitted'] for row in rendered['parameters/coverage_counts.csv']),
                    sum(row['strict_C0'] for row in rendered['scope/extension.csv'])]

        def publish(*events):
            write(root/TABLES[-1], list(events), review.keys())

        def signed(event):
            return dict(event, evidence_sha256=reg().fingerprint(event))

        def update(w=window, rows=readings, h=host):
            write(root/TABLES[1], [h])
            write(root/TABLES[2], [w])
            write(root/TABLES[3], rows)

        write(root/TABLES[0], [source, live.sources['IJAVA']])
        write(root/TABLES[1], [host, live.hosts['IJAVA']])
        write(root/TABLES[2], [window, prior])
        write(root/TABLES[3], readings + clone)
        write(root/TABLES[4], [], ['pair_id'])
        write(root/TABLES[5], targets)
        publish(dict(original, record_id='renamed'))
        check('复制并改名，沿用原摘要不获准', False,
              query(dict(mode='P', target='C0', record_id='renamed'))['accepted'])
        update()
        publish()
        check('完整证据未批准', [False, False, False], state_permissions())
        check('原机未批准拒查', False, query(q)['accepted'])
        check('未授权全部保留缺口', [0,0,0], coverage())
        own, transfer = signed(review), signed(planning)
        publish(own)
        check('仅原机授权，值为 W/台', 110, query(q)['value_W'])
        check('原机不自动授权整机或余项', [True,False,False], state_permissions())
        check('同型异机不得查原机', False, query(dict(q,host_id='other'))['accepted'])
        check('无目标许可不迁移', False, query(plan)['accepted'])
        check('仅原机时真实覆盖函数', [0,0,1], coverage())
        publish(own, signed(dict(planning,transfer_basis='')))
        check('迁移缺独立依据', [0,False], [hit_count(),query(plan)['accepted']])
        publish(own, transfer)
        check('指定目标获准命中一项', [1,1,1], coverage())
        check('同一目标可查指定值', [True,110], [query(plan)['accepted'],query(plan)['value_W']])
        check('事前许可限定目标 ID', False, query(dict(plan,target_id='D099_C0'))['accepted'])
        for key in ('platform','deployment','policy','cpu_model','sockets','target_id'):
            check('事前缺 '+key, False, query({k:v for k,v in plan.items() if k!=key})['accepted'])
        check('事前策略冲突', False, query(dict(plan,policy='eco'))['accepted'])
        check('事前不授权具名其他主机', False, query(dict(plan,host_id='other'))['accepted'])
        publish(own, transfer, transfer)
        write(root/TABLES[2], [window, window])
        check('重复证据和同一审核事件均不重复计数', [1,1,1], coverage())
        check('相同证据重复导入只返回一条', 1, len(api.query(plan)))
        update()
        publish(transfer, own, dict(transfer,review_id='planning2',revision='2',state='revoked'))
        check('同进程追加撤销后恢复初始事前覆盖', [0,0,1], coverage())
        check('撤销只影响指定权限', [False,True], [query(plan)['accepted'],query(q)['accepted']])
        publish(own, transfer, dict(transfer,review_id='conflict',state='revoked'))
        check('相同版本冲突保留缺口', [False,0], [query(plan)['accepted'],hit_count()])
        publish(own, transfer)
        check('首次读取后保持原值', 110, query(q)['value_W'])
        update(dict(window,CPU_mean_W='111',cpu_raw_value='111'), [dict(readings[0],value='51'),readings[1]])
        check('等长读数改变令缓存与原审核失效', [False,False,0],
              [query(q)['accepted'],query(plan)['accepted'],hit_count()])
        update()
        check('恢复摘要绑定的原证据', [True,1], [query(q)['accepted'],hit_count()])
        write(root/TABLES[0],[dict(source,version='2')])
        check('来源版本变更', [False,0], [query(q)['accepted'],hit_count()])
        write(root/TABLES[0],[source])
        for label, w, rows in [
                ('缺一路', dict(window,cpu_raw_value='50', CPU_mean_W='50'), readings[:1]),
                ('第二个别名实为同一插槽',window,[readings[0],dict(readings[1],socket_id='socket-1')]),
                ('状态错误',dict(window,state='S1'),readings),
                ('策略冲突',dict(window,policy='eco'),readings),
                ('通道边界',dict(window,meter_scope_key='one_channel'),readings),
                ('代理量混入',dict(window,cpu_proxy_W='110'),readings),
                ('读数与合计不符',dict(window,CPU_mean_W='111'),readings)]:
            update(w,rows)
            publish(signed(review),signed(planning))
            check('重新绑定仍须通过证据检查 '+label, [False,False,0],
                  [query(q)['accepted'],query(plan)['accepted'],hit_count()])
        update()
        node = dict(review,scope='node',review_id='node1')
        residual = dict(review,scope='residual',review_id='residual1')
        publish(signed(node), signed(residual))
        check('只改授权不补计量证明', [False]*3, state_permissions())
        node_window = dict(window, N_port='AC', G_port='all', sync_proof='isolated',
                           meter_alignment='same_window_weight', N_scope='whole_server_AC',
                           G_scope='all_installed_cards', gpu_count='4', no_overlap='True',
                           N_measured_W='600', G_measured_W='400', independent_residual_proof='isolated')
        update(node_window)
        publish(signed(residual))
        check('余项独立授权', [False,False,True], state_permissions())
        publish(signed(node))
        check('节点独立授权', [False,True,False], state_permissions())
        check('已核节点仅限指定状态', 600, query(dict(q,target='N',to_state='S0'))['value_W'])
        check('不能用整机授权查单项', False, query(q)['accepted'])
        check('仅有节点授权时目标覆盖不变', 0, hit_count())
        update(dict(node_window,gpu_count='3'))
        publish(signed(node),signed(residual))
        check('全卡不完整两项均拒用', [False]*3, state_permissions())
        update()
        run = dict(window,window_id='run',state='S2',mode='online',model='test',engine='vLLM',
                   requests='450',cpu_raw_value='120',CPU_mean_W='120',state_proof='隔离请求日志')
        write(root/TABLES[2], [window, run])
        write(root/TABLES[3], readings + [dict(r,window_id='run',row_id=r['row_id']+'r',value='60')
                                        for r in readings])
        pair = dict(pair_id='pair',host_id=host['host_id'],source_id=source['source_id'],
                    from_window_id='new',to_window_id='run',pair_kind='S0_S2',baseline_id='new',
                    dependency_group='test',valid_controls='True',state_quality='已确认',unit='W/台',
                    from_unit='W/台',to_unit='W/台',boundary_gap='',meter_class='已核实全机封装',
                    time_gap_s='30',chronology='verified',proxy_delta_W='',reported_delta_W='',
                    estimated_delta_W='',scenario_delta_W='')
        write(root/TABLES[4],[pair])
        delta = dict(review,record_id='pair',target='dC02',scope='delta',review_id='delta1')
        contrast = dict(observed(run),row_type='candidate_pair',pair_id='pair',unit='W/台',
                        can_dC02=True,dC02_W=999,from_state='S0',CPU_before_W='110',window_ids='new run')
        publish(own)
        reg().apply(contrast)
        check('原有标志不能旁路正式增量审核', [False,''],[contrast['can_dC02'],contrast['dC02_W']])
        publish(signed(delta))
        reg().apply(contrast)
        check('正式差值重算，保留三类缺口', ['','','10',''], [contrast[k+'_W'] for k in DELTAS])
        check('增量单独批准不传播至原机与规划', [0,0,0],coverage())
        check('增量同步写入摘要及各轮计数', [1,1,1],
              [sum(x['formal'] for x in rendered['parameters/pair_summary.csv']),
               sum(x['formal_pairs'] for x in rendered['scope/extension.csv']),
               sum(x['verified_new_LLM_pairs'] for x in rendered['audit/rounds.csv'])])
        write(root/TABLES[4],[dict(pair,valid_controls='False')])
        publish(signed(delta))
        reg().apply(contrast)
        check('控制条件未通过时清空差值', [False,''],[contrast['can_dC02'],contrast['dC02_W']])
        publish(own,dict(own,state='revoked',review_id='withdrawn',revision='2'))
        check('同进程撤销原机', False,query(q)['accepted'])
        publish(own)
        check('相同 ID 却替换接口主机时不得放行', [False]*3, state_permissions(host_id='other'))
        check('相同 ID 却替换接口功率时不得放行', [False]*3, state_permissions(CPU_after_W='111'))
        api.ROOT = R
    check('退出隔离目录后仅保留真实审核', ['IJAVA_0'], [x['record_id'] for x in api.database()])
    write(R/'revision/b1_regression.csv', captured)
    print('B1', len(captured), 'passed')

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    after()
