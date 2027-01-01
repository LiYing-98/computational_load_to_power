"""Read only. Check the unchanged 36-pair fixture and all 16 annual/short-window ledgers.
python -I -S -B -X utf8 roles.py --base BASE --candidate NEW
python -I -S -B -X utf8 roles.py --base BASE --self-test
See roles.md. A pass checks the data, not execution provenance.
"""
from pathlib import Path
import json,math,sys,hashlib,gzip,copy,argparse
BASE_HASH='ebb00daebd29ebd8e1ff056b89b221b8f5b4bbfb1c70a96589d55fb47ac51e3e'
KV={f'x_p5_kv_{k}_request_bytes' for k in ('mean','p95','max')}
GPU={'x_hardware_'+k for k in ('hbm_bandwidth_gbps','hbm_capacity_gb','interconnect_bandwidth_gbps','precision_matched_peak_compute_tflops','rated_power_w')}
PAIRS={(l,'B'+str(b)) for l in ('L0','L0A','L1','L2','L3','L4') for b in range(6)}
TRACKS=[g+'/'+t for g in 'ABCD' for t in (('compat750','compat750_resume','rated','rated_resume','stress_low750','stress_high750') if g in 'AB' else ('compat750','rated'))]
def need(v,label):
    if not v:raise ValueError(str(label))
def unique(pairs):
    v={}
    for k,t in pairs:
        need(k not in v,'duplicate key '+str(k));v[k]=t
    return v
def invalid(s):raise ValueError('bad number '+s)
def read(f,sha=None):
    b=f.read_bytes()
    if sha:need(hashlib.sha256(b).hexdigest()==sha,str(f)+' digest')
    if f.suffix=='.gz':b=gzip.decompress(b)
    return json.loads(b,object_pairs_hook=unique,parse_constant=invalid)
def index(rows):
    z=unique([((v['L'],v['B']),v) for v in rows])
    need(set(z)==PAIRS,'expected exactly 36 distinct L/B combinations')
    return z
def one(rows,suffix,label):
    z=[r for r in rows if r['path'].endswith('.'+suffix)]
    need(len(z)==1,label+' expected one '+suffix);return z[0]
def same(a,b,label):
    need(all(type(x) in (int,float) and math.isfinite(x) for x in (a,b)) and
         math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-6),label+' value')
def names(a,expected,label):
    need(type(a)==list and len(a)==len(expected) and set(a)==expected,label+' selected fields')
def dtype(rows,cols,label):
    r=one(rows,'context.deployment_dtype.dtype',label)
    other=one(rows,'context.deployment_dtype.kv-cache-dtype',label)
    need(r['raw']=='bfloat16' and r['kv_source']=='dtype' and r['kv_bytes']==2 and r['status']=='used',label+' selected dtype')
    need(r['model_used'] is bool(cols),label+' dtype.model_used')
    need(other['raw']=='auto' and other['model_used'] is False,label+' auto incorrectly credited')
    c=[c for c in r['consumers'] if c['name']=='selected L/B via KV features']
    need(len(c)==1 and c[0]['status']==('used' if cols else 'not_triggered'),label+' KV consumer status')
    names(c[0]['features'],cols,label)
def lookup(row,cols,label):
    need(row['status']=='used' and row['model_used'] is bool(cols),label+' gpu_profile_id.model_used')
    names(row['selected_dependencies'],cols,label+' gpu_profile_id')
def layers(raw,export,ref):
    sel=index(raw['checks']);receipts=index(raw['receipts']);prior=index(ref['receipts'])
    cases=index(export['cases'])
    for ab in sorted(PAIRS):
        label='+'.join(ab);q=sel[ab];r=receipts[ab];rows=cases[ab]['rows']
        need(type(rows)==list and rows,label+' rows')
        for k in ('input_L','input_B'):
            need(set(r[k])==set(prior[ab][k]),label+' selected columns '+k)
        need(q['auxiliary']['kv_source']=='dtype' and q['auxiliary']['kv_bytes']==2,label+' dtype source')
        cols=(set(r['input_L'])|set(r['input_B']))&KV
        need(cols==(KV if ab[0]=='L4' else set()),label+' fixture changed')
        dtype(rows,cols,label)
        for k in KV:
            recorded=[i for i in rows if i['path'].endswith('.features.'+k)]
            if k not in cols:
                need(all(x['model_used'] is False for x in recorded),label+' unused KV');continue
            x=one(rows,'features.'+k,label)
            need(x['model_used'] is True and x['status']=='used',label+' '+k)
            need(q['ledger'][k]['source']=='Step8.compact_physics',label+' origin')
            v=q['values']
            want=2*v['x_model_num_layers']*v['x_model_num_key_value_heads']*v['x_model_head_dim']*2*v['x_workload_benchmark_input_tokens_'+k.split('_')[3]]
            for actual in (x['effective'],v[k],r['input_L'][k],prior[ab]['input_L'][k]):
                same(actual,want,label+' '+k)
def groups(base,cand,ref):
    count=0
    for t in TRACKS:
        k='results/'+t+'/'
        old=read(base/k/'deployments.json.gz',ref[k+'deployments.json.gz']['sha256'])
        deployment=read(cand/k/'deployments.json.gz')
        sel=read(cand/k/'selection.json.gz')
        data=read(cand/k/'effective.json')
        need(set(deployment)==set(old)==set(sel),t+' deployment groups')
        for g,w in deployment.items():
            tag=t+' '+g;count+=1
            rows=[r for r in data['rows'] if r.get('group')==g]
            selector=one(rows,'gpu_profile_id',tag)
            need(selector['run_id']==data['run_id'] and selector['raw']==selector['effective'],tag+' selector')
            fields=set()
            for side in ('L','B'):
                cols=w['inputs_'+side];oldcols=old[g]['inputs_'+side]
                need(w[side]==old[g][side] and set(cols)==set(oldcols),tag+' model or projection')
                for key in cols:
                    v=sel[g]['ledger'][key]
                    if v['source']!='Step8.reference_profile' or 'gpu_profile_id' not in v['dependencies']:continue
                    x=one(rows,'features.'+key,tag)
                    need(x['model_used'] is True and x['status']=='used',tag+' '+key)
                    for a in (oldcols[key],x['effective'],v['value']):same(a,cols[key],tag+' '+key)
                    fields.add(key)
            need(fields==GPU,tag+' fixed reference features')
            lookup(selector,fields,tag)
    need(count==20,'fixed fixture group count')
    return count
def exercises(ref):
    need(len(index(ref['receipts']))==36,'fixture')
    def fixture(with_kv):
        return [dict(path='profiles.X.context.deployment_dtype.dtype',raw='bfloat16',kv_bytes=2,kv_source='dtype',
                     status='used',model_used=with_kv,consumers=[dict(name='selected L/B via KV features',
                     status='used' if with_kv else 'not_triggered',features=sorted(KV) if with_kv else [])]),
                dict(path='profiles.X.context.deployment_dtype.kv-cache-dtype',raw='auto',model_used=False)]
    a=fixture(True);b=fixture(False)
    g=dict(status='used',model_used=True,selected_dependencies=sorted(GPU))
    dtype(a,KV,'positive');dtype(b,set(),'negative');lookup(g,GPU,'positive')
    bad=copy.deepcopy(a);bad[0]['consumers'][0]['features'].pop()
    failed=0
    for fn in (lambda:dtype([dict(a[0],model_used=False),a[1]],KV,'miss'),
               lambda:dtype([dict(b[0],model_used=True),b[1]],set(),'false positive'),
               lambda:dtype(bad,KV,'missing column'),
               lambda:dtype([a[0],dict(a[1],model_used=True)],KV,'auto'),
               lambda:lookup(dict(g,model_used=False),GPU,'selector'),
               lambda:lookup(dict(g,selected_dependencies=[]),GPU,'selector fields')):
        try:fn()
        except ValueError:failed+=1
    need(failed==6,'self-test failure')
    return dict(status='PASS',mode='reader_selftest_only',rejected=failed)
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--base',type=Path,required=True)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--candidate',type=Path);g.add_argument('--self-test',action='store_true')
    a=p.parse_args()
    mf=read(a.base/'manifest.json',BASE_HASH)['files']
    path='audit/choices/layers.json.gz'
    ref=read(a.base/path,mf[path]['sha256'])
    if a.self_test:return exercises(ref)
    need(not a.base.samefile(a.candidate),'BASE and NEW must differ')
    layers(read(a.candidate/path),read(a.candidate/'audit/kv_projection.json'),ref)
    n=groups(a.base,a.candidate,mf)
    return dict(status='PASS',mode='fixed_fixture_export_only',pairs=36,kv_used=6,kv_unused=30,tracks=16,groups=n)
if __name__=='__main__':
    try:print(json.dumps(main()))
    except Exception as e:
        print(json.dumps(dict(status='FAIL',reason=str(e)),ensure_ascii=False),file=sys.stderr);sys.exit(1)
