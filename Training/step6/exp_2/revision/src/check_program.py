"""Black-box checks. Uses a relocated 8-file planner, immutable inputs, and Decimal oracles."""
import csv, json, hashlib, sys, subprocess, shutil, tempfile, argparse
from pathlib import Path
from decimal import Decimal as D, getcontext, ROUND_FLOOR
from collections import Counter
getcontext().prec=75
HERE=Path(__file__).resolve().parents[1]
def ck(value,case):
    if not value: raise AssertionError(case)
def rows(q):
    with q.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(q,seq):
    with q.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(seq[0]),lineterminator='\n');w.writeheader();w.writerows(seq)
def digest(blob):return hashlib.sha256(blob).hexdigest()
def j(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def unique(p):
    ck(len(dict(p))==len(p),'duplicate key');return dict(p)
def finite(s):raise ValueError(s)
def read(raw):return json.loads(raw,parse_constant=finite,parse_float=D,object_pairs_hook=unique)
def absent(r,names):return all(r.get(n) is None for n in names.split())
def plan(**kw):return dict(op='plan',**kw)
def cents(t):return t.quantize(D('0.01'),rounding=ROUND_FLOOR)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    dest=parser.parse_args().out.resolve()
    ck(not dest.is_relative_to(HERE),'use a fresh external directory')
    dest.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        for sub,names in [('prototype','core.py plan.py schedule.py run.py'),
                          ('results','frozen.csv registry.csv rails.csv scale_windows.csv')]:
            (d/sub).mkdir()
            for n in names.split():shutil.copyfile(HERE/sub/n,d/sub/n)
        wd=d/'empty';wd.mkdir()
        with (dest/'extra_calls.jsonl').open('x',encoding='utf8',newline='\n') as log:
            test(d,wd,dest,log)
def test(d,wd,dest,log):
    ref={r['configuration']:r for r in rows(d/'results/frozen.csv')}
    reg=rows(d/'results/registry.csv')
    ck(len(ref)==9 and len({r['parameter_id']for r in reg})==len(reg)==567,'registry keys')
    ck(all(r['default']==r['approved']=='false' for r in reg),'approval')
    ck(Counter((r['target'],r['grade']) for r in reg)=={('U0','C'):540,('B','UNSET'):9,('Rp','UNSET'):9,('R','UNSET'):9},'grades')
    for k in ref:
        sub=[r for r in reg if r['configuration']==k]
        ck(len(sub)==63 and {r['target'] for r in sub if r['grade']=='UNSET' and not r['value']}=={'R','Rp','B'},k)
    calls=[];baseline=[];caps=[]
    def invoke(cid,q,state,rule,check):
        raw=q if isinstance(q,bytes) else j(q).encode()
        p=subprocess.run([sys.executable,'-B',d/'prototype/run.py','-'],input=raw,capture_output=True,cwd=wd,timeout=40)
        ck(not p.returncode and not p.stderr and not list(wd.iterdir()),cid)
        r=read(p.stdout)
        ok=(r['status']==state and all(r[i] is False for i in ('approved','verified','synthetic'))
            and absent(r,'measured_W validated_W validated_kWh approved_parameter normal_completion')
            and bool(check(r)))
        line=dict(case_id=cid,criterion=rule,expected=state,actual=r['status'],passed=ok,
                  request_sha256=digest(raw),response_sha256=digest(p.stdout))
        print(j(dict(**line,request_utf8=raw.decode(),response_utf8=p.stdout.decode())),file=log,flush=True)
        calls.append(line);ck(ok,cid);return r
    for k,t in ref.items():
        g=D(t['G_W']);c=D(t['Cp_W']);m=int(t['job_nodes']);p=g+c
        wire_delta=g-4*D(t['card_W'])
        ck(p==D(t['K_W']) and m*4==int(t['total_cards']) and wire_delta==D(t['wire_delta_W']),k)
        wh=p*m/4/1000
        warn=int(t['finished'])==0
        r=invoke('K_'+k,plan(configuration=k,jobs=1,working_cards=m*4,duration_s=900),
                 'partial','G+Cp，单作业900秒，不补未知整机',lambda r:
                 r['known_W']==p and r['G_W']==g and r['Cp_W']==c and r['hosts']==m
                 and r['known_kWh']==wh and r['known_batch_kW']==p*m/1000
                 and (('NO_COMPLETED_RUN'in r['history_warnings'])==warn)
                 and absent(r,'scenario scenario_kWh capacity'))
        baseline.append(dict(configuration=k,hosts=m,G_W=g,wire_delta_W=wire_delta,Cp_W=c,K_W=p,returned_W=r['known_W'],
                         expected_900s_kWh=wh,returned_kWh=r['known_kWh'],no_completed_run=warn))
        invoke('missing_'+k,plan(configuration=k,working_cards=m*12,duration_s=810,budget_W=42000),
               'partial','虽可整除仍缺 jobs，保留 K、来源和取消限制',lambda r:
               r['known_W']==p and r['hosts_per_job']==m and r['known_source']==t['source_id']
               and 'jobs' in r['missing'] and (('NO_COMPLETED_RUN' in r['history_warnings'])==warn)
               and absent(r,'hosts jobs known_batch_kW known_kWh scenario_batch_kW scenario_kWh capacity'))
    sd='Stable Diffusion v2';lo='Llama-2 70B LoRA'
    plat='Kestrel_EPYC9554x2_H100x4'
    for name,fields,expect in [
        ('three_sd',dict(working_cards=48,workload=sd,jobs=3),'SD-04'),
        ('six_lora',dict(working_cards=48,workload=lo,jobs=6),'LoRA-02'),
        ('three_both',dict(working_cards=48,jobs=3),'SD-04 LoRA-04'),
        ('no_divisor',dict(working_cards=48,jobs=5),''),
        ('no_count',dict(working_cards=24,workload=sd),'SD-01 SD-02'),
        ('no_total',dict(workload=lo,jobs=7),'LoRA-02 LoRA-04 LoRA-08 LoRA-16'),
        ('unknown_task',dict(workload='other',working_cards=16),''),
        ('wrong_site',dict(working_cards=24,platform='other'),''),
        ('idle',dict(working_cards=16,state='idle'),''),
        ('cards6',dict(installed_per_host=6,active_per_host=4,working_cards=16),''),
        ('shared',dict(working_cards=12,jobs=3,exclusive=False),''),
        ('partial',dict(working_cards=6,jobs=3,active_per_host=2),'')]:
        invoke('filter_'+name,plan(gpu_type='H100 SXM 80GB',**fields),'partial','候选 '+(expect or '空'),
               lambda r:sorted(a['configuration'] for a in r.get('candidate_profiles',[]))==sorted(expect.split())
               and all(a['power_is_plan'] is False for a in r.get('candidate_profiles',[]))
               and bool(r['reason']) and absent(r,'known_W hosts jobs known_batch_kW known_kWh scenario capacity'))
    for name,fields in [('divisor',dict(configuration='LoRA-08',working_cards=48)),
                        ('mismatch',dict(configuration='SD-08',workload=lo,jobs=3)),
                        ('zero',dict(configuration='SD-01',jobs=0)),('bool',dict(configuration='SD-01',jobs=True))]:
        invoke('invalid_'+name,plan(**fields),'reject','矛盾或数量非法',lambda r:r['reason'])
    invoke('wrong_both',plan(configuration='LoRA-02',gpu_type='B200',workload=sd),
           'reject','业务冲突不因硬件越域而丢失',lambda r:'业务' in r['reason'])
    invoke('alien_known',plan(configuration='LoRA-08',platform='other'),
           'partial','越域不报功率，保留档位历史',lambda r:'NO_COMPLETED_RUN' in r['history_warnings']
           and absent(r,'known_W scenario known_kWh hosts'))
    invoke('entry_minimum',plan(working_cards=8,jobs=1,workload=lo),
           'reject','沿用原入口，至少需型号、平台、任务量或显式档位',lambda r:'至少' in r['reason'])
    for name,blob in [('duplicate',b'{"op":"plan","configuration":"SD-01","jobs":1,"jobs":2}'),
                      ('nonfinite',b'{"op":"plan","workload_amount":Infinity}')]:
        invoke('bytes_'+name,blob,'reject','保留原始非法字节',lambda r:r['reason'])
    warning='B_BELOW_CPU_PROXY'
    for cfg in ['SD-02','LoRA-08']:
        t=ref[cfg];cp=D(t['Cp_W']);g=D(t['G_W'])
        for tag,delta in [('minus',D('-1e-20')),('zero',D(0)),('plus',D('1e-20'))]:
            raw=j(plan(configuration=cfg,jobs=3,duration_s=720,scenario=dict(model='M3',basis='signed',B_W='EXACT')))
            blob=raw.replace('"EXACT"',format(cp+delta,'f')).encode()
            invoke('sign_'+cfg+'_'+tag,blob,'scenario','精确 B−Cp='+str(delta),lambda r:
                   r['scenario']['Rp_cond_W']==delta and r['scenario']['node_W']==g+cp+delta
                   and (warning in r['history_warnings'])==(delta<0) and r['grade']=='C'
                   and ('NO_COMPLETED_RUN' in r['history_warnings'])==(cfg=='LoRA-08'))
    invoke('missing_with_context',plan(configuration='LoRA-02',working_cards=16,
           scenario=dict(model='M3',basis='example',B_W=99),duration_s=47),
           'partial','单台假设保留双警示，不报整批',
           lambda r: {warning,'NO_COMPLETED_RUN'}<=set(r['history_warnings']) and 'jobs'in r['missing']
           and absent(r,'jobs hosts scenario_batch_kW scenario_kWh known_batch_kW known_kWh'))
    # Cross midnight, disjoint allocations, and reordered descriptions.
    def seq(parts):
        jobs=[];deploy=[];inventory=[];clock=86000
        for i,(host,hw,bundle) in enumerate(parts):
            jid='train'+str(i);a=clock;e=a+700;clock=e+60
            row=dict(job=jid,configuration='SD-01',start_s=a,end_s=e)
            if hw:row['hardware']=hw
            if bundle:
                row['scenario']=dict(model='M2',basis='check',cpu_domain='RAPL_top0+2_proxy',
                  X_W=67,bridge_W=-2,eta=0.95,bundle_id=hw+'.'+bundle)
            jobs.append(row)
            deploy.append(dict(job=jid,host=host,start_s=a,end_s=e,state='active',exclusive=True,active=[3,2,0,1]))
            if host not in inventory:inventory.append(host)
        return plan(kind='schedule',platform=plat,midnight_date='2026-02-28',utc_offset_min=480,
            start_s=86000,end_s=e,inventory=inventory,jobs=jobs,deployments=deploy,budget_W=4900)
    m=('north','K1536','S15a.idle.typical')
    for name,other,field in [('mem',('north','K768',None),'hardware'),
                            ('same_size',('north','K1536','S15b.seq_read.max'),'disk'),
                            ('large',('north','K1536','S76.seq_write.typical'),'disk'),
                            ('small',('north','K1536','S38.idle.max'),'disk')]:
        obj=seq([m,('north',None,None),other])
        reasons=[]
        for order in ('forward','reverse'):
            if order=='reverse':
                obj['jobs'].reverse();obj['deployments'].reverse()
            r=invoke('asset_'+name+'_'+order,obj,'reject','同一机，跨空档、缺项、跨日，冲突字段 '+field,
                     lambda r:all(u in r['reason'] for u in ('HARDWARE_CONFLICT','north','train0','train2',field))
                     and absent(r,'scenario_plan_kWh scenario_inventory_kWh scenario_plan_peak_W within_batch within_per_host'))
            reasons.append(r['reason'])
        ck(len(set(reasons))==1,'unstable diagnostic')
    # Asset identity and activity are separate. Use catalogue lookup and known eta.
    for name,other in [('switch',('north','K1536','S15a.seq_write.max')),
                       ('different',('west','K384','S38.idle.typical'))]:
        obj=seq([m,other]);obj['deployments'].append(obj['deployments'][0])
        u={r['parameter_id']:D(r['value']) for r in reg if r['target']=='U0'}
        k=D(ref['SD-01']['K_W'])
        value=sum((k+u['SD-01_'+v[1]+'.'+v[2]]+65)*700 for v in (m,other))/D('.95')/3600000
        invoke('state_'+name,obj,'scenario','盘态与网卡可变，重复只计一次；只算1400在运秒，库存缺口保留',lambda r:
               r['duplicate_rows_ignored']==1 and r['within_batch'] is True and len(r['days'])==2
               and r['unassigned_inventory_node_s']==len(obj['inventory'])*1460-1400 and r['scenario_inventory_kWh'] is None
               and abs(r['scenario_plan_kWh']-value)<D('1e-35'))
    obj=seq([('north',None,None),('north',None,None)])
    for q,v in zip(obj['jobs'],(70,380)):q['scenario']=dict(model='M3',basis='check',B_W=v)
    invoke('signed_schedule',obj,'scenario','低 B 只提示对应作业，不叠加 Cp',lambda r:
        [warning in w['warning'] for w in r['jobs']]==[True,False] and
        abs(r['scenario_plan_kWh']-(D(ref['SD-01']['G_W'])*2+450)*700/3600000)<D('1e-35'))
    obj=seq([m]);obj['inventory'].append('new')
    a=obj['deployments'][0];a['end_s']=86300
    obj['deployments'].append(dict(a,host='new',start_s=86300,end_s=86700))
    invoke('migration',obj,'scenario','迁移延续同一作业，空余库存700秒',lambda r:
        len(r['moves'])==1 and r['unassigned_inventory_node_s']==700 and r['scenario_inventory_kWh'] is None)
    obj['deployments'][1].update(host='north',start_s=86299)
    invoke('overlap',obj,'reject','同机重叠1秒',lambda r:'重叠' in r['reason'])
    obj=seq([m]);obj['deployments']=[]
    invoke('unmapped',obj,'partial','缺机不能给预算通过或电量',lambda r:
           r['missing_node_s']==700 and absent(r,'known_plan_kWh scenario_plan_kWh scenario_inventory_kWh within_batch'))
    # Recalculate thresholds from unrounded components; the 40 W allowance is never metered.
    windows=rows(d/'results/scale_windows.csv')
    sizes={'frozen':1,'full':5,'hour':30,'rolling':105,'q15':120,'all_q':135}
    ck(Counter(x['scale'] for x in windows)==sizes,'windows')
    energies=[]
    for reserve in (0,40):
        r=invoke('budget_'+str(reserve),plan(configuration='SD-01',jobs=10,budget_W=30000,
                 reserve_W=reserve,duration_s=900,compare_history=True,scenario=dict(model='M3',basis='check',B_W=520)),
                 'scenario','相同输入仅改预算预留，批限判断反转',lambda r:r['capacity']['within']==(reserve==0))
        energies.append((r['known_kWh'],r['scenario_kWh']))
        for scale,n in sizes.items():
            subset=[t for t in windows if t['scale']==scale]
            G=max(D(t['G_W']) for t in subset)
            K=max(D(t['G_W'])+D(t['Cp_W']) for t in subset)
            L=D(3000-reserve)
            b=cents(L-G);rp=cents(L-K)
            if scale=='frozen':
                y=r['frozen_limits'];pair=(y['B_fill_W'],y['Rp_fill_W'])
            else:
                y,=[a for a in r['history'] if a['scale']==scale];ck(y['samples']==n,scale)
                pair=(y['B_bound_W'],y['Rp_bound_W'])
            ck(pair==(b,rp) and K+rp<=L<K+rp+D('.01') and G+b<=L<G+b+D('.01'),scale)
            caps.append(dict(scale=scale,windows=n,reserve_W=reserve,G_peak_W=G,K_peak_W=K,
                  B_W=b,Rp_W=rp,returned_B_W=pair[0],returned_Rp_W=pair[1],known_kWh=r['known_kWh'],
                  scenario_kWh=r['scenario_kWh'],within=r['capacity']['within']))
    ck(energies[0]==energies[1] and energies[0][1]==(D(ref['SD-01']['G_W'])+520)/400,'reserve')
    write(dest/'extra.csv',calls);write(dest/'nine.csv',baseline);write(dest/'budget.csv',caps)
    print('ISOLATED',len(calls),Counter(i['actual'] for i in calls),'9 profiles, 12 budget rows, 567 keys')
if __name__=='__main__':main()
