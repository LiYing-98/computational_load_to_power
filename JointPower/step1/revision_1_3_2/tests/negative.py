"""Probe joint public boundaries. Accept a rejection only for a named defect and a matching reason."""
import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

from ..src import backend as jp
from ..src import examples as ex
from ..src.schema import read, save, iso, stamp, signature, digest


def make_profile(x):
    c, s = x['config'], x['schedule']
    h = c['hosts']['0']
    h['profile'] = 'train_profile'
    entry = dict(h.pop('power'), key=h['profile'], hardware=signature(h), state='training',
                 start=s['start'], end=s['end'])
    c['catalog'].append(entry)
    return entry


def donor(x):
    c = x['config']
    h = c['hosts']['0']
    h['power'] = ex.direct(borrow='r')
    d = c['donors']['r'] = dict(donor_host='D', hardware=signature(h), state='active',
                                source='negative suite synthetic donor', boundary='host_AC_minus_G_Cp', R_W=150)
    return d


def interruption(folder):
    if (folder/'checkpoint.json').is_file() or (folder/'tail.json').is_file():
        return read(folder/'checkpoint.json'), read(folder/'tail.json'), 'evidence/joint/midnight'
    x = ex.midnight()
    head = deepcopy(x)
    t = x['schedule']['cuts'][0]
    head['schedule']['end'] = x['schedule']['start'] = t
    return jp.simulate_period(**head)['checkpoint'], x, 'src.examples.midnight'


def run(out):
    from .guard import protect
    protect()
    cases = []
    def probe(gate, label, action, expected, reason='', *, route='validate_config', check=None):
        cid = f'{gate}-{1+sum(z["gate"]==gate for z in cases):02d}'
        record = dict(id=cid,gate=gate,test=label,entry=route,expected=expected,
                      expected_message=reason,passed=False)
        try:
            receipt = action()
        except ValueError as e:
            record.update(actual='reject',message=str(e),
                          passed=expected=='reject' and any(k in str(e) for k in reason.split('|')))
        except Exception as e:
            record.update(actual='unexpected_error',message=type(e).__name__+' '+str(e))
        else:
            if expected=='reject':
                record.update(actual='accepted')
            else:
                ok, details = check(receipt)
                record.update(actual=expected if ok else 'mismatch', details=details,passed=bool(ok))
        if not record['passed']:
            print(json.dumps(record,ensure_ascii=False),flush=True)
        cases.append(record)

    def reject(gate,label,x,reason,*,simulate=False):
        def execute():
            if simulate:
                return jp.simulate_period(**x)
            return jp.validate_config(x['config'],x['schedule'])
        probe(gate,label,execute,'reject',reason,route='simulate_period' if simulate else 'validate_config')

    def mutations(gate, initial, setters):
        for label, path, value, reason in setters:
            x = deepcopy(initial)
            k = x
            for key in path[:-1]:
                k = k[key]
            k[path[-1]] = value
            reject(gate,label,x,reason)

    base = ex.inference(True)
    h1 = ('config','hosts','H1')
    group = ('config','deployments','G')
    load = ('schedule','loads',0)
    instances = load+('instances',)
    meta = ('schedule','meta')
    site = ('config','site')
    p = h1+('power',)
    mutations('A02',base,[
        ('invalid GPU TDP',h1+('gpu_tdp_W',),-2,'GPU TDP'),
        ('zero CPU TDP',h1+('cpu_tdps_W',0),0,'CPU TDP'),
        ('per-slot limits wrong length',h1+('limit_W',),[650]*7,'limit size'),
        ('unphysical limit',h1+('limit_W',),0,'limit'),
        ('AC state missing source',h1+('states_source',),'','states source'),
        ('negative idle power',h1+('states_W','idle'),-1,'idle'),
        ('hardware mismatch',group+('features','x_hardware_gpu_model'),'H100','GPU mismatch'),
        ('aggregate station count',site+('n_cards',),17,'inventory'),
        ('eta IT above unity',site+('eta_IT',),1.001,'eta_IT'),
        ('zero non-IT efficiency',site+('eta_nonIT',),0,'eta_nonIT'),
        ('unknown strategy',site+('strategy',),'guess','strategy'),
    ])
    independent = deepcopy(base)
    independent['config']['hosts']['H1']['gpu_tdp_W']=700
    probe('A02','physical TDP distinct from reference profile',lambda:jp.simulate_period(**independent),'complete',
          route='simulate_period',check=lambda z:(z['segments'][0]['inference'][0]['limit_W']==2800 and
          z['summary']['center_kWh'] is not None,dict(limit=z['segments'][0]['inference'][0]['limit_W'])))
    mutations('A06',base,[
        ('instance loses slot',instances+('i1',),ex.slots('H1',0,3),'instance cards'),
        ('occupied slot repeated',instances+('i1',1),['H1',0],'slot collision'),
        ('out-of-bounds slot',instances+('i1',1),['H1',8],'host/slot'),
        ('boolean slot',instances+('i1',1),['H1',True],'host/slot'),
        ('bare card shares occupied slot',('schedule','bare',0,'slot'),0,'slot collision'),
        ('card state unknown',('schedule','bare',0,'state'),'missing','nonrun state'),
        ('off host still running',('schedule','states',0,'state'),'off','state collision'),
        ('unknown physical host',instances+('i1',0),['H0',0],'host/slot'),
        ('shared total differs from parts',load+('rho_exec',),'0.23000000000001','online + batch'),
    ])
    for i,j,label in [('i1','i2','same-host swaps'),('i1','i3','wrong-host swaps')]:
        x = deepcopy(base)
        inst = x['schedule']['loads'][0]['instances']
        inst[i],inst[j] = inst[j],inst[i]
        reject('A06',label+' with unchanged slot count',x,'layout binding')
    for key,reason in [('states','host state'),('bare','missing active slot')]:
        x = deepcopy(base)
        x['schedule'][key].pop()
        reject('A06','missing '+key,x,reason)
    x = deepcopy(base)
    x['config']['bindings']['instance/i1'].append(deepcopy(x['config']['bindings']['instance/i1'][0]))
    reject('A06','two simultaneous physical bindings',x,'layout binding')
    x = ex.inference(True,True)
    x['config']['hosts']['H1']['limit_W'] = 880
    def migrate(case,legacy):
        def verify(y):
            z=y['segments'][0]
            msg=y['validation']['migration_warnings']
            return ('slot_weights' in str(msg))==legacy and all(g['used_W']>0 and 'weights' not in g for g in z['inference']),dict(warnings=msg,server=z['power_kW']['server'])
        probe('A06','retired allocation '+str(case['config']['deployments']['G'].get('slot_weights')),lambda:jp.simulate_period(**case),'complete',route='simulate_period',check=verify)
    migrate(x,False)
    for weights,basis in [([.25]*4,''),([.25]*3,'fixture'),([.25]*3+[.5],'fixture'),([-.5,.5,.5,.5],'fixture')]:
        x = ex.inference(True,True)
        x['config']['deployments']['G'].update(slot_weights={'i2':weights},weight_source=basis)
        migrate(x,True)
    # Only physical membership matters.
    for reverse in (False,True):
        x = ex.inference(True,True)
        weights = [.1,.2,.3,.4]
        x['config']['deployments']['G'].update(slot_weights={'i2':weights},weight_source='physical slot test')
        if reverse:
            x['schedule']['loads'][0]['instances']['i2'].reverse()
        def verify_weights(result):
            r = result['segments'][0]
            request, = [a for a in r['inference'] if a['instance_id']=='i2']
            placed = {h['host_id']:a for h in r['hosts'] for a in h['allocation'] if a['instance_id']=='i2'}
            cards=request['card_meter']
            delta=max(abs(placed[h]['W']-request['used_W']/2) for h in placed)
            ok='weights' not in request and set(placed)=={'H1','H2'} and delta<1e-6 and len(cards)==4
            for v,sp in zip(cards,request['slots'],strict=True):
                ok &= (v['host_id'],v['slot'])==tuple(sp) and math.isclose(v['used_W'],request['precap_W']/4,abs_tol=1e-6,rel_tol=1e-9)
            return ok,dict(slots=request['slots'],cards=cards,used_W=request['used_W'],allocation=placed,max_abs_diff=delta)
        probe('A06','physical cards '+('reversed' if reverse else 'normal'),
              lambda:jp.simulate_period(**x),'complete',route='simulate_period',check=verify_weights)
    t = ex.trains(8,5)
    j = ('schedule','jobs',0)
    mutations('A06',t,[
        ('declared cards mismatch',j+('N',),4,'job N/slots'),
        ('declared cards invalid',j+('N',),0,'job N/slots'),
        ('training duplicated slot',j+('slots',2),['0',1],'slot collision'),
        ('training placement swapped with bare',j+('slots',0),['0',5],'layout binding'),
    ])
    mutations('A08',base,[
        ('M0 Rp in inference',p+('Rp_W',),200,'wrong component domain'),
        ('host source empty',p+('source',),'','source or boundary'),
        ('wrong AC boundary',p+('boundary',),'IT','source or boundary'),
        ('path ambiguous with both decompositions',h1+('power',),dict(ex.direct(C_W=100,R_W=150,B_W=250),path=''),'explicit path'),
        ('negative residual',p+('R_W',),-1,'R_W'),
        ('negative CPU',p+('C_W',),-1,'C_W')
    ])
    for path in ['split','direct']:
        x = ex.inference()
        x['config']['hosts']['H1']['power'].update(path=path,B_W=349)
        reject('A08',path+' B differs from C + R',x,'conflicts with split',simulate=True)
    for label,changes,reason in [
            ('Rp already given',{'Rp_W':0},'Rp and borrow'),
            ('borrow with direct',{'path':'direct','B_W':300},'Rp and borrow'),
            ('inference C in training',{'C_W':200},'wrong component domain')]:
        x = deepcopy(t)
        donor(x)
        x['config']['hosts']['0']['power'].update(changes)
        reject('A08',label,x,reason)
    for key,value,reason in [('state','idle','donor mismatch'),('source','','donor mismatch'),
                             ('boundary','host_AC_minus_G_C','donor boundary'),('R_W',-1,'donor R')]:
        x = deepcopy(t)
        donor(x)[key] = value
        reject('A08','donor invalid '+key,x,reason)
    for key,value in [('cards',4),('cpu_model','other'),('gpu_model','B200'),('cpu_tdps_W',[300])]:
        x = deepcopy(t)
        donor(x)['hardware'][key] = value
        reject('A08','donor wrong '+key,x,'donor mismatch')
    x = deepcopy(t)
    donor(x)['boundary'] = 'host_AC_minus_G_C'
    x['config']['hosts']['0']['power']['allow_engineering'] = True
    reject('A08','borrow without scope difference',x,'donor boundary')

    x = deepcopy(t)
    make_profile(x)
    x['config']['catalog'].append(deepcopy(x['config']['catalog'][0]))
    reject('A02','two matching registry records',x,'ambiguous profile')
    x = deepcopy(t)
    make_profile(x)
    x['config']['hosts']['0']['power'] = ex.direct(Rp_W=160)
    reject('A02','manual in conflict without override',x,'require override')
    x['config']['hosts']['0']['override'] = True

    def host_probe(gate,label,sample,status,expect):
        sample=deepcopy(sample)
        sample["config"]["emit_host_power"]=True
        def assess(result):
            rec = result['segments'][0]['hosts'][0]
            q = rec['profile']
            summary = result['summary']
            details = dict(status=q.get('status'),path=rec['path'], active_W=rec['active_W'],
                           bare_W=rec['bare_W'],C_W=rec['C_W'],R_W=rec['R_W'],B_W=rec['B_W'],
                           AC_W=rec['AC_W'],center_kWh=summary['center_kWh'],pue=summary['pue'],
                           peak=summary['peak_quarter_kW'],coverage=summary['coverage'],
                           issue=rec['issue'],unverified=q.get('unverified'))
            ok = all(details[k]==v for k,v in expect.items())
            ok &= details['active_W'] is not None and details['active_W']>0
            if status=='partial':
                ok &= all(details[k] is None for k in ('AC_W','center_kWh','pue','peak'))
                ok &= details['coverage']==0 and bool(details['issue'])
            else:
                ok &= details['AC_W'] is not None and details['center_kWh']>0 and details['coverage']==1
                details['max_abs_diff'] = abs(rec['AC_W']-(rec['active_W']+rec['bare_W']+rec['B_W']))
                ok &= math.isclose(rec['AC_W'],rec['active_W']+rec['bare_W']+rec['B_W'],abs_tol=1e-6,rel_tol=1e-9)
            return ok, details
        probe(gate,label,lambda:jp.simulate_period(**sample),status,route='simulate_period',check=assess)
    host_probe('A02','override with provenance',x,'complete',dict(status='override',R_W=160))
    x = deepcopy(t)
    make_profile(x)
    host_probe('A02','unique catalog match',x,'complete',dict(status='catalog',R_W=150))
    for key,value in [('cpu_model','ALT'),('gpu_model','B200'),('cpu_tdps_W',[300,300]),('cards',4)]:
        x = deepcopy(t)
        make_profile(x)['hardware'][key] = value
        host_probe('A02','no profile match '+key,x,'partial',dict(status='no_match',R_W=None))
    x = deepcopy(t)
    entry = make_profile(x)
    entry.update(start=iso(stamp(entry['start'])-900),end=entry['start'])
    host_probe('A02','profile validity expired',x,'partial',dict(status='no_match'))
    x = deepcopy(t)
    donor(x)['boundary'] = 'host_AC_minus_G_C'
    x['config']['hosts']['0']['power'].update(allow_engineering=True,difference='RAPL proxy vs inference CPU')
    host_probe('A08','explicit donor boundary difference',x,'complete',dict(R_W=150,unverified=True))
    for label,power,status,expected in [
        ('explicit Rp zero',ex.direct(Rp_W=0),'complete',dict(R_W=0)),
        ('Rp missing',ex.direct(),'partial',dict(R_W=None)),
        ('direct does not count components',dict(ex.direct(B_W=350,Cp_W=200,Rp_W=150),path='direct'),
         'complete',dict(C_W=None,R_W=None,B_W=350)),
        ('direct B missing',dict(ex.direct(),path='direct'),'partial',dict(C_W=None,R_W=None,B_W=None)),
        ('known zero direct',dict(ex.direct(B_W=0),path='direct'),'complete',dict(B_W=0)),
        ('split B only cannot stand in for Rp',ex.direct(B_W=350),'partial',dict(R_W=None,B_W=None))
    ]:
        x = deepcopy(t)
        x['config']['hosts']['0']['power'] = power
        host_probe('A08',label,x,status,expected)
    x = deepcopy(t)
    x['config']['hosts']['0']['states_W'].pop('bare')
    host_probe('A06','missing bare power keeps active GPU',x,'partial',dict(bare_W=None))


    for v,unit,reason in [('1.1','fraction','range'),('-1e-20','fraction','range'),
                       ('NaN','fraction','range'),('inf','fraction','range'),
                       ('100.00001','percent','range'),('0.999999999999999999999','fraction','precision'),
                       ('1e-1000','fraction','precision'),('0.501','ratio','unit'),
                       ('50.1','fraction','range'),('3%','percent','format')]:
        x = deepcopy(base)
        x['schedule']['loads'][0].update(unit=unit,rho_exec=v,rho_online_exec=v,rho_batch_exec='0')
        reject('A13','rho '+v+' '+unit,x,reason)
    mutations('A13',base,[
        ('host ID conflicts with dictionary',h1+('host_id',),'H2','host_id mismatch'),
        ('unknown deployment',load+('group',),'not-configured','unknown group'),
        ('empty instance',group+('instances',0),'','instance identity'),
        ('instance ID mismatch',group+('instances',0),'unknown','instance identity'),
        ('empty deployment ID',group+('deployment_id',),'','deployment IDs'),
        ('unknown schema version',meta+('schema_version',),'JP-annual-9.9','schema_version'),
        ('execution rule overwrites schedule version',meta+('policy_version',),'JP-rho-2','policy_version'),
        ('empty business version',meta+('business_version',),'','business mode/version'),
        ('mode mismatch',meta+('mode',),'replay','business mode/version'),
        ('site mismatch',meta+('site_id',),'other','site mismatch'),
        ('facility mismatch',meta+('facility_id',),'other','site mismatch'),
        ('layout mismatch',meta+('layout_version',),'other','site mismatch'),
        ('time zone wrong',meta+('timezone',),'UTC','timezone'),
        ('facility zone wrong',site+('timezone',),'+00:00','timezone'),
        ('thermal model site conflict',site+('spec','site_id'),'wrong','thermal site'),
        ('conflicting duration',load+('duration_s',),901,'duration_s'),
        ('start timestamp no time zone',('schedule','start'),'2026-02-01T10:00:00','clock'),
        ('fractional timestamp',('schedule','start'),'2026-02-01T10:00:00.01+08:00','clock'),
        ('zero report interval',('schedule','end'),base['schedule']['start'],'report time'),
        ('inverted load',load+('end',),'2026-02-01T09:59:59+08:00','empty interval'),
    ])
    mutations('A13',t,[
        ('actual start later than visible segment',j+('actual_start',),t['schedule']['end'],'job actual times'),
        ('actual end before visible segment',j+('actual_end',),t['schedule']['start'],'job actual times')
    ])
    for key,reason in [('states','host state'),('loads','load overlap')]:
        x = deepcopy(base)
        x['schedule'][key].append(deepcopy(x['schedule'][key][0]))
        reject('A13','overlap '+key,x,reason)
    x = deepcopy(t)
    x['schedule']['jobs'].append(dict(x['schedule']['jobs'][0],template='LoRA'))
    reject('A13','job ID same, conflicting templates',x,'job identity conflict')
    x = deepcopy(base)
    x['config']['deployments']['G2'] = deepcopy(x['config']['deployments']['G'])
    reject('A13','deployment ID duplicate',x,'deployment_id collision')
    x = deepcopy(t)
    x['weather'].append(deepcopy(x['weather'][0]))
    reject('A13','two concurrent weather records',x,'overlapping forcing',simulate=True)
    x = deepcopy(t)
    x['actions'] = [dict(start=t['schedule']['start'],end=t['schedule']['end'],set_C=v) for v in (23,24)]
    reject('A13','conflicting action intervals',x,'overlapping forcing',simulate=True)
    probe('A13','snapshot over multiple drivers',lambda:jp.predict_snapshot(ex.midnight(),ex.midnight()['config']),
          'reject','constant drivers',route='predict_snapshot')

    cp,tail,source = interruption(out/'evidence/joint/midnight')
    def check_resume(result):
        duration = stamp(tail['schedule']['end'])-stamp(cp['history'][0]['start'])
        details = dict(expected_s=duration,actual_s=result['summary']['duration_s'],
                       previous_segments=result['previous_segments'],coverage=result['summary']['coverage'])
        return (duration==details['actual_s'] and details['previous_segments']==len(cp['history'])
                and details['coverage']==1),details
    probe('A12','valid baseline before single-defect changes',lambda:jp.resume_simulation(cp,**tail),
          'complete',route='resume_simulation',check=check_resume)
    def resume_test(label,state,sample,reason):
        probe('A12',label,lambda:jp.resume_simulation(state,**sample),'reject',reason,route='resume_simulation')
    def signed(changes):
        state = dict(cp,**changes)
        state['checksum'] = digest({k:v for k,v in state.items() if k!='checksum'})
        return state
    resume_test('absent checkpoint',None,tail,'no valid checkpoint')
    resume_test('altered digest',dict(cp,checksum='other'),tail,'checkpoint checksum')
    resume_test('stale model signature',signed(dict(signature='previous release')),tail,'checkpoint time/site/version')
    resume_test('no thermal continuation',signed(dict(thermal=None)),tail,'checkpoint state unavailable')
    resume_test('history lost last interval',signed(dict(history=cp['history'][:-1])),tail,'checkpoint state unavailable')
    hist = cp['history']
    for label,changed in [
            ('missing origin',hist[1:]), ('gap midway',hist[:2]+hist[3:]),
            ('repeat midway',hist[:3]+hist[2:]), ('wrong duration',[dict(hist[0],duration_s=7)]+hist[1:])]:
        resume_test('history '+label,signed(dict(history=changed)),tail,'checkpoint history')
    for key in ['quarter','hour']:
        altered = deepcopy(cp['partial'])
        altered[key]['center_kWh'] += 1
        resume_test('unfinished '+key+' total changed',signed(dict(partial=altered)),tail,'checkpoint partial')
    resume_test('thermal clock shifted',signed(dict(thermal=dict(cp['thermal'],
                start=iso(stamp(cp['time'])+1)))),tail,'checkpoint clock')
    for delta in (-1,1):
        x = deepcopy(tail)
        x['schedule']['start'] = iso(stamp(cp['time'])+delta)
        resume_test('overlap one second' if delta<0 else 'gap one second',cp,x,'checkpoint time/site/version')
    for key,value in [('gpu_tdp_W',680),('states_source','changed state profile')]:
        x = deepcopy(tail)
        x['config']['hosts']['T'][key] = value
        resume_test('machine changed '+key,cp,x,'checkpoint time/site/version')
    x = deepcopy(tail)
    x['schedule']['meta']['business_version'] = 'new'
    resume_test('business version changed',cp,x,'checkpoint time/site/version')
    for key,value in [('template','LoRA'),('gpu_policy','ratio')]:
        x = deepcopy(tail)
        x['schedule']['jobs'][-1][key] = value
        resume_test('running job changed '+key,cp,x,'checkpoint job/instance identity')
    for key in ['age_s','slots','job_id']:
        changed = deepcopy(cp['running'])
        j0 = changed['jobs'][0]
        j0[key] = dict(age_s=0,slots=j0['slots'][:-1],job_id='reused')[key]
        resume_test('incorrect checkpoint '+key,signed(dict(running=changed)),tail,'checkpoint job/instance identity')

    summary = {}
    for gate in sorted({v['gate'] for v in cases}):
        rows = [v for v in cases if v['gate']==gate]
        passed = sum(r['passed'] for r in rows)
        summary[gate] = dict(tested=len(rows),passed=passed,expected_rejections=sum(
            r['expected']=='reject' for r in rows),not_run=0,
            max_abs_diff=max(r.get('details',{}).get('max_abs_diff',0.) for r in rows),
            status='PASS' if passed==len(rows) else 'FAIL')
    result = dict(summary=summary, cases=cases, checkpoint_source=source,
                  status='PASS' if all(r['passed'] for r in cases) else 'FAIL',
                  scope='Discrete domain, missing-field and exception tests. max_abs_diff is zero for matched logical results.')
    save(out/'evidence/negative.json',result)
    print(json.dumps(summary),flush=True)
    if result['status']!='PASS':
        raise SystemExit(1)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    run(parser.parse_args().out)

