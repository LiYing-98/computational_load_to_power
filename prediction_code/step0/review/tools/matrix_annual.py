"""Phase 0. Read only registered inputs. Test all pairs through JP2 v1.1.1 in a fresh output."""
import csv, gzip, json, argparse, hashlib, math, shutil, os, sys, traceback
from datetime import datetime, timezone
from pathlib import Path
from copy import deepcopy

REV='JointPower/step2/revision_1_1_1'
FIX='JointPower/step1/revision_1_3_2/configs/L4_B5.json'
def now():
    return datetime.now(timezone.utc).isoformat()
def read(p):
    with (gzip.open(p,'rb') if p.suffix=='.gz' else p.open('rb')) as f:return json.load(f)
def rows(p):
    with (gzip.open(p,'rt',encoding='utf-8-sig',newline='') if p.suffix=='.gz' else p.open(encoding='utf-8-sig',newline='')) as f:return list(csv.DictReader(f))
def put(p,o):
    p.parent.mkdir(exist_ok=True,parents=True)
    p.write_text(json.dumps(o,ensure_ascii=False,allow_nan=False,indent=1),encoding='utf8')
def write(p,data):
    p.parent.mkdir(exist_ok=True,parents=True)
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(dict.fromkeys(k for row in data for k in row)))
        w.writeheader();w.writerows(data)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def sig(o):
    return hashlib.sha256(json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def need(ok,label):
    if not ok:raise AssertionError(label)
def close(x,y,ratio=False):
    need(math.isfinite(x) and math.isfinite(y) and math.isclose(x,y,abs_tol=1e-10 if ratio else 1e-6,rel_tol=1e-10 if ratio else 1e-9),f'delta {x} vs {y}')
    return abs(x-y)
def trusted(root,kit):
    models=rows(kit/'handover/models/LB_artifacts.csv')
    need(len(models)==12,'model register')
    return {r['层级']:r for r in models if (root/r['原工程相对路径']).is_file() and sha(root/r['原工程相对路径'])==r['SHA256']}
def fixture(root,out,source):
    ref=root/REV/'configs';base=read(ref/'B.json')
    old=base['profiles']['P0010']
    dep=read(root/FIX)['config']['deployments']['G']
    hw=read(ref/base['hardware'])
    groups=rows(source/'business/inference_groups.csv')
    need(len(groups)==1 and set(base['groups'])=={'G01'} and groups[0]['group_id']=='G01','group coverage')
    need(all(base['groups']['G01'][k]==groups[0][k] for k in ('features_key','pool_mode','ref_id','deployment_id','service_id')),'business group')
    need(hw['gpu_model']==read(root/FIX)['config']['hosts']['H1']['gpu_model']=='B200','physical model')
    need(old['cards']==dep['cards']==int(groups[0]['cards_per_instance'])==4 and old['gpu_profile_id']==dep['gpu_profile_id'],'instance profile')
    need(all(old['features'][k]==v for k,v in dep['features'].items()),'common features')
    base['profiles']['P0010']={k:dep[k] for k in ('features','context','gpu_profile_id','cards')}
    put(out/'fixture.json',dict(original=sha(ref/'B.json'),complete=sha(root/FIX),new_profile=sig(base['profiles']['P0010']),
        group='G01',cards=old['cards'],instances=int(groups[0]['instances']),gpu=hw['gpu_model'],
        context=dep['context'],shared_fields=len(dep['features']),via_context=sorted(old['features'].keys()-dep['features'].keys()),
        unchanged='B site, hosts, groups except L/B, source, layout, business; resolve checks omitted values for every pair'))
    return base,old,ref
def verify(d,r,model,site,q,pre):
    L,B=r['L'],r['B']
    sm=read(d/'summary.json');r['run_id']=sm['run_id']
    c=read(d/'complete.json');w=read(d/'seal.json')
    sel=read(d/'selection.json.gz')['G01'];dep=read(d/'deployments.json.gz')['G01']
    eff=read(d/'effective.json');bind=read(d/'binding.json')
    rid=r['run_id'];ref=dep['reference'];rat=dep['ratio_model']
    r.update(actual_L=dep['L'],actual_B=dep['B'],fit_id=ref['fit_id'],candidate_id=rat['candidate_id'],version=dep['version'],state_version=c['version'],
        quarters=sm['quarters'],energy_complete=sm['energy_complete'],formal=sm['formal'],business_sha256=bind['lock']['history'],business_version=sm['business_version'],
        L_columns=len(dep['inputs_L']),B_static_columns=len(dep['inputs_B']),L_input_sha256=sig(dep['inputs_L']),B_input_sha256=sig(dep['inputs_B']),
        L_sha256=sel['levels'][L]['identity']['sha256'],B_sha256=rat['sha256'],context_basis='B/P0010 + G (Step1 L4_B5)',seal_sha256=sha(d/'seal.json'))
    need(c['status']=='complete' and c['energy_complete'] and sm['energy_complete'] and not sm['formal'] and sm['hours']==1 and sm['quarters']==4 and sm['center_valid_s']==3600,'complete')
    need(c['version']=='JP2R-state-4' and rid==c['run_id']==bind['lock']['id']==eff['run_id'] and c['seal']==r['seal_sha256'] and all(sha(d/f)==h for f,h in w.items()),'seal')
    need(all((u['L'],u['B'])==(L,B) for u in [sel,dep,q]) and ref['level']==L and ref['target']=='G-perGPU' and ref['fit_id']==r['expected_fit_id'] and rat['candidate_id']==r['expected_candidate_id'],'model identity')
    need(all(bind['dependencies'][model[k]['原工程相对路径']]==model[k]['SHA256']==r[k[0]+'_sha256'] for k in (L,B)),'artifact digest')
    for k in (L,B):
        v=dep['inputs_'+k[0]]
        need(len(v)==int(model[k]['静态列数']) and all(sel['values'][key]==q['values'][key]==x for key,x in v.items()),'input projection')
        need(any(a['path']=='groups.G01.'+k[0] and a['effective']==k and a['run_id']==rid and a['status']=='used' for a in eff['rows']),'effective selection')
    r['selected_dependency_rows']=sum(bool(a.get('selected_dependencies')) for a in eff['rows'])
    need(r['selected_dependency_rows']>0,'effective paths')
    r['sealed']=True
    inf=rows(d/'inference.csv.gz');quarters=rows(d/'quarter.csv')
    need(len(quarters)==4 and len(inf)==len(dep['strata'])==1,'homogeneous B strata or quarter count')
    x=inf[0];n=int(x['instances']);meter=json.loads(x['sample_meter'])
    need((x['L'],x['B'],x['fit_id'],x['ratio_id'])==(L,B,r['fit_id'],r['candidate_id']) and len(meter)==int(x['cards'])==4 and n==len(dep['instances'])==3,'instance identity')
    close(ref['native']*4,float(x['ref_W']));close(ref['total_w'],float(x['ref_W']))
    raw,used=float(x['k_raw']),float(x['k_used'])
    close(used,1 if float(x['rho_exec'])==1 else raw,True)
    close(float(x['ref_W'])*raw,float(x['model_W']))
    close(float(x['ref_W'])*used,float(x['precap_W']))
    for m in meter:
        close(m['precap_W'],float(x['precap_W'])/4)
        close(m['used_W'],min(m['limit_W'],m['precap_W']))
    close(sum(m['used_W'] for m in meter),float(x['used_W']))
    r.update({k:x[k] for k in ('rho_exec','instances','cards','ref_W','k_raw','k_used','precap_W','used_W','capped')})
    r['instance_sum_error_kWh']=close(float(x['used_W'])*n/1000,sm['infer_gpu_kWh'])
    balance=[]
    for row in quarters+[sm]:
        s,i,t,c,a,l,e=(float(row[k+'_kWh']) for k in ('server','shared','it','cooling','aux','loss','center'))
        balance.extend([close(t,s+i),close(e,t/site['eta_IT']+(c+a)/site['eta_nonIT']),close(e,t+c+a+l)])
    r['balance_error_kWh']=max(balance)
    r['pue_error']=close(sm['pue'],sm['center_kWh']/sm['it_kWh'],True)
    r['peak_error_kW']=close(sm['peak_15m_kW'],max(float(v['center_kWh'])*4 for v in quarters))
    for k in sm:
        if k.endswith('_kWh') and k in quarters[0]:close(sm[k],sum(float(v[k]) for v in quarters))
        if k.endswith('_kWh') or k in ('peak_15m_kW','pue','peak_15m_at','peak_15m_ties'):r[k]=sm[k]
    for f in ['selection.json.gz','deployments.json.gz','effective.json','inference.csv.gz','summary.json','quarter.csv']:r[f+'_sha256']=w[f]
def run(root,out,kit,source=None,only=None,kind='portable'):
    root,out,kit=(Path(x).resolve() for x in (root,out,kit))
    source=Path(source).resolve() if source else root/'Workload/step2/results/B_leap_2040'
    out.mkdir(parents=True,exist_ok=False)
    os.environ.setdefault('MPLCONFIGDIR',str(out/'mpl'))
    sys.path.insert(0,str(root))
    model=trusted(root,kit)
    from JointPower.step2 import revision_1_1_1 as jp
    need(Path(jp.__file__).resolve().is_relative_to(root),'backend outside root')
    data=[];ids=set();base,old,ref=fixture(root,out,source)
    only=set(only.split(',')) if isinstance(only,str) else only
    for row in rows(kit/'plan/annual_pairs.csv'):
        name=row['test_id']; L,B=row['L'],row['B']
        if only and name not in only:continue
        d=out/name;cfg=deepcopy(base);cfg['groups']['G01'].update(L=L,B=B)
        folder=out/'cfg'/name;p=folder/'B.json';put(p,cfg)
        for k in ['hardware','site']:shutil.copyfile(ref/cfg[k],folder/cfg[k])
        r=dict(row,execution=kind,started_utc=now(),group='G01',input_sha256=sha(p),evidence=name+'/complete.json',status='FAIL',error='',backend='JP2/1.1.1',python=sys.version.split()[0],command='matrix_annual.py --root ROOT --out OUT --kit KIT --only '+name)
        try:
            pre=jp.resolve_bindings(source,p,cache=out/'business_index')
            need(set(pre)=={'G01'},'all groups')
            q=pre['G01'];choice=next(x for x in q['combinations'] if x['L']==L and x['B']==B)
            r.update(static_ready=choice['static_ready'],weights_ready=choice['weights_ready'],missing_inputs=json.dumps(q['missing_inputs'],ensure_ascii=False),
                    weight_issues=json.dumps(q['weight_issues'],ensure_ascii=False),instance_metering_ready=q['readiness']['instance_metering_ready'],
                    static_pairs=sum(x['static_ready'] for x in q['combinations']))
            if not (L in model and B in model and choice['weights_ready']):
                r['status']='BLOCKED';raise RuntimeError('untrusted or missing artifact')
            need(r['static_pairs']==36 and r['static_ready'] and r['instance_metering_ready'] and not q['missing_inputs'] and not any(x in q['weight_issues'] for x in [L,B]),'preflight')
            need(all(q['values'][k]==v for k,v in old['features'].items()),'P0010 structure differs')
            jp.simulate_annual(source,p,d,hours=1,cache=out/'business_index',run=name)
            verify(d,r,model,read(folder/cfg['site']),q,pre)
            need(r['run_id'] not in ids,'reused run id')
            ids.add(r['run_id']);r['status']='PASS'
        except Exception as e:
            if isinstance(e,(FileNotFoundError,ModuleNotFoundError)):r['status']='BLOCKED'
            r['error']=type(e).__name__+': '+str(e).replace(str(root),'ROOT').replace(str(out),'OUT')[:350]
            (out/(name+'.log')).write_text(traceback.format_exc(),encoding='utf8')
        r['ended_utc']=now();r['exit_code']=int(r['status']!='PASS')
        data.append(r)
        print(name,r['status'],r.get('run_id',''),r['error'],flush=True)
        write(out/'annual_pairs.csv',data)
    need(len(data)==(len(only) if only else 36),'coverage')
    return data
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for k in ('root','out','kit','source'):ap.add_argument('--'+k,type=Path,required=k!='source')
    ap.add_argument('--only');ap.add_argument('--kind',default='portable')
    data=run(**vars(ap.parse_args()))
    sys.exit(int(any(r['status']!='PASS' for r in data)))

