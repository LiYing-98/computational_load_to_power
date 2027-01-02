"""Stage 0: verify frozen artifacts, call original tests in LAB, join predictions by exact text key.
Run with -B -X utf8. ROOT is read-only. LAB must be a separate, verified physical copy.
"""
import sys,os,subprocess,uuid,json,hashlib,argparse,re
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from matrix_annual import REV,FIX,rows,sha,sig,read,put,write,now,need,close
PIN='step8/revision_2/pins.json'
LOCK='step8_exp_1_2/03_modeling/candidate_lock.json'
CONTRACT='step8/02_feature_engineering/feature_contract.json'
def artifacts(root,lab,kit):
    table=rows(kit/'handover/models/LB_artifacts.csv')
    need(len(table)==len({x['层级'] for x in table})==12,'level count')
    for file in [PIN,LOCK,CONTRACT,FIX]:
        need(sha(root/file)==sha(lab/file),'source mismatch '+file)
    pins=read(root/PIN);lock=read(root/LOCK)
    candidates=list((root/'step8/07_final_fit/unique_fits').rglob('model_pipeline.joblib'))+list((root/'step8/revision_2/model').rglob('model_pipeline.joblib'))+list((root/'step8_exp_1_2/03_modeling/artifacts').rglob('*.joblib'))
    result=[]
    for x in table:
        k=x['层级'];rel=x['原工程相对路径'];p=root/rel;q=lab/rel
        need(not Path(rel).is_absolute() and '..' not in Path(rel).parts,'artifact path')
        z=dict(test_id='W_'+k,level=k,module='step8' if k.startswith('L') else 'step8_exp_1_2',model_id=x['模型标识'],version=x['版本'],path=rel,
               source=PIN if k.startswith('L') else LOCK,expected_sha256=x['SHA256'],algorithm=x['算法'],static_columns=int(x['静态列数']),total_columns=int(x['专业模型总列数']),
               affected='6 pairs; '+x['16轨使用场景'],license='仅限本机核查，未确认再分发授权',execution='inventory+live',loaded=False,called=False,
               exists=p.is_file(),link=p.is_symlink(),broken_link=p.is_symlink() and not p.exists(),lab_exists=q.is_file(),status='BLOCKED')
        z.update(bytes=p.stat().st_size if p.is_file() else 0,original_sha256=sha(p) if p.is_file() else '',actual_sha256=sha(q) if q.is_file() else '',
                 repair='none' if p.is_file() and q.is_file() and sha(p)==sha(q) else 'review required')
        same=[c for c in candidates if c.name==p.name]
        z.update(same_name_count=len(same),same_name_and_hash_count=sum(sha(c)==x['SHA256'] for c in same),search_scope='unique_fits + revision_2/model + 03_modeling/artifacts')
        if p.is_file():
            with p.open('rb') as f:z['lfs_pointer']=f.read(80).startswith(b'version https://git-lfs.github.com/spec/')
        if k.startswith('L'):
            pin=pins[k];src='step8/'+pin['relative_dir']+'/full_fit/model_pipeline.joblib'
            receipt=p.with_name('completion_receipt.json')
            z.update(lock_sha256=sha(root/PIN),target=pin['target'],registered_path=src,contract_sha256=sha(root/CONTRACT),receipt_sha256=sha(receipt),lookup_id=pin['fit_id'])
            meta=sha(receipt)==sha(q.with_name(receipt.name))==pin['receipt_sha256'] and read(receipt)['files'][p.name]==x['SHA256'] and pin['target']=='G-perGPU' and z['contract_sha256']==pin['contract_sha256'] and pin['version']==x['版本'] and pin['algorithm']==x['算法']
            pin_digest=pin['sha256']
        else:
            support='L3_reference' if k=='B5' else 'full'
            selected=lock['level_winners'][support][k];name=support+'__'+selected+'.joblib'
            src='step8_exp_1_2/03_modeling/artifacts/'+name
            z.update(lock_sha256=sha(root/LOCK),target='k_raw',support=support,registered_path=src,lookup_id=selected,contract_sha256=lock['protocol_sha256'])
            pin_digest=lock['artifact_hashes'][name];meta=lock['level_winners'][support][k]==x['模型标识']
        z.update(metadata_valid=meta,lock_artifact_sha256=pin_digest,original_match=(z['original_sha256']==x['SHA256']),lab_match=(z['actual_sha256']==x['SHA256']))
        z['trusted']=z['lab_match'] and z['original_match'] and not z['link'] and z['bytes']>0 and not z.get('lfs_pointer',False) and src==rel and pin_digest==x['SHA256'] and z['lookup_id']==x['模型标识'] and meta
        result.append(z)
    return result
def commands(rev,tag):
    folder='audit/'+tag+'/choices'
    return [('layers',['-B','-X','utf8','tests/host_choices.py','--phase','layers','--out',folder]),
            ('rest',['-B','-X','utf8','tests/host_choices.py','--phase','rest','--out',folder]),
            ('check',['-I','-S','-B','-X','utf8','tests/host_choices_check.py','--out',folder,'--write'])]
def expert(rev,out):
    tag='phase0_matrix_'+uuid.uuid4().hex[:8]
    need(not (rev/'audit'/tag).exists() and not (out/'timings.txt').exists(),'fresh expert output required')
    (out/'tag.txt').write_text(tag,encoding='utf8')
    for phase,cmd in commands(rev,tag):
        start=now()
        with (out/(phase+'.log')).open('xb') as f:
            code=subprocess.run([sys.executable,*cmd],cwd=rev,stdout=f,stderr=subprocess.STDOUT).returncode
        with (out/'timings.txt').open('a',encoding='utf8') as f:f.write(f'{phase} {start} {now()} {code}\n')
        if code:raise RuntimeError(phase+' failed. Inspect private log before resuming.')
def projection(m,cols,q,pair):
    paths=[]
    for t in ('L','B'):
        k=pair[t]
        expected=sorted([v for v in cols if v[k] and v['编号']!='动态'],key=lambda v:int(v[k]))
        inp=pair['input_'+t]
        need(len(inp)==m[k]['static_columns'] and list(inp)==[v['模型特征原名'] for v in expected],k+' column order')
        for c in expected:
            key=c['模型特征原名'];z=q['ledger'][key]
            need(z['value']==inp[key] and z['source']==c['专业样例来源'],k+' provenance '+key)
            paths.append(dict(L=pair['L'],B=pair['B'],level=k,order=c[k],name=key,ref=c['编号'],source=z['source'],unit=z['unit'],value_sha256=sig(inp[key])))
    return paths
def collect(root,lab,kit,out,review,m,tag):
    rev=lab/REV;e=review/'evidence/matrix'
    need(re.fullmatch(r'phase0_matrix[a-zA-Z0-9_]+',tag),'invalid audit name')
    d=rev/'audit'/tag/'choices';proof=read(d/'check.json')
    need(proof['status']=='PASS' and all(sha(d/k)==h for k,h in proof['receipt_sha256'].items()),'fresh expert checks')
    put(e/'host_choices_check.json',proof)
    timings=[v.split() for v in (out/'timings.txt').read_text('utf-8-sig').splitlines()]
    log=[]
    for (name,cmd),(key,t0,t1,code) in zip(commands(rev,tag),timings,strict=True):
        need(key==name and int(code)==0,'expert process')
        log.append(dict(phase=key,command='python '+' '.join(cmd),cwd='LAB/'+REV,start=t0,end=t1,exit_code=int(code),python=sys.version.split()[0],log='matrix/'+key+'.log',log_sha256=sha(out/(key+'.log')),script_sha256=sha(rev/next(x for x in cmd if x.endswith('.py')))))
    put(e/'processes.json',log)
    data=read(d/'layers.json.gz');bad=read(d/'boundaries.json.gz')
    need(len(bad)==72 and len(data['checks'])==len(data['receipts'])==36,'receipt coverage')
    need(data['fixture']==read(lab/FIX),'fixture')
    by={};projections=[];models={v['level']:v for v in m}
    cols=rows(kit/'handover/models/LB_features.csv')
    for i,(q,pair) in enumerate(zip(data['checks'],data['receipts'],strict=True)):
        l,b=pair['L'],pair['B']
        need(q['L']==l and q['B']==b and q['readiness']['instance_metering_ready'] and not q['missing_inputs'],'readiness')
        projections.extend(projection(models,cols,q,pair))
        for j,(item,batch) in enumerate(zip(pair['points'],pair['raw_batch'],strict=True)):
            key=(l,b,item['load']['rho_exec'])
            need(key not in by,'duplicate calculation')
            by[key]=(i,j,q,pair,item['actual'],batch)
    write(e/'input_projection.csv',projections)
    ref=rev/'audit/choices/pairs.csv'
    baseline=rows(ref);keyer=lambda r:(r['L'],r['B'],r['rho_text'])
    history={keyer(v):v for v in baseline}
    need(len(by)==len(history)==len(baseline)==180 and by.keys()==history.keys(),'baseline keys')
    actual=[];summaries=[]
    for row in rows(kit/'plan/model_cases.csv'):
        l,b,t=keyer(row);valid=row['case_type']=='valid'
        r=dict(row,execution='live',command='evidence/matrix/processes.json#layers',started_utc=log[0]['start'],ended_utc=log[0]['end'],exit_code=log[0]['exit_code'],
               evidence='LAB/'+(d.relative_to(lab)).as_posix()+'/',input_fixture_sha256=sha(lab/FIX),G='G',instance='i1',host='H1',cards=4,status='FAIL',error='')
        try:
            if valid:
                i,j,q,pair,x,batch=by[(l,b,t)];base=history[l,b,t]
                r['evidence']+=f'layers.json.gz#receipts/{i}/points/{j}'
                r.update({k:x[k] for k in ['reference_version','policy_version','fit_id','candidate_id','ref_sha256','sha256','cache_hit','reference_input_sha256','ratio_input_sha256','native','ref_W','k_raw','k_used','model_W','precap_W','used_W','limit_W','capped','capped_cards','reduction_W']})
                r.update(actual_L=x['L'],actual_B=x['B'],endpoint=x['endpoint_override'],k_batch=batch['k'],prediction_available=x['prediction_available'],card_meter=json.dumps(x['card_meter'],separators=(',',':')),input_L=len(pair['input_L']),input_B=len(pair['input_B']),projection='evidence/matrix/input_projection.csv#'+l+'+'+b)
                need((x['L'],x['B'])==(l,b) and x['fit_id']==row['expected_fit_id']==base['fit_id'] and x['candidate_id']==row['expected_candidate_id']==base['model']==batch['candidate_id'],'model identity')
                need(x['ref_sha256']==models[l]['actual_sha256'] and x['sha256']==batch['sha256']==models[b]['actual_sha256'],'model digest')
                need(x['reference_input_sha256']==sig(pair['input_L']) and x['ratio_input_sha256']==sig([float(t),pair['input_B']]),'input hash')
                need(not x['cache_hit'] and x['prediction_available'] and batch['prediction_available'] and x['rho']==batch['rho_request']==float(t),'new prediction')
                need(x['endpoint_override']==(t=='1')==(base['endpoint']=='True')==(row['expected_endpoint']=='true'),'endpoint')
                r['batch_error']=close(x['k_raw'],batch['k'],True)
                close(x['k_used'],1. if t=='1' else x['k_raw'],True)
                close(x['ref_W'],x['native']*4);close(x['model_W'],x['ref_W']*x['k_raw']);close(x['precap_W'],x['ref_W']*x['k_used'])
                close(x['used_W'],sum(min(x['precap_W']/4,u['limit_W']) for u in x['card_meter']))
                need(t!='0' or x['used_W']>0,'residency')
                for k in ('ref_W','k_raw','k_used','precap_W','used_W'):
                    r['expected_'+k]=base[k];r['abs_error_'+k]=close(x[k],float(base[k]),k.startswith('k_'))
            else:
                key=f'{l}+{b}@{t}';x=bad[key]
                r['evidence']+='boundaries.json.gz#'+key
                r.update(refusal=x['actual'],actual_L=x['specimen']['L'],actual_B=x['specimen']['B'])
                need(x['specimen']==dict(L=l,B=b,rho=float(t)) and x['actual']=='rho_request outside [0,1]','wrong rejection')
            r['status']='PASS'
        except Exception as exc:r['error']=type(exc).__name__+' '+str(exc)
        actual.append(r)
    need(len(actual)==len({keyer(x) for x in actual})==252,'case keys')
    write(review/'model_points.csv',actual)
    ann=rows(out/'annual/annual_pairs.csv') if (out/'annual/annual_pairs.csv').exists() else []
    if ann:
        need(len(ann)==len(set(x['test_id'] for x in ann))==36,'annual results')
        for v in ann:
            v['evidence']='matrix/annual/'+v['evidence']
            v['command']+=' --kind live'
        write(review/'annual_pairs.csv',ann)
        put(e/'annual_fixture.json',read(out/'annual/fixture.json'))
        put(e/'annual_receipts.json',{x['test_id']:read(out/'annual'/x['test_id']/'complete.json') for x in ann if x['status']=='PASS'})
    for row in rows(kit/'plan/annual_pairs.csv'):
        l,b=row['L'],row['B'];same=[x for x in actual if (x['L'],x['B'])==(l,b)]
        ok=[x for x in same if x['case_type']=='valid' and x['status']=='PASS'];rej=sum(x['case_type']!='valid' and x['status']=='PASS' for x in same)
        y=next((v for v in ann if v['test_id']==row['test_id']),{})
        summaries.append(dict(test_id='P_'+l+'_'+b,L=l,B=b,fit_id=row['expected_fit_id'],candidate_id=row['expected_candidate_id'],execution='live',valid_pass=len(ok),rejected_correct=rej,
              endpoint_count=sum(x['endpoint'] for x in ok),new_calls=sum(x.get('prediction_available',False) and not x.get('cache_hit',True) for x in same),
              baseline_match=len(ok)==5,boundary_match=rej==2,max_W_error=max((x['abs_error_'+v] for x in ok for v in ('ref_W','precap_W','used_W')),default=None),
              max_ratio_error=max((x['abs_error_'+v] for x in ok for v in ('k_raw','k_used')),default=None),status='PASS' if len(ok)==5 and rej==2 else 'FAIL',
              annual_status=y.get('status','NOT_RUN'),annual_run_id=y.get('run_id',''),evidence='model_points.csv#M_'+l+'_'+b))
    write(review/'model_pairs.csv',summaries)
    for v in m:
        key=v['level'];which=key[0]
        points=[x for x in actual if x[which]==key and x['case_type']=='valid' and x['status']=='PASS']
        v.update(loaded=len(points)>0,called=len(points)>0,predictions=len(points),annual_pass=sum(x[which]==key and x['status']=='PASS' for x in ann),evidence='model_points.csv#'+key,stage='before LAB copy / after copy / live receipt')
        if v['trusted'] and len(points)==30:v['status']='PASS'
    write(review/'models_12.csv',m)
    put(e/'baseline.json',dict(reference=ref.relative_to(lab).as_posix(),old_sha256=sha(ref),new_sha256=sha(d/'pairs.csv'),strict_pair_file_match=sha(ref)==sha(d/'pairs.csv'),
         valid=len(by),out_of_range=len(bad),projections=len(projections),point_status=dict(Counter(r['status'] for r in actual)),pair_status=dict(Counter(r['status'] for r in summaries))))
    print('expert',Counter(r['status'] for r in actual),'annual',Counter(r['status'] for r in ann))
    return int(any(r['status']!='PASS' for r in [*actual,*ann]))
def negatives(out,review):
    def redacted(x):
        x=dict(x)
        if x['test_id'] in ('N_collision','N_duplicate_instance','N_ratio') and x['expected'] in x.get('actual',''):
            x['actual']='[row redacted] '+x['expected']
        return x
    main=rows(out/'negative/negatives.csv');history=[]
    for d in sorted(out.iterdir()):
        if not d.name.startswith(('restore','retry')) or not (d/'negatives.csv').exists():continue
        for r in rows(d/'negatives.csv'):
            i=next(i for i,x in enumerate(main) if x['test_id']==r['test_id'])
            history.append(main[i]);r['evidence']=r['evidence'].replace('negative/',d.name+'/');main[i]=r
    for x in main:x['evidence']=out.name+'/'+x['evidence']
    main=list(map(redacted,main));history=list(map(redacted,history))
    by={x['test_id']:x for x in main}
    if len(main)==26 and all(x['status']=='PASS' for x in main):
        need(len({x['pid'] for x in main})==26,'fresh processes expected')
        aux,unknown,zero=(by['N_'+k] for k in ('aux_unknown','network_unknown','network_zero'))
        need('aux_missing' in aux['reason'] and 'network 缺投运数量' in unknown['reason'] and not zero['missing'],'precise missing reasons')
        close(float(unknown['known_shared_kWh']),float(zero['known_shared_kWh']))
        close(float(by['N_limit_omitted']['center_kWh']),float(by['N_limit_null']['center_kWh']))
        close(float(by['N_limit_explicit']['center_kWh']),15.005264378628858)
        put(review/'evidence/matrix/negative_checks.json',dict(processes=len(main),unknown_count_and_zero_known_shared_kWh=zero['known_shared_kWh'],
            center_valid_s={'unknown':unknown['center_valid_s'],'zero':zero['center_valid_s']},omitted_equals_null=True,explicit_equal_C_compat=True))
    write(review/'negatives.csv',main)
    if history:write(review/'evidence/matrix/negative_previous.csv',history)
    put(review/'evidence/matrix/negative_receipts.json',{r['test_id']:redacted(read(out.parent/r['evidence'])) for r in main})
    print('negative',Counter(r['status'] for r in main))
    return int(any(r['status']!='PASS' for r in main))
def main():
    p=argparse.ArgumentParser()
    for k in ('root','lab','kit','out','review'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--phase',choices=['inventory','expert','annual','negative','collect','all'],default='all')
    p.add_argument('--tag')
    a=p.parse_args();root,lab,kit,out,review=[getattr(a,k).resolve() for k in ('root','lab','kit','out','review')]
    need(root!=lab and not (lab/'.git').exists() and (lab/REV/'manifest.json').exists(),'use isolated LAB')
    out.mkdir(exist_ok=True,parents=True);review.mkdir(exist_ok=True,parents=True)
    m=artifacts(root,lab,kit);write(out/'inventory.csv',m)
    need(all(x['trusted'] for x in m),'untrusted or absent model, do not load')
    if a.phase=='inventory':return 0
    os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',MPLCONFIGDIR=str(out/'mpl'))
    if a.phase in ('all','expert'):expert(lab/REV,out)
    if a.phase in ('all','annual'):
        import matrix_annual
        matrix_annual.run(lab,out/'annual',kit,kind='live')
    if a.phase in ('all','negative'):
        import matrix_neg
        matrix_neg.run(lab,out/'negative',kit)
    code=0
    if a.phase in ('all','collect','expert','annual') and (out/'timings.txt').exists():
        tag=a.tag or (out/'tag.txt').read_text('utf8').strip()
        code=collect(root,lab,kit,out,review,m,tag)
    if (out/'negative/negatives.csv').exists():code=max(code,negatives(out,review))
    return code
if __name__=='__main__':sys.exit(main())

