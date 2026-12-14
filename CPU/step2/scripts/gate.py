"""Classify physical evidence independently of fit outcomes. Validate streams and issue a locked cohort."""
from common import *
def branch(full,known_pair,quality):
    if not (known_pair and quality):return 'B'
    return 'V' if full else 'P'
def main():
    m=pd.read_parquet(A/'run_master.parquet');w=pd.read_parquet(A/'window_power.parquet')
    q=pd.read_csv(A/'channel_quality.csv');a=pd.read_csv(A/'archive_inventory.csv')
    assert set(m.family)==set(FAMS) and m.run_id.is_unique and w.window_id.is_unique
    assert m.job_id.nunique()==m.host_id.nunique()==m.session_id.nunique()==3
    assert len(q)==24 and not q.duplicated(['session_id','channel_id']).any()
    assert q.dt_duplicates.sum()+q.reverse.sum()==0
    top=q[q.channel_id.isin(['cpu0','cpu1'])]
    assert len(top)==6 and top.aligned_abs_diff_p99_W.lt(.1).all() and top.aligned_abs_diff_p50_W.lt(top.reverse_lag_abs_diff_p50_W).all()
    assert not a.member.str.contains('idle|stress',case=False).any()
    assert set(w[w.is_primary].run_id)==set(m.loc[m.primary_identified,'run_id'])
    assert w.label_status.eq('proxy_only').all() and (w.coverage<=1+1e-8).all()
    assert np.allclose(w.cpu_W,w.cpu0_W+w.cpu1_W)
    assert np.allclose(w.two_component_W,w.cpu_W+w.gpu_W)
    assert np.allclose(w.cpu_J,w.valid_s*w.cpu_W)
    # Lag is an exploratory co-fluctuation check only. Never realign the original time axes.
    lag=w.eligible_pair&w.window_type.isin(['steady_candidate','inference_active','interior_80pct'])
    if not w.lag_eligible.equals(lag):
        assert not (A/'measurement_gate.json').exists()
        w['lag_eligible']=lag
        w.to_parquet(A/'window_power.parquet',index=False)
    hw=[];ev=[];cd=[];summary=[]
    for row in m.drop_duplicates('session_id').itertuples():
        s=row.session_id;f=row.family
        names=dict(job_id=row.job_id,session_id=s,host_id=row.host_id,platform_id='NLR_Kestrel',family=f)
        hw.append(dict(**names,cpu='AMD EPYC 9554',cores_per_socket=64,architecture='Zen 4/Genoa',socket_reference=2,verified_sockets='unknown',logical_threads='unknown',slurm_cpus=row.slurm_cpus,tdp_each_W=360,cap_actual_W='unknown',ctdp_range_W='320–400',ppt='unknown',governor='unknown',numa='unknown',affinity='unknown',memory='unknown',num_gpus=row.num_gpus,visible_gpu_indices='0|1|2|3',gpu='H100 SXM 80GB',gpu_limit_W='unknown',interconnect='NVLink reference',model=row.model,tp=row.tensor_parallel,precision=row.precision,vllm_version=row.vllm_version,config=raw(f)+'config.json',log_header=row.rapl_member,source_ref='hardware_field_sources.csv',evidence_level='field-specific, platform is not host confirmation'))
        for key,domain,role,proof in [
          ('cpu0|cpu1','RAPL top level indices 0,1','proxy_only','Head + historical WattAMeter reads powercap package-N; raw name, driver, binary version and CPU topology not recorded'),
          ('core0|core1','RAPL core subdomain','diagnostic_excluded','Name corresponds to a subdomain, AMD lead CPU semantics possible. Avoid overlap; not an all-core sum'),
          ('gpu0..3','NVML device mW, memory included','same_host_device_sum','4 visible channels match Slurm; instance UUID, isolation, firmware, cap not observed'),
          ('dram','not recorded','missing','Never add inferred DRAM'),
          ('official','CPU top-level plus two core fields','diagnostic_only','postprocess.py includes both; risk of nested quantities, do not assign difference to a specific component')]:
            ev.append(dict(**names,channel_id=key,domain=domain,decision=role,reason=proof,raw_source=row.nvml_member if key.startswith('gpu') else agg(f)+'postprocess.py' if key=='official' else row.rapl_member,source_ref='reports/external_evidence.md',actual_backend='unresolved'))
        for r in q[q.session_id==s].itertuples():
            cd.append(dict(**names,channel_id=r.channel_id,source=r.source,raw_field=r.field,w_field=r.power_field,
                        stored=r.channel_id+'_W',units='W',time='timestamp naive local, µs precision; reading-time[ns] duration only',
                        calculation='forward delta uJ ×1e-6/dt_s; no negative repair' if r.stream=='cpu' else 'mW ×0.001, forward hold until next sample, approx 1s telemetry smoothing',
                        role='top-level proxy' if r.channel_id.startswith('cpu') else 'diagnostic only' if r.channel_id.startswith('core') else 'four-device sum'))
        p=m[m.session_id==s]
        summary.append(dict(**names,branch='P',full_cpu=False,physical_identity='platform only',clock='same tracking start, same job and host, local clock',raw_runs=len(p),eligible=int(p.eligible_pair.sum()),windows=int((w.session_id==s).sum())))
    csv(pd.DataFrame(hw),A/'hardware_inventory.csv')
    rows=[]
    for col in hw[0]:
        if col in ['cpu','cores_per_socket','architecture','socket_reference','gpu','interconnect','platform_id']:tag,source='platform_reference','Vercellino v1 §§3.1, Appendix A; AMD 9554 specifications'
        elif col in ['tdp_each_W','ctdp_range_W']:tag,source='vendor_reference','AMD EPYC 9554 specifications'
        elif col in ['tp','precision','vllm_version']:tag,source='online_only','server_log_receipt.json; offline unknown'
        elif col in ['verified_sockets','logical_threads','cap_actual_W','ppt','governor','numa','affinity','memory','gpu_limit_W']:tag,source='unknown','not recorded per job'
        else:tag,source='recorded_or_derived','config.json, tracking headers, dataset path, local identities'
        rows.append(dict(field=col,evidence_level=tag,source_ref=source))
    csv(pd.DataFrame(rows),A/'hardware_field_sources.csv')
    csv(pd.DataFrame(ev),A/'domain_evidence_matrix.csv');csv(pd.DataFrame(cd),A/'channel_dictionary.csv')
    contract=dict(measurement_status='proxy_only',verified_full_cpu=False,top_channels=['cpu-0','cpu-1'],exclude=['cpu-0-core','cpu-1-core'],
      cpu='µJ forward differences of top-level pair ×1e-6 per actual second; negative/reset intervals excluded, no imputation',
      gpu='NVML 0..3 mW/1000. Forward ZOH; sensitivity linear. Raw ~0.1s polling; approximately 1s internal smoothing possible.',
      timing='seconds since shared local naive tracking start per session; reading_ns is overhead; no cross-session pairing',
      quality='dt in (0,3*median], finite nonnegative values; retain zeros and flag >800 W, no backfill. Joint coverage >=.95',
      cpu_W='paired-time average; cpu_own_W uses CPU-only valid time',cpu_J='covered joint intervals only',lag='1s and 5s exploration within selected execution intervals, never causal',
      unsupported=['verified package power','CPU+GPU as node total','causal ordering','idle or pressure substitution','cross-platform scaling'])
    save(P/'measurement_contract.json',contract,True)
    cov=w.groupby(['family','window_type'])[['coverage_90','eligible_pair','coverage_100']].sum().reset_index()
    csv(cov,A/'coverage_sensitivity.csv')
    save(A/'alignment_receipt.json',dict(clock=contract['timing'],method='ordered union of breakpoints; interval intersections only; clipped endpoint overlaps',sessions=summary,
        coverage_min=w.coverage.min(),coverage_conditioned=int((~w.coverage_100).sum()),duplicate_timestamps=int(q.dt_duplicates.sum()),reverse=int(q.reverse.sum()),
        max_forward_median_W=top.aligned_abs_diff_p50_W.max(),lag=contract['lag'],sensitivity='finite_plus_1s; interior_80pct; gpu_linear_W; coverage_sensitivity.csv'))
    cohort=dict(n_runs=len(m),V=[],P=sorted(m.loc[m.eligible_pair,'run_id']),B=sorted(m.loc[~m.eligible_pair,'run_id']),
        all_windows=len(w),eligible_primary_windows=sorted(w.loc[w.is_primary&w.eligible_pair,'window_id']),
        independent_startup_windows=sorted(w.loc[w.window_type=='startup','window_id']),exclusions='exclusions.csv')
    save(A/'cohort_manifest.json',cohort,True)
    paths=[A/k for k in ['design.csv','window_power.parquet','run_master.parquet','cohort_manifest.json','channel_quality.csv','domain_evidence_matrix.csv','run_window_manifest.csv','archive_receipt.json']]
    paths+=list(sorted((A/'timeseries').glob('*.parquet')))+[P/(k+'.json') for k in ['analysis_protocol','temporal_protocol','measurement_contract','model_protocol','feature_contract']]+[E/'candidate_lock.json']
    gate=dict(status='proxy_only',label_status='proxy_only',branch='P',verdict='proxy_evidence_only',sessions=summary,
        V=0,P=len(cohort['P']),B=len(cohort['B']),full_status='unresolved',verified_full_cpu=False,eligible_pair=len(cohort['P']),
        reason='No original powercap name, socket map and per-job meter version. Paired RAPL top levels and all four NVML devices, same node and clock.',
        sha256={p.relative_to(R).as_posix():sha(p) for p in paths})
    save(A/'measurement_gate.json',gate,True)
    print({k:gate[k] for k in ['status','V','P','B']})
if __name__=='__main__':main()
