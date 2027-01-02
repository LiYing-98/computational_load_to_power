"""Phase 0 only. Use verified LAB or PORT copies. Never pass an original research root.
A = existing C, B = regenerated C/D, C or D = repeat a single regeneration.
Writes new JP results to --out and generated business under Workload/step2/scratch.
No inspection of historical power outputs. Test constants from the two handover CSVs.
"""
import argparse
import contextlib
import csv
import gzip
import hashlib
import json
import math
import os
from collections import Counter, defaultdict
from datetime import datetime,timedelta,timezone
from decimal import Decimal,localcontext
from pathlib import Path
import runpy
import sys
import traceback
from uuid import uuid4

# H/inputs/Workload基准清单.csv and H/tables/验收基准_16轨.csv, C/D compat750
REF = {
  "C": {
    "business_version": "wl2_499059c07199d10e93e49eb6",
    "files": {
      "business/inference_groups.csv": [
        559,
        "7e79f7aa6ae02824f97972ac90c57fd162a1eaea4a32e064d617842272a458f6"
      ],
      "business/hosts.csv": [
        428,
        "129e8522fed55d77e1798ac6826759cc60331e3672f3b57b3deaf9bcdb0203c3"
      ],
      "business/inference_slots.csv": [
        230,
        "f83f9b5195b1565671cc3da6f23cccfdeb85c6df0c0f8d4157aa18aafdd6c438"
      ],
      "business/training_slots.csv": [
        884,
        "b6c433ae4c1e2398545aa9c38a5b706ed0dc4061a72ce6c0931ac4190eab7ea5"
      ],
      "business/training_jobs.csv": [
        485,
        "7e8b5999391699b5f983b126e86b0713bde5d71614f4125851c9ba9c674b557e"
      ],
      "business/card_states.csv": [
        543,
        "c6adf6088d3c4ecce67ab73a1cde6b5bb38ef587028b0f8dc0ee49ae84e433a1"
      ],
      "business/manifest.json": [
        501,
        "33a59d17f26c0423d60396273eccbcc9092fc84a71c669a05c2261e44922a08d"
      ],
      "binding.json": [
        850,
        "7f17afeb45050f18ed3f7caf6e3e4c25f0f27ce5efdb62ce7149be53dc6eab8c"
      ],
      "inventory.csv": [
        484,
        "0aa26b80ab7e3226191ca47a6d73b8fb69ee483622642832a8316fb264064890"
      ],
      "business/inference_load.csv": [
        16939,
        "fcb29213b33bce2c89e46c516a95dbd0b3b6a7e0a89e278acd5c5e5afcc9d5d3"
      ],
      "business_index.csv": [
        1101,
        "32f1a4429a1249a297de3f09cba59a62281a90f245ff0c42db5f4f566fa350e7"
      ],
      "business/host_states.csv": [
        697,
        "b5a1379abc3092808acb837049c62663b3e16b5ce189f60bcd6d8da3ec9e32f5"
      ]
    },
    "fingerprint": "8cea053b04ee1cb040fa25da8c5a5c7f0a1b663ae63897d4008668bbb2a0c772",
    "hours": 72,
    "energy": {
      "center_kWh": "1083.3020779734454",
      "server_kWh": "831.9716538523767",
      "shared_kWh": "126.74376000000002",
      "it_kWh": "958.7154138523766",
      "cooling_kWh": "56.373398966261476",
      "aux_kWh": "16.272000000000002",
      "loss_kWh": "51.94126515480717",
      "pue": "1.1299516648224586",
      "mean_kW": "15.04586219407563",
      "peak_15m_kW": "16.017445203094454",
      "peak_15m_at": "2027-01-02T15:00:00+08:00",
      "peak_15m_ties": "4",
      "load_factor": "0.9393421986652952"
    },
    "layout_version": "layout_7485f62ca44609635832",
    "scenario": "C_crossday"
  },
  "D": {
    "business_version": "wl2_75316875990b6f897bf6818d",
    "files": {
      "business/inference_groups.csv": [
        248,
        "d0cc6a994e4ab2a4db844b9d321f7c1f3c49fa11e0e2b49328633ff9ead23638"
      ],
      "business/hosts.csv": [
        7388,
        "36efe198cebe5f0fa119abf35bca0ce7a4c67d2c6ef0ee0af842dac9d45af56b"
      ],
      "business/inference_slots.csv": [
        322,
        "b69605e013bef9bf39bd94b5900d7d8869723829951f1edd6739124ff9a6b662"
      ],
      "business/training_slots.csv": [
        6663206,
        "117af2522e63bbfbba4fe17db6add0d9f63047d1ecf318036ecc421d57c49aab"
      ],
      "business/training_jobs.csv": [
        98355,
        "594d32b29ababa98de4a4d1f2c0c2d098ecc6d6afb428a0240590063ce286f6d"
      ],
      "business/card_states.csv": [
        39,
        "9d2ba31fd3b31e525536e54ad6413a803d5145aaadd29bb37196d6f3e576fca0"
      ],
      "business/manifest.json": [
        505,
        "7dce992a0141859732c91a3002d119fde742d15acca4e18975eabfd133b7ac75"
      ],
      "binding.json": [
        537,
        "712f5986fab5a2d8a727d3afb7962f7f35fe2b60ded804d67aa08aa6318f9e59"
      ],
      "inventory.csv": [
        8300,
        "fcb9fa1414e11899de04f5ae4edd1d8a15d3a311fe80b56ad517d2b8ab8ad971"
      ],
      "business/inference_load.csv": [
        797388,
        "28550ebc1c660a5979fdf3186c31d1cd7876e5d2b77a534e177558717ac88997"
      ],
      "business_index.csv": [
        1125,
        "21c2861ad591ac1a991f815d40654b9b7cd00979fb6cf5a5a4c93310901baffc"
      ],
      "business/host_states.csv": [
        3153915,
        "c8651cdb9eea64fb8c26ad2c1e4237606a9a75e56dce2db83f0105f82f9db3fc"
      ]
    },
    "fingerprint": "202d2e0b6ba3eab1a47085445c149c4e9b29adbe6abc6242d5dbe8edf2852838",
    "hours": 8760,
    "energy": {
      "center_kWh": "5818.712228324506",
      "server_kWh": "4168.40762859154",
      "shared_kWh": "887.2063200000001",
      "it_kWh": "5055.613948591539",
      "cooling_kWh": "199.0730683688493",
      "aux_kWh": "288.0",
      "loss_kWh": "276.025211364118",
      "pue": "1.150940773463441",
      "mean_kW": "80.81544761561814",
      "peak_15m_kW": "164.91957677391872",
      "peak_15m_at": "2029-01-01T03:00:00+08:00",
      "peak_15m_ties": "1",
      "load_factor": "0.4900294385693496"
    },
    "layout_version": "layout_14a8835eeb24fbe374f9",
    "scenario": "custom_example"
  }
}
ONE = dict(center_kWh=15.005264378628858,peak_15m_kW=15.005264378628858,pue=1.1231014730121678)
STATE = "JP2R-state-4"
REV = "JointPower/step2/revision_1_1_1"
def now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')
def check(ok,msg):
    if not ok: raise ValueError(msg)
def near(x,y,key,ratio=False):
    x,y=float(x),float(y)
    check(math.isfinite(x) and math.isfinite(y) and abs(x-y)<=(1e-10 if ratio else max(1e-6,1e-9*abs(y))),f'{key}: {x} != {y}')
    return abs(x-y)
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(path,body):
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_text(json.dumps(body,ensure_ascii=False,indent=1,allow_nan=False,default=str)+'\n',encoding='utf-8')
def read(path):
    if path.suffix=='.gz':
        with gzip.open(path,'rb') as f:return json.load(f)
    return json.loads(path.read_bytes())
def rows(path):
    with (gzip.open(path,'rt',encoding='utf-8-sig',newline='') if path.suffix=='.gz' else path.open(encoding='utf-8-sig',newline='')) as f:
        yield from csv.DictReader(f)
def table(path,data):
    if not data:return
    path.parent.mkdir(exist_ok=True,parents=True)
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(dict.fromkeys(k for a in data for k in a)))
        w.writeheader()
        for a in data:w.writerow({k:json.dumps(v,ensure_ascii=False,allow_nan=False,separators=(',',':')) if isinstance(v,(dict,list)) else v for k,v in a.items()})
def sanitize(msg):
    for p,k in ((OUT,'OUT'),(ROOT,'ROOT'),(BUNDLE,'BUNDLE'),(Path(sys.executable).parent,'PYTHON'),(Path.home(),'HOME'),(Path.cwd(),'CWD')):
        msg=msg.replace(str(p),k).replace(p.as_posix(),k)
    return msg
def generate(case):
    key='scratch/phase0_'+case+'_'+uuid4().hex[:10]
    src=WL/key
    check(not src.exists(),'generated target already exists')
    run=WL/'run.py'
    conf=WL/'configs'/('C72.json' if case=='C' else 'template.json')
    tail=['--test-hours','72'] if case=='C' else []
    args=[str(run),'run',str(conf),*tail,'--out',key,'--bundle',str(BUNDLE)]
    log=OUT/('generate_'+case+'.log')
    old=sys.argv
    sys.argv=args
    sys.path.insert(0,str(WL))
    try:
        with log.open('x',encoding='utf-8') as f,contextlib.redirect_stdout(f),contextlib.redirect_stderr(f):
            runpy.run_path(str(run),run_name='__main__')
    finally:
        sys.argv=old
        sys.path.remove(str(WL))
    meta=read(src/'run.json')
    check(meta['hours']==REF[case]['hours'] and meta['business_version']==REF[case]['business_version'],'generated business identity')
    check(meta['scope']==('annual' if case=='D' else 'short_fixture'),'sampling scope')
    check(all(sha(BUNDLE/b['path'])==b['sha256'] for b in meta['sources'].values()),'source digests')
    return src,dict(generation_cli='python -B -X utf8 '+sanitize(' '.join(args)),generation_log=log.name,
             config_sha256=sha(conf),training_seed=meta['training_seed'],inference_seed=meta['inference_seed'],
             source_sha256={k:v['sha256'] for k,v in meta['sources'].items()},generation_scope=meta['scope'],
             generation_fingerprint=meta['fingerprint'],numpy=sys.modules['numpy'].__version__,pandas=sys.modules['pandas'].__version__)

def validate_files(src,case,new):
    ref=REF[case]
    facts={k:[(src/k).stat().st_size,sha(src/k)] for k in ref['files']}
    check(len(facts)==12 and facts==ref['files'],'input differs '+str([k for k in facts if facts[k]!=ref['files'][k]]))
    count=0
    if (src/'files.csv').exists():
        ix={r['file']:r for r in rows(src/'files.csv')}
        for k in (ix if new else facts):
            p=src/k
            check(p.resolve().is_relative_to(src) and p.stat().st_size==int(ix[k]['bytes']) and sha(p)==ix[k]['sha256'],'files.csv '+k)
            count+=1
        check(set(facts)<=set(ix),'incomplete files.csv')
    b=src/'business'
    m=read(b/'manifest.json')
    check(m['business_version']==ref['business_version'] and m['layout_version']==ref['layout_version'] and m['scenario_id']==ref['scenario'],'identity')
    check(m['timezone']=='Asia/Shanghai' and m['policy_version']=='JP-rho-1' and m['schema_version']=='JP-annual-1.0','protocol')
    start,end=map(datetime.fromisoformat,(m['start'],m['end']))
    hours=ref['hours']; span=hours*3600
    check(end-start==timedelta(hours=hours) and all(x.utcoffset()==timedelta(hours=8) and x.minute==x.second==x.microsecond==0 for x in (start,end)),'calendar')
    group={r['group_id']:r for r in rows(b/'inference_groups.csv')}
    counts=Counter(); zero=0
    with localcontext() as ctx:
        ctx.prec=70
        for r in rows(b/'inference_load.csv'):
            g=r['group_id'];mode=group[g]['pool_mode']
            a,batch,total=(Decimal(r[k]) for k in ('rho_online_exec','rho_batch_exec','rho_exec'))
            check(a+batch==total<=1 and min(a,batch)>=0 and int(r['duration_s'])==3600,'rho sum')
            check(mode=='shared' or mode=='batch_only' and a==0 or mode=='online_only' and batch==0,'routing')
            check(datetime.fromisoformat(r['start'])==start+timedelta(hours=counts[g]),'load time')
            counts[g]+=1
            zero+=total==0
    check(counts=={g:hours for g in group},'hourly completeness')
    hosts={r['host_id']:int(r['installed_gpus']) for r in rows(b/'hosts.csv')}
    intervals=defaultdict(list); tenancy=defaultdict(list); states=Counter()
    def offset(t):return int((datetime.fromisoformat(t)-start).total_seconds())
    for r in rows(b/'host_states.csv'):
        h=r['host_id'];left,right=offset(r['start']),offset(r['end'])
        intervals[h].append((left,right))
        states[r['state']]+=right-left
        if r['state'] in ('idle','standby','off'):
            for j in range(hosts[h]):tenancy[h,j].append((left,right))
    for r in rows(b/'inference_slots.csv'):
        z=group[r['group_id']]
        tenancy[r['host_id'],int(r['slot'])].append((offset(z['start']),offset(z['end'])))
    jobs={r['job_id']:r for r in rows(b/'training_jobs.csv')}
    slots=Counter()
    for file in ('training_slots','card_states'):
        for r in rows(b/(file+'.csv')):
            if file=='training_slots':
                name=r['job_id'];j=jobs[name]
                check(j['submit']<=j['start']==r['start']<r['end']==j['end'],'job interval')
                slots[name]+=1
            tenancy[r['host_id'],int(r['slot'])].append((max(0,offset(r['start'])),min(span,offset(r['end']))))
    check(slots=={k:int(j['allocated_gpus']) for k,j in jobs.items()},'allocated cards')
    check(set(hosts)==set(intervals) and set(tenancy)=={(h,j) for h,n in hosts.items() for j in range(n)},'host/slot identity')
    for seq in [*intervals.values(),*tenancy.values()]:
        pos=0
        for left,right in sorted(seq):
            check(left==pos<right,'gap/overlap')
            pos=right
        check(pos==span,'tail')
    executing=sum((max(0,min(259200,offset(r['end']))-max(0,offset(r['start']))))*int(r['allocated_gpus']) for r in jobs.values())
    q={}
    if new:
        hh=list(rows(src/'hourly.csv'))
        check(len(hh)==hours and sum(int(r['train_active_gpu_s']) for r in hh[:72])==executing,'training schedule')
        q=dict(queued_hours=sum(int(r['train_queue_end_jobs'])>0 for r in hh),
               batch_backlog_hours=sum(any(Decimal(r[g+'_queue_end'])>0 for g in group) for r in hh))
        for r in hh:
            for g in group:check(Decimal(r[g+'_rho_online_exec'])+Decimal(r[g+'_rho_batch_exec'])==Decimal(r[g+'_rho_exec']),'queued versus executed')
    return dict(files=facts,matched_files=len(facts),files_csv_verified=count,hosts=len(hosts),cards=sum(hosts.values()),
                host_s=states,slots_s=sum(hosts.values())*span,job_count=len(jobs),active_gpu_s_72=executing,
                pool_modes={g:z['pool_mode'] for g,z in group.items()},load_rows=sum(counts.values()),zero_rho_rows=zero,**q)

def result(folder,z,case,nh):
    done=read(folder/'complete.json');run_id=z['run_id']
    check(done['status']=='complete' and done['version']==STATE and done['run_id']==run_id and done['energy_complete'] and done['seal']==sha(folder/'seal.json'),'completion')
    seal=read(folder/'seal.json')
    check(all(sha(folder/k)==v for k,v in seal.items()),'seal content')
    check(z['energy_complete'] and z['thermal_complete'] and z['cooling_satisfied'] and z['within_band'] and z['formal'] is False,'scope/completeness')
    check(z['duration_s']==nh*3600 and z['quarters']==nh*4 and z['limit_W']==750 and z['business_version']==REF[case]['business_version'],'case/time')
    check(read(folder/'input.json')['fingerprint']==REF[case]['fingerprint'],'source fingerprint')
    qu=list(rows(folder/'quarter.csv'))
    check(len(qu)==4*nh and all(int(r['duration_s'])==900 for r in qu),'quarters')
    near(sum(float(r['center_kWh']) for r in qu),z['center_kWh'],'quarter integration')
    near(z['center_kWh']/z['it_kWh'],z['pue'],'PUE',True)
    expected=ONE if nh==1 else REF[case]['energy']
    errors={}
    for k,v in expected.items():
        if k in ('peak_15m_at','peak_15m_ties'):check(str(z[k])==v,k)
        else:errors[k]=near(z[k],v,k,k in ('pue','load_factor'))
    lock=read(folder/'binding.json')['lock']
    dep=read(folder/'deployments.json.gz')
    check(all(d['L']=='L1' and d['B']=='B3' for d in dep.values()),'selection')
    check(lock['history']==REF[case]['fingerprint'],'lock history')
    return dict(summary=z,expected=expected,errors=errors,seal=done['seal'],seal_verified=len(seal),
                inputs=lock['inputs'],dependencies=lock['dependencies'],prediction=lock['prediction'],
                groups={g:[d['L'],d['B'],d['reference']['fit_id'],d['ratio_model']['candidate_id']] for g,d in dep.items()})
def equalize(x,y):
    err={}
    for k,a in x.items():
        if k in ('run_id','run'):continue
        b=y[k]
        if type(a) is float:err[k]=near(a,b,k,k in ('pue','load_factor'))
        else:check(a==b,'summary.'+k)
    check(x['run_id']!=y['run_id'],'non-unique run IDs')
    return err
def tags(case,new):
    return (('new_' if new else 'existing_')+case)
def execute(case,new):
    tag=tags(case,new);ref=REF[case]
    started=now()
    evidence='evidence/chain/'+tag+'.json'
    out=dict(test_id=tag,case=case,origin='generated' if new else 'existing',execution=EXECUTION,
             begin_utc=started,command=CMD,wd='launcher',interpreter=PY,backend=REV,status='NOT_RUN',evidence=evidence)
    audit=dict(receipt=out,api=[],checks={});jobs.append(audit)
    def mark(name,start,actual,expected,run_id='',target='',error=''):
        audit['api'].append(dict(test_id=tag+'_'+name,case=tag,execution=EXECUTION,api=name,run_id=run_id,
            status='PASS',actual=actual,expected=expected,error=error,begin_utc=start,end_utc=now(),exit_code=0,
            backend=REV,command=CMD,wd='launcher',interpreter=PY,source=out['source'],output=target,evidence=evidence))
    test='inputs'
    try:
        if new:
            test='generate'
            src,meta=generate(case);out.update(meta)
            check(src.is_relative_to(WL/'scratch') and not src.is_relative_to(WL/'results'),'source location')
        else:src=WL/'results'/ref['scenario']
        out.update(source=src.relative_to(ROOT).as_posix(),expected_fingerprint=ref['fingerprint'],expected_business_version=ref['business_version'])
        test='business'
        facts=validate_files(src,case,new)
        audit['checks']['business']=facts
        out.update({k:v for k,v in facts.items() if k!='files'},schedule_hours=ref['hours'],business_status='PASS')
        test='inspect_inputs';t=now()
        from JointPower.step2 import revision_1_1_1 as jp
        check(Path(jp.__file__).resolve()==ROOT/REV/'__init__.py','module location')
        info=jp.inspect_inputs(src)
        save(OUT/(tag+'_inspect.json'),info)
        check(info['fingerprint']==ref['fingerprint'] and info['jobs']==facts['job_count'] and info['seconds']==ref['hours']*3600 and not info['cache_hit'],'input checks')
        out.update(business_version=info['manifest']['business_version'],fingerprint=info['fingerprint'])
        mark(test,t,dict(seconds=info['seconds'],jobs=info['jobs'],fingerprint=info['fingerprint'],cache_hit=info['cache_hit']),dict(hours=ref['hours'],jobs=facts['job_count'],fingerprint=ref['fingerprint']))
        test='resolve_bindings';t=now();sel=jp.resolve_bindings(src,case)
        save(OUT/(tag+'_resolve.json'),sel)
        check(set(sel)==set(facts['pool_modes']) and all((v['L'],v['B'])==('L1','B3') and v['readiness']['instance_metering_ready'] for v in sel.values()),'binding readiness')
        mark(test,t,{g:[v['L'],v['B'],v['readiness']] for g,v in sel.items()},'L1+B3 metering ready')
        def run(nh,run_name,pause=False):
            nonlocal test
            base=tag+'_'+run_name
            folder=OUT/base
            opts=dict(hours=nh,run=run_name)
            if new:opts['emit_host_power']=True
            t=now();test='simulate_annual_'+run_name
            if pause:
                opts['cuts']=[450]
                stop=jp.simulate_annual(src,case,folder,stop=450,**opts)
                tip=read(folder/'committed.json')
                checkpoint=folder/'checkpoints'/tip['path']
                check(tip['cursor']==stop['paused']==450 and tip['path']==stop['checkpoint']=='450.json' and tip['version']==STATE and tip['sha256']==sha(checkpoint),'checkpoint pointer')
                save(OUT/(base+'_450_pointer.json'),tip)
                audit['checks'][base+'_pointer']=tip
                mark(test,t,stop,dict(paused=450,checkpoint='450.json'),tip['run_id'],base)
                test='resume_annual_'+run_name;t=now()
                z=jp.resume_annual(checkpoint,src,case,folder,**opts)
                check(z['run_id']==tip['run_id'],'resume identity')
            else:z=jp.simulate_annual(src,case,folder,**opts)
            report=result(folder,z,case,nh)
            audit['checks'][base]=report
            mark(test,t,{k:z[k] for k in report['expected']},report['expected'],z['run_id'],base,report['errors'])
            test='query_window_'+run_name;t=now()
            win=jp.query_window(src,case,folder,0,seconds=1,run=run_name,version=ref['business_version'])
            save(OUT/(base+'_first.json'),win)
            check(win['run_id']==z['run_id'] and win['version']==ref['business_version'] and not win['diagnostic'] and win['start']==z['start'] and len(win['segments'])==1 and win['segments'][0]['overlap_s']==1,'first second')
            power=float(win['segments'][0]['record']['center_kW'])
            target=ONE['center_kWh'] if case=='C' else float(next(rows(folder/'segments.csv.gz'))['center_kW'])
            mark(test,t,power,target,z['run_id'],base,near(power,target,'first second kW'))
            if nh==72 and case=='C':
                test='crossday_3s_H01';t=now()
                w=jp.query_window(src,case,folder,104476,3,host='H01',run=run_name,version=ref['business_version'])
                save(OUT/(base+'_cross.json'),w)
                data=[[p['training']['row']['job_id'],p['training']['age_s'],p['overlap_s']] for p in w['segments']]
                expected=[['C1',108076,1],['C2',0,2]]
                check(data==expected and w['run_id']==z['run_id'],'crossday handoff')
                both=jp.query_window(src,case,folder,104476,3,run=run_name,version=ref['business_version'])
                check([p['record'] for p in w['segments']]==[p['record'] for p in both['segments']],'queried station record')
                audit['checks'][base+'_cross']=dict(data=data,station_equal=True,center_3s_kWh=math.fsum(float(p['record']['center_kW'])*p['overlap_s'] for p in w['segments'])/3600)
                mark(test,t,data,expected,z['run_id'],base)
            return z
        if not new:
            paused=run(1,'handover_C',True)
            cont=run(1,'continuous_C')
            test='continuous_vs_resume';t=now()
            diff=equalize(paused,cont)
            audit['checks'][test]=diff
            mark(test,t,dict(continuous=cont['run_id'],max_abs_error=max(diff.values())),'same physical summary, distinct run ids',paused['run_id'],'existing_C_continuous_C')
        z=run(72,'compat750',new and case=='C')
        test='execution_only'
        check(z['active_gpu_s']==facts['active_gpu_s_72'],'charged GPU seconds include unexecuted work')
        out.update(status='PASS',exit_code=0,run_id=z['run_id'],power_hours=72,quarters=z['quarters'],energy_complete=z['energy_complete'],
                   center_kWh=z['center_kWh'],expected_kWh=ref['energy']['center_kWh'],pue=z['pue'],peak_15m_kW=z['peak_15m_kW'],
                   output=tag+'_compat750')
    except Exception as exc:
        traceback.print_exc()
        failure='BLOCKED' if isinstance(exc,(ImportError,FileNotFoundError,PermissionError,MemoryError)) or 'dependency missing' in str(exc) else 'FAIL'
        msg=sanitize(str(exc))
        out.update(status=failure,exit_code=1,stage=test,error=msg)
        audit['api'].append(dict(test_id=tag+'_'+test,case=tag,execution=EXECUTION,api=test,status=failure,error=msg,
                                  begin_utc=started,end_utc=now(),exit_code=1,backend=REV,command=CMD,wd='launcher',interpreter=PY,evidence=evidence))
    out['end_utc']=now()
    save(REVIEW/evidence,audit)
    print(tag,out['status'],out.get('stage',''),out.get('error',''),out.get('run_id',''),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--root',type=Path,required=True);a.add_argument('--out',type=Path,required=True)
    a.add_argument('--bundle',type=Path);a.add_argument('--review',type=Path)
    a.add_argument('--mode',choices=['A','B','C','D','all'],default='all')
    opt=a.parse_args()
    check(not sys.flags.optimize,'optimization disabled only')
    sys.dont_write_bytecode=True
    for key in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[key]='1'
    ROOT=opt.root.resolve();OUT=opt.out.resolve();WL=ROOT/'Workload/step2'
    REVIEW=opt.review.resolve() if opt.review else OUT/'review'
    BUNDLE=opt.bundle.resolve() if opt.bundle else ROOT/'Workload/step1/source/Workload_step1_执行包'
    OUT.mkdir(exist_ok=False,parents=True)
    sys.path.insert(0,str(ROOT))
    EXECUTION='live' if opt.review else 'portable'
    PY='Python '+sys.version.split()[0]
    CMD=f'python -I -B -X utf8 tools/chain.py --root ROOT --out OUT --mode {opt.mode}'+(' --bundle BUNDLE' if opt.bundle else '')+(' --review REVIEW' if opt.review else '')
    jobs=[]
    save(OUT/'invocation.json',dict(argv=sys.argv,interpreter=sys.executable,cwd=str(Path.cwd()),utc=now()))
    if opt.mode in ('A','all'):execute('C',False)
    for case in ('C','D'):
        if opt.mode in ('all','B',case):execute(case,True)
    if len(jobs)==3 and jobs[0]['receipt']['status']==jobs[1]['receipt']['status']=='PASS':
        err=equalize(jobs[0]['checks']['existing_C_compat750']['summary'],jobs[1]['checks']['new_C_compat750']['summary'])
        save(REVIEW/'evidence/chain/generated_vs_existing.json',dict(max_abs=max(err.values()),errors=err))
    table(REVIEW/'api_live.csv',[i for j in jobs for i in j['api']])
    table(REVIEW/'workload.csv',[j['receipt'] for j in jobs])
    save(OUT/'chain_summary.json',[j['receipt'] for j in jobs])
    raise SystemExit(int(any(j['receipt']['status']!='PASS' for j in jobs)))

