"""R03. Exact cuts in relative time. Durations are common valid seconds, not wall-clock occupancy."""
from base import *
sys.path.insert(0,str(B/'prototype'))
from supply import exact_supply
def wt(v,k):
    return sum(x[k]*x['s']for x in v)/sum(x['s']for x in v)
def energy(v,k):return sum(x[k]*x['s']for x in v)/3600000
def load():
    assert (O/'audit/first_plot.json').exists() and read(O/'audit/first_plot.json')['before_summary']
    raw=[r for r in get('quarter.csv')if r['group_id']=='single_SD']
    hours={(r['run_id'],int(r['i'])):r for r in get('hours.csv')if r['group_id']=='single_SD'}
    runs=sorted({r['run_id']for r in raw});assert len(runs)==5
    ALL=[];Q=[];H=[];mask=[]
    for rid in runs:
        rr=sorted((x for x in raw if x['run_id']==rid),key=lambda x:int(x['i']))
        q=[]
        for i,r in enumerate(rr):
            assert int(r['i'])==i and int(r['start_us'])==i*900000000
            assert int(r['GC_proxy_us'])+int(r['gap_us'])==int(r['nominal_us'])
            valid=int(r['nominal_us'])==900000000 and int(r['GC_proxy_us'])>=855000000
            assert valid==(r['status']=='candidate') and not r['N_W']
            g=D(r['G_W_per_node']);c=D(r['C_proxy_W_per_node']);s=D(r['GC_proxy_us'])/10**6
            assert close((g+c)*s/3600000,r['components_only_group_kWh'],'1e-12')
            v=dict(run_id=rid,scale='q',i=i,start_s=i*900,nominal_s=D(r['nominal_us'])/10**6,
                s=s,G_W=g,C_W=c,K_W=g+c,headroom_W=3000-g-c,mask=r['mask_sha256'],status=r['status'])
            ALL.append(v)
            if valid:q.append(v)
        assert [x['i']for x in q[:24]]==list(range(24))
        Q+=q
        for h in range(6):
            v=q[h*4:h*4+4];assert [x['i'] for x in v]==list(range(4*h,4*h+4))
            row=hours.pop((rid,h));s=sum(t['s']for t in v)
            g=wt(v,'G_W');c=wt(v,'C_W')
            assert D(row['start_s'])==3600*h and s==D(row['valid_s'])
            assert close(g+c,row['parts_W_per_node'],'1e-9')and close((g+c)*s/3600000,row['group_kWh'],'1e-10')
            stamps='|'.join(t['mask']for t in v)
            H.append(dict(run_id=rid,scale='h',i=h,start_s=h*3600,nominal_s=3600,s=s,G_W=g,C_W=c,K_W=g+c,headroom_W=3000-g-c,mask=stamps,status='candidate'))
            mask.append(dict(run_id=rid,h=h,quarters='|'.join(str(x['i'])for x in v),masks=stamps,
                valid_s=s,gap_s=3600-s,old_s=row['valid_s'],known_W=g+c,old_W=row['parts_W_per_node'],
                delta_W=g+c-D(row['parts_W_per_node']),known_kWh=(g+c)*s/3600000,delta_kWh=(g+c)*s/3600000-D(row['group_kWh']),
                note='四窗原号连续，各自按有效秒加权，缺口保留'))
    assert not hours and len(ALL)==140 and len(Q)==135 and len(H)==30
    write('results/observations.csv',ALL+H);write('results/hour_check.csv',mask)
    return runs,ALL,Q,H
def summarize(rows,name,tag,key):
    v=[x for x in rows if x['estimate_W']is not None]
    ok=[x for x in v if x['estimate_W']>3000];atmax=max(v,key=lambda x:x['estimate_W'])if v else None
    return dict(sample=name,mode=tag,scale=rows[0]['scale'],run_id=key,n=len(rows),valid=len(v),unknown=len(rows)-len(v),
        over=len(ok),within=len(v)-len(ok),common_s=sum(x['s']for x in rows),covered_s=sum(x['s']for x in v),over_window_s=sum(x['s']for x in ok),
        peak_W=atmax['estimate_W']if v else None,peak_run=atmax['run_id']if v else None,peak_i=atmax['i']if v else None,
        peak_start_s=atmax['start_s']if v else None,max_excess_W=max(0,atmax['estimate_W']-3000)if v else None,
        over_kWh=sum(x['s']*(x['estimate_W']-3000)for x in ok)/D(3600000)if v else None,
        conditional_kWh=energy(v,'estimate_W')if len(v)==len(rows)else None,covered_kWh=energy(v,'estimate_W')if v else None,
        known_kWh=energy(rows,'K_W'),max_K_W=max(x['K_W']for x in rows),min_headroom_W=min(x['headroom_W']for x in rows),
        executable_fixed_R_W=min(x['headroom_W']for x in rows).quantize(D('.01'),rounding=ROUND_FLOOR),
        windows_within_30000_same_load=min(int(30000//x['estimate_W'])for x in v)if len(v)==len(rows)else None,
        full_ac_kWh=None)
def errors(v,name,run,k):
    w=[k-x['K_W']for x in v]
    return dict(sample=name,scale=v[0]['scale'],run_id=run,n=len(v),ref_W=k,valid_s=sum(x['s']for x in v),
       observed_weighted_W=wt(v,'K_W'),weighted_signed_W=k-wt(v,'K_W'),min_err_W=min(w),max_err_W=max(w),
       MAE_W=sum(map(abs,w))/len(v),MAPE_pct=sum(abs(e)/x['K_W']for e,x in zip(w,v))*100/len(v),
       weighted_MAE_W=sum(abs(e)*x['s']for e,x in zip(w,v))/sum(x['s']for x in v),
       under_count=sum(z<0 for z in w),over_count=sum(z>0 for z in w),under_at_peak_W=max(0,max(x['K_W']for x in v)-k),
       abs_peak_error_W=abs(max(x['K_W']for x in v)-k),
       estimated_minus_observed_kWh=sum(e*x['s']for e,x in zip(w,v))/3600000,
       measured_node_W=None,basis='G 与 CPU 代理之和，历史已暴露')
def main():
    runs,allq,good,hour=load()
    jobs=countmap(get('jobs.csv'),'run_id');en=countmap(get('energy.csv'),'run_id')
    k=D(countmap(get('known_groups.csv'),'configuration')['SD-01']['frozen_W'])
    u0=D(countmap(get('psu.csv'),'case')['min_10']['other_dc_W'])
    q24=[x for x in good if x['i']<24];after=[x for x in q24 if x['i']>=4]
    windows=[];scales=[];byrun=[];err=[];extra=[];flat=[];decisions=[];nonlin=[];earlier={}
    for name,v in [('front6',q24),('front6',hour),('after1',[x for x in hour if x['i']>=1]),('after1',after),('all_candidates',good)]:
        sc=v[0]['scale'];profiles={u:[x for x in v if x['run_id']==u]for u in runs}
        means={r:(wt(lst,'G_W'),wt(lst,'C_W'))for r,lst in profiles.items()}
        for rid,s in [*profiles.items(),('ALL',v)]:err.append(errors(s,name,rid,k))
        modes=['R200','R210','R230','R240','R250','flat_C','flat_G','Delta_150','HPE_150','Delta_min','Delta6_150','HPE6_150']
        for mode in modes:
            series=[]
            for r in v:
                g,c=r['G_W'],r['C_W'];rid=r['run_id'];gm,cm=means[rid]
                eta12=eta54=l=x12=x54=note=u=fixed=covered=None
                if mode.startswith('R')or mode.startswith('flat'):
                    fixed=int(mode[1:])if mode.startswith('R')else 240
                    if mode=='flat_C':c=cm
                    if mode=='flat_G':g=gm
                    y=g+c+fixed
                else:
                    m,level=mode.split('_');u=u0 if level=='min'else D(level);a=2 if m.endswith('6')else 1
                    calc,_=exact_supply(m.rstrip('6'),g,c,u,a,2*a)
                    y=calc['AC_W'];l=calc['loss_W'];note='|'.join(calc['missing']);covered=calc['covered_AC_W']
                    x12,x54=[b['unit_dc_W']for b in calc['branches']]
                    eta12,eta54=[b['eta']for b in calc['branches']]
                z=dict(sample=name,mode=mode,run_id=rid,scale=sc,i=r['i'],start_s=r['start_s'],s=r['s'],
                    G_used_W=g,C_proxy_used_W=c,K_W=r['K_W'],headroom_W=r['headroom_W'],fixed_R_proxy_W=fixed,U_W=u,
                    unit12_dc_W=x12,unit54_dc_W=x54,eta12=eta12,eta54=eta54,loss_W=l,covered_AC_W=covered,estimate_W=y,missing=note,
                    deficit_W=max(0,y-3000)if y else None,over=y>3000 if y else None,energy_kWh=y*r['s']/3600000 if y else None,
                    observed_ac_W=None)
                series.append(z)
                if name=='front6':
                    windows.append(z)
                    if sc=='q':earlier[rid,mode,r['i']]=z
                    else:
                        prev=[earlier[rid,mode,i]for i in range(4*r['i'],4*r['i']+4)]
                        hit=[t for t in prev if t['estimate_W']is not None]
                        before=wt(prev,'estimate_W')if len(hit)==4 else None
                        diff=before-y if before and y else None
                        nonlin.append(dict(run_id=rid,mode=mode,hour=r['i'],s=r['s'],supported_q=len(hit),from_quarters_W=before,
                            from_hour_W=y,quarter_first_minus_hour_W=diff,delta_kWh=diff*r['s']/3600000 if diff is not None else None,
                            over_q_first=before>3000 if before else None,over_h_first=y>3000 if y else None))
                        if fixed is not None and not mode.startswith('flat'):assert abs(diff)<D('1e-45')
            summary=summarize(series,name,mode,'ALL');scales.append(summary)
            for rr in runs:
                part=[z for z in series if z['run_id']==rr];agg=summarize(part,name,mode,rr)
                byrun.append(agg)
                if mode.startswith('flat'):
                    diff=agg['conditional_kWh']-agg['known_kWh']-D(240)*agg['common_s']/3600000
                    assert abs(diff)<D('1e-45')
                    flat.append(dict(sample=name,mode=mode,scale=sc,run_id=rr,mean_G_W=means[rr][0],mean_C_proxy_W=means[rr][1],
                        energy_delta_kWh=diff,valid_s=agg['common_s'],over=agg['over'],peak_W=agg['peak_W']))
    # Give each relative quarter the run IDs of the exceedances. These are not simultaneous fleet readings.
    sync=[]
    for i in range(24):
        vs=[x for x in q24 if x['i']==i];hits=[x['run_id']for x in vs if x['K_W']+240>3000]
        sync.append(dict(i=i,start_s=i*900,runs=len(vs),over=len(hits),IDs='|'.join(hits),max_W=max(x['K_W']for x in vs)+240,min_W=min(x['K_W']for x in vs)+240))
    for r in runs:
        v=[x for x in allq if x['run_id']==r]
        assert close(wt(v,'K_W'),en[r]['GC_proxy_W_per_node'],'1e-8') and close(energy(v,'K_W'),en[r]['GC_proxy_kWh_group'],'1e-10')
        assert sum(x['s']for x in v)==D(en[r]['valid_s'])
        t=jobs[r];s=wt(v,'K_W')
        extra.append(dict(run_id=r,scheduled_utc=t['scheduler_start_utc'],component_anchor_local=t['stream_anchor_local'],
            valid_s=en[r]['valid_s'],full_intervals=sum(x['status']=='candidate'for x in v),tail_nominal_s=v[-1]['nominal_s'],
            tail_active_s=v[-1]['s'],tail_known_W=v[-1]['K_W'],full_K_W=s,ref_W=k,signed_W=k-s,abs_W=abs(k-s),
            under=k<s,known_kWh=energy(v,'K_W'),all_inlets=None,extrapolated_s=0))
    groups=defaultdict(list)
    for t in extra:groups[t['scheduled_utc']].append(datetime.datetime.fromisoformat(t['component_anchor_local']))
    save('results/relative_time.json',dict(all_five_over=sum(r['over']==len(runs)for r in sync),
       scheduled=[dict(utc=g,runs=len(s),component_start_spread_s=(max(s)-min(s)).total_seconds())for g,s in groups.items()]))
    # Budget diagnostics compare a frozen constant with same-mode window values, including both signs of the deployed-count error.
    for mode in ['R200','R210','R230','R240','R250','Delta_150','HPE_150','Delta_min']:
        g,c=(D(get('psu.csv')[0][x]) for x in ['G_dc_W','C_proxy_dc_W'])
        ref=k+int(mode[1:])if mode.startswith('R')else exact_supply(mode.split('_')[0],g,c,u0 if mode.endswith('min')else 150)[0]['AC_W']
        for v in [x for x in windows if x['mode']==mode]:
            p=v['estimate_W'];pr=int(30000//ref);ob=int(30000//p)if p else None
            decisions.append(dict(mode=mode,scale=v['scale'],run_id=v['run_id'],i=v['i'],s=v['s'],ref_W=ref,
               comparable_W=p,pred_minus_comparable_W=ref-p if p else None,abs_W=abs(ref-p)if p else None,under=ref<p if p else None,
               proposed=pr,conditional_max=ob,count_high=max(pr-ob,0)if p else None,count_low=max(ob-pr,0)if p else None,
               over_at_proposed_W=max(pr*p-30000,0)if p else None,over_at_ten_W=max(10*p-30000,0)if p else None))
    for key,data in [('windows',windows),('scales',scales),('per_run',byrun),('error',err),('full_span',extra),('relative_quarters',sync),
                 ('replacements',flat),('nonlinear',nonlin),('deployment_risk',decisions)]:
        write('results/'+key+'.csv',data)
    agg=[]
    for m in modes:
        vv=[x for x in nonlin if x['mode']==m];valid=[x for x in vv if x['delta_kWh']is not None]
        agg.append(dict(mode=m,total=len(vv),comparable=len(valid),from_quarters_valid=sum(x['from_quarters_W']is not None for x in vv),
             from_hour_valid=sum(x['from_hour_W']is not None for x in vv),
             from_q_over=sum(x['over_q_first']is True for x in valid)if valid else None,
             from_h_over=sum(x['over_h_first']is True for x in valid)if valid else None,
             max_abs_W=max(abs(x['quarter_first_minus_hour_W'])for x in valid)if valid else None,
             from_q_kWh=energy(valid,'from_quarters_W')if valid else None,
             from_h_kWh=energy(valid,'from_hour_W')if valid else None,
             delta_kWh=sum(x['delta_kWh']for x in valid)if valid else None))
    write('results/nonlinear_summary.csv',agg)
    print('R03 n=',len(windows),len(scales),len(byrun),len(decisions))
    for r in scales:
        if (r['sample']=='front6' and r['mode'] in ['R240','flat_C','flat_G','Delta_150','HPE_150','Delta_min'])or r['mode']=='R240':
            print(r['sample'],r['mode'],r['scale'],r['n'],r['valid'],r['over'],str(r['covered_kWh'])[:12],str(r['peak_W'])[:11],r['peak_run'],r['peak_i'])
if __name__=='__main__':main()
