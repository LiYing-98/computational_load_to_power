"""R05. Record static responses, dynamic cold/warm projections and error phases.
The standalone review imports neither the joint backend nor model libraries.
"""
from pathlib import Path
from copy import deepcopy
import argparse, json, hashlib
N=Path(__file__).resolve().parents[1]

def read(p):
    def pairs(items):
        if len(dict(items))!=len(items):raise ValueError('duplicate key')
        return dict(items)
    return json.loads(p.read_bytes(),object_pairs_hook=pairs)

M=read(N/'contracts/matrices.json')
F=dict(enumerate(M['L4'],1))
def sig(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()).hexdigest()

def cases():
    src={d['case_id']:d['source'] for d in read(N/'task13/inputs/resolution.json')}
    rows={}
    def add(name,fmt,d=None,**facts):
        x=dict(deepcopy(d or src['base_L0']),L='L0',B='B1')
        x['features'][F[3]]=fmt
        if not d:x['features'][F[7]]=125
        for k,v in facts.items():x['features'][F[int(k[1:])]]=v
        assert name not in rows
        rows[name]=x
        return x
    for label in ('FP32','fP32','Float32','BFLOAT16','BF16','FP8','MxFp4','FP16','Int8','Fp4','fp8_e4m3'):
        add(label,label)
    for b in (16,8,4):
        add('opaque'+str(b),'external-v1',f8=b)
        add('bad'+str(b),'FP32',f8=b)
    add('bad_bf','bF16',f8=8)
    add('bad_unknown','float32',f8=None)
    add('bad_f9','FP32',f9=249999999999)
    add('bad_peak','bf16',f14=4500)
    add('mixed','W4A16+BF16')
    add('mixed_external','W4A16+BF16',f8=8.5,f14=64.25)
    add('opaque_null','external-v1',f8=4,f14=None)
    add('missing_f3',None,f8=16)
    add('explicit_peak','FP32',f14=77.5)
    add('direct_omitted','FP32',src['direct_hardware'],f7=125)['features'].pop(F[14])
    add('legacy_external','mixed-external',src['legacy_ready'])
    add('separate','FP32',f14=None)['context']={'deployment_dtype':{'dtype':'float16','kv-cache-dtype':'fp8'}}
    profile=deepcopy(src['profile_route'])
    profile['context']['model_profile'].update(adopt_benchmark=True,basis='same published benchmark')
    add('alias_profile','BF16',profile)
    add('bad_profile','FP32',profile)
    add('bad_archive_bits','bfloat16',profile,f8=8)['features'].pop(F[3])
    return rows

def collect(out):
    from .guard import protect
    from unittest.mock import patch
    from ..src import gpu,features
    from ..src.schema import save
    protect()
    rows=[]
    for name,req in cases().items():
        gpu._static.cache_clear()
        r=dict(id=name,input=deepcopy(req))
        args,op=features.ARITH[9]
        trace=[]
        def traced(*v):
            trace.append(list(v))
            return op(*v)
        with patch.object(features,'hardware',wraps=features.hardware) as hw,patch.dict(features.ARITH,{9:(args,traced)}):
            try:
                z=gpu.resolve(req)
            except ValueError as exc:
                r.update(status='rejected',actual={'error':str(exc)})
            else:
                r.update(status='returned',actual={k:z[k] for k in ('values','missing_inputs','available_pairs',
                    'available','weights_ready','ledger','auxiliary','source_sha256','values_sha256')})
            r.update(hardware_calls=hw.call_count,F9_calls=trace)
        assert req==r['input']
        rows.append(r)
    gpu._static.cache_clear()
    cache={}
    sequence=[]
    for name in ('explicit_peak','BF16','mixed_external','bad16','BF16','explicit_peak'):
        d=cases()[name]
        before=gpu._static.cache_info()
        r=dict(id=name)
        try:
            y=gpu.resolve(d)
        except ValueError as exc:
            r['error']=str(exc)
        else:
            r['source_sha256']=y['source_sha256']
            r['weight_precision']=deepcopy(y['auxiliary']['weight_precision'])
            y['auxiliary']['weight_precision']['sources'].clear()
            y['ledger'][F[3]]['candidates'].clear()
            receipt=gpu.predict(d,.23,cache=cache,physical=([['H',i] for i in range(4)],[[1000,'actual_limit'] for _ in range(4)]))
            r['prediction']=deepcopy(receipt)
            receipt['card_meter'][0]['used_W']=-1
        after=gpu._static.cache_info()
        r.update(hits=after.hits-before.hits,misses=after.misses-before.misses)
        sequence.append(r)
    save(out/'evidence/precision_extra.json',dict(rows=rows,tested=len(rows),
         expected_rejections=sum(t['status']=='rejected' for t in rows),cache=sequence))
    print('Recorded precision cases',len(rows),'cache sequence',len(sequence))

def review(out):
    data=read(Path(out)/'evidence/precision_extra.json')
    rows={t['id']:t for t in data['rows']}
    inp=cases()
    assert __debug__ and rows.keys()==inp.keys() and len(rows)==len(data['rows'])==data['tested']==32
    reject={k:['precision conflict','F3','F8',F[3],F[8],'expected_bits','supplied'] for k in
            ('bad16','bad8','bad4','bad_bf','bad_unknown','bad_archive_bits')}
    reject['bad_archive_bits'].append('Step8.benchmark_opt_in')
    reject.update(bad_f9=['conflict',F[9],'supplied','derived'],bad_peak=['conflict',F[14],'Step8.reference_profile','4500'],
                  bad_profile=['conflict',F[3],'FP32','bfloat16','Step8.benchmark_opt_in'])
    prompt14={'FP32','fP32','Float32','FP16','Int8','Fp4','fp8_e4m3','opaque4','opaque8','opaque16','direct_omitted','missing_f3'}
    widths={'FP16':16,'Int8':8,'Fp4':4,'fp8_e4m3':8,'BFLOAT16':16,'BF16':16,'FP8':8,'MxFp4':4,'alias_profile':16}
    peaks={'BFLOAT16':2250,'BF16':2250,'FP8':4500,'MxFp4':9000,'alias_profile':2250}
    for key,x in inp.items():
        row=rows[key]
        assert sig(row['input'])==sig(x),key
        y=row['actual']
        if key in reject:
            assert row['status']=='rejected' and all(t in y['error'] for t in reject[key]),(key,y)
            if key not in ('bad_f9','bad_peak'):
                assert row['hardware_calls']==0 and row['F9_calls']==[]
            continue
        v=y['values']
        led=y['ledger']
        info=y['auxiliary']['weight_precision']
        assert row['status']=='returned' and sig(x)==y['source_sha256'] and sig(v)==y['values_sha256']
        assert info['raw']==v[F[3]]==x['features'][F[3]]
        assert info['sources']=={F[i]:[j['source'] for j in led[F[i]]['candidates']] for i in (1,3,7,8,9,14) if F[i] in v}
        assert info['rule']=='JP1.3.2/static.3'
        prompts={14} if key in prompt14 else {8,14} if key=='mixed' else set()
        assert [r['key'] for r in y['missing_inputs']]==sorted(F[i] for i in prompts),key
        assert y['available'] is (not prompts) and y['weights_ready'] is True,key
        if key=='mixed':
            assert F[8] not in v and F[9] not in v and F[14] not in v
            continue
        bits=x['features'].get(F[8],widths.get(key,32))
        assert type(v[F[8]]) in (float,int) and v[F[8]]==bits
        assert v[F[9]]==x['features'][F[7]]*1_000_000_000*bits/8
        assert led[F[9]]['dependencies']==[F[7],F[8]]
        if F[8] not in x['features']:
            assert led[F[8]]['dependencies']==[F[3]] and led[F[8]]['source']=='derived'
        if key in prompt14:
            assert not info['matched'] and F[14] not in v and not y['available_pairs']
        elif key in peaks:
            assert info['matched'] and v[F[14]]==peaks[key]
            assert led[F[14]]['dependencies']==[F[1],F[3],F[8],'gpu_profile_id']
        else:
            assert not info['matched'] and v[F[14]]==x['features'][F[14]]
        if key=='alias_profile':
            assert led[F[3]]['verified_by']==['Step8.benchmark_opt_in']
        if key=='separate':
            assert y['auxiliary']['kv_bytes']==1 and y['auxiliary']['kv_source']=='kv-cache-dtype' and bits==32
        if key=='legacy_external':assert len(y['available_pairs'])==36 and v==x['features']
    seq=data['cache']
    assert [r['id'] for r in seq]==['explicit_peak','BF16','mixed_external','bad16','BF16','explicit_peak']
    seen={}
    for t in seq:
        k=t['id']
        y=rows[k]['actual']
        if k in reject:
            assert t['error']==y['error'] and (t['hits'],t['misses'])==(0,1)
            continue
        assert t['weight_precision']==y['auxiliary']['weight_precision']
        r=t['prediction']
        assert sig({f:y['values'][f] for f in M['L0']})==r['reference_input_sha256']
        assert r['source_sha256']==t['source_sha256']==y['source_sha256']
        assert r['values_sha256']==y['values_sha256'] and r['used_W']>0
        assert r['cache_hit'] is (k in seen)
        assert (t['hits'],t['misses'])==((2,0) if k in seen else (1,1))
        if k in seen:assert r==dict(seen[k],cache_hit=True)
        else:seen[k]=r
    assert len({r['cache_key'] for r in seen.values()})==3
    assert len(reject)==data['expected_rejections']
    return dict(tested=len(rows),passed=len(rows),expected_rejections=len(reject),max_abs_diff=0,
                prediction_hits=2,prediction_misses=3,cache_rejection_repeats=1)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--review',action='store_true')
    opt=parser.parse_args()
    out=opt.out.resolve()
    if opt.review:print(review(out))
    else:
        assert __debug__ and out.is_relative_to(N/'local') and not (out/'evidence/precision_extra.json').exists()
        collect(out)
