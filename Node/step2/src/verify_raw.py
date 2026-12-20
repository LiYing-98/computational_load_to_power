"""Verify source bytes and measurements offline. Never import or run upstream scripts."""
from base import *
import io,tarfile
from datetime import datetime
import numpy as np
import pyarrow.parquet as pq

def blob(b):
    return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def raw_check():
    checks=[]
    for t in read('evidence/retrieval.csv'):
        p=RAW/t['key']
        if t['sha256']:
            check(p.is_file() and t['sha256']==sha(p) and int(t['bytes'])==p.stat().st_size,t['key'])
            if t['git_blob']:check(blob(p.read_bytes())==t['git_blob'],t['key'])
            checks.append(t['key'])
    return len(checks)
def a1():
    control=source('control'); by=groups(control,'file')
    keys={};results=[];other=[]
    for v in source('origin'):
        file=Path(v['path']).name
        content=(RAW/('A1_'+file)).read_bytes()
        check(blob(content)==v['git_blob_id'],file)
        lines=list(map(json.loads,content.splitlines()))
        extraction=by.get((file,),[])
        check(len(lines)==int(v['original_rows']) and len(extraction)==int(v['selected_rows']),file)
        check(len(set(int(x['line']) for x in extraction))==len(extraction))
        check([int(t['line']) for t in extraction]==[i for i,x in enumerate(lines,1) if x.get('phase') not in ('decay_curve','warm_latency','cold_start','vllm_latency_warm','vllm_cold_start',None)],file)
        for x in extraction:
            orig=lines[int(x['line'])-1];uid=orig['uuid']
            key=x['device_key'];keys.setdefault(key,uid)
            check(keys[key]==uid and len(set(keys.values()))==len(keys))
            for field in ('timestamp','phase','gpu_name','condition','model'):
                check(x[field]==(orig.get(field) or ''),(file,field,x['line']))
            for field in ('power_w','power_limit_w','gpu_id','mem_used_mb','sm_clock_mhz','gpu_util_pct','tp_size','dp_size'):
                if x[field]!='':check(near(x[field],orig[field]),(field,file,x['line']))
        results.append(dict(file=file,blob=v['git_blob_id'],original=len(lines),selected=len(extraction),match=True,physical_devices=len(set(x['device_key'] for x in extraction))))
        if file=='multi_gpu.jsonl':
            other=[q for q in lines if q['phase']=='decay_curve']
    check(len(keys)==12 and len(other)==6024)
    dump('audit/vadari_blob_checks.csv',results)
    # Host timestamps for each query, no unmeasured transition before first sample imputed.
    traces=[];timeline=[]
    for (cond,),run in groups(other,'condition').items():
        t0=datetime.fromisoformat(run[0]['timestamp'])
        for (u,),group in groups(run,'uuid').items():
            ts=np.array([(datetime.fromisoformat(i['timestamp'])-t0).total_seconds() for i in group])
            w=np.array(vec(group,'power_w'))
            check(np.all(np.diff(ts)>0))
            k=next(t for t,id_ in keys.items() if id_==u)
            for t,power,row in zip(ts,w,group):
                timeline.append(dict(condition=cond,device_key=k,sec_since_first_record=t,power_W=power,util_pct=row['gpu_util_pct'],clock_MHz=row['sm_clock_mhz']))
            steady=st.mean(float(r['power_w']) for r in control if r['file']=='multi_gpu.jsonl' and r['condition']==cond and r['device_key']==k)
            for a,b in [(0,10),(10,60),(60,180),(180,290),(0,290)]:
                ix=(ts>=a)&(ts<b)
                if not ix.any(): continue
                aa=max(float(ts[0]),a);bb=min(float(ts[-1]),b)
                if aa>=bb:continue
                times=np.r_[aa,ts[(ts>aa)&(ts<bb)],bb]
                pw=np.interp(times,ts,w)
                integral=np.sum(np.diff(times)*(pw[1:]+pw[:-1])/2)
                traces.append(dict(condition=cond,device_key=k,from_s=a,to_s=b,observed_start_s=aa,observed_end_s=bb,n=int(ix.sum()),max_step_s=float(np.max(np.diff(times))),weighted_avg_W=integral/(bb-aa),later_S1_W=steady,excess_over_later_J=integral-steady*(bb-aa),note='首个监测点作组内时标，含请求后降频过渡，非 S1 新样本'))
    dump('audit/transition_points.csv',timeline);dump('audit/transition_windows.csv',traces)
    check(len(timeline)==6024)
    latency=[]
    for suffix in ('h100_sxm','a100_sxm4'):
        tag='A1_latency_retest_'+suffix+'.json'
        src=json.loads((RAW/tag).read_bytes());check(src['idle_soak_s']==60)
        dims=[k for k,v in keys.items() if v==src['gpu']['uuid']]
        for j,run in enumerate(src['results'],1):
            c,w=run['cold']['all'],run['warm']['all']
            check(len(c)==5 and len(w)==50)
            latency.append(dict(file=tag,gpu=src['gpu']['name'],model=src['model'],device_key=','.join(dims) or '另一实体',order=j,condition=run['condition'],soak_s=60,first_request_ms=c[0]*1000,remaining_four_median_ms=st.median(c[1:])*1000,warm_50_median_ms=st.median(w)*1000,independent_bursts=1,measure='整次请求，非TTFT，非SLA验证'))
    dump('audit/latency.csv',latency)
    t=json.loads((RAW/'A1_throughput_h100_sxm.json').read_bytes())
    dump('audit/throughput.csv',[dict(gpu=t['gpu']['gpu_name'],model=t['model'],condition=k,**{s:v[s] for s in ['concurrency','completed','failed','wall_s','total_output_tokens','throughput_tok_s']},protocol='另一批次饱和吞吐，不能与首请求逐次配对') for k,v in t['results'].items()])
    bad=[x for x in control if float(x['gpu_util_pct'])>0]
    check(len(bad)==1 and bad[0]['line']=='4261',str([x['line'] for x in bad]))
    subset=[x for x in control if x['condition']=='dp2_baseline']
    def weighted(a):return sum(st.mean(vec(q,'power_w')) for q in groups(a,'device_key').values())
    sensitivity=dict(point=bad[0]['line'],util_pct=bad[0]['gpu_util_pct'],group_W_kept=weighted(subset),group_W_removed=weighted([x for x in subset if x not in bad]))
    return dict(blobs=len(results),unfiltered=sum(i['original'] for i in results),selected=len(control),devices=len(keys),transient_readings=len(timeline),sensitivity=sensitivity)
def a23():
    hosts={}
    for t in source('ready_meta'):
        b=(RAW/('A2_'+Path(t['path']).name)).read_bytes()
        check(blob(b)==t['git_blob_id'])
        x=json.loads(b);h=t['host_token']
        hosts.setdefault(h,x['host'])
        check(x['host']==hosts[h] and x['args']['idle_seconds']==30 and x['args']['power']=='nvml')
        check(x['device']['n_gpus_measured']==2 and x['args']['model']==t['model'])
        check(all(near(t[g+'_W'],x['idle_W'][g]) for g in ('gpu0','gpu1')))
    check(len(set(hosts.values()))==2)
    b=(RAW/'A3_h100_qwen2.5-7b.jsonl').read_bytes()
    check(blob(b)=='5f03583c3776848ca75da6f789c7b62f56ff9bbe',blob(b))
    c=Counter(json.loads(s)['idle_w'] for s in b.splitlines())
    check(c=={float(i['idle_w']):int(i['occurrences']) for i in source('reused_idle_frequency')})
    return dict(A2_hosts=len(hosts),A2_meta=len(source('ready_meta')),A3_rows=sum(c.values()),A3_distinct=len(c))
def a4():
    artifact=RAW/'A4_telemetry.tar.gz'
    check(sha(artifact)=='cfb040e9dcc13c536e5eb54b5f964f585595a4fe65b1750777e3d003b050f363')
    man=csvindex(read(RAW/'A4_serverless-gpu-energy_runs_manifest.csv'),'run_id')
    published=csvindex(read(RAW/'A4_serverless-gpu-energy_idle_runs.csv'),'run_id')
    available=csvindex(source('loaded_intervals'),'run_id')
    check(set(published)==set(available) and len(published)==21)
    blobs=defaultdict(dict);uids={};out=[]
    required=['meta.json','summary.json','samples_nvml.parquet']
    with tarfile.open(artifact,'r|gz') as t:
        for f in t:
            if not f.isfile():continue
            rid,part=f.name.split('/')[-2:]
            if rid in available and part in required:
                b=t.extractfile(f).read()
                check(hashlib.sha256(b).hexdigest()==man[rid][part.replace('.','_')+'_sha256'],rid+' '+part)
                check(part not in blobs[rid]);blobs[rid][part]=b
    for rid,r in available.items():
        a=blobs[rid]; m=json.loads(a['meta.json']);s=json.loads(a['summary.json'])['segments'][-1]
        check(m['run_id']==rid and m['gpu_uuid']==man[rid]['gpu_uuid'] and m['gpu_name']==r['gpu_name'])
        token=r['unit_token'];uids.setdefault(token,m['gpu_uuid']);check(uids[token]==m['gpu_uuid'])
        check(m['enforced_power_limit_w']==float(r['enforced_power_limit_w']))
        check(published[rid]['meta_sha256']==man[rid]['meta_json_sha256'])
        start,end=m['marks'][-2:]
        check(start['name']=='window_end' and end['name']=='idle_end' and s['work_units']==0)
        t0=start['t_epoch_s']; t1=end['t_epoch_s']
        dt=t1-t0;energy=(end['e_mj']-start['e_mj'])/1000
        check(near(dt,r['idle_s']) and near(energy,r['idle_energy_j']) and near(energy,s['energy_counter_j']))
        check(near(energy/dt,published[rid]['idle_power_w']))
        table=pq.read_table(io.BytesIO(a['samples_nvml.parquet']),columns=['t_epoch_s','energy_mj','power_w'])
        ts,ej,pw=[v.to_numpy() for v in table.columns];ej=ej/1000
        check(np.all(np.diff(ts)>0) and np.all(np.diff(ej)>=0),rid)
        sec=ts-t0
        def window(x,y):
            # Clamp to the observed span when sampler terminates before the end mark.
            x=max(x,sec[0]);y=min(y,sec[-1])
            return (np.interp(y,sec,ej)-np.interp(x,sec,ej))/(y-x)
        a60=window(0,60);z300=window(dt-300,dt)
        out.append(dict(run_id=rid,unit_token=token,hardware=m['gpu_name'],modal_gpu=m['modal_gpu'],policy_W=m['enforced_power_limit_w'],model=m['model_id'],batch=m['batch_size'],precision=m['precision'],torch=m['torch_version'],transformers=m['transformers_version'],warmup_s=m['warmup_s'],job_s=m['window_s'],duration_s=dt,energy_J=energy,work_units=s['work_units'],n_points=s['nvml_samples'],max_gap_s=s['nvml_max_gap_s'],full_counter_W=energy/dt,full_trace_counter_W=window(0,dt),NVML_integration_W=s['energy_nvml100ms_j']/dt,first60_interpolated_W=a60,tail300_interpolated_W=z300,first60_minus_input_W=a60-float(r['first60_mean_w']),tail300_minus_input_W=z300-float(r['idle_steady_power_w']),left_gap_s=max(0,sec[0]),right_gap_s=max(0,dt-sec[-1]),parts_verified=len(a)))
    check(len(set(uids.values()))==len(uids)==7)
    dump('audit/telemetry_verified.csv',out)
    g=read(RAW/'A4_gpu-energy_summary.csv')
    for r in source('engine_short'):
        sel=[x for x in g if x['config_id']==r['config_id'] and x['phase'] in ('prefill','decode')]
        check(len(sel)==2 and all(near(r['short_idle_W'],z['idle_power_w']) for z in sel))
    return dict(physical=len(uids),runs=len(out),verified_objects=sum(x['parts_verified'] for x in out),n_points=sum(v['n_points'] for v in out),max_first_delta_W=max(map(abs,vec(out,'first60_minus_input_W'))),max_tail_delta_W=max(map(abs,vec(out,'tail300_minus_input_W'))),max_integration_delta_W=max(abs(v['full_counter_W']-v['NVML_integration_W']) for v in out))
def qwen():
    for f,pattern in [('Qwen-run.py','idle = T.idle_power'),('Qwen-telemetry.py','def idle_power'),('Qwen-plots.py','macro("idlePowerMedian"'),('Qwen-summary.py','row["idle_power_w"]')]:
        text=(RAW/f).read_text('utf-8');check(pattern in text)
        if f=='Qwen-run.py':check(text.index(pattern)<text.index('srv = S.Server'))
    sel=[x for x in read(RAW/'Qwen-results.csv') if x['smoke']!='True' and x['kind']=='throughput' and x['group_id'].startswith('A_') and x['idle_power_w']]
    v=vec(sel,'idle_power_w');check(len(v)==471 and round(st.median(v))==113)
    dump('audit/h100_nvl_reuse.csv',[dict(group=q,engine=g[0]['engine'],rows=len(g),before_launch_W=w,meaning='既有后台应用，服务启动前，排除 S0 与 S1') for (q,w),g in groups(sel,'group_id','idle_power_w').items()])
    return dict(rows=len(v),distinct_values=len(set(v)),row_median_W=st.median(v),distinct_median_W=st.median(set(v)),accepted=False)
def run():
    r=dict(files=raw_check(),A1=a1(),A23=a23(),A4=a4(),QwenNVL=qwen())
    save('audit/raw_validation.json',r);print(r);return r
if __name__=='__main__':run()
