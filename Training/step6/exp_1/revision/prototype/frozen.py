"""Validate legacy sources by content and call in an isolated read-only subprocess."""
from pathlib import Path
import os,sys,csv,json,hashlib,subprocess
from accounting import D,need,number,count,keys,plain
BASE=Path(__file__).resolve().parents[1]
from pins import local,pinned
def wire(x):
    if type(x)is D:return str(x)
    if type(x)is dict:return '{'+','.join(json.dumps(k)+':'+wire(v) for k,v in x.items())+'}'
    if type(x)is list:return '['+','.join(wire(v)for v in x)+']'
    return json.dumps(x,allow_nan=False)
PLATFORM='Kestrel_EPYC9554x2_H100x4'
def read_csv(p):
    with p.open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def nonblank(s):return type(s)==str and bool(s.strip())and s==s.strip()
def catalog(name,chosen=None):
    need(nonblank(name),'machine type required')
    if chosen is not None:need(nonblank(chosen),'configuration required')
    return [x for x in read_csv(local('catalog.csv'))if x['platform']==name and (chosen is None or chosen==x['configuration'])]
def files():return pinned()
def legacy(q):
    if q.get('duration_s')is not None:
        dt=number(q['duration_s'],'duration',positive=True);w=number(q.get('grid_s',900),'grid',positive=True)
        t=number(q.get('origin_s',0),'origin',signed=True)
        need(t+dt>t and t+w>t and dt/w<=200000,'unsupported grid size or numerical precision')
        # The upstream clock uses floats. Do not send it an interval where adding grid width can stall.
        import math
        need(float(t)+float(dt)>float(t) and float(w)>=math.ulp(max(abs(float(t)),abs(float(t+dt)))),'unsupported grid size or numerical precision')
    if 'rows'in q:
        need(type(q['rows'])==list and all(type(r)==dict for r in q['rows']),'row objects required')
    root,entry=files()
    p=subprocess.run([sys.executable,'-B','-X','utf8',str(entry),'-'],cwd=BASE,input=wire(q).encode(),
        capture_output=True,timeout=120,env=dict(os.environ,REVR_FIXED=str(root),PYTHONDONTWRITEBYTECODE='1'))
    need(p.returncode in (0,1)and p.stdout,'historical entry failed to produce an answer')
    y=json.loads(p.stdout)
    need((y.get('kind')=='reject')==(p.returncode==1),'historical status mismatch')
    return y
def base_result(n,d):
    z=dict.fromkeys('known_kW known_kWh full_kW full_kWh scenario_kW scenario_kWh engineering_kW engineering_kWh validated_kW validated_kWh'.split())
    return dict(z,status='partial',grade='unresolved',approved=False,complete_hosts=0,unknown_hosts=n,hosts=n,duration_s=d,
        inventory_unit_kW_per_W=D(n)/1000,inventory_unit_kWh_per_W=None if d is None else n*d/3600000,
        unit_kW_per_W=D(n)/1000,unit_kWh_per_W=None if d is None else n*d/3600000,unknown_node_h=None if d is None else d*n/3600,
        subtotal_kW=0,subtotal_kWh=None if d is None else 0,missing=[],conditions=[],parameter_ids=[])
def schedule(q):
    # Preserve serialized legacy coverage for consumers. Never infer metering from its round-off.
    from decimal import localcontext
    with localcontext() as context:
        context.prec=28
        return _schedule(q)
def _schedule(q):
    need(q.get('mode')in ('S01','synthetic','minimal'),'explicit evidence mode required')
    if q['mode']=='synthetic':need('rows'in q,'explicit synthetic rows required')
    y=legacy(q)
    if y['kind']=='reject':return dict(status='reject',grade='unresolved',approved=False,missing=y['reasons'],original=y)
    fake=q['mode']=='synthetic';n=q.get('hosts') or len({r['host']for r in y['ledger']})
    d=number(q.get('duration_s'),nullable=True,positive=True)
    z=base_result(n,d)
    for k in ['complete_hosts','unknown_hosts','unknown_node_h','known_kW','known_kWh','subtotal_kW','subtotal_kWh','full_kW','full_kWh',
              'scenario_kW','scenario_kWh','scenario_known_kW','scenario_known_kWh','scenario_subtotal_kW','scenario_subtotal_kWh']:
        if k in y:z[k]=y[k]
    if fake:z['subtotal_kW']=z['subtotal_kWh']=None
    z.update(original=y,scope='full inventory and horizon including unreported spans',grade='scenario' if fake else 'frozen_components' if z['known_kW']is not None else 'unresolved',
       status='ok'if y['kind']in ('ok','scenario')else 'partial',missing=y.get('reasons',[])+y.get('missing',[]),
       parameter_ids=sorted({s for row in y.get('ledger',[])for s in row.get('parameter_ids',[])}))
    if q['mode']=='minimal':z['branches']=catalog(q['platform'])
    if d is not None:
        total=D(n)*d/3600;unk=D(str(z['unknown_node_h']))
        z['coverage']=dict(inventory_node_h=total,complete_fraction=max(D(0),1-unk/total),
                 basis='complete declared scenarios only'if fake else'complete physical-host totals',
                 covered_node_h=max(D(0),total-unk))
    else:z['coverage']=dict(inventory_node_h=None,complete_fraction=D(z['complete_hosts'])/n,covered_node_h=None)
    # Preserve the predecessor's affected-hours denominator, separately exposing the full inventory.
    z['unit_kW_per_W']=D(z['unknown_hosts'])/1000 if d is None else D(str(z['unknown_node_h']))*D('3.6')/d
    z['unit_kWh_per_W']=None if d is None else D(str(z['unknown_node_h']))/1000
    return z
def snapshot(q):
    keys(q,['platform','hosts'],['mode','configuration','duration_s','deployment','workload'])
    need(q.get('mode','inventory')=='inventory','inventory request expected')
    n=count(q['hosts']);d=number(q.get('duration_s'),'duration',positive=True,nullable=True)
    typ=q['platform'];matches=catalog(typ,q.get('configuration'));z=base_result(n,d)
    z.update(platform=typ,branches=matches,scope='single homogeneous inventory; simultaneous occupancy',time_basis='schedule'if d is not None else 'snapshot')
    if len(matches)>1:z['missing'].append('configuration branch (not needed for matched historical components)')
    if not matches:z['missing'].append('no compatible configuration')
    z['missing'].append('same-boundary remaining power and metering conditions')
    if 'deployment' not in q:
        z['missing'].append('task, model, group size, exclusivity, state, installed and working slots')
    else:
        a=q['deployment']
        fields=['job_nodes','model','business','state','exclusive','slots','active','independent_jobs']
        keys(a,[],fields)
        absent=[u for u in fields if u not in a]
        if absent:z['missing'].extend(absent)
        elif not matches or typ!=PLATFORM:z['missing'].append('no supported platform')
        else:
            m=count(a['job_nodes']);need(m<=n and n%m==0,'requires complete job groups')
            need(type(a['independent_jobs'])is bool and (a['independent_jobs']or m==n),'multiple groups require independent jobs')
            need(m<=16,'job size not supported by frozen table')
            rep={k:a[k]for k in fields if k!='independent_jobs'}
            request=dict(mode='S01',rows=[dict(rep,host='D'+str(i),job='one_block',platform=typ)for i in range(m)])
            y=legacy(request)
            need(y['kind']!='reject','; '.join(y['reasons']))
            z.update(block_count=n//m,representative_block=dict(request=request,response=y),conditions=['homogeneous independent copies of one block; no external power input'])
            if all(row['parts_W'].get('G')is not None and row['parts_W'].get('C_proxy')is not None for row in y['ledger']):
                row=y['ledger'][0];p=row['parts_W']
                z['parameter_ids']=row['parameter_ids']
                z.update(grade='frozen_components',parts_W_per_host=p,cpu_domain=row['cpu_domain'],known_kW=(D(str(p['G']))+D(str(p['C_proxy'])))*n/1000)
                if d is not None:z['known_kWh']=z['known_kW']*d/3600
            else:z['missing'].extend(y['reasons'])
    if 'workload'in q:
        need(d is None,'do not combine a schedule and a workload estimate')
        v=q['workload'];keys(v,['unit','quantity_per_job'],['rate'])
        need(nonblank(v['unit']),'workload unit')
        amount=number(v['quantity_per_job'],'quantity',positive=True)
        z.update(time_basis='workload only',workload=v)
        if 'rate'not in v:z['missing'].append('matched job throughput including overheads or external schedule')
        else:
            rate=v['rate'];keys(rate,['per_second','unit','source','matched_job','includes_overheads'])
            need(rate['unit']==v['unit'] and nonblank(rate['source']) and rate['matched_job']is True and rate['includes_overheads']is True,'throughput not matched to the full job')
            need(z.get('block_count') and z['known_kW']is not None,'workload trial requires supported deployment')
            sec=amount/number(rate['per_second'],'job rate',positive=True)
            z['time_basis']='workload with declared scenario rate; one concurrent batch'
            z['workload_trial']=dict(grade='scenario',duration_s=sec,scenario_known_kWh=z['known_kW']*sec/3600,
                scenario_unknown_node_h=n*sec/3600,scenario_kWh=None,source=rate['source'],notes='separate from external schedule')
    return z
