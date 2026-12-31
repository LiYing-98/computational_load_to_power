# Revision of OLD/tests/choices_probe.py; independent test inputs and receipts.
"""J03/J04. Keep production under unchanged permissions. Call selection and both frozen models."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[4]))
import argparse, itertools
from copy import deepcopy,copy
from collections import Counter
from JointPower.step1.revision_1_3_2.src import backend as jp, gpu
from JointPower.step2.revision.src import bridge,profiles,business
from host_panels import seal,rejects

F=gpu.PREC
N=bridge.N
LEVELS=('L0','L0A','L1','L2','L3','L4')
RR=('0','0.05','0.501','0.9999999999999999','1')


def ratio(text,a=None,b='0',unit='fraction'):
    return dict(rho_exec=text,rho_online_exec=text if a is None else a,
                rho_batch_exec=b,unit=unit)


def layers(out):
    base=bridge.read(bridge.O/'configs/L4_B5.json')
    checks,rows=[],[]
    for L,B in itertools.product(LEVELS,gpu.BS):
        x=deepcopy(base)
        c,s=x['config'],x['schedule']
        d=c['deployments']['G'];d.update(L=L,B=B)
        r=jp.resolve_models(c,s)['G']
        if not r['readiness']['instance_metering_ready']:raise ValueError((L,B,r['missing']))
        checks.append(r)
        dep=gpu.enrich(d,c,s)
        slots=s['loads'][0]['instances']['i1']
        limits=[jp.limit(c['hosts'][h],i) for h,i in slots]
        X=gpu._validate(r['values'],L)
        Y=gpu._validate(r['values'],B)
        preds=[]
        for txt in RR:
            row=ratio(txt)
            v=profiles.checked(row,'shared')
            z=gpu.predict(dep,v,physical=(slots,limits))
            preds.append(dict(load=row,actual=z))
        rows.append(dict(L=L,B=B,input_L=X,input_B=Y,points=preds,
                         raw_batch=gpu.raw.predict_many(B,[float(z) for z in RR],Y)))
    seal(out,'layers',dict(fixture=base,checks=checks,receipts=rows))
    refused={}
    for L,B in itertools.product(LEVELS,gpu.BS):
        dep.update(L=L,B=B)
        for rho in (-0.01,1.0001):
            rejects(refused,f'{L}+{B}@{rho}', 'rho',lambda:gpu.predict(dep,rho,physical=(slots,limits)),dict(L=L,B=B,rho=rho))
    seal(out,'boundaries',refused)
    print('sealed layers',len(rows),flush=True)


def scenarios(out):
    data={}
    for code in 'CABD':
        p,cfg=bridge.opt(code)
        b=business.Business(bridge.W/cfg['scenario_id'])
        c,h=bridge.view(b,p,cfg)
        data[code]=p,cfg,b,c,h
    return data


def binding(out,inputs):
    results={}
    failures={}
    for code,(p,cfg,b,c,h) in inputs.items():
        groups={}
        for name,dep in c['deployments'].items():
            regs={'instance/'+k:[dict(start=b.groups[name]['start'],end=b.groups[name]['end'],
                                      slots=slots)] for k,slots in b.instances[name].items()}
            g=gpu.enrich(dep,dict(c,bindings=regs),b.meta)
            q=gpu.resolve(g)
            groups[name]=dict(physical=dep['cards'],instances=len(dep['instances']),L=g['L'],B=g['B'],
                              version=g['version'],features=g['features'],weights_ready=q['weights_ready'],
                              available=q['available'],static_sha256=q['source_sha256'],source_id=cfg['groups'][name]['profile'])
        fields={k:dict(Counter(r[k] for r in b.hosts.values())) for k in
                ('installed_gpus','hardware_id','gpu_model','cpu_model','sockets','cooling','power_profile_id')}
        gaps=dict(station=[k for k in ('site_id','facility_id') if b.meta[k].startswith('pending')],
                  hardware=[k for k in fields if any(v.startswith(('pending','unspecified','scenario_')) for v in fields[k])],
                  sockets_unknown=b.binding['sockets_placeholder'],
                  power_inputs=['TDP/limit','CPU socket ratings','state/AC profiles','Rp basis','weather and controls',
                                'cooling capacity and initial state','shared IT','auxiliary heat and electricity','PSD efficiency'],
                  model_templates=dict(Counter(r['template_id'] for r in b.jobs.values())),
                  groups=b.binding['groups'])
        results[code]=dict(meta=b.meta,binding=b.binding,hardware=fields,
              raw_diagnosis=dict(status='pending',gaps=gaps,energy_complete=False,center_kWh=None),
              effective=dict(site=c['site']['site_id'],facility=c['site']['facility_id'],
                             layout_version=c['site']['layout_version'],hardware_version=h['business_version'],
                             groups=groups,hosts=len(c['hosts'])))
    p,cfg,b,c,h=inputs['C']
    sample=bridge.case('C',start=0,end=900)
    rejected=deepcopy(sample['schedule'])
    rejected['meta']=deepcopy(b.meta)
    old=bridge.read(bridge.O/'configs/L4_B5.json')['config']['site']
    bad=dict(sample['config'],site=old)
    rejects(failures,'unbound_site','site mismatch site_id',lambda:jp.validate_config(bad,rejected),
            dict(source_meta=b.meta,wrong_site=old['site_id'],wrong_facility=old['facility_id']))
    validated=jp.validate_config(sample['config'],sample['schedule'])
    for k,v in [('scenario_id','foreign'),('business_version','wrong'),('layout_version','wrong'),
                ('sha256','0'*64),('hardware','hosts_D.json'),('site','site_D.json')]:
        token={'sha256':'profile source digest','hardware':'hardware business_version','site':'start'}.get(k,'binding '+k)
        rejects(failures,k,token,lambda:bridge.view(b,p,dict(cfg,**{k:v})),{k:v})
    for k in ('features_key','ref_id','deployment_id','service_id','pool_mode'):
        other=deepcopy(cfg)
        other['groups']['Live'][k]='mismatch'
        rejects(failures,k,'deployment conflict Live/'+k,lambda:bridge.view(b,p,other),other['groups']['Live'])
    cut=deepcopy(cfg)
    del cut['groups']['Live']
    rejects(failures,'omitted_group','missing deployment mapping',lambda:bridge.view(b,p,cut),list(cut['groups']))
    for k in ('site_id','facility_id','sockets_placeholder'):
        bad=copy(b)
        if k=='sockets_placeholder':
            bad.binding=dict(b.binding,sockets_placeholder=True)
            token='sockets_placeholder conflict'
        else:
            bad.meta=dict(b.meta,**{k:'confirmed-unrelated'})
            token='unresolved or conflicting '+k
        rejects(failures,'conflict_'+k,token,lambda:bridge.view(bad,p,cfg),bad.meta if k!='sockets_placeholder' else bad.binding)
    cfgA=inputs['A'][1]; cfgB=inputs['B'][1]
    bA=inputs['A'][2]
    mixed=dict(cfgA,groups=cfgB['groups'],profiles=cfgB['profiles'])
    rejects(failures,'A_B_G01','instance width G01',lambda:bridge.view(bA,p,mixed),mixed['groups']['G01'])
    wrong=deepcopy(sample['config'])
    wrong['deployments']['Live']['gpu_profile_id']='pending_profile'
    rejects(failures,'gpu_profile','gpu_profile_id mismatch B200',
            lambda:jp.resolve_models(wrong,sample['schedule']),'pending_profile')
    missing=deepcopy(sample['config'])
    del missing['deployments']['Mixed']['features'][gpu.C]
    result=jp.resolve_models(missing,sample['schedule'])['Mixed']
    seal(out,'bindings',dict(diagnoses=results,rejections=failures,matched_C=validated,
                              missing_concurrency=result))


def precision(out,inputs):
    p,cfg,b,c,h=inputs['B']
    vocabulary={}
    for L in LEVELS:
        trans=gpu.reference(L).pipeline.named_steps['preprocess']
        for name,m,cols in trans.transformers_:
            if F in cols:
                vocabulary[L]=m[-1].categories_[list(cols).index(F)].tolist()
    for B in gpu.BS:
        m,identity=gpu.raw._binding(B)
        cols=identity['spec']['categorical']
        if F in cols:
            vocabulary[B]=m['context'].named_transformers_['category'][-1].categories_[cols.index(F)].tolist()
    book=bridge.read(N/'configs/precision.json')
    vals=gpu.pd.read_parquet(bridge.R/book['source'],columns=[F])
    panel={}
    negatives={}
    pairs=next(iter(b.instances['G01'].values()))
    limits=[jp.limit(c['hosts'][h],i) for h,i in pairs]
    def run(dep):
        dep=dict(dep,reuse={gpu.GPU:c['hosts'][pairs[0][0]]['gpu_model'],gpu.NG:len(pairs)})
        d=gpu.resolve(dep)
        a=gpu.predict(dep,.05,physical=(pairs,limits))
        return dict(input_L=gpu._validate(d['values'],dep['L']),input_B=gpu._validate(d['values'],dep['B']),
                    receipt=a)
    for spelling in ('bfloat16','BF16',' Bf16 ','bFLoAT16','  bfloat16  '):
        raw=deepcopy(c['deployments']['G01'])
        raw['features'][F]=spelling
        before=run(raw)
        change=deepcopy(cfg)
        change['profiles']['P0010']['features'][F]=spelling
        clone,_=bridge.view(b,p,change)
        after=run(clone['deployments']['G01'])
        panel[spelling]=dict(original=spelling,raw=before,normalized=after)
    for idx,name in enumerate(['half','FP32','int8','FP8_E4M3','bf16+int8','4','opaque','float16','unknown','']):
        rejects(negatives,'unmapped_'+str(idx),'ambiguous precision',lambda:bridge.native(name),name)
    for bits in (4,8,16):
        d=deepcopy(c['deployments']['G01'])
        d['features'].update({F:'FP32',gpu.BITS:bits})
        d.update(reuse={gpu.GPU:'B200',gpu.NG:4})
        rejects(negatives,'FP32_bits_'+str(bits),'precision conflict F3',lambda:gpu.resolve(d),
                {F:'FP32',gpu.BITS:bits})
    seal(out,'precision',dict(original_config=cfg,book=book,vocabulary=vocabulary,
                               source_categories=sorted(vals[F].unique().tolist()),panel=panel,rejections=negatives))


def ratios(out):
    failures={}
    for key,z,mode,token in [
        ('decimal_mismatch',ratio('0.500000000000000001','0.25','0.25'),'shared','rho_exec !='),
        ('sum_mismatch',ratio('0.501','0.5','0.01'),'shared','rho_exec !='),
        ('wrong_units',ratio('50',unit='percent'),'shared','annual ratio unit'),
        ('wrong_range',ratio('50'),'shared','rho range'),
        ('negative',ratio('-0.01'),'shared','rho range'),
        ('float_endpoint',ratio('0.9999999999999999999999'),'shared','rho endpoint precision'),
        ('not_finite',ratio('NaN'),'shared','rho range'),
        ('online_contamination',ratio('0.3','0.2','0.1'),'online_only','dedicated pool online_only'),
        ('batch_contamination',ratio('0.3','0.2','0.1'),'batch_only','dedicated pool batch_only'),
        ('pool',ratio('0.6'),'two_pools','pool mode')]:
        rejects(failures,key,token,lambda:profiles.checked(z,mode),dict(load=z,pool=mode))
    good=[]
    for mode,z in [('shared',ratio('0.501','0.001','0.5')),('batch_only',ratio('0.8','0','0.8')),
                   ('online_only',ratio('0.05')),('shared',ratio('1','0.3','0.7'))]:
        good.append(dict(load=z,mode=mode,actual=profiles.checked(z,mode)))
    seal(out,'ratios',dict(good=good,rejections=failures))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',required=True,type=Path)
    ap.add_argument('--phase',choices=('layers','rest','all'),default='all')
    a=ap.parse_args()
    if not a.out.resolve().is_relative_to(N):raise ValueError('output outside Step2')
    a.out.mkdir(parents=True,exist_ok=True)
    if a.phase in ('layers','all'):layers(a.out)
    if a.phase in ('rest','all'):
        inputs=scenarios(a.out)
        binding(a.out,inputs)
        precision(a.out,inputs)
        ratios(a.out)
    print(bridge.dump(dict(phase=a.phase,sealed={f.name:bridge.sha(f) for f in sorted(a.out.glob('*.json.gz'))})))
