"""Business-only fixture audit. No scheduler, model, or power calculation."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import runpy
import shutil
import sys
from collections import Counter, defaultdict
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D, localcontext
from pathlib import Path
from tempfile import TemporaryDirectory

REPO = Path(__file__).resolve().parents[3]
JP = REPO / 'JointPower/step1/revision'
NEW = REPO / 'step8_exp_1_2/revision'
RHO = ('rho_online_exec', 'rho_batch_exec', 'rho_exec')
STEP = 900

# One row per field, with keys scoped to a single manifest.
KEYS = {
    'manifest': 'scenario_id site_id layout_version business_version',
    'hosts': 'host_id',
    'host_states': 'host_id start',
    'card_states': 'host_id slot start',
    'training_jobs': 'job_id',
    'training_slots': 'job_id host_id slot start',
    'inference_groups': 'group_id',
    'inference_load': 'group_id start',
    'inference_slots': 'group_id instance_id host_id slot',
}
FIELDS = {
    'schema_version': ('版本','JP-annual-1.0','现成协议'),
    'scenario_id': ('标识','场景唯一标识','情景输入'),
    'site_id': ('标识','site.site_id','双方对齐'),
    'facility_id': ('标识','site.facility_id','续6配置'),
    'timezone': ('时区','Asia/Shanghai','现成协议'),
    'layout_version': ('版本','site.layout_version','双方对齐'),
    'policy_version': ('版本','原结构检查器锁定 JP-rho-1','续6配置'),
    'business_version': ('版本','关联需求、队列、违约与种子','情景输入'),
    'source': ('来源','合成、历史或混合，标明状态依据','情景输入'),
    'resolution_note': ('文本','原始粒度及保持方法','情景输入'),
    'window_s': ('秒','报告窗 900','现成协议'),
    'mode': ('枚举','planning','现成协议'),
    'start': ('北京时间','整秒，包含起点','可计算'),
    'end': ('北京时间','整秒，不含终点','可计算'),
    'duration_s': ('秒','正整数，不同时给 end','可计算'),
    'host_id': ('标识','装机登记，区分实装与占用','双方对齐'),
    'hardware_id': ('标识','机型目录','双方对齐'),
    'gpu_model': ('型号','核对部署及硬件','情景输入'),
    'installed_gpus': ('卡/台','物理实装，正整数','情景输入'),
    'cpu_model': ('型号','未知须显式 unspecified 并给情景','情景输入'),
    'sockets': ('颗/台','物理封装数，正整数','情景输入'),
    'cooling': ('枚举','冷却兼容性，R1b 限 air','双方对齐'),
    'power_profile_id': ('标识','宿主机参数及状态依据','续6配置'),
    'state': ('枚举','inference / training / idle / standby / off','排程后可计算'),
    'slot': ('卡位','零起，严格小于 installed_gpus','映射后可计算'),
    'power_key': ('标识','匹配卡型与非运行状态','续6配置'),
    'group_id': ('标识','部署不变的均衡同质组','映射后可计算'),
    'deployment_id': ('标识','服务、参考能力与卡型一致','双方对齐'),
    'service_id': ('标识','不合并不同能力分母','情景输入'),
    'pool_mode': ('枚举','shared / online_only / batch_only','情景输入'),
    'model_path': ('枚举','frozen 或 artifact，快照仅作复算','续6配置'),
    'ref_id': ('标识','登记参考键，新部署不得冒用历史编号','续6配置'),
    'features_key': ('标识','新部署关联 L1 的 26 列','续6配置'),
    'instances': ('实例','固定组正整数','情景输入'),
    'cards_per_instance': ('卡/实例','正整数，单个实例同机','双方对齐'),
    'instance_id': ('标识','组内同一实例可占多卡','映射后可计算'),
    'rho_online_exec': ('比例','在线实际完成量 / 同组能力','可计算'),
    'rho_batch_exec': ('比例','实际批量完成量 / 同组能力','可计算'),
    'rho_exec': ('比例','分项之和，端点严格一致','可计算'),
    'job_id': ('标识','新实例编号，追溯原抽样索引','可计算'),
    'submit': ('北京时间','目标提交，早于报告期也保留','可计算'),
    'template_id': ('标识','适用任务、平台与总卡数，未知待配','续6配置'),
    'template_source': ('来源','真实依据或 scenario','双方对齐'),
    'allocated_gpus': ('卡/作业','实际参与总数，非实装或来源规模','排程后可计算'),
    'source_nodes': ('台','来源规模','现成数据'),
    'source_gpus_per_node': ('卡/台','来源配置，不限定目标主机','现成数据'),
    'sampled_duration_s': ('秒','整条记录的占用时长，不加历史等待','现成数据'),
}
FK = dict(host_id='hosts.host_id',group_id='inference_groups.group_id',job_id='training_jobs.job_id',
          power_key='catalog.card_profiles',power_profile_id='catalog.profiles',template_id='catalog.templates',
          ref_id='部署注册表',features_key='catalog.features',deployment_id='部署目录',service_id='服务目录',
          hardware_id='硬件目录',site_id='site.site_id',layout_version='site.layout_version',
          facility_id='site.facility_id',slot='hosts.host_id + 实装槽号')

def mapping():
    for table, keys in KEYS.items():
        cols = {
            'manifest':'schema_version scenario_id site_id timezone start end window_s layout_version policy_version source resolution_note facility_id business_version mode',
            'hosts':'host_id hardware_id gpu_model installed_gpus cpu_model sockets cooling power_profile_id',
            'host_states':'host_id start end state source',
            'card_states':'host_id slot start end state power_key',
            'inference_groups':'group_id deployment_id service_id pool_mode model_path ref_id features_key instances cards_per_instance start end',
            'inference_load':'group_id start duration_s rho_online_exec rho_batch_exec rho_exec',
            'inference_slots':'group_id instance_id host_id slot',
            'training_jobs':'job_id template_id template_source submit start end allocated_gpus source_nodes source_gpus_per_node sampled_duration_s',
            'training_slots':'job_id host_id slot start end',
        }[table]
        for field in cols.split():
            unit, rule, origin = FIELDS[field]
            if field in ('start','end'):
                origin = '情景输入' if table in ('manifest','inference_groups') else '排程后可计算'
            if table == 'card_states' and field == 'state':
                rule = 'bare / resident / inactive，仅在用主机剩余卡'
            if table == 'host_states' and field == 'source':
                origin = '排程后可计算'
            fk = FK.get(field,'')
            if (table,field) in [('hosts','host_id'),('inference_groups','group_id'),('training_jobs','job_id')]:
                fk = ''
            req = '必填'
            if field == 'features_key':
                req = 'frozen 留空，artifact 必填'
            if field in ('source_nodes','source_gpus_per_node','sampled_duration_s'):
                req = '列必备，未知可空并说明'
            suffix = '.json' if table == 'manifest' else '.csv'
            yield dict(file=table+suffix,field=field,unit=unit,required=req,primary_key=keys,
                       key_member=int(field in keys.split()),foreign_key=fk,writer='续7',
                       supplied_by={'双方对齐':'双方','续6配置':'续6'}.get(origin,'续7'),
                       availability=origin,rule=rule)

def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f,strict=True))

def write(path,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)

def obj(path):
    return json.loads(path.read_text('utf-8-sig'),parse_float=D)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def need(ok,*args):
    if not ok:
        raise ValueError(' '.join(map(str,args)))

def instant(s):
    t=datetime.fromisoformat(s)
    need(t.utcoffset()==timedelta(hours=8) and not t.microsecond,'时区或精度',s)
    return int(t.timestamp())

def iso(x):
    return datetime.fromtimestamp(x,timezone(timedelta(hours=8))).isoformat()

def span(row):
    a=instant(row['start'])
    b=instant(row['end']) if 'end' in row else a+int(row['duration_s'])
    need(a<b,'区间长度',row)
    return a,b

def independent(folder):
    """Partition time by all physical events, no checker functions used."""
    m=obj(folder/'manifest.json')
    a,b=span(m)
    tables={n:read(folder/(n+'.csv')) for n in KEYS if n!='manifest' and (folder/(n+'.csv')).exists()}
    hosts={x['host_id']:int(x['installed_gpus']) for x in tables['hosts']}
    jobs={x['job_id']:x for x in tables['training_jobs']}
    groups={x['group_id']:x for x in tables['inference_groups']}
    events=set(range(a,b+1,STEP))
    all_slots={(h,k) for h,n in hosts.items() for k in range(n)}
    for name,rows in tables.items():
        ids=[tuple(r[k] for k in KEYS[name].split()) for r in rows]
        need(len(set(ids))==len(ids),'主键重复',name)
        for r in rows:
            if 'start' in r:
                l,u=span(r)
                events.update(x for x in (l,u) if a<x<b)
                r['_span']=l,u
    for j,r in jobs.items():
        l,u=span(r)
        need(instant(r['submit'])<=l and (not r['sampled_duration_s'] or u-l==int(r['sampled_duration_s'])),'作业起止',j)
    inst=defaultdict(lambda:defaultdict(list))
    for r in tables['inference_slots']:
        inst[r['group_id']][r['instance_id']].append((r['host_id'],int(r['slot'])))
    for g,r in groups.items():
        need(len(inst[g])==int(r['instances']),g,'实例数')
        for i,slots in inst[g].items():
            need(len({h for h,k in slots})==1 and len(set(slots))==len(slots)==int(r['cards_per_instance']),g,i,'实例卡位')
    windows=defaultdict(Counter)
    loads=[]
    marks=sorted(events)
    for t,u in zip(marks,marks[1:]):
        active=lambda r:r['_span'][0]<=t<r['_span'][1]
        dt=u-t
        key=a+(t-a)//STEP*STEP
        states=[r for r in tables['host_states'] if active(r)]
        state={r['host_id']:r['state'] for r in states}
        need(len(states)==len(hosts) and state.keys()==hosts.keys(),iso(t),'状态缺失或重叠')
        slots={}
        def add(h,k,kind,owner):
            need((h,k) in all_slots and (h,k) not in slots,iso(t),'卡位冲突',h,k)
            need(state[h]==kind or kind=='card' and state[h] in ('training','inference'),iso(t),'状态错配',h,k)
            slots[h,k]=kind,owner
        for h,s in state.items():
            if s in ('idle','standby','off'):
                for k in range(hosts[h]):add(h,k,s,h)
        for r in tables.get('card_states',[]):
            if active(r):add(r['host_id'],int(r['slot']),'card',r['state'])
        tr=defaultdict(set)
        used=Counter()
        for r in tables['training_slots']:
            if active(r):
                h,j=r['host_id'],r['job_id']
                add(h,int(r['slot']),'training',j)
                tr[h].add(j)
                used[j]+=1
        need(all(len(v)==1 for v in tr.values()),iso(t),'多作业混用')
        need(dict(used)=={j:int(r['allocated_gpus']) for j,r in jobs.items() if active(r)},iso(t),'参与卡数')
        demand=[r for r in tables['inference_load'] if active(r)]
        need(Counter(r['group_id'] for r in demand)==Counter(g for g,r in groups.items() if active(r)),iso(t),'负荷缺口或重叠')
        ih=set()
        for r in demand:
            g=r['group_id']
            for i,ids in inst[g].items():
                for h,k in ids:
                    add(h,k,'inference',i)
                    ih.add(h)
            x,y,z=(D(r[f]) for f in RHO)
            need(all(v.is_finite() and 0<=v<=1 for v in (x,y,z)) and x+y<=1 and
                 abs(x+y-z)<=D('1e-12') and (x+y==0)==(z==0) and (x+y==1)==(z==1),iso(t),g,'比例')
            mode=groups[g]['pool_mode']
            need((mode!='online_only' or y==0) and (mode!='batch_only' or x==0),iso(t),'专用池分量')
            n=len(inst[g])
            loads.append(dict(window=iso(key),start=iso(t),duration_s=dt,group_id=g,instances=n,
                              source_start=r['start'],**{f:r[f] for f in RHO},ratio_error=abs(x+y-z),
                              executed_instance_s=n*dt*z,remaining_instance_s=n*dt*(1-z)))
        need(slots.keys()==all_slots and ih=={h for h,v in state.items() if v=='inference'}
             and set(tr)=={h for h,v in state.items() if v=='training'},iso(t),'物理覆盖')
        w=windows[key]
        w.update(seconds=dt,all_gpu_s=dt*len(slots),all_host_s=dt*len(states),
                 training_gpu_s=dt*sum(used.values()),training_host_s=dt*len(tr),
                 inference_gpu_s=dt*sum(x=='inference' for x,y in slots.values()),
                 unused_gpu_s=dt*sum(x=='card' for x,y in slots.values()))
        for s in ('off','standby','idle','inference'):
            w[s+'_host_s']+=dt*sum(x==s for x in state.values())
    # Independent overlap against original job and host-state intervals, not split rows.
    result=[]
    for t,w in sorted(windows.items()):
        def overlap(r):
            l,u=span(r)
            return max(0,min(u,t+STEP)-max(t,l))
        job_gpu=sum(overlap(r)*int(r['allocated_gpus']) for r in jobs.values())
        host_s=sum(overlap(r) for r in tables['host_states'] if r['state']=='training')
        need(job_gpu==w['training_gpu_s'] and host_s==w['training_host_s'] and w['seconds']==STEP,iso(t),'独立求交')
        result.append(dict(start=iso(t),**w,job_gpu_s=job_gpu,state_training_host_s=host_s))
    return result,loads

def cli(checker,folder):
    """Execute the supplied script's real __main__ and capture its JSON text."""
    saved=sys.argv
    buf=io.StringIO()
    try:
        sys.argv=[str(checker),str(folder)]
        with redirect_stdout(buf):
            runpy.run_path(str(checker),run_name='__main__')
    finally:
        sys.argv=saved
    return json.loads(buf.getvalue())

def compare(test,expected,actual,unit='项',tol=0,where='',note=''):
    if isinstance(expected,(int,D)) and isinstance(actual,(int,D)):
        err=abs(D(actual)-D(expected))
    else:
        err=int(actual!=expected)
    return dict(test=test,expected=expected,actual=actual,unit=unit,absolute_error=err,tolerance=tol,
                status='通过' if err<=tol else '失败',first_difference='' if err<=tol else where or test,note=note)

def trials(base,check,reader,out,rhos,case):
    changes=[]
    checks=[]
    # Working copy includes only the demo site's input records needed by jp_io.read.
    with TemporaryDirectory(prefix='read_',dir=out) as tmp:
        tmp=Path(tmp)
        shutil.copytree(JP/'cases/mixed/site',tmp/'site')
        dest=tmp/'business'
        shutil.copytree(base,dest)
        file=dest/'inference_load.csv'
        raw=read(file)
        for target in [None,*rhos]:
            v='original' if target is None else str(target)
            wanted=[dict(r) if target is None else dict(r,rho_online_exec=v,rho_batch_exec='0',rho_exec=v) for r in raw]
            write(file,wanted)
            check(dest)
            # Only the reader is called. No Predictor, solver, model or scheduling.
            received=reader(tmp,branch=True)[0]['inference_load']
            checks.append(compare(case+'.rows.'+v,len(wanted),len(received),'行'))
            for n,(s,r) in enumerate(zip(wanted,received),2):
                err=max(abs(D(r[k])-D(s[k])) for k in RHO)
                changes.append(dict(case=case,variant=v,line=n,group_id=s['group_id'],start=s['start'],
                    **{'sent_'+k:s[k] for k in RHO},**{'read_'+k:r[k] for k in RHO},
                    expected=s['rho_exec'],actual=r['rho_exec'],unit='比例',absolute_error=err,tolerance=0,
                    status='通过' if s==r else '失败',first_difference=next((k for k in s if s[k]!=r[k]),'')))
        if case!='mini_2h':
            return changes,checks
        write(file,raw)
        neg=[
            ('slot_conflict','inference_slots',1,dict(slot='0')),
            ('job_slot_conflict','training_slots',1,dict(slot='0')),
            ('host_gap','host_states',0,dict(start='2026-01-01T23:00:01+08:00')),
            ('host_mismatch','host_states',3,dict(state='inference')),
            ('load_gap','inference_load',0,dict(duration_s='3599')),
            ('overload','inference_load',0,dict(rho_online_exec='0.9',rho_batch_exec='0.2',rho_exec='1.1')),
            ('negative','inference_load',0,dict(rho_online_exec='-0.1',rho_batch_exec='0.2',rho_exec='0.1')),
            ('near_zero','inference_load',0,dict(rho_online_exec='0',rho_batch_exec='0',rho_exec='0.0000000000001')),
            ('near_one','inference_load',0,dict(rho_online_exec='0.8',rho_batch_exec='0.2',rho_exec='0.9999999999999')),
            ('pool_mode','inference_groups',0,dict(pool_mode='online_only')),
            ('wrong_job_size','training_jobs',0,dict(allocated_gpus='15')),
            ('missing_hour','inference_load',0,None),
            ('sum_mismatch','inference_load',0,dict(rho_exec='0.3')),
            ('shared_3_20','inference_load',0,dict(rho_online_exec='0.03',rho_batch_exec='0.20',rho_exec='0.23')),
        ]
        for ident,name,idx,mutation in neg:
            p=dest/(name+'.csv')
            rows=read(base/p.name)
            if mutation is None:
                del rows[idx]
            else:
                rows[idx].update(mutation)
            write(p,rows)
            expected='接受' if ident=='shared_3_20' else '拒绝'
            for tool,call in [('source',lambda:check(dest)),('jp_io',lambda:reader(tmp,branch=True)),('independent',lambda:independent(dest))]:
                try:
                    call()
                    msg=''; actual='接受'
                except ValueError as exc:
                    msg=str(exc);actual='拒绝'
                spot=f'{name}.csv:{idx+2}'
                checks.append(compare(ident+'.'+tool,expected,actual,'判定',where=spot,note=spot+' '+str(mutation)+' '+msg))
            shutil.copyfile(base/p.name,p)
    return changes,checks

def acceptance(bundle,root):
    """Read saved results, then open the independent criteria."""
    results=read(root/'samples.csv')
    windows=read(root/'windows.csv')
    rounds=read(root/'roundtrip.csv')
    audit=read(root/'checks.csv')
    segments=read(root/'inference_segments.csv')
    ref=obj(bundle/'checking/acceptance.json')['interface']
    check=[compare('fixtures',len(ref['windows']),len(results))]
    for k,row in enumerate(results):
        name=row['case']
        subset=[w for w in windows if w['case']==name]
        for j,v,unit in [('sample_lengths_hours','hours','小时'),('windows','windows','刻钟'),('inference_load_rows','rho_rows','行')]:
            check.append(compare(name+'.'+j,ref[j][k],int(row[v]),unit))
        check.append(compare(name+'.overlap_windows',ref['windows'][k],len(subset),'刻钟'))
        for m,unit in [('gpu','卡秒'),('host','台秒')]:
            key='training_'+m+'_s'
            val=sum(int(x[key]) for x in subset)
            check.append(compare(name+'.'+key,ref['training_'+m+'_seconds_in_each'],val,unit))
            nonzero=[w for w in subset if int(w[key])]
            check.append(compare(name+'.'+key+'.active_windows',2,len(nonzero),'刻钟'))
            pivot='2026-01-01T12:00:00+08:00' if name=='day_24h' else '2026-01-02T00:00:00+08:00'
            for offset in (-900,0):
                t=iso(instant(pivot)+offset)
                val=sum(int(w[key]) for w in nonzero if w['start']==t)
                check.append(compare(name+'.'+key+'.'+t,9600 if m=='gpu' else 2400,val,unit,where=t))
        for col,scale,unit in [('all_gpu_s',32,'卡秒'),('all_host_s',6,'台秒'),('inference_gpu_s',16,'卡秒')]:
            check.append(compare(name+'.'+col,scale*ref['windows'][k]*STEP,sum(int(w[col]) for w in subset),unit))
        check.append(compare(name+'.roundtrip',ref['inference_load_rows'][k]*6,sum(r['case']==name for r in rounds),'行'))
        for g in ('A','D'):
            seq=[s for s in segments if s['case']==name and s['group_id']==g]
            check.append(compare(name+'.'+g+'.duration',ref['windows'][k]*STEP,sum(int(s['duration_s']) for s in seq),'秒'))
            bad=next((s for s in seq if D(s['ratio_error'])>D('1e-12')),None)
            check.append(compare(name+'.'+g+'.max_sum_error',0,max(D(s['ratio_error']) for s in seq),'比例',D('1e-12'),
                                 where=bad['start'] if bad else ''))
    for tab,rows in [('checks',audit),('roundtrip',rounds)]:
        bad=[i for i,r in enumerate(rows,2) if r['status']!='通过']
        check.append(compare(tab+'.errors',0,len(bad),'行',where=str(bad[:1])))
    write(root/'acceptance.csv',check)
    need(all(r['status']=='通过' for r in check),'接口验收失败，见 audit/interface/acceptance.csv')

def run(bundle:Path,out:Path):
    bundle=Path(bundle).resolve()
    out=Path(out).resolve()
    root=out/'audit/interface'
    root.mkdir(parents=True,exist_ok=True)
    (out/'reports').mkdir(exist_ok=True)
    cfg=obj(bundle/'experiment.json')['interface']
    need(cfg['power_calculation'] is False,'只可核查业务')
    with localcontext() as ctx:
        ctx.prec=80
        checker=bundle/'context/check_business.py'
        check=runpy.run_path(str(checker))['check']
        sys.path.insert(0,str(JP))
        try:
            reader=runpy.run_path(str(JP/'jp_io.py'))['read']
        finally:
            sys.path.pop(0)
        checked=[checker,JP/'sources/kit/checks/check_business.py',JP/'jp_io.py',JP/'jp_rho.py',JP/'planning.py',
                 NEW/'joint_planning.py',NEW/'handoff.md',NEW/'adapter_pins.json']
        checked.extend((JP/'cases/mixed/site').glob('*.*'))
        write(root/'versions.csv',[dict(path=f.relative_to(REPO).as_posix() if f.is_relative_to(REPO) else f.name,sha256=sha(f)) for f in sorted(checked)])
        fields=list(mapping())
        write(root/'fields.csv',fields)
        rows=[];windows=[];segments=[];rounds=[];checks=[]
        for rel in cfg['fixtures']:
            folder=bundle/rel
            case=folder.parent.name
            meta=obj(folder/'manifest.json')
            record=cli(checker,folder)
            a,b=span(meta)
            need((b-a)%3600==0,'样例整小时')
            rows.append(dict(case=case,hours=(b-a)//3600,**record))
            write(root/'samples.csv',rows)
            for table in KEYS:
                if table=='manifest':
                    keys=set(meta)
                else:
                    with (folder/(table+'.csv')).open(encoding='utf-8-sig',newline='') as f:
                        keys=set(next(csv.reader(f)))
                expected={x['field'] for x in fields if x['file'].split('.')[0]==table}
                checks.append(compare(case+'.'+table+'.fields',0,len(expected-keys),'缺字段',note=','.join(sorted(expected-keys))))
            fixed,parts=independent(folder)
            windows.extend(dict(case=case,**r) for r in fixed)
            segments.extend(dict(case=case,**r) for r in parts)
            changes,tests=trials(folder,check,reader,root,cfg['roundtrip_rho'],case)
            rounds.extend(changes);checks.extend(tests)
        for tab,data in [('windows',windows),('inference_segments',segments),('roundtrip',rounds),('checks',checks)]:
            write(root/(tab+'.csv'),data)
        acceptance(bundle,root)
        report(out,rows,len(fields),len(rounds),len(checks))

def report(out,rows,n_fields,n_rounds,n_checks):
    table='\n'.join(f"| {r['case']} | {r['hours']} | {r['rho_rows']} | {r['windows']} | 19,200 | 4,800 |" for r in rows)
    (out/'reports/interface.md').write_text(f"""# 年度业务接口的结构、计时与精度

三套合成业务输入通过原结构检查及独立的物理时间核账。{n_rounds} 行原始与变形负荷经 CSV 写入、本地联合模型读取器回读，三列比例及其余字段逐字符一致。测试未排程，未调用任何功率模型。故此次通过限于样例的数据传递。

|样例|小时|负荷行|刻钟|训练卡秒|训练台秒|
|---|---:|---:|---:|---:|---:|
{table}

## 复核过程

证据均在 [audit/interface](../audit/interface/) 下。samples.csv 记录逐目录执行原 context/check_business.py 主程序的返回摘要。windows.csv 按北京时间左闭右开，合并所有事件与刻钟边界后对每一小段核查六机、32 卡、实例归属和状态。按照槽位计卡秒、物理主机去重计台秒，再用作业与整机状态原区间分别求交复核。inference_segments.csv 可按 case、group_id、source_start 追溯负荷原行。小时保持切出的刻钟不提供新增观测。

J001 提交后 80 分钟才启动，等待不计运行。2 与 72 小时样例从 23:50 至次日 00:10，24 小时样例从 11:50 至 12:10。各自前后两个刻钟各交叠 600 秒，16 卡和 4 台分别得到 9,600 卡秒、2,400 台秒。结束后 T1 空闲，其他训练机断电。该 4 台四卡测试不能证明 Seren 最小 40 卡作业可在 16 卡池运行。队列中尚未开始的作业只留在业务账。

A 组有两个四卡实例，D 组有八个单卡实例。实例按组绑定在单机互斥卡位，执行量以各自部署充分供给时的参考能力为分母，不能混用。只有可共享、同质且负荷均衡才合并。在线执行 3%、批量实际执行 20% 时传 23%，无预留余量 77%。仅到达的批量不进入执行，积压、超期、未服务、源周与种子通过 business_version 在续7追溯。组功率后续仅乘实例数，CPU 与剩余项每台一次，整机状态不再逐卡叠加。卸载不传零占位。

## 传输与版本边界

[fields.csv](../audit/interface/fields.csv) 分列清单与八张表共 {n_fields} 个字段。主键按业务目录定义，时段还须满足连续互斥。整机状态、槽位和实际起止由续7后续排程确定，空表保留表头，无剩余卡时可省 card_states。续6需提供 site.json、weather.csv、power_catalog.json，核对机型、状态功率、参考部署、训练模板、气象、热初态及版本。物理资源清单与版本由双方确认。未匹配模板只能标情景或待配。固定布局仅复用同版表；跨日保留作业原始年龄。

roundtrip.csv 保留原字符串，并在三个样例副本中依次将全部批量执行改为零、在线及综合改为 0、0.03、0.473、0.501、1.0。每次用原检查器及 JointPower/step1/revision/jp_io.py 的 read(branch=True) 回读，所需 site 只取该版本 cases/mixed 的演示副本。此分支仅检查读取，跳过日长限制。checks.csv 含 {n_checks} 项字段、行数和正反例检查，包括重复槽位、主机状态空洞、少一个小时、超界、近零近满载不一致、专用池混用及 3% 加 20% 正控。验收读取已落盘表及 checking/acceptance.json，见 acceptance.csv。版本源指纹见 versions.csv。

当前原 business 结构检查器限定 JP-annual-1.0 与 JP-rho-1。R1b 默认入口可读取连续小数，完整规划限同一自然日内，仍按配置处理低负荷代理、内部缺口与高段插值。续1已实现 step8_exp_1_2/revision/joint_planning.py 的隔离适配 JP-rho-2（planning_continuous_v1），有效上下界之间含内部稀疏段按原比例调用，末段连接至 100% 参考，合法参考可独立用在满载。零与低负荷代理仅在仍部署且有有效下限时可用。两条路径不会自动切换。保留原输入版本，实际功率规则、适配版本、目录及缓存标识由续6另记。续7不抬高需求、不离散化、不插值。该判断来自接口及源码核对，未以本次小样验证变负荷预测精度、全年联算或站点适用性。

注意 context/jp_annual.md 示例中的 A 首段在线比例 0.301 与随包 S7_mini_2h 原行不同。此处按原表读写，未移用文中示例的功率值或执行比例。
""",encoding='utf-8')

