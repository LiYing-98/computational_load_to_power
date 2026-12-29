"""Task-specific acceptance gates. Only reads completed results, never predicts power."""
from inventory import *
from make_cases import ALL,hashes,source,PARENTS
from preflight import RULE,BASE,MODEL,INPUT,COMMIT,validate_receipt
from collections import Counter
from math import isclose,fsum
import traceback,sys
GOOD='建议在单日规划与历史复算范围内冻结 JointPower_step1，待独立复审'
def assess(root):
    assert __debug__
    root=Path(root).resolve()
    if root!=N:local(root)
    ev=root/'evidence'
    runs=root/'results'
    cases=root/'cases'
    master=ev/'legacy' if (ev/'legacy').is_dir() else N/'evidence/legacy'
    output=[]
    def case(group,title,expected,evidence,fn,kind='实调及独立复算'):
        why=''
        actual=None
        try:
            ok,actual=fn()
            status='PASS' if ok else 'FAIL'
            if not ok:why='实得与判据不一致，见实际值与证据'
        except Exception as exc:
            status='BLOCKED' if isinstance(exc,OSError) else 'FAIL'
            why=f'{type(exc).__name__} {exc}\n'+traceback.format_exc(limit=2)
        output.append(dict(gate=group,item=title,method=kind,expected=expected,actual=actual,status=status,evidence=evidence,reason=why))
    def approved(p):
        z=js(p)
        return z['status']=='PASS',z
    def provenance():
        a,b=[js(ev/'upstream'/(t+'.json')) for t in ['before','after']]
        s=js(ev/'upstream/sources.json')
        ok=(not b['changes'] and a['snapshot']==b['snapshot']==sha(ev/'upstream/before.csv')==sha(ev/'upstream/after.csv')
            and not a['pin_errors'] and not b['pin_errors'] and s['matched']==s['registered'] and s['versions']==MODEL
            and s['available'] and s['g'].get('same')==50 and not s['g'].get('different')
            and s['prior_different']==['commands.json','runs.csv'] and a['head']==b['head'])
        return ok,dict(registered=s['registered'],matched=s['matched'],before=a['snapshot'],after=b['snapshot'],changes=b['changes'],
                    missing_before=a['missing'],missing_after=b['missing'],snapshot=s,git_head=a['head'])
    case(1,'受信版本及工件','登记依赖均匹配，执行前后原件零变化，无新增缺件','evidence/upstream/',provenance,'文件摘要及 Git 树核对')
    def strict():
        r=js(master/'summary.json')['r1a']
        return r['status']=='PASS' and r['mode']=='grid_snapshot' and r['tables']==16 and r['identical_cells']==199066,r
    hist=master.relative_to(N).as_posix()
    case(1,'历史严格复算','16 表、199066 单元格，28+11 项，10% 按严格口径留缺，E3 电量及峰一致',hist+'/summary.json',strict,'隔离实调及发布归档核对' if master==ev/'legacy' else '只读核对原隔离实调及归档')
    def receipts():
        data=[]
        identities={}
        for tag in ['legacy','new_A','new_B']:
            d=runs/tag
            assert js(d/'command.json')['exit_code']==0
            for name in ALL:
                path=d/name
                item=js(path/'integration.json')
                assert item['receipt_check']=='PASS' and not item['anomalies']
                assert hashes(cases/name)==item['original_sha256']==item['effective_sha256']
                assert validate_receipt(path,item,tag=='legacy')['entry_sha256']==item['entry_sha256']
                assert identities.setdefault(tag,item['process_id'])==item['process_id']
                data.append(dict(batch=tag,scenario=name,**{k:item[k] for k in ['process_id','executed_rule','actual_policy','model_version','original_registration','trace_rows','receipt_check']}))
        table(ev/'versions.csv',data)
        return len(set(identities.values()))==3,dict(processes=identities,runs=len(data),rows=sum(r['trace_rows'] for r in data),new=MODEL,old=BASE)
    case(1,'隔离及回执','三个独立进程，45 项运行，逐行核验实际版本及输入摘要','evidence/versions.csv',receipts)
    points=ev/'probes/summary.json'
    def suite(section):
        z=js(points)
        c=next(q for q in z['checks'] if q['name']==section)
        return z['status']==c['status']=='PASS',c['actual']
    case(2,'直接调用','旧 24 点、双版 38 点和各 12 例，续1 37 个原始 Node 请求一致','evidence/probes/summary.json',lambda:suite('standard'))
    case(2,'边界与缓存','上下限、相邻值、极值、非整数百分比、精度转换、无二次插值','evidence/probes/boundaries.csv',lambda:suite('boundary'))
    def allkeys():
        z=js(points)
        a=z['all_keys']
        return (z['status']=='PASS' and a['exactly_equal_L1']==116 and a['restored_count']==22 and a['requests_per_version']==464
                and all(v['new_available']==(116 if k=='1' else 94) and v['old_available']==94 for k,v in a['counts'].items())),a
    case(2,'满载及非满载','两版各 464 次，满载 94 → 116，另三档各保留 22 缺口','evidence/probes/compare_116.csv',allkeys)
    def paths():
        p=runs/'new_A/artifact'
        rt=js(p/'raw_inference/runtime.json')
        calls=rows(p/'inference_trace.csv')
        inventory=js(p/'model_inventory.json')
        fit=[k for k in rt['verified_session_sources'] if k.endswith('F_e3c4f0af9e06961f29af2899/full_fit/model_pipeline.joblib')]
        mode=set((r['group_id'],r['model_path']) for r in calls)
        return (len(fit)==1 and mode=={('A','artifact'),('D','frozen')} and all(r['raw_request_sha256'] for r in calls)
                and not any(r['missing_columns'] or r['empty_required'] or r['unexpected'] for r in inventory['artifact_features'])),dict(paths=sorted(mode),fit=fit,features=inventory['artifact_features'])
    case(2,'新旧部署路径','A 实调 L1 CatBoost 工件，D 读取冻结预测','results/new_A/artifact/',paths)
    def full():
        p='p0015_full'
        a,b=[js(runs/d/p/'summary.json') for d in ('legacy','new_A')]
        t=[r for r in rows(runs/'new_A'/p/'inference_trace.csv') if r['group_id']=='A']
        w=float(next(r for r in rows(ev/'probes/restored_22.csv') if r['ref_id']=='P0015')['L1_reference_W'])
        return (a['center_kWh'] is None and not a['valid_s'] and b['valid_s']==86400 and b['center_kWh']>0 and len(t)==24 and
                all(r['planning_method']=='reference_anchor' and float(r['group_gpu_kW'])==w*2/1000 for r in t)),dict(before=a['valid_s'],after=b['valid_s'],kW=w*2/1000,center_kWh=b['center_kWh'])
    case(2,'满载恢复至全中心','P0015 两个四卡实例，旧版整站缺失，新版满 86400 秒','results/new_A/p0015_full/',full)
    def entry():
        x=js(ev/'entry/summary.json')
        rr=rows(ev/'entry/entry_checks.csv')
        return (x['status']=='PASS' and x['states_rejected']==40 and x['legacy']==19 and x['tampered_receipts_detected']==4
                and x['scientific']=='exact' and len(rr)==x['tests'] and all(r['passed']=='True' for r in rr)),x
    case(3,'公共入口','19 项旧拒绝，40 项状态与错绑拒绝，正例、科学计数、版本、专用池依据等符合预期','evidence/entry/entry_checks.csv',entry,'命令行、Python 接口与副本篡改反例')
    def derivations():
        o=js(cases/'origins.json')
        assert set(o)==set(ALL)
        for key in ALL:
            case_dir=cases/key
            parent=source(PARENTS.get(key,key))
            assert hashes(case_dir)==o[key]['input_sha256'] and digest(hashes(parent))==o[key]['parent_digest']
            if key not in PARENTS:
                assert hashes(parent)==hashes(case_dir)
                continue
            allowed={'business/inference_groups.csv','business/inference_load.csv','business/manifest.json'}
            if key=='batch_only':allowed.add('site/power_catalog.json')
            assert {name for name,val in hashes(parent).items() if hashes(case_dir).get(name)!=val}<=allowed
            for path in allowed:
                if path.endswith('.csv'):
                    for a,b in zip(rows(parent/path),rows(case_dir/path),strict=True):
                        expected=dict(a)
                        if key=='p0015_full' and a['group_id']!='A':pass
                        elif 'pool_mode' in a:
                            if key=='p0015_full':expected['ref_id']='P0015'
                            else:expected['pool_mode']=key
                            if key=='batch_only':
                                assert a['deployment_id']!=b['deployment_id']
                                expected['deployment_id']=b['deployment_id']
                        else:
                            t='1' if key=='p0015_full' else a['rho_exec']
                            expected.update(rho_online_exec='0' if key=='batch_only' else t,rho_batch_exec=t if key=='batch_only' else '0',rho_exec=t)
                        assert b==expected
                else:
                    a,b=js(parent/path),js(case_dir/path)
                    if 'manifest' in path:b['scenario_id']=a['scenario_id']
                    else:b.pop('batch_transfer')
                    assert a==b
        return len({v['scenario_id'] for v in o.values()})==len(o),dict(total=len(o),parents=PARENTS)
    case(3,'输入及路由','原 12 份同字节，3 份派生只改约定字段，所有标识唯一','cases/origins.json',derivations,'输入逐字段复核')
    def sites():
        x=js(master/'summary.json')
        return all(x[k]['status']=='PASS' for k in ['thermal','site']),{k:x[k] for k in ['thermal','site']}
    case(4,'训练及热失效','原 33 项、库存核销、235 秒、895 秒和 900 秒三种失效，未知热态不恢复',hist+'/',sites)
    def reconcile():
        x=js(ev/'reconciliation/summary.json')
        return (x['status']=='PASS' and x['ok'] and x['repeat']['mismatches']==x['archive']['mismatches']==0 and
                all(set(x['results'][k])==set(ALL) for k in ('legacy','new_A','new_B'))),{k:x[k] for k in ('counts','archive','repeat','issues','csv_rows')}
    case(4,'三批结果与独立积分','45 例逐请求逐段、刻钟、小时、统计期和同版对照零不一致','evidence/reconciliation/summary.json',reconcile,'离线独立复算')
    def physical():
        mixed=[]
        for batch in ['legacy','new_A','new_B']:
            d=runs/batch
            for key in ALL:
                rec=js(d/key/'summary.json')
                if key=='mini_2h':
                    assert rec['power_rows']==4 and 'center_kWh' not in rec and not (d/key/'segments.csv').exists()
                    continue
                partial=key in ['missing_key','empty_features','weather_gap'] or key=='p0015_full' and batch=='legacy'
                assert rec['status']==('partial' if partial else 'scenario')
                if partial:
                    assert rec['valid_s']==(28800 if key=='weather_gap' else 0)
                    assert all(rec[k] is None for k in ['center_kWh','load_factor','max_15min_kW','max_hour_kW','pue','next_state'])
                else:assert rec['valid_s']==rec['duration_s']
            idle,off=[js(d/k/'summary.json') for k in ('no_job_idle','no_job_off')]
            assert abs(idle['it_kWh']-off['it_kWh']-28.8)<1e-9
            assert len([r for r in rows(d/'no_job_idle/states.csv') if r['state']=='idle' and r['unverified']])==4
            mixed.append(js(d/'mixed/summary.json'))
        a,b,_=mixed
        trace=rows(runs/'new_A/mixed/inference_trace.csv')
        u=Counter(r['planning_method'] for r in trace)
        assert u==dict(direct=29,zero_proxy=4,low_proxy=6,reference_anchor=3,high_endpoint_interpolation=6)
        sparse=[r for r in trace if r['original_support_status']=='sparse_rho_neighbourhood']
        assert len(sparse)==6 and all(r['planning_method']=='direct' and not r['original_group_W'] and not r['original_k'] for r in sparse)
        return True,dict(methods=u,sparse_kWh=fsum(float(r['group_gpu_kWh']) for r in sparse),mixed_delta={k:b[k]-a[k] for k in
                    ['infer_gpu_kWh','cooling_kWh','supply_loss_kWh','center_kWh','estimated_run_gpu_kWh','max_15min_kW']})
    case(4,'完整期及缺口','缺失时完整指标留空，跨日仅推理，空闲增量 28.8 kWh，稀疏区直算 6 条','results/new_A/',physical,'物理量与状态断言')
    def demos():
        checks=[]
        for label,batch,name in [('demo_01','new_A','mixed'),('mini_01','new_A','mini_2h'),('previous_01','legacy','within_day')]:
            p=runs/label
            assert js(p/'command.json')['exit_code']==0
            for f in ['summary.json','inference_trace.csv','method_coverage.csv']:
                assert sha(p/f)==sha(runs/batch/name/f)
            checks.append(label)
        rc=js(ev/'steps.json') if (ev/'steps.json').exists() else {}
        return not any(rc.values()),dict(command_demos=checks,other_exit_codes=rc)
    case(5,'命令与重放','新旧单例及跨日分支退出成功，3 份关键表与各自批次一致','results/*/command.json',demos,'实调')
    def docs():
        paths=['README.md','report.md','handoff_to_workload.md','verify.py','independent.py','tests/check_entry.py','figures/curves.png','figures/mixed.png','figures/mixed_15min.csv','taskbook.md']
        sizes={p:(N/p).stat().st_size for p in paths}
        return min(sizes.values())>0 and sha(N/'taskbook.md')=='092ac84e0792ce939d3cb4a96b86f41edb76a8ed8c7eb94d189a61d4e03a0ec1',sizes
    case(5,'复核与交接','任务书原件、实调程序、测试、离线程序、报告、图和续7说明齐全','README.md',docs,'文件检查')
    def gate(items):
        states={x['status'] for x in items}
        return 'FAIL' if 'FAIL' in states else 'BLOCKED' if 'BLOCKED' in states else 'PASS'
    status=gate(output)
    result=dict(status=status,formal=False,recommendation=GOOD if status=='PASS' else '暂缓冻结',
                scope='Historical replay and single-day planning with synthetic inputs. No field accuracy claim.',
                gates={k:gate([v for v in output if v['gate']==k]) for k in range(1,6)},checks=output)
    write(ev/'acceptance.json',result)
    print(status,result['gates'])
    for r in output:
        if r['status']!='PASS':print(r['item'],r['reason'][:450])
    return status=='PASS'
if __name__=='__main__':raise SystemExit(int(not assess(sys.argv[1])))
