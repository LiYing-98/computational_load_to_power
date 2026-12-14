"""Lock identities using job, invocation, service-ready and benchmark records only."""
from common import *
import io,sys,re
def derive(z,f):
    meta=identity(z,f);org=meta['origin']
    logs=json.loads(z.read(raw(f)+'log.json'))
    cfg=json.loads(z.read(raw(f)+'config.json'))
    original=pd.read_csv(io.BytesIO(z.read(agg(f)+'metadata.csv')),dtype={'id':str},usecols=lambda c:c in ['id','start_time','end_time','path_run','request_rate','request_rate_x','batch_size','max_output_tokens','_repeat','repeat','seed','dataset-path','hf-output-len','run_completed','start_time_vllm','end_time_vllm'])
    assert len(logs)==len(original) and original.path_run.is_unique and original.start_time.is_unique
    finite={}
    if f=='finite':
        for line in z.read(raw(f)+'log_vllm.json').splitlines():
            if not line:continue
            b=json.loads(line);assert b['id'] not in finite
            finite[b['id']]=b
        assert set(finite)<=set(v['id'] for v in logs)
    if f!='offline':
        bench=z.read(raw(f)+'vllm_bench.log').decode(errors='replace')
        wait,ready=[clock(l.split(']')[0][1:],org) for l in bench.splitlines()[:2]]
        assert 'Server is ready!' in bench.splitlines()[1]
        ns=[l for l in bench.splitlines() if 'Namespace(' in l]
        assert len(ns)==len(logs)==len(cfg['experiments'])
    rows=[]
    for i,r in enumerate(logs):
        u=original.iloc[i];sid=r.get('id',str(i).zfill(6))
        a=clock(r['start_time'],org);e=clock(r['end_time'],org)
        assert e>a and (not rows or a>=rows[-1]['outer_end_s'])
        if f!='offline':
            assert sid==u.id and all(r[k]==v for k,v in cfg['experiments'][i].items() if k in r)
            assert float(u.get('request_rate',u.get('request_rate_x')))==r['request_rate']
            assert r['dataset-path']==u['dataset-path'] and r['burstiness']==100000
            assert float(re.search(r'request_rate=([0-9.]+)',ns[i])[1])==r['request_rate']
            assert 'max_concurrency=None' in ns[i] and r['dataset-path'] in ns[i]
            seed=int(re.search(r'\bseed=([0-9]+)',ns[i])[1])
            assert 'seed' not in r or r['seed']==seed
            dataset='InstructCoder' if 'InstructCoder' in r['dataset-path'] else 'MLPerf'
            assert dataset=='InstructCoder' or 'mlperf' in r['dataset-path']
        else:
            assert all(r[k]==u[k] for k in ['batch_size','max_output_tokens','repeat','seed'])
            seed=r['seed'];dataset='offline_unspecified'
        a0=clock(u.start_time,org);e0=clock(u.end_time,org)
        l=r.get('request_rate',np.nan);bs=r.get('batch_size',np.nan)
        cap=r.get('hf-output-len',r.get('max_output_tokens',np.nan))
        ex=finite.get(sid)
        if f=='rate':
            assert r['num-prompts']==300*l
            x=a+60;y=x+180
            assert abs(x-a0)<1e-5 and abs(e0-y)<1e-5
            group='rate_'+dataset
        elif f=='finite':
            assert abs(a+10-a0)<1e-5 and abs(e-10-e0)<1e-5
            group=f'finite_{dataset}_L{cap}_S{seed}'
            if ex:
                assert ex['num_prompts']==r['num-prompts']==1000 and ex['request_rate']==l
                y=clock(pd.to_datetime(ex['date'],format='%Y%m%d-%H%M%S'),org);x=y-ex['duration']
                assert a<=x<y<=e
            else:x=y=np.nan
        else:
            x,y=a,e;group=f'offline_L{cap}'
            assert abs(a-a0)<1e-5 and abs(e-e0)<1e-5 and abs(r['elapsed']-(e-a))<1e-4
        demand=l if f!='offline' else bs
        cfgkey=group.split('_S')[0]+'_'+str(demand)
        key=f'{f}_{sid}';typ='steady_candidate' if f=='rate' else 'inference_active'
        item=dict(**meta,run_id=key,window_id=key+'__'+typ,window_type=typ,state=typ,
                  source_index=i,original_id=sid,outer_start_s=a,outer_end_s=e,outer_start_local=r['start_time'],outer_end_local=r['end_time'],
                  start_s=x,end_s=y,official_start_s=a0,official_end_s=e0,
                  official_file=agg(f)+'results/'+u.path_run.split('/')[-1],primary_identified=bool(np.isfinite(x)),
                  ready_s=ready if f!='offline' else np.nan,server_wait_s=wait if f!='offline' else np.nan,
                  scan_group_id=group,match_quality='partially_matched',config_id=cfgkey,dataset=dataset,lambda_config=l,
                  demand=demand,num_prompts=r.get('num-prompts',np.nan),burstiness=r.get('burstiness',np.nan),
                  batch_size=bs,max_output_tokens=cap,seed=seed,repeat=r.get('_repeat',r.get('repeat',np.nan)),
                  tensor_parallel=4 if f!='offline' else np.nan,precision='bfloat16' if f!='offline' else 'unknown',
                  vllm_version='0.11.0' if f!='offline' else 'unknown',
                  client_status='result_returned' if ex else 'missing_result' if f=='finite' else 'no_completion_record' if f=='rate' else 'execution_logged',
                  label_status='proxy_only')
        if ex:
            item.update(completed=ex['completed'],duration_benchmark_s=ex['duration'],Q_completed=ex['request_throughput'],
                        Q_tok_in=ex['total_input_tokens']/ex['duration'],Q_tok_out=ex['output_throughput'],
                        input_tokens=ex['total_input_tokens'],output_tokens=ex['total_output_tokens'],
                        max_observed_concurrency=ex.get('max_concurrent_requests'),mean_ttft_ms=ex.get('mean_ttft_ms'),
                        official_vllm_overflows=(clock(u.end_time_vllm,org)>e),client_stamp=ex['date'])
        rows.append(item)
    return rows
def main(preview=False):
    with archive(preview) as z:
        d=pd.DataFrame([item for f in FAMS for item in derive(z,f)])
    assert d.run_id.is_unique and d.window_id.is_unique and d.official_file.is_unique
    csv(d,A/'design.csv')
    print(d.groupby('family').agg(runs=('run_id','size'),groups=('scan_group_id','nunique'),identified=('primary_identified','sum')))
    print('date+duration beyond invocation',d.official_vllm_overflows.eq(True).sum())
    return d
if __name__=='__main__':main('--preview' in sys.argv)
