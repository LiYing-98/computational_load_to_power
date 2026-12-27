"""Eligibility, paper aggregates, configuration contrasts and time isolation.
Runs on the archived subset only. None of the computed paper gaps populate physical label fields.
"""
from lib import *
def key(name):return {r['run_id']:r for r in rows('audit/'+name+'.csv')}
labels=[];splits=[]
def exhibit(src,id,scope,domain,why,**kw):
    row=dict(source_id=src,observation=id,scope=scope,window_s=None,valid_s=None,domain=domain,N_W=None,
             G_W=None,C_W=None,B_W=None,R_W=None,R_proxy_W=None,eligible_for='diagnostic',reason=why,
             Cp_W=None,paper_N_W=None,paper_G_W=None,paper_C_W=None,paper_gap_W=None,paper_R_arithmetic_W=None,
             native_quantity='W',meter=None,interval=None,all_inlets='unverified',clock='unverified',
             asset=None,attempt=None,exclusive='unverified',installed=None,active=None,
             other_jobs=None,mask=None,quality='未提供仪表误差及复位、缺口原流',family=None,eligible_label=False)
    row.update(kw);labels.append(row)
def historical():
    jobs=key('history_jobs');raw=key('raw_jobs');prior=key('prior_runs')
    agg=key('prior_energy');hosts=groups(rows('audit/host_q.csv'),'run_id')
    qt=groups(rows('audit/quarter.csv'),'run_id');channels=groups(rows('audit/raw_channels.csv'),'run_id')
    assert jobs.keys()==raw.keys()==prior.keys()==agg.keys()==hosts.keys()==qt.keys()
    runs=[];split=[];machine=defaultdict(list)
    # A connected component is a conservative exclusion key, not a sample size.
    parent={k:k for k in jobs}
    def root(x):
        while parent[x]!=x:x=parent[x]
        return x
    for j,r in jobs.items():
        prev=prior[j];a=agg[j];p=raw[j];cfg=prev['configuration'];m=int(r['hosts'])
        h=sorted({z['host_alias']for z in hosts[j]})
        assert len(h)==m and p['state']==r['state']==prev['state']
        assert r['eligible_N']=='False' and not any((p['raw_J'],p['raw_Wh'],a['raw_J_group'],a['raw_Wh_group']))
        assert p['hosts_match'].lower()=='true' and r['host_set_equal'].lower()=='true'
        for hh in h:machine[hh].append(j)
        us=sum(int(z['GC_proxy_us'])for z in qt[j]);s=Q(us,10**6)
        assert us==int(p['valid_us'])
        g=Q(a['G_J_group'])/(m*s);c=Q(a['C_proxy_J_group'])/(m*s)
        assert abs(g+c-Q(a['GC_proxy_W_per_node']))<Q('1e-6')
        pack=dict(run_id=j,configuration=cfg,m=m,hosts='|'.join(h),terminal=r['state'],start_utc=r['scheduler_start_utc'],
                  end_utc=r['scheduler_end_utc'],valid_s=s,missing_s=Q(int(p['span_us'])-us,10**6),
                  observed_node_h=m*s/3600,G_W_per_node=g,Cp_W_per_node=c,K_W_per_node=g+c,
                  group_known_kWh=(g+c)*m*s/3600000,qual_q=prev['job_q'],qual_h=prev['job_h'],eligible=False)
        runs.append(pack)
        exhibit('NR312',j,cfg,'GCp共同段，按组除同时节点数的分项均值','缺全部交流进线、有效资产和独占、采集时标确认与重试键。按已匹配主记录保留',
          window_s=Q(int(p['span_us']),10**6),valid_s=s,eligible_for='K_only',G_W=g,Cp_W=c,native_quantity='mW|uJ|us',
          meter='四卡 NVML 加 RAPL 顶层0+2，302仅给调度',interval='逐通道见 audit/raw_channels.csv',
          asset='|'.join(h),attempt=r['attempt']+'/302 unreported',installed=4*m,active=4*m,
          clock='MDT 假设，起讫偏移见 audit/raw_jobs.csv',other_jobs='调度相交 '+r['other_jobs_positive_intersection']+'，独占未证',
          mask='audit/quarter.csv#'+j,quality='长断点及回落不跨接，缺口不补。误差未标定',family='Vercellino-312|Clark-302')
    for j,z in enumerate(runs):
        for a in runs[:j]:
            if z['start_utc']==a['start_utc'] or set(z['hosts'].split('|'))&set(a['hosts'].split('|')):
                parent[root(z['run_id'])]=root(a['run_id'])
    for z in runs:
        if z['configuration']=='SD-01':parent[root(z['run_id'])]=root('N10742933')
    for z in runs:
        j=z['run_id']
        prev=[a for a in runs if a['end_utc']<z['start_utc']]
        split.append(dict(run_id=j,source_family='NLR312|OEDI8651',platform='Kestrel',configuration=z['configuration'],
         attempt='a1/重试未知',asset_keys=z['hosts'],start=z['start_utc'],end=z['end_utc'],
         overlap_group=root(j),strict_block='Kestrel_Sep2025',ended_before=len(prev),
         ended_disjoint=sum(not set(v['hosts'].split('|'))&set(z['hosts'].split('|')) for v in prev),
         verified_readable=0,n_fit=0,n_eval=0,split='暴露历史。可读时刻、资产期和交流目标不全，禁止同批相邻窗切分'))
    splits.extend(split)
    save('results/runs.csv',runs)
    grouped=groups(runs,'configuration');kstats=[]
    f={r['configuration']:r for r in rows('results/frozen.csv')}
    for cfg,t in sorted(grouped.items()):
        v=f[cfg]
        for target in ['G','Cp','K']:
            z=[a[target+'_W_per_node']for a in t];w=[a['observed_node_h']for a in t]
            x=Q(v[target+'_W']);dd=[x-h for h in z]
            kstats.append(dict(configuration=cfg,target=target,**dist(z),coded_hosts=len(set(h for a in t for h in a['hosts'].split('|'))),
             node_h=sum(w),weighted_W=wavg(z,w),frozen_W=x,diagnostic_mae_W=avg(map(abs,dd)),
             diagnostic_bias_W=avg(dd),diagnostic_mape_pct=avg(abs(a/b)*100 for a,b in zip(dd,z)),q=sum(int(a['qual_q'])for a in t),
             complete=sum(a['terminal']=='COMPLETED' for a in t),scope='含尾共同支持，已暴露的分项值，不是整机或事前验证'))
    save('results/profile_stats.csv',kstats)
    # Within-code comparisons for all matching hosts, only between fresh run keys.
    member=[]
    for h,rr in groups(rows('audit/host_q.csv'),'host_alias').items():
        for j,t in groups(rr,'run_id').items():
            ss=[Q(x['GC_proxy_us']) for x in t]
            member.append(dict(host=h,run_id=j,configuration=prior[j]['configuration'],s=sum(ss)/10**6,
                G=wavg([Q(x['G_W'])for x in t],ss),Cp=wavg([Q(x['C_proxy_W'])for x in t],ss)))
    contrasts=[]
    for a,b in combinations(member,2):
        if a['run_id']==b['run_id']:continue
        samehost=a['host']==b['host'];samecfg=a['configuration']==b['configuration']
        t1,n1=a['configuration'].split('-');t2,n2=b['configuration'].split('-')
        if samehost and t1!=t2 and n1==n2:k='same_code_change_workload'
        elif samehost and t1==t2 and n1!=n2:k='same_code_change_scale'
        elif not samehost and samecfg:k='same_profile_other_code'
        else:continue
        if (a['configuration'],a['run_id'])>(b['configuration'],b['run_id']):a0,b0=b,a
        else:a0,b0=a,b
        dg=b0['G']-a0['G'];dc=b0['Cp']-a0['Cp']
        contrasts.append(dict(contrast=k,a=a0['run_id'],b=b0['run_id'],cfg_a=a0['configuration'],cfg_b=b0['configuration'],
             code_a=a0['host'],code_b=b0['host'],delta_G=dg,delta_Cp=dc,delta_K=dg+dc))
    save('results/host_contrasts.csv',contrasts)
    out=[]
    for dim in ['same_code_change_workload','same_code_change_scale','same_profile_other_code','change_active_per_host']:
        subset=[p for p in contrasts if p['contrast']==dim]
        out.append(dict(contrast=dim,pairs=len(subset),unique_runs=len({p[j]for j in ['a','b']for p in subset}),
           unique_codes=len({p[j]for j in ['code_a','code_b']for p in subset}),
           median_abs_dK_W=quant([abs(p['delta_K'])for p in subset],.5)if subset else None,
           B_pairs=0,Rp_pairs=0,reason='同机代码仅作配对线索，组合重用且时段不同。资产、部署及环境控制不全'if subset else '无匹配项，四卡均工作，跨主机不替代占卡对照'))
    save('results/contrasts.csv',out)

def literature():
    paper=rows('audit/measured_paper.csv');tab=[]
    for r in paper:
        src=r['family'];n=Q(r['source_N_W']);g=sum(Q(v)for v in r['gpu_values_or_total'].split('|'));c=Q(r['source_C_W'])if r['source_C_W'] else None
        is_v=src=='VIN';t=r['condition']
        reason='WT310E、RAPL 与 NVML 同设10 Hz，完整支路、封装与有效区间未证'if is_v else 'IPMI 20 s 物理进线与 GPU 共同掩码未证，无 CPU'
        exhibit(src,r['host']+'_'+t,r['group'],'table',reason,paper_N_W=n,paper_G_W=g,paper_C_W=c,paper_gap_W=n-g,
            paper_R_arithmetic_W=None if c is None else n-g-c,window_s=r['nominal_s'],eligible_for='table_only',
            meter='WT310E|NVML|RAPL'if is_v else 'IPMI|GPU telemetry',interval='0.1 s'if is_v else 'IPMI 20 s',
            family='Koszczal-VIN-N03'if is_v else 'Latif-Cooling-ISCA-H100',asset=r['host'],
            installed=r['installed_cards'],active=r['active_cards'],other_jobs=r['extra_processes'])
        tab.append(dict(source_id=src,host=r['host'],condition=t,active=r['active_cards'],group=r['group'],reported_N=n,reported_G=g,
                table_B=n-g,table_R=None if c is None else n-g-c,usable=False))
    save('results/table_recheck.csv',tab)
    # Derive a same-table contrast, not an attribution of cooling.
    differences=[]
    for t,u in groups([r for r in tab if r['source_id']=='S02'],'condition').items():
        a,b=sorted(u,key=lambda v:v['host'],reverse=True);assert a['host']=='CML'and b['host']=='CMA'
        differences.append(dict(pair=t,contrast='CMA-CML',delta_N=b['reported_N']-a['reported_N'],delta_G=b['reported_G']-a['reported_G'],
            delta_B=b['table_B']-a['table_B'],unit='W',issue='同时换机、CPU 和散热，分项域未闭合'))
    save('results/paired_table.csv',differences)
    # SR670 averages and rounded energies. No claim that 1-s logging means fresh 1-s AC observations.
    hd=[];lo=[];bygroup=[]
    for row in rows('audit/sr670.csv'):
        t=Q(row['minute']);e=Q(row['AC_kWh']);g=Q(row['G_kWh'])
        dn=e*60000/t;dg=g*60000/t;db=dn-dg
        arm=row['group'];key=row['setting'];nodes=int(row['nodes'])
        low=(e-g-Q('.01'))*60000/(t+Q('.5'));high=(e-g+Q('.01'))*60000/(t-Q('.5'))
        obs=dict(setting=key,source_table=row['table'],group=arm,nodes=nodes,minutes=t,AC_kWh=e,G_kWh=g,
          AC_eq_W=dn,G_eq_W=dg,gap_kWh=e-g,gap_W=db,rounding_lo_W=low,rounding_hi_W=high,
          included=not row['duplicate_of'] and nodes==1,duplicate_of=row['duplicate_of'],use='单机工况表'if nodes==1 else '整组，禁止除台数')
        hd.append(obs)
        if row['duplicate_of']:continue
        exhibit('HD',key,'SR670 '+arm,'paper_energy_interval','30秒滚动电源均值与卡采样端点、缺测及备用路映射未证。仅报告能量对应区间',
              paper_N_W=dn,paper_G_W=dg,paper_gap_W=db,eligible_for='group_table_only' if nodes>1 else 'energy_table_only',
              native_quantity='kWh, min',window_s=t*60,meter='PSU AC/DC via BMC + nvidia-smi',interval='1s, AC 30s moving',
              family='Hodak2019',asset='SR670×'+str(nodes),installed=4*nodes,active=4*nodes)
    save('results/external_intervals.csv',hd)
    exhibit('HD','default_mean','SR670 full training','table_power',
        '同表全程均值。CPU 另见表2，封装域未证。与能量法为同次对照',window_s=16920,paper_N_W=1331,paper_G_W=862,
        paper_C_W=183,paper_gap_W=469,paper_R_arithmetic_W=286,eligible_for='table_only',
        meter='PSU AC input + nvidia-smi + turbostat',interval='1s, AC 30s moving',installed=4,active=4,asset='SR670',family='Hodak2019')
    checks=[]
    for name,w,ek,source in [('AC',1331,'6.27','T1'),('GPU',862,'4.06','T1'),('DC',1231,'5.71','T1'),
                             ('DC',1231,'5.83','T1+text'),('DC',1211,'5.71','T2+T1'),('DC',1211,'5.83','T2+text')]:
        ek=Q(ek);pred=w*Q(282)/60000;dev=pred-ek
        low=(w-Q('.5'))*Q('281.5')/60000;high=(w+Q('.5'))*Q('282.5')/60000
        checks.append(dict(quantity=name,source=source,published_W=w,published_kWh=ek,implied_kWh=pred,diff_kWh=dev,
             round_min=low,round_max=high,intersects=low<=ek+Q('.005')and high>=ek-Q('.005'),note='分钟与W均假设就近到1，kWh到0.01。非仪表公差'))
    save('results/paper_conflicts.csv',checks)
    single=[z for z in hd if z['included']];assert len(single)==20
    # Do not count reprints. Do not fit M1. Single-family condition deletion has no independent degrees of freedom.
    for name,cells in [('unique_single',single)]+list(groups(single,'group').items()):
        b=[x['gap_W']for x in cells];t=[x['minutes']for x in cells];m=avg(b)
        bygroup.append(dict(arm=name,**dist(b),minutes=sum(t),weighted_W=wavg(b,t),n_eval=0,independent_hosts=None,
                            equivalent_dc_gap_W=None,scope='按工况格，不等于作业分布或在运先验'))
    save('results/external_stats.csv',bygroup)
    for z in single:
        train=[a for a in single if a['setting']!=z['setting']]
        for kind,group in [('other_settings',train),('other_arms',[a for a in train if a['group']!=z['group']])]:
            for rule in ['mean','median','duration']:
                b=[a['gap_W']for a in group]
                guess={'mean':avg(b),'median':quant(b,.5),'duration':wavg(b,[a['minutes']for a in group])}[rule]
                err=guess-z['gap_W']
                lo.append(dict(omitted=z['setting'],block=kind,rule=rule,n_ref=len(b),estimate_W=guess,
                 table_W=z['gap_W'],difference_W=err,share_reported_AC_pct=100*abs(err)/z['AC_eq_W'],
                 delta_kWh=err*z['minutes']/60000,scope='原机表内删格压力，不是独立误差'))
    save('results/external_diagnostic.csv',lo)
    save('results/external_sensitivity.csv',[dict(block=block,rule=rule,n=len(vals),mean_abs_W=avg(abs(v['difference_W'])for v in vals),
             mean_difference_W=avg(v['difference_W']for v in vals),max_abs_W=max(abs(v['difference_W'])for v in vals),
             mean_abs_share_N_pct=avg(v['share_reported_AC_pct'] for v in vals),n_eval=0)
             for block,sub in groups(lo,'block').items() for rule,vals in groups(sub,'rule').items()])
    pairs=[]
    for r in rows('audit/titan.csv'):
        key=r['combination'];w=Q(r['wall_1_1_W'])
        v=[Q(r[k])for k in ['workload1_G_W','workload2_G_W']if r[k]]
        ref=sum(v)if v else None
        delta=w-ref if v else None
        note='表3是业务量，双业务分配到两张不同卡及掩码均未证' if len(v)==2 else '只报一项，另一张卡功率未知' if v else '无全卡读数'
        pairs.append(dict(combination=key,power_1_1=w,printed_gpu_items=len(v),item_sum_W=ref,unassigned_W=delta,
             max_minus_min_W=max(Q(r[k])for k in r if k.startswith('wall_'))-min(Q(r[k])for k in r if k.startswith('wall_')),
             B_W=None,reason=note+'。正文100/120秒冲突'))
        exhibit('KIM',key,r['workload_1']+'+'+r['workload_2'],'1:1 表格，未确认最终均值时段',note+'。正文100/120秒冲突',
                paper_N_W=w,eligible_for='reported_only',interval='1s',asset='2 Titan V',meter='wall meter+nvidia-smi',
                installed=2,family='Kim2026',other_jobs='两种混部业务',native_quantity='W')
    save('results/mixed_literature.csv',pairs)
    for src,desc,hw,why in [('HD','Hodak2019','SR670 4×V100','汇总表无逐作业时间和独立主机号，默认格重复'),
         ('KIM','Kim2026','2×Titan V','同机、混部与缺卡，时间窗矛盾'),('VIN','Koszczal-VIN-N03','4×RTX5000','重复工况仅报汇总'),
         ('S02','Latif-Cooling-ISCA-H100','CML/CMA 8×H100','与 ISCA 重合疑点，均未证独立资产域')]:
        splits.append(dict(run_id=src,source_family=desc,platform=hw,configuration='表格全组',strict_block=desc,
             n_fit=0,n_eval=0,split=why))
    from bouza import supplement
    supplement(exhibit,splits)
    save('results/labels.csv',labels);save('audit/split.csv',splits)
if __name__=='__main__':
    historical();literature()
    print('labels reviewed',len(labels),'eligible',sum(x['eligible_label']for x in labels))
