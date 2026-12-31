# Revision of OLD/tests/hosts_probe.py; independent test inputs and receipts.
"""J05/J06, C derivatives & same-window controls. Real calls only, clean output required."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[4]))
import csv, gzip, json, argparse, hashlib
from copy import deepcopy
from JointPower.step1.revision_1_3_2.src import backend as jp, train, schema, meter
from JointPower.step1.revision_1_3_2.tests import train_run as panel
from JointPower.step2.revision.src import hosts

BASE = hosts.BASE
OLD = schema.N
ROOT = train.ROOT


def seal(out, key, obj):
    buf = json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
    if not out.resolve().is_relative_to(BASE/'audit'): raise ValueError('unsupported output location')
    with (out/(key+'.json.gz')).open('wb') as f:
        f.write(gzip.compress(buf,compresslevel=6,mtime=0))


def csvrows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)


def registry():
    files = {name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
             for name in (*train.PINS, *('Training/step7/revision/'+k for k in jp.STEP7_PINS))}
    return dict(sha256=files, source_gpu=[row for row in csvrows(ROOT/train.F)
                if row['split_id']=='candidate_all_S01_v1' and row['domain']=='card_share'
                and row['model_id']=='F' and row['parameter']=='base_W'],
                source_cpu=[row for row in csvrows(ROOT/train.CP)
                if row['model'] in ('C0','C1') and row['parameter']=='full_W'],
                source_native=list(csvrows(ROOT/train.FROZEN)))


def rejects(records, key, token, fn, specimen):
    try:
        fn()
    except ValueError as e:
        if token not in str(e):
            raise
        records[key] = dict(expected_reason=token,actual=str(e),specimen=specimen)
    else:
        raise AssertionError('unexpected acceptance: '+key)


def training(out):
    records = []
    for group, x in panel.scenarios():
        y = train.predict(**x)
        records.append(dict(group=group,inputs=x,receipt=y))
    # Exercise the exact Step2 homogeneous cache with changed age, host names, duration and order.
    p = hosts.read('A')
    grid = hosts.table(p,panel.SIZES)
    changes = {}
    for n in panel.SIZES:
        slots = [['alternative-'+str(i//p['cards']),i%p['cards']] for i in reversed(range(n))]
        hw = {h:hosts._hw(p) for h, _ in slots}
        job = dict(hosts.job(p,n),job_id='late-'+str(n),N=n,slots=slots,duration_s=77,age_s=86413)
        changes[n] = dict(job=job,hosts=hw,receipt=train.predict(job,hw))
    seal(out,'training',dict(registry=registry(),calls=records,grid=grid,alternatives=changes,
                             profile=p,no_jobs=hosts.table(p,[])))
    negatives = {}
    for x in panel.invalid():
        name = x['job']['job_id']
        reason = {
            'no_cards':'training: N','negative':'training: N','fraction':'training: N','bool':'training: N',
            'placement':'slots/N','duplicate':'duplicate/invalid slot','wrong_host':'host_id',
            'out_of_range':'duplicate/invalid slot','no_mapping':'unsupported template','unjustified':'basis',
            'direct_missing':'gpu_direct_W','dual_input':'gpu_direct_W conflicts','source_gpu':'source_gpu_tdp_W',
            'source_cpu':'source_cpu_tdps_W','contradict':'business/template conflict',
            'unexpected_cfg':'configuration/N/template conflict','ambiguous':'ambiguous cpu_model',
            'wrong_size':'limit_W by slot','bad_limit':'training: limit_W','invalid_TDP':'cpu_tdps_W',
            'bad_platform':'Kestrel platform conflict'}[name]
        rejects(negatives,name,reason,lambda:train.predict(**x),x)
    c = hosts.read('C')
    h = list(csvrows(ROOT/'Workload/step2/results/C_crossday/inventory.csv'))
    for k, v in [('gpu_model','H100'),('installed_gpus','5'),('cpu_model','not-installed'),
                 ('cooling','liquid'),('sockets','1'),('power_profile_id','confirmed-profile')]:
        rows=[dict(h[0],**{k:v})]
        rejects(negatives,'host_'+k,'host H01 conflict '+k,lambda:hosts.bind(c,rows),rows)
    rejects(negatives,'template','template_id=',lambda:hosts.job(p,5,'pending_training_4'),
            dict(N=5,template_id='pending_training_4'))
    for k,v,reason in [('residual',dict(p['residual'],Rp_W=0),'hardware.residual.Rp_W'),
                       ('limit_W',[0]*8,'hardware.limit_W'),('hardware_id','unspecified','hardware.hardware_id'),
                       ('gpu_tdp_W',None,'gpu_tdp_W'),('inference',{},'inference.C_W'),
                       ('training',dict(p['training'],basis=''),'hardware.training.basis')]:
        patch = {k:v}
        rejects(negatives,'unresolved_'+k,reason,lambda:hosts.rates(dict(p,**patch)),patch)
    seal(out,'training_reject',negatives)


def identify(x, key):
    s = x['schedule']
    s['meta']['business_version'] += '-derived-'+key
    return x


def physical(out):
    cases, refusals = {}, {}
    original=schema.read(OLD/'cases/cross.json')
    for key in ('spread','equal','reversed','uncached','detail','tdp','missing','direct','mixed'):
        x=identify(deepcopy(original),key)
        c,s=x['config'],x['schedule']
        a,b=c['hosts']['H1'],c['hosts']['H2']
        a['limit_W']=900
        b['limit_W']=500
        s['cuts']=['2026-02-01T10:05:17+08:00']
        if key=='equal': a['limit_W']=b['limit_W']=700
        if key=='reversed':
            for slots in s['loads'][0]['instances'].values(): slots.reverse()
            s['loads'][0]['instances']=dict(reversed(s['loads'][0]['instances'].items()))
        if key=='uncached': c['cache']=False
        if key=='detail': c['emit_host_power']=True
        if key in ('tdp','missing'):
            b['limit_W']=[500,500,500,None,500,500,500,500]
            if key=='missing': b['gpu_tdp_W']=None
        if key in ('direct','mixed'):
            for machine in [a,b] if key=='direct' else [b]:
                machine['power'].update(path='direct',B_W=350)
        cases[key]=dict(input=x,receipt=jp.simulate_period(**x))
    for name, token in [('duplicate','instance/i2 slot collision'),('registration','layout binding instance/i2'),
                        ('wrong_B','B conflicts with split host H2'),('missing_bare','missing active slot H2'),
                        ('bare_collision','bare slot collision'),('invalid_limit','limit_W H1/0')]:
        x=identify(deepcopy(original),name)
        c,s=x['config'],x['schedule']
        if name=='duplicate': s['loads'][0]['instances']['i2'][0]=['H1',0]
        if name=='registration': c['bindings']['instance/i2'][0]['slots'][0]=['H2',4]
        if name=='wrong_B': c['hosts']['H2']['power'].update(B_W=550)
        if name=='missing_bare': s['bare'].pop()
        if name=='bare_collision': s['bare'][0]['slot']=0
        if name=='invalid_limit': c['hosts']['H1']['limit_W']=0
        rejects(refusals,name,token,lambda:jp.validate_config(c,s),x)
    for name in ('source_layout','standby_bare','donor_conflict','donor_wrong_hw',
                 'direct_host','missing_Rp','missing_Cp','no_jobs'):
        x=identify(schema.read(OLD/'cases/train5x4.json'),name)
        c,s=x['config'],x['schedule']
        for hw in c['hosts'].values():
            hw.update(hosts._hw(hosts.read('C')),power=hosts._power(hosts.read('C'),'training'))
        c['donors']=hosts._donors(hosts.read('C'))
        j=s['jobs'][0]
        j.update(hosts.job(hosts.read('C'),j['N']))
        if name=='source_layout':
            j['slots']=[['0',i] for i in range(5)]
            c['bindings']['job/task'][0]['slots']=deepcopy(j['slots'])
        if name in ('standby_bare','no_jobs'):
            s['jobs']=[]; c['bindings']={}
            for r in s['states']:r['state']='standby'
            if name=='no_jobs':s['bare']=[]
        if name=='donor_conflict': c['hosts']['1']['power']['Rp_W']=0
        if name=='donor_wrong_hw':c['donors']['inference']['hardware']['gpu_model']='A100'
        if name=='direct_host':
            for hw in c['hosts'].values():
                hw['power']=dict(path='direct',B_W=350,source='JP132 train_direct synthetic B',boundary='host_AC')
        if name=='missing_Rp': c['hosts']['1']['power'].pop('borrow')
        if name=='missing_Cp': j.pop('source_cpu_tdps_W')
        reasons=dict(source_layout='host/slot',standby_bare='state collision bare',
                     donor_conflict='Rp and borrow exclusive',donor_wrong_hw='donor mismatch')
        if name in reasons:
            rejects(refusals,name,reasons[name],lambda:jp.validate_config(c,s),x)
        else:
            cases[name]=dict(input=x,receipt=jp.simulate_period(**x))
    seal(out,'physical',cases)
    seal(out,'physical_reject',refusals)


def shift_ports(x):
    c,s=x['config'],x['schedule']
    k0='2027-01-01T00:05:17+08:00'
    s['cuts']=['2027-01-01T00:03:19+08:00',k0]
    j=next(j for j in s['jobs'] if j['job_id']=='C1')
    for rows,old in [(s['jobs'],j),(c['bindings']['job/C1'],c['bindings']['job/C1'][0])]:
        shifted=deepcopy(old); shifted['start']=k0; old['end']=k0
        shifted['slots'][shifted['slots'].index(['H02',0])]=['H02',1]
        rows.insert(rows.index(old)+1,shifted)
    first=next(r for r in s['bare'] if r['host_id']=='H02' and r['slot']==1 and r['start']==s['start'])
    s['bare'].append(dict(first,slot=0,start=k0));first['end']=k0


def derivatives(out,source):
    from JointPower.step2.revision.src import bridge
    raw=bridge.case('C')
    source=out/'revision_input.json'
    bridge.save(source,raw)
    first=raw['schedule']['start']
    explanation=dict(
        reference='原版 C 第一个刻钟，重交原始区间',
        detail='仅开启整机交流输入明细',
        no_training='首日取消全部训练，清除对应裸卡及登记，H01/H02 全机 idle，保留推理',
        empty='首日所有任务与部署撤除，去掉活动裸卡与登记，按顺序给五机 idle/standby/off/idle/standby',
        zero='首刻钟三组执行比各列全部置零，部署与训练不动',
        withdraw='首刻钟所有推理撤除，H03/H04 进入 standby，训练与其余卡不变',
        swap='C1 于 00:05:17 将 H02 的执行卡位从 0 换到 1，原 0 改 inactive，00:03:19 设恢复点',
        rp250='仅训练 Rp 改为 250 W，取自 JP132 engineering.json 的 H100 四卡双路情景差额，显式跨 GPU 迁移',
        fallback='仅训练改由目标 GPU TDP 回退，推理保持原限值')
    cases={}
    for key,change in explanation.items():
        x=deepcopy(raw) if key=='reference' else identify(deepcopy(raw),key)
        c,s=x['config'],x['schedule']
        s['end']=schema.iso(schema.stamp(first)+(86400 if key in ('no_training','empty') else 900))
        if key=='detail': c['emit_host_power']=True
        if key in ('no_training','empty'):
            s.update(jobs=[],bare=[])
            c['bindings']={k:v for k,v in c['bindings'].items() if k.startswith('instance/')}
            for row in s['states']:
                if row['host_id'] in ('H01','H02'): row['state']='idle'
        if key in ('empty','withdraw'):
            c['deployments']={};s['loads']=[]
            c['bindings']={k:v for k,v in c['bindings'].items() if k.startswith('job/')}
            modes=dict(H01='idle',H02='standby',H03='off',H04='idle',H05='standby')
            for r in s['states']:
                if key=='empty':r['state']=modes[r['host_id']]
                elif r['state']=='inference':r['state']='standby'
        if key=='zero':
            for r in s['loads']:
                r.update(rho_exec='0',rho_online_exec='0',rho_batch_exec='0')
        if key=='swap': shift_ports(x)
        if key=='rp250':
            rp=schema.read(OLD/'cases/engineering.json')['config']['donors']['R_H100']['R_W']
            for h in ('H01','H02'):
                c['hosts'][h]['power']=dict(boundary='host_AC',path='split',source=change,Rp_W=rp)
        if key=='fallback':
            for h in ('H01','H02'): c['hosts'][h]['limit_W']=None
        cases[key]=dict(change=change,input=x,receipt=jp.simulate_period(**x))
    x=cases['swap']['input']
    s=x['schedule']
    cut=s['cuts'][0]
    pre=jp.simulate_period(**dict(x,schedule=dict(s,end=cut)))
    tail=dict(x,schedule=dict(s,start=cut))
    post=jp.resume_simulation(pre['checkpoint'],**tail)
    changed=deepcopy(tail)
    bad=next(j for j in changed['schedule']['jobs'] if j['start']==s['cuts'][1])
    bad['basis']+=' updated'
    neg={}
    rejects(neg,'changed_future_assignment','commitment jobs/C1',
            lambda:jp.resume_simulation(pre['checkpoint'],**changed),bad)
    seal(out,'derivatives',dict(cases=cases,swap_head=pre,swap_tail=post,negative=neg,
                                source_version=raw['schedule']['meta']['business_version'],
                                source_sha256=hashlib.sha256(source.read_bytes()).hexdigest()))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--phase',choices=['base','C','all'],default='all')
    ap.add_argument('--source',type=Path,default=BASE/'audit/cross/input.json')
    a=ap.parse_args()
    if not a.out.resolve().is_relative_to(BASE): raise ValueError('output outside Step2')
    a.out.mkdir(parents=True,exist_ok=True)
    if a.phase in ('base','all'):
        training(a.out)
        physical(a.out)
    if a.phase in ('C','all'):
        derivatives(a.out,a.source)
    print(json.dumps(dict(phase=a.phase,sealed={f.name:hashlib.sha256(f.read_bytes()).hexdigest()
                         for f in sorted(a.out.glob('*.json.gz'))})))
