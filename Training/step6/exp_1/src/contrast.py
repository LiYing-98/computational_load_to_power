"""Level diagnostics on already exposed aggregated conditions. Never predictive labels."""
from plots import *
from statistics import mean,median
from collections import defaultdict
def papers():
    f=pd.read_csv(P/'audit/paper_columns.csv')
    f['G']=f.gpu_values_or_total.apply(lambda s:sum(map(float,str(s).split('|'))))
    f['B']=f.source_N_W-f.G;f['R']=f.B-f.source_C_W
    ref=pd.read_csv(Q/'results/papers/levels.csv')
    for r in f.itertuples():
        y=ref[(ref.host==r.host)&(ref.key==r.condition)].iloc[0]
        assert abs(y.G-r.G)<1.e-8 and abs(y.B-r.B)<1.e-8 and (pd.isna(y.R)and pd.isna(r.R) or abs(y.R-r.R)<1.e-8)
    out=[];pairs=[];allow=[]
    for r in f.itertuples():
        for pct in [1,3,5]:
            allow.append(dict(source_id=r.family,host=r.host,condition=r.condition,reported_N_W=r.source_N_W,tolerance_pct=pct,
                contribution_budget_W=r.source_N_W*pct/100,adverse_30_10_remaining_W=r.source_N_W*pct/100-40,grade='scenario on reported mean'))
    table('results/paper_allowances.csv',allow)
    for fam,ff in f[f.group!='idle'].groupby('family'):
        for key in ['B','R']if fam=='VIN'else['B']:
            for r in ff.itertuples():
                act=r.active_cards;host=r.host;biz=r.group
                if fam=='VIN':
                    # Pair all records at the tested active count when holding out that count.
                    alt=ff[ff.active_cards!=act];one=ff[ff.condition!=r.condition]
                    levels=[('hold_card_pair','common',alt),('hold_card_pair','business',alt[alt.group==biz]),('hold_one','common',one),('hold_one','business',one[one.group==biz]),('hold_one','cards',one[one.active_cards==act])]
                    # Do not use a C built from an active measurement as a predictor.
                    idle=f.loc[f.group=='idle',key].item()
                else:
                    alt=ff[ff.condition!=r.condition]
                    levels=[('hold_task_pair','common',alt),('hold_task_pair','business',alt[alt.group==biz]),('hold_task_pair','machine',alt[alt.host==host]),('hold_task_pair','machine_business',alt[(alt.host==host)&(alt.group==biz)])]
                    idle=None
                for split,info,z in levels:
                    assert len(z)>0 and r.Index not in z.index
                    for method in ['mean','median','nominal_seconds']:
                        y=z[key].to_numpy()
                        pred={'mean':float(y.mean()),'median':float(np.median(y)),'nominal_seconds':float(np.average(y,weights=z.nominal_s))}[method]
                        base=dict(source_id=fam,quantity=key,split=split,information=info,estimator=method,host=host,business=biz,key=r.condition,active=act,
                           donor_rows=len(z),donor_hosts=z.host.nunique(),donors='|'.join(t.host+'@'+t.condition for t in z.itertuples()),reported_N_W=r.source_N_W,nominal_s=r.nominal_s,independent=False)
                        truth=getattr(r,key);err=pred-truth
                        if idle is not None:
                            assert abs(pred-(idle+{'mean':float(np.mean(y-idle)),'median':float(np.median(y-idle)),'nominal_seconds':float(np.average(y-idle,weights=z.nominal_s))}[method]))<1.e-9
                        out.append(dict(**base,held_value_W=truth,A_W=pred,error_W=err,abs_W=abs(err),pct_N=abs(err)*100/r.source_N_W,nominal_error_kWh=err*r.nominal_s/3.6e6,
                                 C_idle_only_W=idle,C_increment_reexpressed_W=pred-idle if idle is not None else None))
            for k,v in ff.groupby('active_cards'if fam=='VIN'else'condition'):
                u,w=(v[v.group=='Xception'].iloc[0],v[v.group!='Xception'].iloc[0])if fam=='VIN' else (v[v.host=='CML'].iloc[0],v[v.host=='CMA'].iloc[0])
                pairs.append(dict(source=fam,pair=k,quantity=key,reference='plain'if fam=='VIN'else'CML',contrast='mixed'if fam=='VIN'else'CMA',
                    base_W=u[key],other_W=w[key],difference_W=w[key]-u[key],N_shift_W=w.source_N_W-u.source_N_W,
                    interpretation='joint change incl workload/CPU or hardware; no intervention'))
    t=pd.DataFrame(out);put(t,'results/paper_deletions.csv');table('results/paper_pairs.csv',pairs)
    ag=[]
    for ks,v in t.groupby(['source_id','quantity','split','information','estimator']):
        base=t[(t.source_id==ks[0])&(t.quantity==ks[1])&(t.split==ks[2])&(t.estimator==ks[4])&(t.information=='common')]
        assert len(v)==len(base) and list(zip(v.host,v.key))==list(zip(base.host,base.key))
        diff=v.abs_W.to_numpy()-base.abs_W.to_numpy()
        ag.append(dict(source_id=ks[0],quantity=ks[1],split=ks[2],information=ks[3],estimator=ks[4],test_cells=len(v),donor_min=v.donor_rows.min(),
             cell_abs_mean_W=v.abs_W.mean(),cell_mean_error_W=v.error_W.mean(),worst_cell_W=v.abs_W.max(),mean_abs_pct_reported_N=v.pct_N.mean(),
             within1=(v.pct_N<=1).sum(),within3=(v.pct_N<=3).sum(),within5=(v.pct_N<=5).sum(),mean_abs_nominal_kWh=v.nominal_error_kWh.abs().mean(),
             change_vs_same_rule_common_W=diff.mean(),improved=(diff<-1e-7).sum(),worsened=(diff>1e-7).sum(),eligible=False))
    t0=pd.DataFrame(ag);put(t0,'results/paper_summary.csv')
    print(t0[(t0.estimator=='mean')&(t0.split!='hold_one')][['quantity','split','information','cell_abs_mean_W','mean_abs_pct_reported_N','worst_cell_W','improved','worsened']].round(2).to_string(index=False))
    ix=[]
    for k,g in t[t.information.isin(['business','machine_business'])].groupby(['source_id','quantity','split','information','estimator','host','business']):
        ix.append(dict(source=k[0],quantity=k[1],split=k[2],information=k[3],estimator=k[4],host=k[5],business=k[6],cases=len(g),abs_W=g.abs_W.mean(),bias_W=g.error_W.mean(),worst_W=g.abs_W.max(),pct_N=g.pct_N.mean()))
    table('results/condition_groups.csv',ix)
    # Published whole-run summaries have no time-resolved samples, repeated runs, or evaluation timestamps.
    levels=[]
    for ks,u in f[f.group!='idle'].groupby(['family','host','group']):
        for key in ['B','R']if ks[0]=='VIN'else['B']:
            levels.append(dict(source_id=ks[0],host=ks[1],state=ks[2],target=key,rows=len(u),installed_cards=u.installed_cards.iloc[0],active='|'.join(map(str,sorted(u.active_cards.unique()))),
                     mean_W=u[key].mean(),median_W=u[key].median(),nominal_seconds_weighted_W=np.average(u[key],weights=u.nominal_s),low_reported_W=u[key].min(),high_reported_W=u[key].max(),
                     independent_jobs_verified=0,nominal_seconds=u.nominal_s.sum(),usable_as_default=False))
    table('results/condition_levels.csv',levels)
def exposure():
    groups=rows(F/'Training/step5/audit/groups.csv')
    # Do not let a transitive physical alias or repeated configuration bypass blocking.
    axes=[];splt=[]
    for u in groups:
        h=set(u['host_set'].split('|'))
        prior=[x for x in groups if x['end_local']<=u['start_local']]
        same=[x for x in prior if x['config_id']==u['config_id']]
        distinct=[x for x in same if not h.intersection(x['host_set'].split('|'))]
        axes.append(dict(run_id=u['run_id'],configuration=u['config_id'],end_precedes_start_local=len(prior),
            same_configuration=len(same),also_disjoint_codes=len(distinct),read_time_verified=sum(bool(x['readable_at'])for x in distinct),
            confirmed_independent_hardware=0,qualified_donors=0,reason='no N; original clock/read time, lineage and asset epochs unresolved'))
    table('audit/historical_cutoffs.csv',axes)
    for desc,by in [('time','whole run before target and available at origin'),('machine','different assets after lineage and time block'),('business','unseen training type after machine and time block'),('platform','unseen hardware after earlier screens')]:
        for pop,m,why in [('Kestrel',46,'no N or energy; readable times absent'),('Eagle',15832,'two clock hypotheses; all reviewed records; no independent feed calibration'),('papers_active',22,'cells only, no run-level meter streams or chronology')]:
            splt.append(dict(order=desc,population=pop,total_units=m,rule=by,eligible=0,excluded=m,why=why,prior_exposure=True))
    table('audit/holdouts.csv',splt)
def same_support():
    r=pd.read_csv(O/'results/runs.csv');en=pd.read_csv(O/'results/energy.csv')
    q=pd.read_csv(O/'results/quarter.csv');h=pd.read_csv(O/'results/hours.csv')
    gpu={(u['business'],int(u['cards'])):u for u in rows(F/'Training/step4/revision/registry/parameters.csv') if u['tier']=='B1' and u['gpu']=='H100' and u['model_id']=='F' and u['registry_id'].startswith('S01_')}
    cpu={u['business']:u for u in rows(F/'Training/step5/revision/registry/applicability.csv') if u['model']=='C1'and u['platform']=='Kestrel_EPYC9554x2_H100x4'}
    fixed=[];trial=[]
    for u in r.itertuples():
        biz=u.group_id.split('_')[1];gm=gpu[biz,4*u.nodes];cm=cpu[biz]
        frozen=4*float(gm['value'])+float(cm['value'])
        value=en[en.run_id==u.run_id].GC_proxy_W_per_node.item()
        qb=q[(q.run_id==u.run_id)&(q.status=='candidate')];h4=h[h.run_id==u.run_id]
        fixed.append(dict(run_id=u.run_id,configuration=u.configuration,scope=u.group_id,terminal=u.state,hosts=u.nodes,gpu_ref=gm['registry_id'],cpu_ref=cm['params_id'],frozen_W=frozen,
              joint_run_W=value,job_q=len(qb),q_min_W=None if qb.empty else qb.measured_parts_W_per_node.min(),q_max_W=None if qb.empty else qb.measured_parts_W_per_node.max(),job_h=len(h4),
              h_min_W=None if h4.empty else h4.parts_W_per_node.min(),h_max_W=None if h4.empty else h4.parts_W_per_node.max(),
              descriptive_shift_W=frozen-value,shift_if_equal_support_group_kWh=(frozen-value)*u.nodes*u.valid_all_s/3.6e6,eligibility=False))
        if u.group_id=='single_SD':
            for step,v in [('joint', [value]),('q',qb.measured_parts_W_per_node.tolist()),('h',h4.parts_W_per_node.tolist())]:
                for i,y in enumerate(v):
                    trial.append(dict(run_id=u.run_id,scale=step,idx=i,observed_GC_proxy_W=y,hypothetical_per_host_budget_W=3000,hypothetical_R_limit_W=3000-y,
                        frozen_R_limit_W=3000-frozen,shift_W=frozen-y,grade='same history sensitivity, not predictive'))
    table('results/known_comparison.csv',fixed);table('results/known_thresholds.csv',trial)
    t=pd.DataFrame(fixed).merge(r[['run_id','valid_all_s']],on='run_id')
    agg=[]
    for k,z in t.groupby('configuration'):
        agg.append(dict(configuration=k,n=len(z),complete=(z.terminal=='COMPLETED').sum(),hosts_per_job=z.hosts.iloc[0],
              frozen_W=z.frozen_W.iloc[0],run_equal_mean_W=z.joint_run_W.mean(),run_median_W=z.joint_run_W.median(),
              node_second_weighted_W=np.average(z.joint_run_W,weights=z.valid_all_s*z.hosts),n_q=z.job_q.sum(),n_h=z.job_h.sum(),
              q_min_W=z.q_min_W.min(),q_max_W=z.q_max_W.max(),observed_run_min_W=z.joint_run_W.min(),observed_run_max_W=z.joint_run_W.max(),
              trained_residual_labels=0,context='observed G+Cproxy only; configuration-level summaries'))
    table('results/known_groups.csv',agg)
    print(pd.DataFrame(trial).groupby('scale').hypothetical_R_limit_W.agg(['min','max']).round(3))
if __name__=='__main__':papers();exposure();same_support()
