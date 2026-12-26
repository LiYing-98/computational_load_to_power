"""Build the usage register, then exercise each S01 choice via the actual CLI."""
from preflight import rows,save,sha,dump,Path,collections,json,hashlib,argparse
from concurrent.futures import ThreadPoolExecutor
from statistics import fmean
import subprocess,sys,shutil,csv
def main(repo,o):
    s=repo/'Training/step4';q=s/'results';b=o/'results';d=o/'registry';d.mkdir(parents=True,exist_ok=True)
    plans=o/'plans/catalog';plans.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(s/'registry/parameters.csv',d/'parameters.csv')
    reg=collections.defaultdict(list)
    for p in rows(d/'parameters.csv'):reg[p['registry_id']].append(p)
    jobs={r['run_id']:r for r in rows(q/'jobs.csv') if r['quality']=='full'}
    scores={}
    with open(q/'scores.csv',encoding='utf-8-sig',newline='') as f:
        for z in csv.DictReader(f):
            if z['target_key'] in jobs and z['slice']=='primary' and z['scale_s']=='900' and z['origin_s']=='0' and z['metric']=='MAE':scores[z['prediction_id']]=z
    catalog=[];calls=[];validation=[]
    common='明确标定域、型号、单作业物理卡号、计划编号、起点及时区、情景和假设、外给时长、装机量、组编号及入场时刻、状态'
    expr={'F':'P=N·F','H':'P=N·H','S':'P=N·(H−3600E/d·I[0≤age<d]); d=E=0 → H',
        'stage':'P=N·(stage_W if a≤age<a+L else base_W)',
        'stage+pulse':'P=N·(high_W if (age−a+φ) mod T < high_s else low_W) in [a,a+L), else N·base_W'}
    def entry(mid,rid,task,gpu,n,status,mode,phase=False):
        g=dict(id='g',cards=list(range(n)),start_s=0,registry_id=rid,tier='B1' if task else 'B0',business=task,mode=mode)
        if phase:g.update(phase_s=0,age_s=0)
        plan=dict(id=mid,assumption='外给一小时，单组，参数域 S01，未标定保持未知',scenario='external_1h',gpu=gpu,installed=n,origin='2027-01-01T00:00:00+08:00',duration_s=3600,groups=[g],scales_s=[900,3600])
        dump(plans/(mid+'.json'),plan);calls.append((mid,status))
        return f'python -B src/plan_generate.py --plan plans/catalog/{mid}.json --registry registry/parameters.csv --out .runtime/example/{mid}'
    for rid,par in reg.items():
        p=par[0];task=p['business'];n=int(p['cards']);tier=p['tier'];ids=p['run_ids'].split()
        for m in p['expression'].split('/'):
            phase=m.startswith('stage');mode='enter' if m=='S' else 'ongoing'
            mid=rid+'_'+m.replace('+','_')
            status='scenario' if phase or m in ['H','S'] and task!='LoRA' else 'callable'
            cmd=entry(mid,rid,task,p['gpu'],n,status,mode,phase)
            assert all(jobs[i]['gpu']==p['gpu'] and int(jobs[i]['active_cards'])==n for i in ids)
            val=[];nw=0
            if not phase:
                for i in ids:
                    key='same-'+i+'-'+tier+'-'+m
                    y=scores[key];val.append(float(y['value']));nw+=int(y['n_windows'])
                    validation.append(dict(model_id=mid,run_id=i,prediction_id=key,n_windows=y['n_windows'],mae_W4=y['value'],evidence='../results/scores.csv primary @0/900'))
            scope='S01 H100，节点四卡平均÷4，输出乘实际运行卡数'
            limit=('单一历史片段。单次阶段，脉冲仅阶段内重复。不能用于定容' if phase else
                 ('4卡只有扩散，不能推给LoRA' if n==4 else '混合历史不代表未来占比') if not task else
                 'Llama-2 70B 同档，冷热未独立标定' if task=='LoRA' else 'SD v2 同档，首段参数仅作敏感性')
            if m=='H':limit+='。在运假设，全记录比较未隔离真正已启动子集'
            if m=='F':limit+='。不可再扣启动亏电'
            if m=='S':limit+='。d为零而E非零、负功率或缺参拒绝'
            catalog.append(dict(model_id=mid,version=p['split_id']+'/rev1',task_type=task or 'unknown',domain=scope,gpu=p['gpu'],group_size=n,method=m,
              equation=expr[m],required_inputs=common+'、'+tier+'、'+rid+'、'+mode+('、业务' if task else '')+('、阶段年龄与相位' if phase else ''),
              optional_inputs='续算状态、统计尺度、已标定非运行功率'+('、相位随机种子及同步组' if phase else ''),
              lookup='registry/parameters.csv registry_id='+rid,parameters='|'.join(z['parameter']+'='+z['value'] for z in par),units='|'.join(z['unit'] for z in par),
              provenance='Step3 revision → Step4 registry v1；'+p['evidence'],calibration_ids=p['run_ids'],coverage=f'{len(ids)} calibration; {len(val)} jobs / {nw} quarters scored',
              validation='results/r05_validation.csv 同档整作业留一，原折输出' if val else '无新作业直接检验，仅情景积分',
              metric=f'W4 MAE {fmean(val):.8f}' if val else '',limitations=limit,
              fallback='无标定留空。H/S 缺项显式另选同档 F。阶段未知用同档 F',status=status,entrypoint=cmd,test_evidence='results/catalog/'+mid+'/pool_900.csv'))
    Z=rows(b/'r03/scores.csv');S=rows(b/'r02_jobs.csv')
    X={z['run_id']:z for z in rows(q/'jobs.csv') if z['quality']=='PASS_MAIN'}
    for gpu in ['H100','H200','A100']:
        for branch in ['B0','B1','add_method','B2','B3']:
            for task in {'B0':['unknown'],'B1':['full','peft'],'add_method':['full','lora','qlora'],'B2':['all'],'B3':['all']}[branch]:
                sel=[z for z in Z if z['protocol']=='same' and z['branch']==branch and z['gpu']==gpu and
                    (task in ('unknown','all') or task==z['method'] or task=='peft' and z['method']!='full')]
                if not sel:continue
                mid='X04_'+gpu+'_'+task+'_'+branch
                filt={'B0':'','B1':'、粗类','add_method':'、粗类和方法','B2':'、粗类、方法、规模、完整模型、精度','B3':'、B2、批次、微批、累积、序列、dp、tp、pp、标称保存和验证间隔'}[branch]
                for z in sel:
                    validation.append(dict(model_id=mid,run_id=z['run_id'],prediction_id='same-'+z['run_id']+'-'+branch+'-F',n_windows=z['n_windows'],mae_W4=z['mae_W4'],evidence='results/r03/scores.csv same'))
                catalog.append(dict(model_id=mid,version='same-F/rev1',task_type=task,domain='X04 export4',gpu=gpu,group_size=4,method=branch,
                    equation='F4=Σ历史F4/命中作业数，依序筛选',required_inputs='X04导出域、同GPU四卡'+filt,optional_inputs='仅用事前可知项，缺项退前池',
                    lookup='../results/fit/registry.csv via results/r05_validation.csv registry_id',parameters='full_W per fold; IDs and weights via donors_key',units='W/export4',
                    provenance='X04 same grouped LOO',calibration_ids='每折见 ../results/fit/registry.csv 的 donor_ids，目标见 results/r05_validation.csv',
                    coverage=f"{len(sel)} jobs / {sum(int(z['n_windows']) for z in sel)} quarters",validation='results/r03/scores.csv, results/r04_errors.csv',
                    metric=f"W4 MAE {fmean(float(z['mae_W4']) for z in sel):.8f}",limitations='内部验证，未接入规划。完整配置无全匹配。A100仅两份 LoRA' if gpu=='A100' else '内部验证，无跨域校验。完整配置无全匹配',
                    fallback='字段未填或无同值保留上一级历史池，无同硬件则未知',status='offline',entrypoint='python -B run.py r03 --out .runtime/only03',test_evidence='audit/r03_rechecks.csv'))
    for method in ('matched','blocks'):
        for c in (4,8,16,32,64):
            subset=[z for z in S if z['cohort']=='same25' and z['method']==method and int(z['cards'])==c]
            catalog.append(dict(model_id=f'SD_{c}_{method}',version='transfer24/rev1',task_type='SD',domain='S01 node4_mean',gpu='H100',group_size=c,method=method,
               equation='P4(t)=首块实值，后续完整块取共同均值，完整块用尽回退' if method=='matched' else 'P4(t)=对应300秒块均值，完整块用尽回退',
               required_inputs='同档扩散、外给时长、与模板相同入场原点',optional_inputs='前推另需可读历史',lookup='../results/transfer/sealed.csv → templates.csv representative+method',
               parameters='start_s,end_s,power_W,after_history_W',units='s, s, W4, W4',provenance='Step4 24 h',calibration_ids='每折 ../results/transfer/sealed.csv donors / representative',
               coverage=f"{len(subset)} jobs / {sum(int(z['n_windows']) for z in subset)} quarters",validation='results/r02_jobs.csv same25 by cards',
               metric=f"W4 MAE {fmean(float(z['mae_A_W4']) for z in subset):.8f}",limitations='只作分段敏感性，不循环，阶段未锚定。原型未自动选代表',fallback='同档 F',status='offline',
               entrypoint='python -B run.py r02 --out .runtime/only02',test_evidence='audit/r02_rechecks.csv'))
    for mid,task,gpu,n in [('unknown_LoRA4','LoRA','H100',4),('unknown_other_gpu','','H800',16)]:
        cmd=entry(mid,'not_calibrated',task,gpu,n,'unsupported','ongoing')
        catalog.append(dict(model_id=mid,version='rev1',task_type=task or 'unknown',domain='S01',gpu=gpu,group_size=n,method='no calibration',equation='unknown',required_inputs=common,optional_inputs='',lookup='',parameters='',units='',provenance='no support',calibration_ids='',coverage='0',
          validation='缺参回归',metric='',limitations='无同档支持',fallback='只保留卡时',status='unsupported',entrypoint=cmd,test_evidence='results/catalog/'+mid+'/pool_900.csv'))
    pids={z['prediction_id']:z for z in rows(q/'predictions.csv')}
    for row in validation:
        z=pids[row['prediction_id']]
        row.update({key:z[key] for key in ['registry_id','windows_key','donors_key']})
    save(d/'models.csv',catalog);save(b/'r05_validation.csv',validation)
    def call(case):
        mid,status=case;out=b/'catalog'/mid
        log=subprocess.check_output([sys.executable,'-B',Path(__file__).with_name('plan_generate.py'),'--plan',plans/(mid+'.json'),'--registry',d/'parameters.csv','--out',out])
        v=rows(out/'pool_900.csv');u=rows(out/'pool_3600.csv')[0]
        assert len(v)==4 and all(bool(z['total_kWh'])==(status!='unsupported') for z in v)
        return dict(model_id=mid,status=status,first_W=v[0]['mean_W'],first_kWh=v[0]['total_kWh'],hour_kWh=u['total_kWh'],unknown_card_h=u['unknown_card_h'],actual_cli=log.decode().strip(),input_sha256=sha(plans/(mid+'.json')),output_sha256=sha(out/'pool_900.csv'))
    with ThreadPoolExecutor(max_workers=3) as pool:save(b/'r05_calls.csv',list(pool.map(call,calls)))
    print(collections.Counter(z['status'] for z in catalog))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();main(a.repo.resolve(),a.out.resolve())
