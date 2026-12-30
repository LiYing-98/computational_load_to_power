"""Independent review of exported GPU records. --offline uses only Python's standard library."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import sys

N=Path(__file__).absolute().parents[1]
A=N/'task12/acceptance'
LS=('L0','L0A','L1','L2','L3','L4')
BS=tuple('B'+str(i) for i in range(6))

def read(p):
    return json.loads(p.read_bytes())

def read_table(p):
    with p.open(encoding='utf-8-sig',newline='') as stream:
        return list(csv.DictReader(stream))

def write_table(p,rows):
    with p.open('w',encoding='utf8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def write(p,item):
    p.write_text(json.dumps(item,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf8')

def digest(p):
    return sha256(p.read_bytes()).hexdigest()

def indexed(rows,*fields):
    out={tuple(r[f] for f in fields):r for r in rows}
    assert len(rows)==len(out),('duplicate keys',fields)
    return out

def source_exports(out,bind):
    # This process has no dependency on the implementation or its metering functions.
    import pandas as pd
    root=N.parents[2]
    bp=root/'step8_exp_1_2/revision_2/evidence'
    lp=root/'step8/revision_2/evidence/replay/new'
    refs=[]
    ratios=[]
    probes=[]
    for l in LS:
        frame=pd.read_parquet(lp/(l+'.parquet'))
        for r in frame.to_dict('records'):
            refs.append({k:r[k] for k in ('paper_row_id','level','fit_id','target','sha256','native','total_w')})
    for b in BS:
        for r in read_table(bp/b/'history_diff.csv'):
            assert r['split']=='confirmatory'
            ratios.append(dict(level=b,pair_id=r['pair_id'],ref_id=r['ref_paper_row_id'],
                               rho_request=r['rho_request'],support=r['support'],candidate_id=r['candidate_id'],
                               k=r['k'],legacy_support=r['api_support_status']))
        for key,r in read(bp/b/'cases_diff.json').items():
            probes.append(dict(level=b,case=key,rho_request=r['rho_request'],k=r['k']))
    for k,b in bind.items():
        assert digest(root/b['model_path'])==b['sha256'],k
    write_table(out/'L_archive.csv',refs)
    write_table(out/'B_archive.csv',ratios)
    write_table(out/'probes_archive.csv',probes)

def review(out,offline):
    if not __debug__:
        raise RuntimeError('do not disable assertions')
    # Run in both package mode and isolated (-I -S) execution from the review ZIP.
    import runpy
    hist=runpy.run_path(str(Path(__file__).with_name('history_check.py')))['review'](out,offline)
    bindings=read(out/'bindings.json')
    if not offline:
        source_exports(out,bindings)
    expected=read(A/'source_manifest.json')['summary']
    summary={}
    def close(a,b,ratio=False):
        x,y=float(a),float(b)
        assert math.isfinite(x) and math.isfinite(y) and math.isclose(x,y,rel_tol=1e-12,
            abs_tol=1e-12 if ratio else 1e-10),(a,b)
        return abs(x-y)
    def gate(name,n,diff=0.,**details):
        selected=[r for r in tests if r['scope']==name]
        rejected=sum(r['rejected'] for r in selected)
        assert all(bool(r['reason'])==r['rejected'] for r in selected)
        summary[name]=dict(status='PASS',tested=n+len(selected),passed=n+len(selected),
            expected_rejections=rejected,not_run=0,max_abs_diff=diff,**details)
    tests=read(out/'tests.json')
    assert len(tests)>=35
    redirected={r['name']:r for r in tests if 'read_count' in r}
    assert len(redirected)==8
    for level,alternate in [('L3','L0'),('B3','B1')]:
        for fault in ('missing weight','wrong digest'):
            for mode in ('uncached','cache_hit'):
                r=redirected[f'{level} {fault} {mode}']
                assert r['rejected'] and r['read_count']>=1 and r['source']==bindings[level]['model_path']
                assert r['substituted_with']==(None if fault=='missing weight' else bindings[alternate]['model_path'])
    assert set(bindings)==set(LS+BS)
    assert bindings['L3']['fit_id']=='F_50745942c01f83988fbb2ce1'
    assert [len(bindings[k]['columns']) for k in LS+BS]==[13,16,26,45,56,63,0,1,2,8,27,57]
    for k,b in bindings.items():
        assert len(b['sha256'])==64
        if k in LS:
            assert b['target']=='G-perGPU' and b['version']=='S8R2.1'
            assert b['implementation']=='step8/revision_2/predict.py'
        else:
            assert b['version']=='raw_ratio_v2' and b['support']==('L3_reference' if k=='B5' else 'full')
            assert b['implementation']=='step8_exp_1_2/revision_2/raw_ratio_v2.py'
    inputs=read(out/'inputs.json')
    calls=read(out/'calls.json')
    history=defaultdict(list)
    scans=defaultdict(dict)
    probes=defaultdict(list)
    for key,obj in inputs.items():
        level,x=obj['level'],obj['x']
        h=sha256(json.dumps([level,x],ensure_ascii=False,sort_keys=True,separators=(',',':'),
                            allow_nan=False).encode()).hexdigest()
        assert h==key and list(x)==(['rho_request'] if level=='B0' else bindings[level]['columns'])
    for j,call in enumerate(calls,1):
        assert j==call['call'] and call['inputs']
        for key,value in zip(call['inputs'],call['outputs'],strict=True):
            assert call['level']==inputs[key]['level'] and 0<value<math.inf
            stage=call['stage']
            if stage=='history':
                history[key].append(value)
            elif stage=='continuous_scan':
                rho=inputs[key]['x'].get('rho_request')
                seen=scans[call['level']].setdefault(rho,value)
                close(seen,value,True)
            elif stage=='published_probes':
                probes[key].append(value)
    size=read(out/'statistics.json')
    assert size['actual_calls']==len(calls) and size['unique_inputs']==len(inputs)
    assert size['input_rows']==sum(len(c['inputs']) for c in calls)
    assert size['legacy_low_or_high_on_new_path']==0
    gate('A01',len(bindings),actual_calls=len(calls),unique_inputs=len(inputs),
         history_input_rows=sum(map(len,history.values())),history_calls=size['history_calls'])
    resolution=read(out/'resolutions.json')
    assert resolution['low']['resolution']['available'] and not resolution['missing']['resolution']['available']
    assert resolution['low']['prediction']['reference_version']=='S8R2.1'
    assert sum(a['available'] for a in resolution['high']['resolution']['combinations'])==36
    gate('A02',0)
    gate('A13',0)
    ltab=indexed(read_table(out/'L_actual.csv'),'level','paper_row_id')
    btab=indexed(read_table(out/'B_actual.csv'),'level','pair_id')
    ptab=indexed(read_table(out/'probes.csv'),'level','case')
    diffs={}
    for tag,keys,tab,levels,counts,fields in (
        ('L',('level','paper_row_id'),ltab,LS,[116,116,116,107,107,34],('fit_id','target','sha256')),
        ('B',('level','pair_id'),btab,BS,[415]*5+[379],('ref_id','support','candidate_id')),
        ('probes',('level','case'),ptab,BS,[15,30,30,35,36,38],())):
        archive=indexed(read_table(out/(tag+'_archive.csv')),*keys)
        assert set(tab)==set(archive)
        for level,count in zip(levels,counts,strict=True):
            rows=[(key,v) for key,v in tab.items() if key[0]==level]
            assert len(rows)==count
            errors=[]
            for key,x in rows:
                a=archive[key]
                assert all(x[k]==a[k] for k in fields)
                assert x['sha256']==bindings[level]['sha256']
                h=x['input_hash']
                z=inputs[h]['x']
                if tag=='L':
                    assert x['physically_positive']=='True'
                    errors.extend([close(x['total_w'],a['total_w']),close(x['native'],a['native']),
                                   close(x['total_w'],float(x['native'])*z['x_hardware_num_gpus']),
                                   close(x['total_w'],history[h].pop())])
                else:
                    assert float(x['rho_request'])==float(a['rho_request'])==z['rho_request']
                    assert x['prediction_available']=='True' and x['transfer_validation_status']=='not_yet_validated'
                    assert x['policy_version']=='raw_ratio_v2'
                    assert x['candidate_id']==bindings[level]['candidate_id']
                    source=probes if tag=='probes' else history
                    errors.extend([close(x['k'],a['k'],True),close(x['k'],source[h].pop(),True)])
            diffs[tag+'_'+level]=dict(rows=count,max_abs_diff=max(errors))
    assert not any(history.values()) and not any(probes.values())
    cache=read_table(out/'cache.csv')
    assert len(cache)==48 and len({r['key'] for r in cache})==42
    cache_errors=[]
    for r in cache:
        assert (r['hit']=='True')==(r['position']=='4')
        cache_errors.append(close(r['single_ref'],r['batch_ref']))
        if r['batch_k']:
            cache_errors.append(close(r['single_k'],r['batch_k'],True))
        assert bool(r['final'])==bool(r['limit_W'])
    gate('A03',len(ltab)+len(btab)+len(cache),max([d['max_abs_diff'] for k,d in diffs.items()
            if not k.startswith('probes')]+cache_errors),L=len(ltab),B=len(btab),cache_rows=len(cache),rebuilt_fields=hist['rebuilt_cells'],
            cache_hits=sum(x['hit']=='True' for x in cache),by_level={k:v for k,v in diffs.items() if not k.startswith('probes')})
    checks={}
    for tag in ('gpu','endpoint'):
        result=subprocess.run([sys.executable,'-I','-S','-B','-X','utf8',str(A/'compare.py'),tag,str(out/(tag+'_actual.csv'))],
                              capture_output=True,encoding='utf8')
        receipt=json.loads(result.stdout)
        assert result.returncode==0 and receipt['pass'],receipt
        checks[tag]=receipt
    def power(x,ref,k,rho,limit):
        assert float(x['rho'])==rho and float(x['limit_W'])==limit
        override=rho==1.
        factor=1. if override else k
        model=ref*k
        pre=ref*factor
        assert (x['endpoint_override']=='True')==override and int(x['capped'])==int(pre>limit)
        return max(close(x['ref_W'],ref),close(x['k_raw'],k,True),close(x['k_used'],factor,True),
                   close(x['model_W'],model),close(x['precap_W'],pre),close(x['used_W'],min(pre,limit)),
                   close(x['endpoint_delta_W'],pre-model),close(x['endpoint_delta_k'],factor-k,True))
    data=indexed(read_table(out/'gpu_actual.csv'),'L','B','pair_id')
    counts=defaultdict(Counter)
    pairs=Counter()
    capped=[]
    diff=[]
    for (l,b,p),r in data.items():
        lr=ltab[l,r['ref_id']]
        br=btab[b,p]
        assert r['ref_id']==br['ref_id'] and lr['fit_id']==r['fit_id'] and br['candidate_id']==r['candidate_id']
        rho,k=float(br['rho_request']),float(br['k'])
        limit=inputs[ltab['L0',r['ref_id']]['input_hash']]['x']['x_hardware_aggregate_rated_power_w']
        diff.append(power(r,float(lr['total_w']),k,rho,limit))
        counts[l,b].update(dict(rows=1,k_gt_1=int(k>1),capped=int(r['capped'])))
        pairs[p]+=1
        if int(r['capped']):
            capped.append((l,b,p))
    refcounts=read_table(A/'gpu_36_counts.csv')
    assert len(counts)==len(refcounts)==36
    for r in refcounts:
        assert all(counts[r['L'],r['B']][key]==int(r[key]) for key in ('rows','k_gt_1','capped'))
    all36=sum(v==36 for v in pairs.values())
    kgt=sum(v['k_gt_1'] for v in counts.values())
    assert all36==90 and len(capped)==2 and kgt==825 and len(data)==12450
    assert sum(l=='L3' for l,b,p in data)==expected['L3_rows']==2274
    assert sorted(capped)==[('L0','B4','P0133_P0141'),('L0','B4','P0136_P0141')]
    gate('A04',len(data),max(diff+[max(checks['gpu']['max_abs_diff'].values())]),pairs_all_36=all36,
         k_gt_1=kgt,capped=capped,history_products=len(data),export=checks['gpu'])
    scan=indexed(read_table(out/'scan.csv'),'L','B','case')
    axis={r['case']:float(r['rho']) for r in scan.values()}
    assert len(scan)==36*len(axis) and len(axis)>=110
    assert axis['after_zero']==math.nextafter(0.,1.) and axis['before_one']==math.nextafter(1.,0.)
    assert axis['fractional']==.501 and axis['non_grid']==.4732198765432109
    assert all(axis['grid_'+str(j)]==j/100 for j in range(101))
    assert all(k in axis for k in ('gap_midpoint','local_min_below','local_min_above','local_max_below','local_max_above'))
    errors=[]
    for (l,b,key),r in scan.items():
        x=axis[key]
        assert r['fit_id']==bindings[l]['fit_id'] and r['candidate_id']==bindings[b]['candidate_id']
        errors.append(power(r,scans[l][None],scans[b][x],x,4000))
    assert all(('B3',k) in ptab for k in ('unseen_gpu','unseen_joint_P0128','gap_midpoint','more_replicas'))
    controls=[]
    gap=read(out/'gap_reference.json')
    assert gap['paper_row_id']=='P0037' and gap['split']=='development' and gap['level']=='L1'
    gc,=[c for c in calls if c['stage']=='gap_control']
    assert gc['inputs']==[gap['input_hash']] and gc['outputs']==[gap['total_w']]
    for r in read_table(out/'legacy_control.csv'):
        probe=ptab['B3',r['case']]
        x=float(probe['rho_request'])
        assert x==float(r['rho'])
        ref=gap if r['ref_id']=='P0037' else ltab['L1',r['ref_id']]
        src=inputs[ref['input_hash']]['x']
        assert all(k=='rho_request' or src[k]==v for k,v in inputs[probe['input_hash']]['x'].items())
        w=float(ref['total_w'])
        limit=float(ref['limit_W'])
        old=float(r['old_k'])
        new=1. if x==1. else float(probe['k'])
        old_w=min(w*old,limit)
        new_w=min(w*new,limit)
        controls.append(dict(**r,ref_W=w,limit_W=limit,k_raw=probe['k'],k_used=new,
                             delta_k=new-old,old_W=old_w,new_W=new_w,delta_W=new_w-old_w))
    gate('A05',len(scan)+len(ptab),max(errors+[d['max_abs_diff'] for k,d in diffs.items() if k.startswith('probes')]+
        [max(checks['endpoint']['max_abs_diff'].values())]),grid=36*101,extra=len(scan)-36*101,probes=len(ptab),
        legacy_triggers_on_new_path=0,export=checks['endpoint'],endpoint_changes=hist['endpoint'])
    if not offline:
        write_table(out/'policy_change_L1_B3.csv',controls)
        write(out/'check.json',summary)
    else:
        assert read(out/'check.json')==json.loads(json.dumps(summary))
        for r,old in zip(controls,read_table(out/'policy_change_L1_B3.csv'),strict=True):
            assert all(str(v)==old[k] for k,v in r.items())
    print('GPU offline arithmetic' if offline else 'GPU independent archive comparison',
          {k:(v['tested'],v['expected_rejections'],v['max_abs_diff']) for k,v in summary.items()})
    return summary

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--offline',action='store_true')
    options=p.parse_args()
    review(options.out.resolve()/'evidence/gpu',options.offline)
