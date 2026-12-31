# Revision of OLD/tests/choices_check.py; independent test inputs and receipts.
"""Offline J03/J04 arithmetic audit. No project imports or learned model binaries."""
from pathlib import Path
import json,csv,gzip,hashlib,io,math,argparse
from decimal import Decimal
from collections import Counter
from itertools import product

ROOT=Path(__file__).resolve().parents[1]
F='x_model_benchmark_weight_precision'
if not __debug__: raise RuntimeError('Do not run with -O')
errors={}
counts=Counter()


def sig(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,allow_nan=False,
                                     separators=(',',':')).encode()).hexdigest()


def eq(k,x,y,unit='W'):
    eps=1e-10 if unit=='ratio' else 1e-6
    assert math.isfinite(x) and math.isfinite(y)
    assert math.isclose(x,y,abs_tol=eps,rel_tol=min(1e-9,eps)),(k,x,y)
    diff=abs(x-y)
    if unit not in errors or diff>errors[unit]['max_abs']:
        errors[unit]=dict(max_abs=diff,at=k)
    counts[unit]+=1


def failures(d,size):
    q=d['rejections']
    assert len(q)==size
    assert all(x['expected_reason'] and x['expected_reason'] in x['actual'] for x in q.values())
    return size


def layers(d):
    checks=d['checks']
    rows=d['receipts']
    expected=set(product(['L0','L0A','L1','L2','L3','L4'],['B'+str(k) for k in range(6)]))
    assert len(checks)==len(rows)==len(expected)==36
    assert {(r['L'],r['B']) for r in rows}==expected
    out=[]
    for q,r in zip(checks,rows,strict=True):
        a,b=r['L'],r['B']
        assert (q['L'],q['B'])==(a,b)
        assert q['available'] and q['weights_ready'] and q['readiness']['instance_metering_ready']
        assert q['readiness']['layout']['physical_layout_valid'] and not q['missing_inputs']
        assert len(q['ledger'])==len(q['values'])==63
        assert all(v['source'] and v['value']==q['values'][k] for k,v in q['ledger'].items())
        assert len(q['combinations'])==36 and {(x['L'],x['B']) for x in q['combinations']}==expected
        assert all(x['available'] and x['weights_ready'] for x in q['combinations'])
        ref,coef=(q['levels'][name]['identity'] for name in (a,b))
        for projection in (r['input_L'],r['input_B']):
            assert all(q['values'][k]==v for k,v in projection.items())
        assert [z['load']['rho_exec'] for z in r['points']]==['0','0.05','0.501','0.9999999999999999','1']
        for z,raw in zip(r['points'],r['raw_batch'],strict=True):
            t=z['load']['rho_exec'];x=z['actual']
            rho=Decimal(t);tag=f'{a}/{b}/{t}'
            assert (x['L'],x['B'])==(a,b) and x['reference_version']=='S8R2.1'
            assert raw['policy_version']==x['policy_version']=='raw_ratio_v2'
            assert x['fit_id']==ref['fit_id'] and x['ref_sha256']==ref['sha256']
            assert x['sha256']==raw['sha256']==coef['sha256']
            assert x['candidate_id']==raw['candidate_id']==coef['candidate_id']
            assert x['reference_input_sha256']==sig(r['input_L'])
            assert x['ratio_input_sha256']==sig([float(rho),r['input_B']])
            assert x['rho']==raw['rho_request']==float(rho) and raw['prediction_available']
            assert x['endpoint_override'] is (rho==1)
            v=raw['k']
            eq(tag+'/batch',x['k_raw'],v,'ratio')
            used=1. if rho==1 else v
            eq(tag+'/k_used',x['k_used'],used,'ratio')
            n=len(x['card_meter'])
            assert x['target']=='G-perGPU' and n==4
            w=x['native']*n
            eq(tag+'/reference',w,x['ref_W'])
            eq(tag+'/raw',w*v,x['model_W'])
            eq(tag+'/precap',w*used,x['precap_W'])
            adopted=[]
            for i,m in enumerate(x['card_meter']):
                assert (m['host_id'],m['slot'])==('H1',i)
                h=d['fixture']['config']['hosts'][m['host_id']]
                assert m['limit_W']==h['gpu_tdp_W'] and m['limit_source']=='TDP'
                eq(tag+'/average',w*used/n,m['precap_W'])
                adopted.append(min(w*used/n,h['gpu_tdp_W']))
                eq(tag+'/card',m['used_W'],adopted[-1])
            eq(tag+'/postcap',sum(adopted),x['used_W'])
            if rho==0:assert x['used_W']>0
            out.append(dict(L=a,B=b,rho_text=t,fit_id=ref['fit_id'],model=coef['candidate_id'],
                            ref_W=w,k_raw=v,k_used=x['k_used'],endpoint=x['endpoint_override'],
                            precap_W=x['precap_W'],used_W=x['used_W']))
    assert sum(r['endpoint'] for r in out)==36
    return out


def bindings(d):
    assert set(d['diagnoses'])==set('ABCD')
    versions=set()
    for code,q in d['diagnoses'].items():
        raw=q['raw_diagnosis']
        assert raw['status']==q['binding']['status']=='pending'
        assert raw['center_kWh'] is None and not raw['energy_complete']
        assert set(raw['gaps']['station'])=={'site_id','facility_id'}
        assert {'gpu_model','cpu_model','hardware_id','power_profile_id'}<=set(raw['gaps']['hardware'])
        assert raw['gaps']['sockets_unknown']==(code in 'AB')
        assert raw['gaps']['power_inputs'] and raw['gaps']['model_templates']
        x=q['effective']
        assert x['layout_version']==q['meta']['layout_version']
        assert x['hardware_version']==q['meta']['business_version']
        assert x['hosts']==sum(q['hardware']['installed_gpus'].values())
        assert all(not x[k].startswith(('pending','unspecified')) for k in ('site','facility'))
        assert set(x['groups'])=={v['group_id'] for v in q['binding']['groups']}
        for row in x['groups'].values():
            assert row['available'] and row['weights_ready'] and row['version'] not in versions
            versions.add(row['version'])
    assert d['diagnoses']['A']['effective']['groups']['G01']['source_id']!=d['diagnoses']['B']['effective']['groups']['G01']['source_id']
    assert 'site mismatch site_id' in d['rejections']['unbound_site']['actual']
    assert 'instance width G01' in d['rejections']['A_B_G01']['actual']
    c=d['matched_C']
    assert c['physical_layout_valid'] and c['allocation_valid'] and not c['unresolved_hosts']
    assert all(k['available'] and k['weights_ready'] for k in c['models'].values())
    missing=d['missing_concurrency']
    assert not missing['available'] and not missing['readiness']['instance_metering_ready']
    assert [m['key'] for m in missing['missing_inputs']]==['x_deployment_max_num_seqs']
    return failures(d,18)


def precision(d):
    voc=d['book']['vocabulary']
    assert d['source_categories']==voc==sorted({'bfloat16','fp8','mxfp4'})
    assert set(d['vocabulary'])==set(['L0','L0A','L1','L2','L3','L4','B3','B4','B5'])
    for k,vals in d['vocabulary'].items():
        assert vals==(['bfloat16','fp8'] if k=='L4' else voc)
    panel=d['panel']
    assert len(panel)==5
    expected=panel['bfloat16']['raw']
    rows=[]
    for key,v in panel.items():
        assert v['original']==key
        assert v['raw']['input_B'][F]==v['raw']['input_L'][F]==key
        for r in [v['raw'],v['normalized']]:
            actual=r['receipt']
            assert actual['ratio_input_sha256']==sig([.05,r['input_B']])
            assert actual['reference_input_sha256']==sig(r['input_L'])
            assert actual['rho']==.05 and actual['L']=='L3' and actual['B']=='B3'
        assert v['normalized']==expected
        a,b=v['raw']['receipt'],v['normalized']['receipt']
        if key!='bfloat16':
            assert a['k_raw']!=b['k_raw'] and a['used_W']!=b['used_W']
        rows.append(dict(original=key,native=v['normalized']['input_B'][F],
                         raw_k=a['k_raw'],normalized_k=b['k_raw'],raw_ref_W=a['ref_W'],
                         normalized_ref_W=b['ref_W'],raw_W=a['used_W'],normalized_W=b['used_W']))
    for n in [4,8,16]:
        x=d['rejections']['FP32_bits_'+str(n)]
        assert 'conflict F3' in x['actual'] and 'F8' in x['actual'] and 'FP32' in x['actual']
    return failures(d,13),rows


def ratios(d):
    for r in d['good']:
        x=r['load']
        a,b,c=(Decimal(x[k]) for k in ('rho_exec','rho_online_exec','rho_batch_exec'))
        assert a==b+c and min(a,b,c)>=0 and a<=1 and float(a)==r['actual']
        assert (r['mode']!='batch_only' or b==0) and (r['mode']!='online_only' or c==0)
    assert len(d['good'])==4
    return failures(d,10)


def main(root,write):
    def get(k):return json.loads(gzip.decompress((root/(k+'.json.gz')).read_bytes()))
    pairs=layers(get('layers'))
    boundaries=get('boundaries')
    assert len(boundaries)==72 and all('rho' in x['actual'] for x in boundaries.values())
    b=bindings(get('bindings'))
    p,aliases=precision(get('precision'))
    r=ratios(get('ratios'))
    report=dict(status='PASS',frozen=False,counts=dict(counts),errors=errors,
                probes=dict(raw_bindings=4,matched_C=1,requires_concurrency=1,layer_selections=36,
                            single_and_batch_vectors=len(pairs),aliases=len(aliases),fraction_checks=4),
                negatives=dict(binding=b,precision=p,fractions=r,out_of_range=len(boundaries)),
                receipt_sha256={q.name:hashlib.sha256(q.read_bytes()).hexdigest() for q in sorted(root.glob('*.json.gz'))})
    result={'check.json':(json.dumps(report,allow_nan=False,indent=2)+'\n').encode()}
    for name,values in [('pairs',pairs),('aliases',aliases)]:
        buf=io.StringIO(newline='')
        w=csv.DictWriter(buf,fieldnames=list(values[0]),lineterminator='\n')
        w.writeheader();w.writerows(values)
        result[name+'.csv']=buf.getvalue().encode()
    for f,data in result.items():
        if write:
            with (root/f).open('xb') as stream:stream.write(data)
        else:
            assert (root/f).read_bytes()==data
    print(json.dumps(report))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',type=Path,default=ROOT/'audit/choices')
    ap.add_argument('--write',action='store_true')
    a=ap.parse_args()
    main(a.out,a.write)
