"""JointPower 1.0: planned mixed-load study. No model is trained or selected here."""
from pathlib import Path
import argparse, csv, datetime as dt, hashlib, json, math, re, sys, traceback, os
import inference, training, facility, metrics, compatibility

STEP=Path(__file__).resolve().parent
KIT=STEP/'sources/execution/JointPower_step1'
SCHEMA='case_id infer_hosts train_hosts train_json state_schedule dT_C Rp_W'.split()
BASE='case_id slot start duration_s hosts active_train_hosts infer_gpu_kW infer_cpu_kW infer_residual_kW infer_kW train_gpu_kW train_cp_kW train_rp_kW train_kW server_kW shared_kW it_kW T_out_C solar_W_m2 T_end_C cooling_kW other_aux_kW supply_loss_kW center_kW center_kWh status'.split()

BASE += 'idle_kW known_train_kW train_reason infer_reason facility_reason valid_s'.split()

def need(cond,msg):
    if not cond: raise ValueError(msg)

def read(path):
    with path.open(encoding='utf-8-sig',newline='') as stream:
        src=csv.DictReader(stream,strict=True)
        cols=src.fieldnames
        need(cols and len(set(cols))==len(cols) and all(k and k.strip()==k for k in cols),f'{path.name} 表头重复、空白或含额外空格')
        rows=list(src)
        need(all(None not in x and None not in x.values() for x in rows),f'{path.name} 列数不符')
        return rows

def save(path,rows,columns=()):
    keys=list(dict.fromkeys([*columns,*(k for r in rows for k in r)]))
    with path.open('x',encoding='utf8',newline='') as fp:
        wr=csv.DictWriter(fp,keys)
        wr.writeheader()
        wr.writerows(rows)

def write_json(path,obj):
    with path.open('x',encoding='utf8') as fp:
        json.dump(obj,fp,allow_nan=False,ensure_ascii=False,indent=2)

def unique(pairs):
    need(len(dict(pairs))==len(pairs),'JSON 键重复')
    return dict(pairs)

def reject(value): raise ValueError('非法值 '+str(value))

def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def preflight(root,data,only=None):
    req=['site.json','cases.csv','weather.csv']
    absent=[k for k in req if not (data/k).is_file()]
    need(not absent,'缺少 '+','.join(absent)+'。年度总量、请求数或 Token 数不足。请另给站点时钟、硬件及服务部署、逐窗相对需求、已安排训练作业及逐机状态、逐窗气象和设施参数。')
    site=json.loads((data/'site.json').read_text('utf-8-sig'),object_pairs_hook=unique,parse_constant=reject)
    need(type(site['e7_fixed_pue']) in (float,int) and math.isfinite(site['e7_fixed_pue']) and site['e7_fixed_pue']>=1,'无效 PUE')
    all_cases=read(data/'cases.csv')
    names=[r['case_id'] for r in all_cases]
    need(site['e7_reference'] is None or site['e7_reference'] in names,'E7 参考情景未定义，独立情景可显式置 null')
    need(all_cases and list(all_cases[0])==SCHEMA and len(set(c.upper() for c in names))==len(names),'情景重复或表头单位不符')
    cases=[c for c in all_cases if only is None or c['case_id'] in only]
    need(cases and (only is None or set(only)<=set(names)),'未找到指定情景')
    inputs=set(req)
    for case in cases:
        cid=case['case_id']
        need(re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,47}',cid) and cid.upper() not in ('CON','PRN','AUX','NUL'),'非法情景名')
        need(all(re.fullmatch('0|[1-9][0-9]*',case[k]) for k in ('infer_hosts','train_hosts')),'安装台数应为非负整数')
        ni,nt=int(case['infer_hosts']),int(case['train_hosts'])
        need(ni+nt>0 and math.isfinite(float(case['dT_C'])),'无设备或无效气温')
        if ni:inputs.update(['layout.json','demand.csv','profile_grid.csv'])
        if nt:
            name=case['train_json']
            need(name and Path(name).name==name and name.endswith('.json') and (data/name).resolve().parent==data,'缺少训练作业文件或路径非法')
            inputs.update([name,'train_states.csv'])
        else:need(not any(case[x] for x in ('train_json','state_schedule','Rp_W')),'未安装训练池却指定了作业或差额')
    missing=sorted(n for n in inputs if not (data/n).is_file())
    need(not missing,'缺失部署、逐窗需求、作业或设备状态文件 '+', '.join(missing))
    hashes={k:sha(data/k) for k in sorted(inputs)}
    for k in inputs:
        if k.endswith('.csv'):read(data/k)
        else:json.loads((data/k).read_text('utf-8-sig'),object_pairs_hook=unique,parse_constant=reject)
    compatibility.preflight(data,cases,site)
    for c in cases:
        if int(c['infer_hosts']):inference.preflight(root,data,c,site)
        if int(c['train_hosts']):training.preflight(root,data,c,site)
        facility.preflight(root,data,c,site)
    return site,cases,hashes

def clock(site):
    first=dt.datetime.fromisoformat(site['start'])
    return [dict(slot=i,start=(first+dt.timedelta(seconds=900*i)).isoformat()) for i in range(96)]

def combine(root,data,c,site,out):
    cid=c['case_id']
    times=clock(site)
    ni,nt=int(c['infer_hosts']),int(c['train_hosts'])
    def dispatch(name,fn,*args):
        folder=out/name
        folder.mkdir()
        rows=fn(root,data,c,site,folder,*args)
        need(len(rows)==len(times) and all(x['slot']==t['slot'] and x['start']==t['start'] for x,t in zip(rows,times)),cid+' '+name+' 时标不一致')
        return rows
    a=dispatch('infer',inference.predict) if ni else [dict(t,infer_run_kW=0.,infer_nonrun_kW=0.,infer_gpu_kW=0.,
         infer_cpu_kW=0.,infer_residual_kW=0.,infer_kW=0.,infer_reason='') for t in times]
    b=dispatch('train',training.predict) if nt else [dict(t,train_gpu_kW=0.,train_cp_kW=0.,train_rp_kW=0.,
         train_kW=0.,idle_kW=0.,train_reason='',off_train_hosts=0,idle_train_hosts=0,active_train_hosts=0,
         known_train_kW=0.,train_inventory_coverage=None) for t in times]
    servers=[]
    for t,x,y in zip(times,a,b):
        ix=x['infer_kW']; tr=y['train_kW']
        total=None if ix is None or tr is None else ix+tr
        servers.append(dict(t,duration_s=900,hosts=ni+nt,server_kW=total,spatial_level='site',boundary='AC_input',
                            scope_id=site['site'],series=cid))
    f=dispatch('facility',facility.predict,servers)
    rows=[]
    for x,y,z,s in zip(a,b,f,servers):
        complete=z['center_kW'] is not None
        reason=' | '.join(str(v) for v in (x['infer_reason'],y['train_reason'],z['facility_reason']) if v)
        r={**s,**x,**y,**z,'case_id':cid,'status':'scenario' if complete else 'partial',
           'center_kWh':z['center_kW']*s['duration_s']/3600 if complete else None,
           'valid_s':s['duration_s'] if complete else 0,'reason':reason,'infer_hosts':ni,'train_hosts':nt,
           'infer_version':'45aa89f4 grid_snapshot' if ni else 'not_installed',
           'train_version':'Step7/revision-1 F C1 M0' if nt else 'not_installed','evidence':site['evidence']}
        need(complete or reason,'缺失原因未记录')
        for key,val in r.items():
            if key.endswith('_kW') and val is not None:metrics.watts(val,'kW')
        if complete:
            for bill,components in [('infer',['infer_gpu','infer_cpu','infer_residual']),
                                    ('train',['train_gpu','train_cp','train_rp','idle']),
                                    ('center',metrics.LEAVES)]:
                need(abs(math.fsum(r[p+'_kW'] for p in components)-r[bill+'_kW'])<=1e-7,'分项与计量范围冲突 '+bill)
        rows.append(r)
    return rows

def run(root,data,out,only=None):
    root,data,out=map(lambda p:Path(p).resolve(),(root,data,out))
    need(not out.is_relative_to(data) and not out.is_relative_to(KIT),'禁止写入输入目录')
    need(not any(out.is_relative_to(root/p) for p in ('cluster','Training','External','Node','CPU','prediction_code',*[p.name for p in root.glob('step*')])),'禁止写入上游')
    out.mkdir(parents=True,exist_ok=False)
    try:
        start=dt.datetime.now(dt.timezone.utc).isoformat()
        site,cases,digests=preflight(root,data,only)
        meta=dict(root=str(root),inputs=str(data),out=str(out),interpreter=sys.executable,version=sys.version,argv=sys.argv,
                  started=start,pid=os.getpid(),cases=cases,site=site,source={p.name:sha(p) for p in sorted(STEP.glob('*.py')) if p.stem in ('study','metrics','facility','inference','training','compatibility')},
                  input_sha256=digests,preflight='ok')
        rows = compatibility.preflight(data,cases,site)
        meta["cooling_warnings"] = [r for r in rows if r['warning']]
        if meta["cooling_warnings"]:
            print("ASSUMED_AIR_DEMO_ONLY — 未声明设备仅按原单日风冷情景计算，见 cooling_check.csv", file=sys.stderr)
        save(out/'cooling_check.csv',rows)
        write_json(out/'preflight.json',meta)
        results={}
        for c in cases:
            folder=out/'calls'/c['case_id']
            folder.mkdir(parents=True)
            results[c['case_id']]=combine(root,data,c,site,folder)
        tables=metrics.analyse(results,site)
        rows=[r for batch in results.values() for r in batch]
        save(out/'windows.csv',[{k:r[k] for k in BASE} for r in rows],BASE)
        save(out/'evidence.csv',rows,BASE)
        for name,table in tables.items():
            save(out/(name+'.csv'),table,{'peaks':BASE,'pue':['slot','start','it_kW','center_kW','fixed_kW','matched_kW'],
                 'differences':['comparison','baseline'],'deltas':['comparison','baseline','slot','start']}.get(name,()))
        need(all(sha(data/k)==v for k,v in digests.items()),'运行时输入发生变更')
        files={p.relative_to(out).as_posix():sha(p) for p in sorted(out.rglob('*')) if p.is_file()}
        write_json(out/'completed.json',dict(completed=dt.datetime.now(dt.timezone.utc).isoformat(),rows=len(rows),
                   counts={k:len(v) for k,v in tables.items()},exit_code=0,sha256=files))
        return tables,results
    except Exception:
        (out/'failure.log').write_text(traceback.format_exc(),encoding='utf8')
        raise

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--data',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--only',nargs='+')
    opt=parser.parse_args()
    tables,_=run(opt.root,opt.data,opt.out,opt.only)
    for d in tables['daily']:
        print(d['case_id'],d['status'],d['valid_s'],d['center_kWh'],d['peak_kW'],d['peak_start'],d['pue'])
