"""Score only after inspecting figures. All signed errors use prediction minus observation."""
from math import fsum
from statistics import mean
from hist_lock import paths,rows,keyed,by,save,ids
from hist_replay import T,U

def verdict(d):return 'tie' if abs(d)<=1e-9 else 'win' if d<0 else 'loss'
def job(v,scale,cut):
    v=sorted(v,key=lambda r:int(r['start_us']))
    head=v[0];n=int(head['nodes']);dur=sum(int(r['valid_us']) for r in v)
    def wm(fn):return fsum(int(r['valid_us'])*fn(r) for r in v)/dur
    def bias(p):return wm(lambda r:float(r['error_'+p+'_W']))
    def mae(p):return wm(lambda r:abs(float(r['error_'+p+'_W'])))
    def peak(field):
        a=max(float(r[field]) for r in v)
        times=[int(r['start_us'])//U for r in v if a-float(r[field])<=1e-7]
        return a,times
    y,yt=peak('observed_K_W');yp,ypt=peak('predicted_K_W');ek=bias('K')
    sign=fsum(float(r['error_group_kWh']) for r in v)
    mag=fsum(abs(float(r['error_group_kWh'])) for r in v)
    assert abs(sign-ek*n*dur/3.6e12)<1e-8
    phase=wm(lambda r:abs(float(r['error_K_W'])-ek)) if len(v)>1 else ''
    return dict(run_id=head['run_id'],configuration=head['configuration'],cohort=head['cohort'],branch=head['branch'],
       scale_s=scale,subset=cut,nodes=n,windows=len(v),valid_s=dur/U,mae_node_W=mae('K'),bias_node_W=ek,
       mae_group_kW=mae('K')*n/1000,bias_group_kW=ek*n/1000,group_signed_kWh=sign,sum_abs_window_kWh=mag,
       abs_job_kWh=abs(sign),observed_group_kWh=wm(lambda r:float(r['observed_K_W']))*n*dur/3.6e12,
       predicted_group_kWh=wm(lambda r:float(r['predicted_K_W']))*n*dur/3.6e12,
       mape_pct=100*wm(lambda r:float(r['abs_relative_error'])) if all(r['abs_relative_error'] for r in v) else '',
       mae_G_W=mae('G'),mae_Cp_W=mae('Cp'),bias_G_W=bias('G'),bias_Cp_W=bias('Cp'),
       demeaned_mae_W=phase,observed_peak_W=y,predicted_peak_W=yp,peak_error_W=yp-y,
       peak_under_group_kW=max(0,y-yp)*n/1000,observed_peak_at_s='|'.join(map(str,yt)),
       predicted_peak_at_s='|'.join(map(str,ypt)),first_peak_shift_s=ypt[0]-yt[0] if len(v)>1 else '',
       unique_peak_shift_s=ypt[0]-yt[0] if len(yt)==len(ypt)==1 and len(v)>1 else '',
       same_windows=sum(r['signed_alignment']=='same' for r in v),
       opposing_windows=sum(r['signed_alignment']=='opposite' for r in v),
       cancellation_W=mae('G')+mae('Cp')-mae('K'),
       fallback_s=fsum(float(r['fallback_s']) for r in v),fallback_windows=sum(float(r['fallback_s'])>0 for r in v),
       representative=head['representative'])
def avg(v,k):
    a=[t[k] for t in v if t[k]!='']
    return mean(a) if a else ''
def summary(v,name,cfg,b,scale,cut):
    worst=max(v,key=lambda t:t['mae_node_W']) if v else {}
    def total(k):return fsum(t[k] for t in v) if v else ''
    def wins(s):return sum(t['vs_F']==s for t in v)
    return dict(cohort=name,configuration=cfg,branch=b,scale_s=scale,weighting='job_equal',jobs=len(v),
        windows=sum(r['windows'] for r in v),valid_s=total('valid_s'),mae_node_W=avg(v,'mae_node_W'),bias_node_W=avg(v,'bias_node_W'),
        mae_group_kW=avg(v,'mae_group_kW'),group_signed_kWh=total('group_signed_kWh'),sum_abs_window_kWh=total('sum_abs_window_kWh'),
        wins=wins('win'),ties=wins('tie'),losses=wins('loss'),worst_run=worst.get('run_id',''),
        scope='observed_intersection' if v else 'no_eligible_job_in_stratum',subset=cut,
        worst_mae_node_W=worst.get('mae_node_W',''),bias_group_kW=avg(v,'bias_group_kW'),
        sum_abs_job_kWh=total('abs_job_kWh'),observed_group_kWh=total('observed_group_kWh'),predicted_group_kWh=total('predicted_group_kWh'),
        mape_pct=avg(v,'mape_pct'),mae_G_W=avg(v,'mae_G_W'),mae_Cp_W=avg(v,'mae_Cp_W'),bias_G_W=avg(v,'bias_G_W'),
        bias_Cp_W=avg(v,'bias_Cp_W'),demeaned_mae_W=avg(v,'demeaned_mae_W'),shape_jobs=sum(r['windows']>1 for r in v),
        same_windows=sum(r['same_windows'] for r in v),opposing_windows=sum(r['opposing_windows'] for r in v),
        cancellation_W=avg(v,'cancellation_W'),peak_bias_W=avg(v,'peak_error_W'),under_peak_jobs=sum(r['peak_error_W']<0 for r in v),
        max_peak_under_group_kW=max((r['peak_under_group_kW'] for r in v),default=''),peak_unique_jobs=sum(r['unique_peak_shift_s']!='' for r in v),
        unique_peak_shift_s=avg(v,'unique_peak_shift_s'),fallback_jobs=sum(r['fallback_s']>0 for r in v),
        fallback_windows=sum(r['fallback_windows'] for r in v),fallback_s=total('fallback_s'))
def pattern(R):
    out=[]
    for i,obs in by(rows(R/'hist_observations.csv',configuration='SD-02',status='candidate'),'run_id').items():
        v=[float(t['K_W']) for t in obs]
        lows=[j for j in range(1,len(v)-1) if v[j-1]>v[j]<v[j+1]]
        hi=[j for j in range(1,len(v)-1) if v[j-1]<v[j]>v[j+1]]
        ds=[int(t['valid_us']) for t in obs]
        def levels(index):return sum(v[j]*ds[j] for j in index)/sum(ds[j] for j in index) if index else ''
        def combine(nums):return '|'.join(str(j*15) for j in nums)
        out.append(dict(run_id=i,windows=len(v),startup_K_W=v[0],body_K_W=levels(range(1,len(v))),
                  interior_low_starts_min=combine(lows),interior_peak_starts_min=combine(hi),
                  spacing_min=combine([b-a for a,b in zip(lows,lows[1:])]),
                  low_K_W=levels(lows),peak_K_W=levels(hi),low_marked_window_share=len(lows)/len(v),
                  peak_marked_window_share=len(hi)/len(v),marked_low_valid_s=sum(ds[j] for j in lows)/U,
                  marked_peak_valid_s=sum(ds[j] for j in hi)/U,
                  unit='relative_900s_local_extrema_only_not_state_durations'))
    save(R/'hist_sd02_pattern.csv',out)
def score(D):
    R=D/'results';A=D/'audit'
    assert all((D/'figures'/('hist_'+n+'.png')).is_file() for n in ('lora','sd02','sd02_pattern','sd08','scatter'))
    pattern(R)
    folds=keyed(rows(A/'hist_folds.csv'),'run_id','method')
    allq=list(rows(R/'windows.csv'))
    noextra={v['run_id'] for v in allq if float(v['fallback_s'])}
    coverage=list(rows(R/'coverage.csv'))
    configs=sorted(set(v['configuration'] for v in coverage))
    request=[]
    for (key,scale),val in sorted(by(coverage,'requested','scale_s').items()):
        for cfg in ['ALL','SD','LoRA']+configs:
            vv=[v for v in val if cfg=='ALL' or v['configuration']==cfg or v['configuration'].split('-')[0]==cfg]
            if not vv:continue
            request.append(dict(requested=key,configuration=cfg,scale_s=scale,all_jobs=len(vv),
                direct=sum(v['status']=='direct' for v in vv),service_fallback_excluded=sum(v['status']=='fallback_excluded' for v in vv),
                abstain=sum(v['status']=='abstain' for v in vv),cpu_component_fallback=sum(v['cpu_history_status']=='fallback' for v in vv),
                cpu_component_unknown=sum(v['cpu_history_status']=='unknown' for v in vv),jobs_with_windows=sum(int(v['eligible']) for v in vv),
                requested_windows=sum(int(v['requested_windows']) for v in vv),eligible_windows=sum(int(v['eligible_windows']) for v in vv),
                template_fallback_s=fsum(float(v['template_fallback_valid_s']) for v in vv)))
    save(R/'hist_requests.csv',request)
    jrows=[];scores=[];pairs=[];sens=[];cases=[]
    for scale,windows in ((900,allq),(3600,list(rows(R/'hist_hours.csv')))):
        for cut in ['full','no_extra_fallback']+(['first','later'] if scale==900 else []):
            vs=[v for v in windows if cut=='full' or cut=='no_extra_fallback' and v['run_id'] not in noextra or
                cut=='first' and int(v['start_us'])==0 or cut=='later' and int(v['start_us'])>0]
            jobs={k:job(v,scale,cut) for k,v in by(vs,'run_id','branch').items()}
            for (i,br),t in jobs.items():
                ref=jobs[i,'F+C1'];t['delta_vs_F_W']=t['mae_node_W']-ref['mae_node_W'];t['vs_F']=verdict(t['delta_vs_F_W'])
                jrows.append(t)
            for name in ['all','completed','cancelled']:
                for cfg in ['ALL','SD','LoRA']+configs:
                    business=cfg.split('-')[0]
                    brs=['F+C1']+({'SD':['matched+C1','blocks+C1'],'LoRA':['H+C1','S+C1','S+C3B300']}.get(business,[]))
                    for br in brs:
                        v=[t for (i,m),t in jobs.items() if m==br and (cfg=='ALL' or t['configuration']==cfg or
                           t['configuration'].split('-')[0]==cfg) and (name=='all' or t['cohort']==name)]
                        scores.append(summary(v,name,cfg,br,scale,cut))
                        if not v or br=='F+C1':continue
                        opponents=['F+C1']+{'blocks+C1':['matched+C1'],'S+C1':['H+C1'],'S+C3B300':['S+C1']}.get(br,[])
                        for other in opponents:
                            def compare(va,mode='',excluded=''):
                                prev=[jobs[t['run_id'],other] for t in va]
                                assert all(a['valid_s']==p['valid_s'] and a['windows']==p['windows'] for a,p in zip(va,prev))
                                changes=[t['mae_node_W']-p['mae_node_W'] for t,p in zip(va,prev)]
                                def delta(k):return avg(va,k)-avg(prev,k) if va else ''
                                return dict(cohort=name,configuration=cfg,scale_s=scale,subset=cut,branch=br,reference=other,
                                 jobs=len(va),windows=sum(t['windows'] for t in va),delta_mae_W=delta('mae_node_W'),
                                 delta_G_mae_W=delta('mae_G_W'),delta_Cp_mae_W=delta('mae_Cp_W'),
                                 delta_sum_abs_window_kWh=fsum(t['sum_abs_window_kWh']-p['sum_abs_window_kWh'] for t,p in zip(va,prev)) if va else '',
                                 delta_sum_abs_job_kWh=fsum(t['abs_job_kWh']-p['abs_job_kWh'] for t,p in zip(va,prev)) if va else '',
                                 wins=sum(verdict(x)=='win' for x in changes),ties=sum(verdict(x)=='tie' for x in changes),
                                 losses=sum(verdict(x)=='loss' for x in changes),
                                 worst_delta_W=max(changes,default=''),worst_delta_run=va[changes.index(max(changes))]['run_id'] if va else '',
                                 exclusion=mode,excluded_id=excluded)
                            pairs.append(compare(v))
                            if scale==900 and cut in ('full','no_extra_fallback') and cfg in ('SD','LoRA') and name!='all':
                                for t in v:
                                    x=t['run_id']
                                    sens.append(compare([r for r in v if r['run_id']!=x],'remove_target',x))
                                for method,mode in [(br.split('+')[0],'remove_users_of_gpu_donor'),(br.split('+')[1],'remove_users_of_cpu_donor')]:
                                    used={t['run_id']:ids(folds[t['run_id'],method]['donors']) for t in v}
                                    for k in sorted(set().union(*used.values())):
                                        sens.append(compare([t for t in v if k not in used[t['run_id']]],mode,k))
                                for rep in sorted(set(t['representative'] for t in v if t['representative'])):
                                    sens.append(compare([t for t in v if t['representative']!=rep],'remove_representative_users',rep))
    for (b,br),v in by(({**w,'business':w['configuration'].split('-')[0]} for w in allq),'business','branch').items():
        for typ in ['same','opposite','min_abs_opposite']:
            vv=[r for r in v if r['signed_alignment']==('same' if typ=='same' else 'opposite')]
            if not vv:continue
            t=(min(vv,key=lambda r:abs(float(r['error_K_W']))) if typ=='min_abs_opposite' else
               max(vv,key=lambda r:abs(float(r['error_K_W']))) if typ=='same' else
               max(vv,key=lambda r:float(r['cancelled_abs_W'])))
            cases.append(dict(case=typ,**t))
    for file,data in [('scores',[t for t in scores if t['subset']=='full']),('hist_slices',[t for t in scores if t['subset']!='full']),
                      ('hist_jobs',jrows),('hist_pairs',pairs),('hist_sensitivity',sens),('hist_error_cases',cases)]:
        save(R/(file+'.csv'),data)
    print(len(jrows),'job scores;',len(pairs),'paired contrasts;',len(sens),'deletion diagnostics')
if __name__=='__main__':score(paths()[1])
