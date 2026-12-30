"""Standard library only. Re-evaluate the supplied 62 observations, causes, state and controls."""
import csv, hashlib, json, argparse, sys, runpy, math, tempfile
from datetime import datetime,timedelta
from pathlib import Path,PureWindowsPath,PurePosixPath
from copy import deepcopy
N=Path(__file__).absolute().parents[1]
def unique(items):
    if len(items)!=len(dict(items)):raise ValueError('duplicate key')
    return dict(items)
def invalid(v):raise ValueError(v)
def read(p):return json.loads(p.read_bytes(),object_pairs_hook=unique,parse_constant=invalid)
def digest(o):return hashlib.sha256(json.dumps(o,separators=(',',':'),sort_keys=True,allow_nan=False).encode()).hexdigest()
def log(e,k):
    t=(e/'logs'/(k+'.txt')).read_text('utf8')
    assert t.rstrip().endswith('exit 0')
    return json.loads(t[t.index('{'):t.rindex('}')+1],object_pairs_hook=unique)
def state_request(out,key):
    x=read(out/'boundary/inputs/D02_tail.json')
    t=x['schedule']['cuts'][0]
    j=x['schedule']['jobs']
    typ='orig'
    if key=='H03':j[0].update(cpu_policy='direct',Cp_W=500,basis='test with direct per-host CPU')
    if key=='H05':j[1].update(cpu_policy='direct',Cp_W=500,basis='changed running job')
    w=x['weather'][0]
    if key in ('H06','H08'):
        typ='weather'
        x['weather']=[dict(w,end=t),dict(w,start=t)]
        x['weather'][0 if key=='H06' else 1]['T_out_C']=32
    if key=='H10':
        typ='inactive'
        d=read(out/'cases/cross.json')['config']['deployments']
        del d['G']['L'],d['G']['B']
        x['config']['deployments']=d
    if key=='H12':
        a,b=[(datetime.fromisoformat(w['start'])+timedelta(seconds=i)).isoformat() for i in (150,151)]
        x['weather']=[dict(w,end=a),dict(w,start=a,end=b,T_out_C=32),dict(w,start=b)]
    return x,'cp_'+typ+'.json'
def probes(out):
    e=out/'evidence'
    before=e/'previous'
    after=e/'after'
    judge=runpy.run_path(str(N/'tests/judge132.py'))['check']
    old,new=read(before/'observed.json'),read(after/'observed.json')
    passed=judge(new,'1.3.2')
    assert passed['pass'] and passed==log(e,'probe_check')
    old,new=old['events'],new['events']
    with (N/'task131/reference/probe_index.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
    assert len(rows)==len(new)==len(old)==62 and set(old)==set(new)=={v['编号'] for v in rows}
    fields={
        'B02':['B_W=100','Cp_W=200','host 0','direct','manual'],'B03':['B_W=100','Cp_W=200','host 0','direct'],
        'B04':['B_W=100','Cp_W=200','job task direct'],'B08':['B_W=100','Cp_W=200','training split'],
        'B09':['B_W=100','C_W=200','inference direct'],'B10':['B_W=100','R_W=150','inference direct'],
        'B11':['500 W','200 W','override_job_cpu'],'M04':['context.model_type','shared_absence_basis','gemma3_text'],
        'H03':['10:00:00','10:05:17','jobs/moving','回退'],'H05':['10:05:17','checkpoint job/instance identity'],
        'H06':['10:00:00','10:05:17','weather/site','回退'],'H12':['10:02:30','10:02:31','weather/site','回退'],
        'E01':['positive integer','active_expert_count','residual'],'E03':['positive integer','moe_intermediate_size','residual'],
        'E05':['prefill_mlp_flop','independent','supplied']}
    fields.update({k:['abs(mean-p50) <= std','excess','ddof','tolerance'] for k in ['T01','T02','T03','T04']})
    assert {k for k,v in new.items() if v['status']=='rejected'}==fields.keys()
    pairs=[]
    for row in rows:
        k=row['编号']
        for token in fields.get(k,[]): assert token in new[k]['error'],(k,token)
        io=old[k]['input_sha256']
        if io!=new[k]['input_sha256']:
            assert k in {'H02','H03','H05','H06','H08','H10','H12'}
            x,cp=state_request(out,k)
            for folder,v in [(before,old),(after,new)]:
                assert v[k]['input_sha256']==digest(dict(state=read(folder/cp),request=x)),k
            io=digest(x)
        method='保留'
        expected=row['1.3.1应有行为']
        rationale='相同原始业务与判据，显式整机诊断用于明细核对，换版状态按原业务输入比对'
        if k.startswith('X'):
            method='重验' if k.startswith('X05') else '等价替换'
            expected='物理检查通过，工件就绪可计量。'+('忽略旧字段并提示' if k[1:3] in ('02','03','04','06') else '无迁移警告')
            rationale='按物理卡位逐卡限功，用户比例不参与计量'
        z=new[k]
        y=z.get('result',{})
        measured=z.get('error') or str(y.get('summary',y.get('instance_metering_ready',y.get('layout',y.get('available',z['status'])))))
        pairs.append(dict(id=k,scope=row['验收项'],request_sha256=io,old=old[k]['status'],new=z['status'],
                          intent=row['输入及操作'],method=method,new_id=k,expected=expected,observed=measured,
                          reason=rationale,cause_checked=fields.get(k,[]),status='PASS'))
    return dict(tested=len(pairs),passed=len(pairs),expected_rejections=len(fields),rows=pairs)
def original(out):
    e=out/'evidence'
    ids=read(e/'joint/index.json')
    assert len(ids)==98
    valid=0
    for k in ids:
        d=out/'results'/k
        cp=read(d/'checkpoint.json')
        segments=read(d/'segments.json')
        receipt=read(d/'receipt.json')
        assert receipt['rules']['joint']=='JP-1.3.2' and receipt['rules']['checkpoint']=='JP132-state-1'
        assert receipt['validation']['physical_layout_valid']
        assert receipt['validation']['allocation_valid']
        if cp is None:
            assert segments[-1]['facility']['next_state'] is None
            continue
        valid+=1
        assert cp['checksum']==digest({k:v for k,v in cp.items() if k!='checksum'}) and cp['signature']==digest(cp['lock'])
        assert cp['version']=='JP132-state-1' and cp['thermal']==segments[-1]['facility']['next_state']
        assert cp['time']==segments[-1]['end']
        for x,y in zip(segments,cp['history'],strict=True):
            for key in ('start','end','duration_s','power_kW'):assert x[key]==y[key]
            assert digest(x['facility']['next_state'])==y['thermal_sha256']
            assert set(y['proof'])==set('jobs loads states bare weather actions'.split())
            assert all(len(z)==64 for table in y['proof'].values() for z in table.values())
    cmp=read(e/'external/compare_98.json')
    assert cmp['mode']=='regression' and cmp['pass_check'] and valid==89
    assert all(cmp['counts'][k]==v for k,v in dict(cases=98,complete=88,partial=10,segments=1445,quarter=1397,hour=407,
                               values=182234,hosts=8184,inference=13479,training=57,inference_slots=21750).items())
    assert max(cmp['max_abs_delta'].values())<=1e-6
    calls=read(e/'joint/calls.json')
    assert calls['live_pairs']>0 and calls['cache_hits']>0 and calls['invalid']==1
    assert calls['requests']==calls['cache_hits']+calls['live_pairs']+calls['invalid']==13479
    return dict(comparison=cmp,valid_checkpoints=valid,unavailable_checkpoints=len(ids)-valid,calls=calls)
def portability(out):
    checker=runpy.run_path(str(N/'tests/boundary_check.py'))['case_keys']
    rows=read(out/'evidence/boundary/check.json')['original']
    ids=read(out/'evidence/joint/index.json')
    ref=checker(rows,ids)
    results=[]
    for cls,first in [(PureWindowsPath,'bridge_cap'),(PurePosixPath,'L0A_B0')]:
        ordered=sorted(rows,key=lambda row:cls(row['case']+'.json'))
        assert ordered[0]['case']==first and checker(ordered,ids)==ref
        results.append(dict(test=cls.__name__,first=first,result='accepted'))
    assert checker(list(reversed(rows)),ids)==ref
    results.append(dict(test='reversed',result='accepted'))
    for key,changed in [('missing',rows[1:]),('duplicate',rows[1:]+[rows[1]]),('case',rows[1:]+[dict(rows[0],case=rows[0]['case'].swapcase())]),
                        ('mismatch',rows[1:]+[dict(rows[0],case='other')])]:
        try:checker(changed,ids)
        except ValueError as error:results.append(dict(test=key,result='rejected',reason=str(error)))
        else:raise AssertionError(key)
    assert len(results)==7
    return dict(tested=7,passed=7,expected_rejections=4,rows=results)
def review(out,record=False):
    assert __debug__
    e=out/'evidence'
    if record:
        prior=N.with_name('revision_1_3_1')/'evidence/after'
        for p in prior.glob('*.json'):(e/'previous'/p.name).write_bytes(p.read_bytes())
    ext=read(e/'external/external.json')
    assert ext['phase']=='target' and ext['external_checks_ok']
    for r in ext['checks']:
        assert r['ok'] and r['output_sha256']==hashlib.sha256((e/'external'/(r['name']+'.json')).read_bytes()).hexdigest()
    for f,h in read(e/'program.json').items():assert hashlib.sha256((N/f).read_bytes()).hexdigest()==h,f
    if not record:
        report=runpy.run_path(str(N/'tests/extended.py'))['run'](out)
        assert report==read(e/'extended.json')
    migration=runpy.run_path(str(N/'tests/migration.py'))['run'](out,record)
    data=dict(migration=migration,probes=probes(out),center=original(out),order=portability(out))
    for key in ('meter_extra','history_extra','features_extra','cache_extra','cluster_extra','state_extra','precision_extra','cache_physical','content_faults'):
        data[key]=runpy.run_path(str(N/'tests'/(key+'.py')))['review'](out)
    return data
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--record',action='store_true')
    a=p.parse_args()
    out=a.out.resolve()
    path=out/'evidence/special_check.json'
    summary=review(out,a.record)
    if a.record:
        assert out.is_relative_to(N/'local') and not path.exists()
        path.write_text(json.dumps(summary,ensure_ascii=False,allow_nan=False,indent=1)+'\n',encoding='utf8')
    else:
        assert read(path)==summary
    print('review131 PASS',summary['probes']['tested'],summary['center']['valid_checkpoints'])

