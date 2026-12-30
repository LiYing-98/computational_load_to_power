"""S02/S04 paired integration experiments. The offline reader uses only the standard library."""
import argparse
from contextlib import nullcontext
from copy import deepcopy
from datetime import datetime,timedelta
import hashlib,json,math
from pathlib import Path
from unittest.mock import patch

N=Path(__file__).resolve().parents[1]
KEYS=('hardware_id','gpu_model','cpu_model','cpu_tdps_W','cards')
def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()
def cut(x):
    return (datetime.fromisoformat(x['schedule']['start'])+timedelta(seconds=337)).isoformat()

def variants(seed):
    """Build the case grid without reading model predictions."""
    def base(name): return deepcopy(seed[name])
    def power(x): return next(iter(x['config']['hosts'].values()))['power']
    def train(b,path='direct'):
        x=base('C04')
        p=power(x)
        del p['Rp_W']
        p.update(B_W=b,path=path)
        return x
    scope='S02'
    def item(label,x,entry='simulate',fail=(),check='complete',fault=False):
        return label,scope,x,entry,tuple(fail),check,fault
    for entry in ('validate','snapshot','simulate'):
        for mode in ('host','job'):
            x=train(100)
            if mode=='job': del power(x)['Cp_W']
            yield item('lower-'+mode+'-'+entry,x,entry,['B_W >= Cp_W','100 W','200 W','job task' if mode=='job' else 'manual'])
    for path in ('split','direct'):
        for key in ('C_W','R_W','Cp_W','Rp_W'):
            for valid in (True,False):
                if key in ('C_W','R_W'):
                    x=base('simple')
                    power(x).pop('C_W' if key=='R_W' else 'R_W')
                elif key=='Cp_W': x=train(100)
                else:
                    x=base('C07')
                    power(x)['Rp_W']=150
                p=power(x)
                p.update(path=path,B_W=p[key] if valid else 100)
                yield item(path+'-'+key+'-'+str(valid),x,fail=() if valid else ['B_W >= '+key,'100 W',path],
                           check='complete' if path=='direct' else 'partial')
    for idx,(b,valid) in enumerate([(200-0.9e-6,True),(200-1.1e-6,False),(350,True)]):
        yield item('lower-tolerance-'+str(idx),train(b),fail=() if valid else ['B_W >= Cp_W'])
    for idx,(b,valid) in enumerate([(350+0.9e-6,True),(350+1.1e-6,False)]):
        x=base('C04')
        power(x)['B_W']=b
        yield item('sum-tolerance-'+str(idx),x,fail=() if valid else ['B_W = Cp_W + Rp_W'])
    for idx,(v,valid) in enumerate([(1e6-.0009,True),(1e6-.0011,False)]):
        x=base('simple')
        p=power(x)
        p.pop('R_W')
        p.update(path='direct',C_W=1e6,B_W=v)
        yield item('relative-tolerance-'+str(idx),x,'validate',() if valid else ['B_W >= C_W'])
    for path in ('split','direct'):
        for cp in (0,1):
            x=base('C04')
            power(x).update(B_W=0,Cp_W=cp,Rp_W=0,path=path)
            x['schedule']['jobs'][0].update(Cp_W=cp,basis='synthetic near-zero control')
            yield item('zero-'+path+'-'+str(cp),x,fail=() if cp==0 else ['B_W >= Cp_W'])
    for k,v in (('Cp_W',True),('B_W',-1),('Rp_W',False),('B_W','NaN'),('B_W','<Python.NaN>'),('Rp_W','<Python.Infinity>')):
        x=base('C04')
        power(x)[k]=v
        yield item('typed-'+k+'-'+str(v),x,'validate',[k,'finite'])
    for b,legal in ((200,True),(100,False)):
        x=train(b)
        power(x).update(override_job_cpu=True,override_job_cpu_basis='prefer explicit AC breakdown')
        x['schedule']['jobs'][0].update(Cp_W=500,basis='500 W scenario')
        yield item('authorize-'+str(b),x,fail=() if legal else ['B_W >= Cp_W','200 W'])
    for b,legal in ((160,True),(100,False)):
        x=base('C06')
        power(x).update(B_W=b)
        yield item('multi-no-merge-'+str(b),x,fail=() if legal else ['B_W >= Rp_W'],check='partial')
    for path in ('direct','split'):
        x=base('C07')
        x['schedule']['jobs'][0]['cpu_policy']='keep'
        power(x).update(B_W=100,path=path)
        yield item('proxy-'+path,x,fail=() if path=='direct' else ['B_W >= Cp_W','job task keep'])
        power(x)['Rp_W']=150
        power(x)['B_W']=350
        yield item('full-proxy-'+path,x,fail=['B_W = Cp_W + Rp_W','job task keep'])
    for same in (True,False):
        for b in (350,300):
            x=train(b,'split')
            h=x['config']['hosts']['0']
            p=power(x)
            p.update(borrow='A')
            boundary='host_AC_minus_G_Cp' if same else 'host_AC_minus_G_C'
            if not same: p.update(allow_engineering=True,difference='CPU vs Cp proxy')
            x['config']['donors']['A']=dict(hardware={k:h[k] for k in KEYS},state='active',
                 donor_host='donor A',source='synthetic donor',boundary=boundary,R_W=150)
            yield item('borrow-'+str(same)+'-'+str(b),x,fail=() if b==350 else ['B_W = Cp_W + Rp_W','donor A',boundary])
    for override in (False,True):
        for legal in (False,True):
            x=train(210 if legal else 100)
            s=x['schedule']
            h=x['config']['hosts']['0']
            h['profile']='sample'
            p=dict(power(x),key=h['profile'],hardware={k:h[k] for k in KEYS},state='training')
            x['config']['catalog']=[dict(p,start=s['start'],end=cut(x),B_W=200,source='early profile'),
                 dict(p,start=cut(x),end=s['end'],B_W=(100 if override or not legal else 210),source='late profile')]
            if override:
                h['override']=True
            else:
                del h['power']
            yield item('catalog-'+str(override)+'-'+str(legal),x,
                fail=() if legal else ['B_W >= Cp_W','override' if override else 'late profile',s['start'] if override else cut(x)])
            if not override:
                yield item('catalog-resume-'+str(legal),x,'resume',() if legal else ['B_W >= Cp_W','late profile',cut(x)])
    scope='S04'
    for label,weights,source,reason in [
        ('negative',[.5,.5,.1,-.1],'test','nonnegative'),
        ('boolean',[True,0,0,0],'test','non-boolean'),
        ('blank',[.25]*4,'   ','weight_source'),
        ('not_text',[.25]*4,True,'weight_source'),
        ('absent',[.25]*4,None,'weight_source'),
        ('length',[.25]*3,'test','length'),
        ('null',None,'test','length'),
        ('sum',[.5]*4,'test','sum'),
        ('epsilon',[.25,.25,.25,.25+2e-12],'test','sum'),
        ('missing_card',[.2,.4,None,.4],'test','finite'),
        ('nonfinite',[.2,.4,'<Python.Infinity>',.4],'test','finite'),
        ('nan',[.2,.4,'<Python.NaN>',.4],'test','finite'),
        ('missing_weights',None,None,'cross-host needs weights'),
        ('unknown_limit',None,None,'cross-host needs weights'),
        ('mixed',[.25]*4,'test','GPU mismatch')]:
        x=base('cross')
        c=x['config']
        dep=c['deployments']['G']
        if label=='missing_weights': c['hosts']['H2']['limit_W']=900
        elif label=='unknown_limit': c['hosts']['H2']['gpu_tdp_W']=None
        else:
            dep['slot_weights']={'i2':weights}
            if source is not None: dep['weight_source']=source
            if label=='mixed': c['hosts']['H2']['gpu_model']='H100'
        for entry in ('validate','resolve','simulate','snapshot'):
            fail=()
            if label in ('nan','nonfinite'): fail=('slot_weights','non-finite')
            elif label=='mixed' and entry!='resolve': fail=('invalid allocation','i2',reason)
            yield item(label+'-'+entry,x,entry,fail,check=(
                'mixed' if label=='mixed' else 'partial' if label=='unknown_limit' else 'complete'))
        if label=='missing_weights':
            y=deepcopy(x)
            y['config']['hosts']['H2'].update(limit_W=None,gpu_tdp_W=None)
            yield item('both-missing',y,'resolve',check='partial',fault=True)
    for mode in ('equal','weighted','disparate','reversed','near_one'):
        x=base('cross')
        c=x['config']
        if mode!='equal':
            c['deployments']['G'].update(slot_weights={'i2':[.1,.2,.3,.4],'i3':[.25]*4},weight_source='slot association')
        if mode in ('disparate','reversed','near_one'): c['hosts']['H2']['limit_W']=900
        if mode=='reversed': x['schedule']['loads'][0]['instances']['i2'].reverse()
        if mode=='near_one': c['deployments']['G']['slot_weights']['i3'][1]+=.4e-12
        yield item('physical-'+mode,x)
    for mode in ('activate','release','zero','never'):
        x=base('simple')
        c,s=x['config'],x['schedule']
        t=cut(x)
        s['cuts']=[t]
        if mode=='never':
            c['bindings']={}
            s['states'][0]['state']='idle'
            s['loads']=[]
            del c['deployments']['G']['L'],c['deployments']['G']['B']
        elif mode=='zero':
            s['loads'][0].update(rho_exec='0',rho_online_exec='0',rho_batch_exec='0')
        else:
            key,other=('start','end') if mode=='activate' else ('end','start')
            s['states'].append(dict(s['states'][0],state='idle',**{other:t}))
            for row in (s['states'][0],s['loads'][0],c['bindings']['instance/i1'][0]): row[key]=t
        yield item('life-'+mode,x,'resume')
        if mode!='never':
            yield item('missing-'+mode,x,'resume',['checkpoint model artifacts unavailable'],fault=True)
        else:
            c['deployments']['G'].update(slot_weights={'i1':[.5]*4},weight_source='unused static conflict')
            yield item('idle-bad-static',x,'validate')

def compact(z):
    return dict(start=z['start'],end=z['end'],hosts=z['hosts'],inference=z['inference'],power=z['power_kW'])

def runtime_types(x):
    # Preserve a valid RFC 8259 archive even for Python-only fault injections.
    if isinstance(x,list): return [runtime_types(v) for v in x]
    if isinstance(x,dict): return {k:runtime_types(v) for k,v in x.items()}
    if x=='<Python.Infinity>': return math.inf
    if x=='<Python.NaN>': return math.nan
    return x

def run(out):
    from .guard import protect
    protect()
    from ..src import backend as be,gpu
    from ..src.schema import read,save
    base=N.with_name('revision_1_3_1')
    seeds={k:read(base/('boundary/inputs' if k.startswith('C') else 'cases')/(k+'.json'))
           for k in ('C04','C06','C07','simple','cross')}
    rows=[]
    for label,scope,x,entry,fail,check,fault in variants(seeds):
        row=dict(id=label,scope=scope,input=deepcopy(x),entry=entry,missing_reference=fault)
        x=runtime_types(x)
        # Exercise the optional diagnostic path for the historical AC checks.
        x['config']['emit_host_power']=True
        row['emit_host_power']=True
        row['expected']=dict(rejection_terms=fail,kind='reject' if fail else check)
        c,s=x['config'],x['schedule']
        rows.append(row)
        stage=entry
        try:
            # Controlled missing-file resolver. The real L weights remain untouched.
            ctx=patch.object(gpu,'S8',out/'deliberately-absent') if fault else nullcontext()
            if entry=='validate':
                y=be.validate_config(c,s)
            elif entry=='resolve':
                with ctx: y=be.resolve_models(c,s)['G']['readiness']
            elif entry=='snapshot':
                y=dict(segments=[compact(be.predict_snapshot(x,c,be.facility.initial(c['site'],s['start']))['segment'])])
            elif entry=='resume':
                head=deepcopy(x)
                head['schedule']['end']=s['start']=cut(x)
                stage='head'
                z=be.simulate_period(**head)
                cp=json.loads(json.dumps(z['checkpoint'],allow_nan=False))
                assert cp and z['summary']['coverage']==1
                row['head']=dict(checksum=cp['checksum'],segments=[compact(r) for r in z['segments']])
                stage='resume'
                with ctx: q=be.resume_simulation(cp,**x)
                stage='full'
                full=be.simulate_period(**dict(row['input'],config=dict(row['input']['config'],emit_host_power=True)))
                fields=('checkpoint','quarter','hour','summary','training_stats')
                y=dict(previous=q['previous_segments'],tail=[compact(r) for r in q['segments']],
                    full=[compact(r) for r in full['segments']],summary=q['summary'],
                    whole_hash={k:digest(full[k]) for k in fields},joined_hash={k:digest(q[k]) for k in fields})
            else:
                z=be.simulate_period(**x)
                y=dict(segments=[compact(r) for r in z['segments']],summary=z['summary'],
                       migration_warnings=z['validation']['migration_warnings'])
        except ValueError as e:
            row.update(status='rejected',actual=dict(stage=stage,error=str(e)))
        else:
            row.update(status='returned',actual=y)
        if bool(fail)!=(row['status']=='rejected'):
            print(label,stage,row['status'],str(row['actual'])[:220],flush=True)
    doc=dict(tested=len(rows),passed=sum(bool(f)==(z['status']=='rejected')
        for z,(_,_,_,_,f,_,_) in zip(rows,variants(seeds),strict=True)),
        expected_rejections=sum(bool(q[4]) for q in variants(seeds)),seeds=seeds,rows=rows)
    save(out/'evidence/meter_extra.json',doc)
    print('recorded',len(rows))

def unique(seq):
    if len(seq)!=len(dict(seq)): raise ValueError('duplicate evidence key')
    return dict(seq)

def review(out):
    """Rebuild every modification, independently check per-slot and per-host quantities."""
    if not __debug__: raise ValueError('review needs assertions')
    out=Path(out)
    data=json.loads((out/'evidence/meter_extra.json').read_bytes(),object_pairs_hook=unique)
    counts={s:dict(tested=0,passed=0,expected_rejections=0,max_abs_diff_W=0.) for s in ('S02','S04')}
    for k,x in data['seeds'].items():
        p=out/('boundary/inputs' if k.startswith('C') else 'cases')/(k+'.json')
        if p.is_file():
            assert digest(x)==digest(json.loads(p.read_bytes())),k
    records={z['id']:z for z in data['rows']}
    assert len(records)==len(data['rows'])
    for label,scope,x,entry,fail,check,fault in variants(data['seeds']):
        row=records.pop(label)
        c,s=x['config'],x['schedule']
        assert row['scope']==scope and row['entry']==entry and row['missing_reference'] is fault
        assert digest(row['input'])==digest(x) and row['emit_host_power'] is True,label
        assert row['expected']==dict(rejection_terms=list(fail),kind='reject' if fail else check),label
        legacy=any('slot_weights' in d or 'weight_source' in d for d in c['deployments'].values())
        z=row['actual']
        cnt=counts[scope]
        cnt['tested']+=1
        if fail:
            assert row['status']=='rejected' and z['stage']==entry and all(k in z['error'] for k in fail),(label,z)
            if scope=='S02':
                assert ' W' in z['error'] and 'host '+next(iter(c['hosts'])) in z['error'] and '[' in z['error'],label
            if fault:
                assert 'L0' in z['error'] and 'FileNotFoundError' in z['error'],label
            if '<Python.NaN>' in str(x): assert 'nan' in z['error'],label
            if '<Python.Infinity>' in str(x): assert 'inf' in z['error'],label
            cnt['expected_rejections']+=1
            cnt['passed']+=1
            continue
        assert row['status']=='returned',label
        if entry in ('validate','resolve','simulate'):
            warning=(z['layout'] if entry=='resolve' else z)['migration_warnings']
            assert bool(warning)==legacy and all('slot_weights' in t and '已忽略' in t for t in warning),label
        if entry=='resolve':
            assert z['weights_ready'] is (not fault)
            assert z['allocation_valid'] is (check!='mixed')
            assert z['instance_metering_ready'] is (check=='complete' and not fault)
            assert z['allocation_omitted_from_static_query'] is (check=='mixed')
            issues=z['allocation_issues']
            if check=='mixed':
                assert len(issues)==2 and {a['instance_id'] for a in issues}=={'i2','i3'},label
                for a in issues:
                    assert (a['start'],a['end'])==(s['start'],s['end']) and 'GPU mismatch' in a['reason'],label
                    slots=s['loads'][0]['instances'][a['instance_id']]
                    assert a['slots']==slots and len(a['limits'])==len(slots),label
            else:
                assert not issues and z['physical_limits_known'] is (check=='complete'),label
            cnt['passed']+=1
            continue
        if entry=='validate':
            assert z['physical_layout_valid'] and z['allocation_valid']
            cnt['passed']+=1
            continue
        if entry=='resume':
            assert z['whole_hash']==z['joined_hash'] and set(z['joined_hash'])=={'checkpoint','quarter','hour','summary','training_stats'}
            assert z['previous']==len(row['head']['segments'])==len(z['tail'])==1
            def clean(vals):
                v=deepcopy(vals)
                for step in v:
                    for i in step['inference']: i.pop('cache_hit')
                return v
            parts=z['full']
            assert clean(parts)==clean(row['head']['segments']+z['tail'])
            assert parts[0]['end']==parts[1]['start']==cut(x)
        else:
            parts=z['segments']
        def equal(v,w):
            if w is None: assert v is None,label
            else:
                assert type(v) in (int,float) and math.isclose(v,w,rel_tol=1e-9,abs_tol=1e-6),(label,v,w)
                cnt['max_abs_diff_W']=max(cnt['max_abs_diff_W'],abs(v-w))
        terms=[]
        for part in parts:
            t=part['start']
            hosts={h['host_id']:h for h in part['hosts']}
            assert len(hosts)==len(part['hosts']) and hosts.keys()==c['hosts'].keys()
            requests={r['instance_id']:r for r in part['inference']}
            expected={i:l for l in s['loads'] if l['start']<=t<l['end'] for i in l['instances']}
            assert expected.keys()==requests.keys() and len(expected)==len(part['inference']),label
            for key,r in requests.items():
                assert r['rho']==float(expected[key]['rho_exec']) and r['ref_sha256'] and r['sha256'],label
                assert expected[key]['instances'][key]==r['slots']
                (binding,)=[b for b in c['bindings']['instance/'+key] if b['start']<=t<b['end']]
                registered=binding['slots']
                assert sorted(registered)==sorted(r['slots']) and len(registered)==len({tuple(i) for i in registered})
                assert 'weights' not in r and 'basis' not in r,label
                pre=r['ref_W']*(1 if r['rho']==1 else r['k_raw'])
                avg=pre/len(registered)
                equal(r['precap_W'],pre)
                equal(r['average_precap_W'],avg)
                buckets={}
                known=[]
                triggered=0
                for (hid,i),a in zip(r['slots'],r['card_meter'],strict=True):
                    raw=c['hosts'][hid]
                    limit=raw.get('limit_W')
                    if type(limit)==list: limit=limit[i]
                    source='actual_limit'
                    if limit is None:
                        limit=raw.get('gpu_tdp_W')
                        source='TDP' if limit is not None else 'unresolved'
                    used=min(avg,limit) if limit is not None else None
                    assert (hid,i,source)==(a['host_id'],a['slot'],a['limit_source']),label
                    equal(a['precap_W'],avg)
                    equal(a['limit_W'],limit)
                    equal(a['used_W'],used)
                    assert a['capped'] is (None if used is None else used<avg)
                    if used is not None:
                        known.append(used)
                        triggered+=used<avg
                    buckets.setdefault(hid,[]).append(used)
                complete=len(known)==len(registered)
                equal(r['known_W'],math.fsum(known))
                assert (r['known_cards'],r['capped_cards'])==(len(known),triggered)
                equal(r['used_W'],math.fsum(known) if complete else None)
                equal(r['reduction_W'],pre-math.fsum(known) if complete else None)
                assert bool(r['unresolved_reasons']) is (not complete)
                for hid,watts in buckets.items():
                    (a,)=[z for z in hosts[hid]['allocation'] if z.get('instance_id')==key]
                    assert 'fraction' not in a and sorted(a['slots'])==sorted(i for h,i in registered if h==hid)
                    equal(a['W'],math.fsum(watts) if None not in watts else None)
            for hid,h in hosts.items():
                raw=c['hosts'][hid]
                (state,)=[a['state'] for a in s['states'] if a['host_id']==hid and a['start']<=t<a['end']]
                assert state==h['state']
                if state=='idle':
                    equal(h['AC_W'],raw['states_W']['idle'])
                    continue
                manual=raw.get('power')
                catalog=[q for q in c['catalog'] if q['start']<=t<q['end']]
                q=manual or catalog[0]
                assert h['profile']['source']==q['source'] and h['path']==q['path']
                if catalog: assert h['profile']['status']==('override' if manual else 'catalog')
                for k,v in q.items(): assert h['profile'][k]==v
                if q['path']=='direct':
                    b=q['B_W']
                    assert h['C_W'] is h['R_W'] is None,label
                else:
                    cpu,res=(q.get('Cp_W'),q.get('Rp_W')) if state=='training' else (q.get('C_W'),q.get('R_W'))
                    if 'borrow' in q:
                        donor=c['donors'][q['borrow']]
                        assert h['profile']['donor']==donor and h['profile']['unverified'] is True
                        res=donor['R_W']
                    equal(h['C_W'],cpu)
                    equal(h['R_W'],res)
                    b=cpu+res if None not in (cpu,res) else None
                if q.get('override_job_cpu'):
                    assert h['cpu_resolution']['rule']=='authorized_host_override'
                    assert h['cpu_resolution']['basis']==q['override_job_cpu_basis']
                equal(h['B_W'],b)
                values=[a['W'] for a in h['allocation']]
                equal(h['active_W'],math.fsum(values) if None not in values else None)
                equal(h['bare_W'],math.fsum(raw['states_W'][mode] for i,mode in h['bare_slots']))
                equal(h['AC_W'],None if None in [b,h['active_W']] else h['active_W']+h['bare_W']+b)
            # Main check independent of host AC. Use mutually exclusive inputs.
            counts_W=[]
            for h in hosts.values():
                if h['path']=='whole':
                    counts_W.append(h['whole_W'])
                else:
                    counts_W.extend((h['active_W'],h['bare_W']))
                    counts_W.extend([h['B_W']] if h['path']=='direct' else [h['C_W'],h['R_W']])
            total=None if None in counts_W else math.fsum(counts_W)
            server=part['power']['server']
            equal(1000*server if server is not None else None,total)
            if total is not None:
                terms.append(server*(datetime.fromisoformat(part['end'])-datetime.fromisoformat(t)).total_seconds()/3600)
        if entry=='snapshot':
            assert (parts[0]['power']['center'] is not None)==(check=='complete')
        elif check=='complete':
            assert z['summary']['center_kWh']>0 and z['summary']['coverage']==1
            assert math.isclose(z['summary']['server_kWh'],math.fsum(terms),rel_tol=1e-9,abs_tol=1e-6)
        else:
            assert z['summary']['server_kWh'] is z['summary']['center_kWh'] is None and z['summary']['coverage']==0
        cnt['passed']+=1
    assert not records
    summary={k:sum(v[k] for v in counts.values()) for k in ('tested','passed','expected_rejections')}
    assert all(summary[k]==data[k] for k in summary) and summary['tested']==summary['passed']
    return dict(summary,by_scope=counts)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',required=True,type=Path)
    out=ap.parse_args().out.resolve()
    if not __debug__ or not out.is_relative_to(N/'local') or (out/'evidence/meter_extra.json').exists():
        raise ValueError('choose fresh output under local/')
    run(out)
