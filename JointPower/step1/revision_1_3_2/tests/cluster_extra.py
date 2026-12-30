"""JP132 cluster experiments. run() consumes inputs only. review() runs offline."""
import argparse, hashlib, json, math
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

N=Path(__file__).resolve().parents[1]
def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def variants(seed):
    for key in ('equal','900','tight','same_total','reverse','old_fields','hybrid','within','missing','nocache'):
        x=deepcopy(seed)
        c=x['config']
        a,b=c['hosts']['H1'],c['hosts']['H2']
        if key=='900': b['limit_W']=900
        if key in ('tight','reverse','old_fields','hybrid','nocache'): b['limit_W']=500
        if key=='same_total':
            a['limit_W']=[None]*4+[750]*4
            b['limit_W']=[750]*4+[None]*4
        if key=='reverse':
            for seq in x['schedule']['loads'][0]['instances'].values(): seq.reverse()
            for rows in c['bindings'].values():
                for r in rows: r['slots'].reverse()
        if key=='old_fields':
            c['deployments']['G'].update(slot_weights={'i2':[.1,.2,.3,.4],'i3':[.4,.3,.2,.1]},
                                         weight_source='JP131 legacy')
        if key=='hybrid':
            b['power']=dict(path='direct',boundary='host_AC',source='same AC total',B_W=350)
        if key=='within': a['limit_W']=[400,None,650,750,1000,1000,1000,1000]
        if key=='missing':
            b.pop('gpu_tdp_W')
            b['limit_W']=[500,500,500,None,500,500,500,500]
        if key=='nocache': c['cache']=False
        yield key,x

def bad_inputs(seed):
    for name,limit in [('length',[400]*7),('boolean',True),('physical_bool_list',[500]*7+[True]),
                       ('string','500'),('zero',0),('negative',-1),('infinity','<inf>'),('nan','<nan>')]:
        x=deepcopy(seed)
        x['config']['hosts']['H2']['limit_W']=limit
        yield 'limit_'+name,x,'limit size H2' if name=='length' else 'limit_W H2/'
    for name,value in [('zero',0),('null',None),('string','true')]:
        x=deepcopy(seed)
        x['config']['emit_host_power']=value
        yield 'flag_'+name,x,'emit_host_power must be boolean'

def sentinels(seeds):
    for key in ('simple','train3x4','matched_mixed'):
        x=deepcopy(seeds[key])
        if key=='matched_mixed':
            # Restrict only the report window. Keep the original job and forcing rows.
            j=x['schedule']['jobs'][0]
            x['schedule'].update(start=j['start'],end=j['end'])
        yield key,x

def selection(z):
    return {k:z[k] for k in ('segments','summary','quarter','hour','training_stats')}

def run(out):
    from .guard import protect
    protect()
    from ..src import backend as be,meter
    from ..src.schema import read,save
    base=N.with_name('revision_1_3_1')/'cases'
    seeds={key:read(base/(key+'.json')) for key in ('cross','simple','train3x4','matched_mixed')}
    evidence={}
    for name,x in variants(seeds['cross']):
        modes=[]
        for flag in (None,False,True):
            y=deepcopy(x)
            c,s=y['config'],y['schedule']
            if flag is not None: c['emit_host_power']=flag
            orig=digest(y)
            valid=be.validate_config(c,s)
            ready=be.resolve_models(c,s)['G']['readiness']
            z=be.simulate_period(**y)
            q=be.predict_snapshot(y,c,be.facility.initial(c['site'],s['start']))
            assert digest(y)==orig
            modes.append(dict(emit=flag,preflight=valid,readiness=ready,actual=selection(z),snapshot=q,
                              checkpoint=z['checkpoint']['checksum'] if z['checkpoint'] else None))
        evidence[name]=dict(input=x,modes=modes)
    paths={}
    for name,x in sentinels(seeds):
        records=[]
        for flag in (None,False,True):
            y=deepcopy(x)
            if flag is not None:y['config']['emit_host_power']=flag
            with patch.object(meter,'_host_detail',side_effect=RuntimeError('host AC export visited')) as gate:
                try:
                    z=be.simulate_period(**y)
                except RuntimeError as err:
                    obs=dict(reason=str(err))
                else:
                    obs=dict(actual=selection(z))
                records.append(dict(emit=flag,detail_calls=gate.call_count,**obs))
        with patch.object(meter,'_host_detail',wraps=meter._host_detail) as gate:
            z=be.simulate_period(**y)
            records.append(dict(emit=True,detail_calls=gate.call_count,actual=selection(z)))
        paths[name]=dict(input=x,records=records)
    rejected={}
    for name,x,term in bad_inputs(seeds['cross']):
        y=deepcopy(x)
        h=y['config']['hosts']['H2']
        if h.get('limit_W') in ('<inf>','<nan>'): h['limit_W']=float(h['limit_W'][1:-1])
        rows={}
        # Verify rejection before any segment transaction, without replacing a model.
        with patch.object(be,'_compute',wraps=be._compute) as counter:
            for entry,do in [('preflight',lambda:be.validate_config(y['config'],y['schedule'])),
                             ('period',lambda:be.simulate_period(**y))]:
                try: do()
                except ValueError as exc: rows[entry]=dict(error=str(exc),segment_calls=counter.call_count)
                else: rows[entry]=dict(returned=True,segment_calls=counter.call_count)
        rejected[name]=dict(input=x,records=rows)
    x=deepcopy(seeds['train3x4'])
    del x['config']['hosts']['0']['power']
    missing=dict(input=x,actual=selection(be.simulate_period(**x)))
    save(out/'evidence/cluster_extra.json',dict(seeds=seeds,variants=evidence,sentinels=paths,
                                              invalid=rejected,no_training_profile=missing))
    print('recorded',len(evidence),'cross variants',len(paths),'sentinels',len(rejected),'invalid inputs, 1 unmatched training')

def unique(seq):
    if len(seq)!=len(dict(seq)): raise ValueError('duplicate JSON key')
    return dict(seq)

def stripped(result):
    # Only option-specific host AC and resolved-host audit fields may change.
    d=deepcopy(result)
    for r in d['segments']:
        r['power_kW'].pop('resolved_hosts',None)
        for h in r['hosts']: h.pop('AC_W',None)
    for r in [d['summary'],*d['quarter'],*d['hour']]:
        for k in ('resolved_hosts_kWh','known_resolved_hosts_kWh','resolved_hosts_valid_s'):
            r.pop(k,None)
    return d

def complete(values):
    terms=list(values)
    return math.fsum(terms) if None not in terms else None

def review(out):
    if not __debug__:raise ValueError('review requires assertions')
    out=Path(out)
    data=json.loads((out/'evidence/cluster_extra.json').read_bytes(),object_pairs_hook=unique)
    for name,seed in data['seeds'].items():
        p=out/'cases'/(name+'.json')
        if p.is_file():assert digest(seed)==digest(json.loads(p.read_bytes())),name
    maxima={'W':0.,'kW':0.,'kWh':0.}
    def close(a,b,unit='W'):
        if b is None: assert a is None,(name,a,b)
        else:
            assert type(a) in (float,int) and math.isclose(a,b,abs_tol=1e-6,rel_tol=1e-9),(name,a,b)
            maxima[unit]=max(maxima[unit],abs(a-b))
    def host_view(seg,enabled):
        p=seg['power_kW']
        assert ('resolved_hosts' in p)==enabled
        assert all(('AC_W' in r)==enabled for r in seg['hosts'])
        if enabled:
            close(p['resolved_hosts'],math.fsum(r['AC_W'] for r in seg['hosts'] if r['AC_W'] is not None)/1000,'kW')
            if p['server'] is not None: close(math.fsum(r['AC_W'] for r in seg['hosts']),p['server']*1000)
    def single(evidence):
        (g,)=evidence['segments']
        assert g['duration_s']==900
        return g
    powers={}
    changes={}
    assert len(data['variants'])==10
    for name,x in variants(data['seeds']['cross']):
        source=data['variants'][name]
        assert source['input']==x
        c=x['config']
        hardware=c['hosts']
        s=x['schedule']
        slots=s['loads'][0]['instances']
        assert set(slots)=={'i1','i2','i3'}
        binding={k.partition('/')[2]:v[0]['slots'] for k,v in c['bindings'].items()}
        assert binding==slots
        physical={tuple(slot) for seq in slots.values() for slot in seq}
        assert len(physical)==12
        base=None
        for flag,obs in zip((None,False,True),source['modes'],strict=True):
            assert obs['emit'] is flag
            valid=obs['preflight']
            ready=obs['readiness']
            assert valid['physical_layout_valid'] is True and valid['allocation_valid'] is True
            assert ready['physical_limits_known'] is ready['instance_metering_ready'] is (name!='missing')
            assert ready['weights_ready'] and ready['execution_ratio_valid'] and ready['static_available']
            assert bool(valid['migration_warnings']) is (name=='old_fields')
            assert valid['migration_warnings']==ready['layout']['migration_warnings']
            y=obs['actual']
            g=single(y)
            assert digest(g)==digest(obs['snapshot']['segment'])
            assert obs['snapshot']['next_state']==g['facility']['next_state']
            host_view(g,bool(flag))
            plain=stripped(y)
            if base is None:base=plain
            assert digest(plain)==digest(base)
            p=g['power_kW']
            a={row['instance_id']:row for row in g['inference']}
            assert slots.keys()==a.keys() and len(a)==len(g['inference'])
            cards={}
            for key,r in a.items():
                assert (r['L'],r['B'],r['rho'],r['fit_id'],r['target'])==('L3','B3',.23,'F_50745942c01f83988fbb2ce1','G-perGPU')
                assert r['k_used']==r['k_raw'] and r['endpoint_override'] is False
                assert not ({'weights','basis'}&r.keys()) and r['slots']==slots[key]
                pre=r['ref_W']*r['k_raw']
                close(pre,2843.4266859319714)
                for k in ('precap_W','model_W'): close(r[k],pre)
                mean=pre/4
                close(r['average_precap_W'],mean)
                real=[]
                for (h,i),row,pair in zip(slots[key],r['card_meter'],r['limits'],strict=True):
                    assert (h,i)==(row['host_id'],row['slot']) and type(row['slot']) is int
                    hw=hardware[h]
                    cap=hw.get('limit_W')
                    if isinstance(cap,list):cap=cap[i]
                    src='actual_limit'
                    if cap is None:
                        cap=hw.get('gpu_tdp_W')
                        src='TDP' if cap is not None else 'unresolved'
                    assert pair==[cap,src] and row['limit_source']==src
                    value=None if cap is None else min(mean,cap)
                    close(row['precap_W'],mean)
                    close(row['limit_W'],cap)
                    close(row['used_W'],value)
                    assert row['capped'] is (value<mean if value is not None else None)
                    cards[h,i]=value
                    real.append(value)
                used=complete(real)
                close(r['used_W'],used)
                close(r['known_W'],math.fsum(t for t in real if t is not None))
                close(r['reduction_W'],pre-used if used is not None else None)
                assert r['known_cards']==sum(t is not None for t in real)
                assert r['capped_cards']==sum(t is not None and t<mean for t in real)
                assert r['capped'] is (None if used is None else r['capped_cards']>0)
                assert bool(r['unresolved_reasons'])==(used is None)
            assert cards.keys()==physical
            bare={(b['host_id'],b['slot']):hardware[b['host_id']]['states_W'][b.get('state','bare')] for b in s['bare']}
            assert physical.isdisjoint(bare)
            assert physical|bare.keys()=={(h,i) for h,row in hardware.items() for i in range(row['cards'])}
            watts=dict(infer_gpu=complete(cards.values()),bare=math.fsum(bare.values()),whole=0,train_gpu=0)
            profiles=[h['power'] for h in hardware.values()]
            for path,k,f in [('direct','direct','B_W'),('split','cpu_split','C_W'),('split','residual_split','R_W')]:
                watts[k]=math.fsum(q[f] for q in profiles if q['path']==path)
            watts['gpu_total']=complete([*cards.values(),*bare.values()])
            watts['non_gpu']=math.fsum(watts[k] for k in ('cpu_split','residual_split','direct'))
            watts['server']=complete([watts['gpu_total'],watts['non_gpu']])
            cv=g['coverage_by_path']
            assert cv['split']['hosts']==sum(q['path']=='split' for q in profiles)
            assert cv['direct']['hosts']==sum(q['path']=='direct' for q in profiles)
            assert cv['unmatched']['hosts']==cv['whole']['hosts']==0
            assert cv['bare']['cards']==4 and cv['infer_gpu']['cards']==12
            assert cv['infer_gpu']['known_cards']==12-(name=='missing')
            close(cv['infer_gpu']['known_W'],math.fsum(v for v in cards.values() if v is not None))
            for k,w in watts.items():
                kw=None if w is None else w/1000
                close(p[k],kw,'kW')
                for window in (y['summary'],*y['hour'],*y['quarter']):
                    close(window[k+'_kWh'],kw/4 if kw is not None else None,'kWh')
                    assert window[k+'_valid_s']==(0 if kw is None else 900)
            for h in g['hosts']:
                hid=h['host_id']
                qs=hardware[hid]['power']
                other=qs['B_W'] if qs['path']=='direct' else qs['C_W']+qs['R_W']
                w=[t for (host,i),t in {**cards,**bare}.items() if host==hid]
                if flag: close(h['AC_W'],complete([*w,other]))
            if name=='missing':
                assert all(p[k] is None for k in ('it','center','cooling','loss'))
                assert y['summary']['center_kWh'] is None and y['summary']['center_valid_s']==0
                assert a['i2']['known_cards']==3 and a['i2']['used_W'] is None
            else:
                close(p['it'],p['server']+p['shared'],'kW')
                close(p['center'],math.fsum(p[k] for k in ('it','cooling','aux','loss')),'kW')
                close(y['summary']['center_kWh'],p['center']/4,'kWh')
            powers[name]=p['server']
            changes[name]=[a[i]['reduction_W'] for i in sorted(a)]
    for key in ('old_fields','reverse','hybrid','nocache'):close(powers[key],powers['tight'],'kW')
    for key in ('900','same_total'):close(powers[key],powers['equal'],'kW')
    close(powers['tight'],8.626853371863943,'kW')
    ref=2843.4266859319714
    close(powers['within'],(2*ref+400+ref/4+650+ref/4+940)/1000,'kW')
    close(powers['same_total'],9.470280057795913,'kW')
    assert powers['same_total']>powers['tight']
    for a,b in zip(data['variants']['old_fields']['modes'],data['variants']['tight']['modes'],strict=True):
        assert a['actual']==b['actual'] and a['checkpoint']==b['checkpoint'] and a['snapshot']==b['snapshot']
    sent={}
    assert len(data['sentinels'])==3
    for name,x in sentinels(data['seeds']):
        row=data['sentinels'][name]
        assert row['input']==x
        default,off,trapped,on=row['records']
        assert default['emit'] is None and off['emit'] is False and trapped['emit'] is on['emit'] is True
        assert default['detail_calls']==off['detail_calls']==0
        assert trapped['reason']=='host AC export visited' and trapped['detail_calls']==1
        full=on['actual']
        assert on['detail_calls']==len(full['segments'])>0
        assert default['actual']==off['actual']==stripped(full)
        assert full['summary']['center_kWh']>0
        for r in full['segments']:
            assert bool(r['inference'])==(name!='train3x4') and bool(r['training'])==(name!='simple')
            host_view(r,True)
        for r in off['actual']['segments']:host_view(r,False)
        sent[name]=dict(default=0,off=0,trapped=trapped['reason'],on=on['detail_calls'],
                        center_kWh=full['summary']['center_kWh'])
    bad=data['invalid']
    assert len(bad)==11
    for name,x,term in bad_inputs(data['seeds']['cross']):
        row=bad[name]
        assert row['input']==x
        for entry in ('preflight','period'):
            err=row['records'][entry]
            assert err['segment_calls']==0 and term in err['error'],(name,err)
    x=deepcopy(data['seeds']['train3x4'])
    del x['config']['hosts']['0']['power']
    r=data['no_training_profile']
    assert r['input']==x
    g=single(r['actual'])
    assert g['coverage_by_path']['unmatched']['hosts']==1
    assert g['power_kW']['train_gpu']>0
    for k in ('cpu_split','residual_split','non_gpu','server','center'): assert g['power_kW'][k] is None
    n=len(powers)+len(sent)+len(bad)+1
    return dict(tested=n,passed=n,expected_rejections=len(bad),max_abs_delta=maxima,server_kW=powers,
                reduction_W=changes,sentinels=sent,view_combinations=30,unmatched_training=1)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    out=p.parse_args().out.resolve()
    if not __debug__ or not out.is_relative_to(N/'local') or (out/'evidence/cluster_extra.json').exists():
        raise ValueError('choose a fresh output under local/')
    run(out)

