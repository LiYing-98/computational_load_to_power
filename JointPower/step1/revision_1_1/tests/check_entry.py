"""Negative tests through the public API and CLI. No import into a model worker."""
from pathlib import Path
import sys,subprocess,shutil,copy,math,json,csv,os,argparse
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from inventory import N,J,G,ROOT,rows,table,write,js,sha,local,VER
from preflight import ATTR,RHO,validate_receipt,BASE
from make_cases import hashes
from run_case import run_case
from decimal import Decimal
# Public API must work even when legacy modules already live in the caller.
sys.path.insert(0,str(J))
import planning,jp_io,sources
assert Path(planning.__file__).resolve()==J/'planning.py'

def exercise(cases,dst):
    assert __debug__
    dst=local(dst)
    dst.mkdir(exist_ok=False,parents=True)
    report=[]
    def fixture(name,parent='within_day'):
        case=dst/'inputs'/name
        shutil.copytree(cases/parent,case)
        return case
    def catalog(case,edit,relative='site/power_catalog.json'):
        f=case/relative
        c=js(f)
        edit(c)
        # Deliberately allow non-finite test cases in the rejected inputs only.
        f.write_text(json.dumps(c,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        return case
    def modify(case,file,edit):
        f=case/'business'/(file+'.csv')
        data=rows(f)
        edit(data)
        table(f,data)
        return case
    def test(name,case,why='',category='positive',cli=False):
        out=dst/'calls'/name
        initial=hashes(case)
        rejected=False
        if cli:
            cmd=[sys.executable,'-B','-X','utf8','-m','JointPower.step1.revision_1_1.run_case',str(case),'--out',str(out)]
            p=subprocess.run(cmd,cwd=ROOT,capture_output=True,encoding='utf-8')
            rejected=p.returncode!=0
        else:
            try: result=run_case(case,out)
            except ValueError: rejected=True
            else: assert result['status']=='scenario' and Path(result['output_dir'])==out
        assert rejected==bool(why),(name,why,rejected,(out/'rejection.json').read_bytes() if rejected else '')
        cmd=js(out/'command.json')
        assert (cmd['exit_code']!=0)==rejected and hashes(case)==initial
        if rejected:
            error=js(out/'rejection.json')
            reason=error['reason']
            assert error['status']=='rejected' and all(s in reason for s in why.split('|')),(name,why,reason)
            assert not (out/'summary.json').exists(),name
        else:
            reason='scenario'
            i=js(out/'integration.json')
            assert i['receipt_check']=='PASS' and i['actual_policy']==VER and i['process_id']!=os.getpid()
            assert i['original_sha256']==initial
        report.append(dict(name=name,category=category,via='CLI' if cli else 'API',expected=why or 'scenario',actual=reason,exit=cmd['exit_code'],passed=True))
        table(dst/'entry_checks.csv',report)
        return out
    invalid=J/'evidence/invalid'
    old=rows(invalid/'rejections.csv')
    assert len(old)==19
    for x in old:
        source=invalid/x['name'] if x['path'] else cases/'mini_2h'
        if x['path']:assert sha(invalid/x['path'])==x['sha256']
        reason=x['reason'].split(' ')[0]
        if x['name']=='wrong_pool' or x['name']=='fake_batch':reason='pool conflict'
        if x['name'] in ('train_liquid','infer_liquid'):reason='cooling=liquid_only'
        test(x['name'],source,reason,'legacy19',cli=not x['path'])
    print('Original structural cases passed',flush=True)
    for state,parent,host,profile in [('idle','no_job_idle','T1','P_T'),('standby','unloaded','I2','P_H3')]:
        for suffix,items in [('kW',[('zero',0),('negative',-.1),('boolean',True),('NaN',math.nan),('infinite',math.inf),('absent',None),('string','0.3')]),
                            ('source',[('blank','  '),('numeric',9),('boolean',True),('absent',None),('empty',''),('list',['x'])])]:
            key=state+'_'+suffix
            for label,val in items:
                name=key+'_'+label
                def change(c):
                    p=c['profiles'][profile]
                    if val is None:p.pop(key)
                    else:p[key]=val
                src=catalog(fixture(name,parent),change)
                test(name,src,f'scenario={parent}|host={host}|interval=[|profile={profile}|field={key}','state',cli=label=='zero')
        attrs=next(h for h in rows(cases/parent/'business/hosts.csv') if h['host_id']==host)
        props={k:int(attrs[k]) if k in ('installed_gpus','sockets') else attrs[k] for k in ATTR}
        for k in ATTR:
            name=state+'_different_'+k
            new=props[k]+1 if isinstance(props[k],int) else 'other'
            src=catalog(fixture(name,parent),lambda c:c['profiles'][profile].update({k:new}))
            test(name,src,f'host={host}|profile={profile}|field={k}','hardware')
        name=state+'_matching'
        src=catalog(fixture(name,parent),lambda c:c['profiles'][profile].update(props))
        out=test(name,src,cli=state=='idle')
        audited=[x for x in rows(out/'states.csv') if x['state']==state]
        assert audited and all(x['match']=='matched' or (state=='standby' and x['unverified']=='cpu_model') for x in audited)
    for kw in (.30,.60):
        name='bound_to_B200_'+str(int(kw*100))
        src=catalog(fixture(name,'no_job_idle'),lambda c:c['profiles']['P_T'].update(hardware_id='T8',gpu_model='B200',installed_gpus=8,cpu_model='unspecified',sockets=2,cooling='air',idle_kW=kw))
        test(name,src,'scenario=no_job_idle|host=T1|profile=P_T|field=hardware_id','hardware')
    off=test('explicit_off',catalog(fixture('explicit_off','no_job_off'),lambda c:c['profiles']['P_T'].update(idle_kW=0,idle_source=False)))
    assert js(off/'summary.json')['idle_kWh']==0
    for label,val in [('blank','  '),('number',88),('bool',True),('list',['string']),('absent',None)]:
        name='transfer_'+label
        def change(c):
            if val is None:c.pop('batch_transfer')
            else:c['batch_transfer']['dedicatedB']=val
        test(name,catalog(fixture(name,'unloaded'),change),'batch_transfer[dedicatedB]','pool')
    for name,field,value,f in [('schema','schema_version','other','business/manifest.json'),('policy','policy_version',VER,'business/manifest.json'),
                            ('commit','model_commit','HEAD','site/power_catalog.json'),('registration','model_version',BASE,'site/power_catalog.json'),
                            ('rule','power_rule','JP-rho-1','business/manifest.json')]:
        test(name,catalog(fixture(name),lambda c:c.update({field:value}),f),field,'versions')
    for field in ('measured_reference_power_W','label','predicted_power_W'):
        test(field,catalog(fixture(field,'artifact'),lambda c:next(iter(c['features'].values())).update({field:888})),field,'leakage')
    def load(name,x,y,z,why=''):
        src=modify(fixture(name),'inference_load',lambda data:data[0].update(dict(zip(RHO,[x,y,z]))))
        return test(name,src,why,'precision')
    for name,triple,why in [
      ('lost_zero',('1e-400','0','1e-400'),'precision'),
      ('lost_full',('0.99999999999999999999','0','0.99999999999999999999'),'precision'),
      ('part_lost',('1e-400','0.4','0.4'),'precision'),
      ('sum_exceeds',('0.8','0.20000000000000000001','1'),'sum'),
      ('tol_exceeds',('0.30','0.20','0.500000000001000000000000000001'),'sum'),
      ('infinite',('0.4','0','Inf'),'rho')]:
        load(name,*triple,why)
    at=load('tol_inclusive','0.30','0.20','0.500000000001')
    assert rows(at/'inference_trace.csv')[0]['rho_exec']=='0.500000000001'
    dec=load('plain','0.00001','0','0.00001')
    exp=load('scientific','1e-05','0','1e-05')
    for key in ('inference_trace.csv','summary.json','segments.csv','raw_inference/node_calls.jsonl'):
        assert sha(dec/key)==sha(exp/key),key
    ei=js(exp/'integration.json')
    assert len(ei['conversions'])==2 and ei['original_sha256']!=ei['effective_sha256']==js(dec/'integration.json')['original_sha256']
    assert sha(exp/'effective_load.csv')==ei['effective_sha256']['business/inference_load.csv']
    for name in ['runtime','manifest','row','inventory']:
        target=dst/'tamper'/name
        (target/'raw_inference').mkdir(parents=True)
        for key in ['run_manifest.json','raw_inference/runtime.json','model_inventory.json','inference_trace.csv']:shutil.copyfile(exp/key,target/key)
        if name=='row':
            f=target/'inference_trace.csv'
            trace=rows(f)
            trace[0]['model_version']=BASE
            table(f,trace)
        else:
            f=target/{'runtime':'raw_inference/runtime.json','manifest':'run_manifest.json','inventory':'model_inventory.json'}[name]
            m=js(f)
            if name=='inventory':m['registration']='wrong'
            elif name=='runtime':m['policy_version']='wrong'
            else:m['inference']['rule']='wrong'
            write(f,m)
        try:validate_receipt(target,ei)
        except ValueError as e:
            assert 'conflict' in str(e)
            write(target/'observed.json',dict(expected='conflict',actual=str(e)))
        else:raise AssertionError('unnoticed receipt conflict '+name)
    summary=dict(status='PASS',tests=len(report),rejected=sum(r['exit']!=0 for r in report),accepted=sum(r['exit']==0 for r in report),legacy=19,
                 states_rejected=sum(r['category'] in ('state','hardware') for r in report),tampered_receipts_detected=4,scientific='exact',legacy_caller_loaded=True)
    write(dst/'summary.json',summary)
    print(summary)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--cases',default=N/'cases',type=Path)
    a=p.parse_args()
    exercise(a.cases.resolve(),a.out)
