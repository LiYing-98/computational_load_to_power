"""Supplement the lookup with mechanism diagnostics. These rows never create new S1 evidence."""
from base import *
import tarfile
def run():
    params=csvindex(get('analysis_parameters.csv'),'parameter_id')
    tested=[]
    for k,n,res,pid in [('P01','H100 SXM','g01','A1_h100_dose_response_'),('P10','A100 PCIe 80G','g02','A1_a100_dose_response_'),('P15','L40S','g03','A1_l40s_dose_response_'),('P06','B200','g05','A1_b200_dose_response_')]:
        bare=params[pid+'bare_idle']
        chosen=[x for z,x in params.items() if z.startswith(pid) and 'flag' not in z and x['state']=='C-ctx']
        zero=next(t for t in chosen if t['parameter_id'].endswith('_0gb'))
        check(set(t['paired_set'] for t in [bare]+chosen)=={res})
        v=vec(chosen,'mid_W')
        for x in chosen:
            gb=int(re.search(r'_(\d+)gb$',x['parameter_id'])[1])
            tested.append(dict(device_id=k,device=n,device_key=res,parameter_id=x['parameter_id'],target_GB=gb,condition='默认，目标分配量不含上下文开销',n=x['n'],bare_W=bare['mid_W'],zero_target_W=zero['mid_W'],zero_vs_bare_W=float(zero['mid_W'])-float(bare['mid_W']),ctx_W=x['mid_W'],difference_from_zero_W=float(x['mid_W'])-float(zero['mid_W']),span_across_levels_W=max(v)-min(v),limit='同一设备的合成实验。不同点依赖且按顺序改变，不代表真实模型、S1或线性显存效应。'))
    dump('audit/context_response.csv',tested)
    sample=[]
    for (k,),v in groups(get('audit/post_windows.csv'),'device_id').items():
        means=[st.mean(vec(v,a))for a in ['full_W','first60_mean_w','early300_mean_w','idle_steady_power_w']]
        full,first,early,tail=means
        sample.append(dict(device_id=k,hardware=v[0]['gpu_name'],units=len(set(t['unit_token'] for t in v)),windows=len(v),min_s=min(vec(v,'idle_s')),max_s=max(vec(v,'idle_s')),full_W=full,first60_W=first,early_W=early,tail300_W=tail,first_minus_tail_W=first-tail,full_minus_tail_W=full-tail,min_first_minus_tail_W=min(vec(v,'first_minus_tail_W')),max_first_minus_tail_W=max(vec(v,'first_minus_tail_W')),windows_meaning='三次约600秒窗。前60秒与末300秒均嵌于全窗，子窗非独立样本。'))
    dump('analysis_post_time.csv',sample)
    # Additional task family: training checkpoint pauses have explicit delimiters.
    meta=csvindex(read(RAW/'A4_serverless-gpu-energy_runs_manifest.csv'),'run_id')
    w1={x['gpu_uuid'] for x in meta.values()if x['experiment']=='E4idle'}
    data=[];units={}
    with tarfile.open(RAW/'A4_telemetry.tar.gz','r:gz') as z:
        for t in z:
            if not t.isfile() or not t.name.endswith('/meta.json'):continue
            b=z.extractfile(t).read();x=json.loads(b)
            if x.get('e10_phase')!='save':continue
            r=meta[x['run_id']]
            check(x['experiment']==r['experiment']=='E10' and r['meta_json_sha256']==hashlib.sha256(b).hexdigest())
            mark={m['name']:m for m in x['marks']}
            start=mark['save_end'];end=mark['idle_end']
            delta_t=end['t_epoch_s']-start['t_epoch_s'];delta_J=(end['e_mj']-start['e_mj'])/1000
            check(abs(delta_t-60)<1 and delta_J>0)
            identifier=x['gpu_uuid']
            units.setdefault(identifier,'pause%02d'%(len(units)+1))
            data.append(dict(run_id=x['run_id'],device=x['gpu_name'],internal_key=units[identifier],same_card_as_E4idle=identifier in w1,workload=x['workload'],model=x['model_id'],precision=x['precision'],driver=x['driver_version'],seconds=delta_t,energy_J=delta_J,mean_W=delta_J/delta_t,hash_verified=True,markers='save_end → idle_end',processes_end=x.get('visible_compute_processes_end'),constraint='训练保存后进程暂停约60秒，非推理后持模，独立诊断，不合并入参数或覆盖。'))
    check(len(data)==30)
    dump('audit/training_pause.csv',data)
    out=[]
    for (g,w),v in groups(data,'device','workload').items():
        cards=[st.mean(vec(a,'mean_W'))for a in groups(v,'internal_key').values()]
        out.append(dict(device=g,workload=w,model=v[0]['model'],windows=len(v),units=len(cards),mid_W=st.mean(cards),min_window_W=min(vec(v,'mean_W')),max_window_W=max(vec(v,'mean_W')),same_card_E4idle_all=all(r['same_card_as_E4idle'] for r in v),constraint=v[0]['constraint']))
    dump('audit/training_pause_summary.csv',out)
if __name__=='__main__':run()
