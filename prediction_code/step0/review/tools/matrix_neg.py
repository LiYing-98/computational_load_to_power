"""Phase 0 negative tests. Only disposable copies are mutated. One new Python per case."""
import subprocess,os,sys,traceback,shutil,argparse,json,concurrent.futures
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parent))
from matrix_annual import REV, read, rows, put, write, now, need, close, sha, sig, trusted
CS='Workload/step2/results/C_crossday'
cases={
 'L1_missing':'artifact L1 model_pipeline.joblib FileNotFoundError','L1_wrong':'artifact L1 model_pipeline.joblib ValueError','L1_restored':'predict',
 'B3_missing':'artifact B3 full__B3_extra_trees.joblib FileNotFoundError','B3_wrong':'artifact B3 full__B3_extra_trees.joblib ValueError','B3_restored':'predict',
 'no_concurrency':'x_deployment_max_num_seqs','bad_hardware':'hardware business_version','bad_business':'binding business_version',
 'collision':'duplicate training slot','duplicate_instance':'collision or split instance','ratio':'rho_exec != online + batch',
 'limit_omitted':'TDP omitted','limit_null':'TDP null','limit_explicit':'explicit 750','limit_zero':'hardware.limit_W=0 expected finite positive',
 'clone':'Mixed 64, Live/Batch 128','aux_unknown':'missing aux','network_unknown':'missing network','network_zero':'known zero network',
 'reuse':'output already exists','change':'checkpoint mismatch config','old_version':'checkpoint version mismatch','corrupt':'integrity quarter.csv',
 'foreign_cp':'uncommitted or altered checkpoint path','sealed':'sealed output'}
def isolate(root,work):
    temp=work/'testroot'
    temp.mkdir()
    def ignore(path,names):
        rel=Path(path).relative_to(root).as_posix()
        keep={'.':('JointPower','step3','step8','step8_exp_1_2','step5','Training','External','CPU','Node','cluster','Workload','shared'),
              'JointPower':('step1','step2','__init__.py'),'JointPower/step1':('revision_1_3_2','__init__.py'),
              'JointPower/step2':('revision_1_1_1','__init__.py'),REV:('src','__init__.py','configs','run.py'),
              'Workload':('step2','__init__.py'),'Workload/step2':('results','__init__.py'),'Workload/step2/results':('C_crossday',)}
        return {k for k in names if k in ('__pycache__','.git','.runtime','local','audit','tests','review','reports') or (rel in keep and k not in keep[rel])}
    shutil.copytree(root,temp,ignore=ignore,dirs_exist_ok=True)
    return temp
def reject(fn,want):
    try:fn()
    except ValueError as e:
        need(want in str(e),str(e))
        return str(e)
    raise AssertionError('invalid input accepted')
def trial(key,root,work,r):
    sys.path.insert(0,str(root))
    from JointPower.step2 import revision_1_1_1 as jp
    need(Path(jp.__file__).resolve().is_relative_to(root),'wrong tree')
    cfg=root/REV/'configs'; c=read(cfg/'C.json');hw=read(cfg/c['hardware']);site=read(cfg/c['site'])
    p=work/'C.json';s=root/CS;d=work/'out';want=cases[key]
    def save():
        put(p,c);put(work/c['hardware'],hw);put(work/c['site'],site)
        r['config_sha256']=sig([c,hw,site])
    def run(**kw):
        x=jp.simulate_annual(s,p,d,run=key,hours=1,**kw)
        r['run_id']=read(d/'binding.json')['lock']['id']
        return x
    def outcome():
        return jp.resolve_bindings(s,p)
    def refused(fn,token=want):
        actual=reject(fn,token)
        r['response_sha256']=sig(actual)
        (work/'raw_error.txt').write_text(actual,encoding='utf8')
        if key in ('collision','duplicate_instance','ratio'):
            return '[row redacted] '+actual[actual.index(token):][:len(token)]
        return actual.split('{')[0][:190]
    save()
    if key[:2] in ('L1','B3'):
        level=key[:2]
        b=outcome();m=b['Mixed']
        r.update(issue=m['weight_issues'].get(level),weights_ready=m['weights_ready'],valid_groups=len(b))
        if key.endswith('restored'):
            need(m['weights_ready'] and not m['weight_issues'],'not restored')
            x=run();need(x['energy_complete'] and x['quarters']==4,'completion');close(x['center_kWh'],15.005264378628858)
            r['center_kWh']=x['center_kWh']
            return 'predict'
        need(all(not v['weights_ready'] and want in v['weight_issues'].get(level,'') for v in b.values()),'unexpected preflight '+str(r))
        need(sum(not pair['weights_ready'] for pair in m['combinations'])==6,'other levels affected')
        r['affected_pairs']=6
        return m['weight_issues'][level]
    if key in ('collision','duplicate_instance','ratio'):
        # Same bad rows and corresponding fresh fixture index as REV/tests/biz_negative.py.
        f,old,new={'collision':('training_slots.csv','C1,H01,1','C1,H01,0'),'duplicate_instance':('inference_slots.csv','Mixed_000001,H03,1','Mixed_000001,H03,0'),
                   'ratio':('inference_load.csv',',0.95\n',',0.9500000000000000001\n')}[key]
        t=work/'source'
        shutil.copytree(s/'business',t/'business')
        for k in ('binding.json','inventory.csv','business_index.csv'):shutil.copyfile(s/k,t/k)
        s=t;file=t/'business'/f;raw=file.read_bytes()
        need(old.encode() in raw,'anchor')
        file.write_bytes(raw.replace(old.encode(),new.encode(),1))
        index=t/'business_index.csv';ii=rows(index)
        for row in ii:
            if row['file']==f:row.update(bytes=file.stat().st_size,sha256=sha(file))
        write(index,ii);r['mutated_row_file_sha256']=sha(file)
        return refused(lambda:jp.inspect_inputs(s))
    if key in ('bad_hardware','bad_business','limit_zero'):
        if key=='bad_hardware':hw['business_version']='wrong'
        if key=='bad_business':c['business_version']='wrong'
        if key=='limit_zero':hw['limit_W']=0
        save();return refused(outcome)
    if key.startswith('limit_'):
        mode=key.split('_')[-1]
        if mode=='omitted':del hw['limit_W']
        elif mode=='null':hw['limit_W']=None
        save();x=run()
        value=750 if mode=='explicit' else hw['gpu_tdp_W']
        need(x['limit_origin']==mode and x['limit_W']==value and x['energy_complete'],'limit')
        inf=rows(d/'inference.csv.gz')
        need(all(m['limit_W']==value and (mode=='explicit' or m['limit_source']=='TDP') and m['used_W']==min(m['limit_W'],m['precap_W']) for v in inf for m in json.loads(v['sample_meter'])),'card cap')
        r.update(center_kWh=x['center_kWh'],limit_W=x['limit_W'],limit_origin=x['limit_origin'],per_card=json.loads(inf[0]['sample_meter'])[0]['limit_source'])
        return r['per_card']+' '+mode if mode!='explicit' else mode+' '+str(value)
    if key in ('clone','no_concurrency'):
        field='x_deployment_max_num_seqs';profile=deepcopy(c['profiles']['P0399']);profile['source_row']='P0399'
        if key=='no_concurrency':del profile['features'][field]
        else:profile['features'][field]=64
        c['profiles']['MixedOnly']=profile;c['groups']['Mixed']['profile']='MixedOnly'
        save();b=outcome()
        need(all(b[g]['values'][field]==128 and b[g]['readiness']['instance_metering_ready'] for g in ('Live','Batch')),'sibling changed')
        if key=='clone':
            x=run()
            dep=read(d/'deployments.json.gz')
            vals={g:v['inputs_L'][field] for g,v in dep.items()}
            need(vals==dict(Mixed=64,Live=128,Batch=128),'clone')
            r.update(group_values=json.dumps(vals),center_kWh=x['center_kWh'])
            return 'Mixed 64, Live/Batch 128'
        need(not b['Mixed']['readiness']['instance_metering_ready'] and [v['key'] for v in b['Mixed']['missing_inputs']]==[field],'required field')
        r['reason']=refused(run,'incomplete deployment Mixed')
        return b['Mixed']['missing_inputs'][0]['key']
    if key in ('aux_unknown','network_unknown','network_zero'):
        if key=='aux_unknown':site['aux_kW']=None
        else:site['plan']['groups']['network'][0]['count']=None if key.endswith('unknown') else 0
        save();x=run()
        r.update({k:v for k,v in x.items() if k.endswith('_valid_s') or k.startswith('known_') or k in ('center_kWh','pue','peak_15m_kW','missing','reason','energy_complete','thermal_complete')})
        missing=key.endswith('unknown')
        if missing:
            need(not x['energy_complete'] and x['center_kWh'] is x['pue'] is x['peak_15m_kW'] is None and x['center_valid_s']==0 and x['missing'],'masked center')
            aux=key=='aux_unknown'
            need(('aux_missing' if aux else 'network 缺投运数量') in x['reason'],'missing reason')
            need(x['thermal_complete']==aux and x['it_valid_s']==(3600 if aux else 0) and x['aux_valid_s']==(0 if aux else 3600),'valid seconds')
            r['refusal']=refused(lambda:jp.query_window(s,p,d,0,seconds=1,run=key),'diagnostic=True')
        else:need(x['energy_complete'] and x['center_valid_s']==3600 and x['pue']>1 and not x['missing'] and x['shared_valid_s']==3600,'zero should meter')
        q=jp.query_window(s,p,d,0,seconds=3600,diagnostic=missing,run=key)
        need(q['diagnostic']==missing and q['run_id']==x['run_id'] and sum(v['overlap_s'] for v in q['segments'])==3600,'query')
        put(work/'query.json',q);r['query_sha256']=sha(work/'query.json')
        for name in ('server','it','shared','cooling','aux','center'):
            for key2 in ('known_'+name+'_kWh',name+'_valid_s'):
                close(sum(float(v['record'][key2] or 0) for v in q['segments']),x[key2])
        if missing:need(all(v['record']['missing'] and not v['record']['center_kWh'] for v in q['segments']),'no extrapolation')
        return 'missing aux' if key=='aux_unknown' else 'missing network' if missing else 'known zero network'
    if key in ('change','old_version','foreign_cp','sealed'):
        run(cuts=[450],stop=450)
        tip=read(d/'committed.json');cp=d/'checkpoints'/tip['path']
        need(tip['cursor']==450 and tip['sha256']==sha(cp),'tip')
        r['checkpoint_sha256']=sha(cp)
        def resume():return jp.resume_annual(cp,s,p,d,run=key,hours=1,cuts=[450])
        if key=='change':hw['limit_W']=749;save()
        elif key=='old_version':tip['version']='JP2R-state-3';put(d/'committed.json',tip)
        elif key=='foreign_cp':
            cp=Path(shutil.copyfile(cp,cp.with_name('999999.json')))
        elif key=='sealed':
            resume();tip=read(d/'committed.json');cp=d/'checkpoints'/tip['path']
        return refused(resume)
    run()
    if key=='corrupt':
        bad=work/'bad'
        shutil.copytree(d,bad)
        with (bad/'quarter.csv').open('ab') as f:f.write(b'!')
        return refused(lambda:jp.query_window(s,p,bad,0,seconds=1,run=key))
    if key=='reuse':return refused(run)
    raise AssertionError(key)
def child(root,work,key):
    r=dict(test_id='N_'+key,expected=cases[key],started_utc=now(),execution='live',backend='JP2/1.1.1',python=sys.version.split()[0],pid=os.getpid(),status='FAIL',
           command='matrix_neg.py --root LAB --kit KIT --out NEW --only '+key,evidence='negative/'+key+'/result.json')
    try:
        r['actual']=trial(key,root,work,r)
        need(r['expected'] in r['actual'],'wrong reason')
        r['status']='PASS'
    except Exception as e:
        r['error']=type(e).__name__+': '+str(e).replace(str(root),'ROOT').replace(str(work),'OUT')[:350]
        traceback.print_exc()
    r.update(ended_utc=now(),exit_code=int(r['status']!='PASS'))
    put(work/'result.json',r)
    return r['exit_code']
def run(root,out,kit,only=None,workers=2):
    out.mkdir(parents=True,exist_ok=False)
    src=isolate(root,out)
    models=trusted(src,kit)
    need('L1' in models and 'B3' in models,'untrusted')
    selected=only.split(',') if only else list(cases)
    def start(k):
        w=out/k;w.mkdir()
        env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',MPLCONFIGDIR=str(w/'mpl'))
        cmd=[sys.executable,'-I','-B','-X','utf8',str(Path(__file__).resolve()),'--root',str(src),'--out',str(w),'--child',k]
        with (w/'process.log').open('wb') as f:
            code=subprocess.run(cmd,cwd=w,env=env,stdout=f,stderr=subprocess.STDOUT).returncode
        r=read(w/'result.json');need(code==r['exit_code'],'child result')
        print(k,r['status'],r.get('error',''),flush=True)
        return r
    result=[]
    for level in ('L1','B3'):
        p=src/models[level]['原工程相对路径']
        wanted=models[level]['SHA256']
        hold=p.with_name(p.name+'.trusted')
        p.rename(hold)
        try:
            for k in ['missing','wrong']:
                if k=='wrong':p.write_bytes(b'P0 deliberate invalid digest. This text is never deserialized.')
                if level+'_'+k in selected:
                    x=start(level+'_'+k)
                    x.update(observed_sha256=sha(p) if p.exists() else 'MISSING',expected_sha256=wanted);result.append(x)
        finally:
            if p.exists():p.rename(p.with_name(p.name+'.negative'))
            hold.rename(p)
        need(sha(p)==wanted,'restore')
        if level+'_restored' in selected:
            x=start(level+'_restored');x.update(observed_sha256=sha(p),expected_sha256=wanted);result.append(x)
    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        result.extend(ex.map(start,[k for k in selected if k[:2] not in ('L1','B3')]))
    write(out/'negatives.csv',result)
    return int(any(x['status']!='PASS' for x in result))
if __name__=='__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    ap=argparse.ArgumentParser()
    for k in ('root','out','kit'):ap.add_argument('--'+k,type=Path,required=k!='kit')
    ap.add_argument('--only');ap.add_argument('--workers',type=int,default=2);ap.add_argument('--child')
    a=ap.parse_args()
    if a.child:sys.exit(child(a.root.resolve(),a.out.resolve(),a.child))
    sys.exit(run(a.root.resolve(),a.out.resolve(),a.kit.resolve(),a.only,a.workers))

