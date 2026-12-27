"""No new clock estimate. Treat L and Z as mutually exclusive historical interpretations."""
from plots import *
def run():
    k=pd.read_csv(P/'audit/exposure_keys.csv');a=k[k.reason=='sample_probe'].copy()
    assert len(a)==a.row_id.nunique()==15832 and len(k)==15869
    a['span_h']=(pd.to_datetime(a.end_utc,utc=True,format='mixed')-pd.to_datetime(a.start_utc,utc=True,format='mixed')).dt.total_seconds()/3600
    old=pd.read_csv(H/'results/diagnostic/q900.csv');full=old[old.duration_s==900]
    x=pd.read_csv(Q/'results/eagle/paired900.csv').sort_values(['row_id','i']).reset_index(drop=True)
    key=['row_id','i']
    assert len(x)==len(x.drop_duplicates(key))==34599
    b=x.merge(a,on=['row_id','job','block','host','state','author_final'],validate='m:1')
    c=x.merge(full,on=key,validate='1:1')
    assert len(b)==len(c)==len(x) and (c.valid_s==900).all() and (c.B_W-c.L).abs().max()<1.e-6
    assert (c.N_W_x-c.N_W_y).abs().max()<1.e-6
    x['h']=x.i//4
    h=x.groupby(['row_id','h'],as_index=False).agg(L=('L','mean'),Z=('Z','mean'),N_W=('N_W','mean'),count=('i','size')).query('count==4').rename(columns={'h':'i'})
    his=pd.read_csv(V/'results/eagle/paired3600.csv')
    chk=h.merge(his,on=key,validate='1:1')
    assert len(chk)==len(his)==len(h) and all((chk[t+'_x']-chk[t+'_y']).abs().max()<1.e-6 for t in ['N_W','L','Z'])
    # Always retain complete segments and use within-record simplification only.
    x['run_index']=x.groupby('row_id').i.diff().ne(1).cumsum()
    longest=x.groupby(['row_id','run_index']).size().groupby(level=0).max()/4
    for col,s in [('nominal_q',full),('L95',full[full.valid_s>=855]),('Lfull',full[full.valid_s==900]),('common_q',x),('common_h',h)]:
        a[col]=a.row_id.map(s.groupby('row_id').size()).fillna(0).astype(int)
    a['max_continuous_h']=a.row_id.map(longest).fillna(0)
    a['common_obs_h']=a.common_q/4
    a['common_fraction_of_span']=a.common_obs_h/a.span_h
    a['tail_s']=a.span_h*3600-a.nominal_q*900
    assert a.tail_s.min()>=-1.e-7 and a.tail_s.max()<900 and a.max_continuous_h.max()<=a.common_obs_h.max()
    assert a.nlargest(1,'span_h').row_id.item()==47934
    strata={'all':a.span_h>0,'span_ge24':a.span_h>=24,'span_ge48':a.span_h>=48,'observed_ge24':a.common_obs_h>=24,
            'observed_ge48':a.common_obs_h>=48,'continuous_ge24':a.max_continuous_h>=24,'continuous_ge48':a.max_continuous_h>=48,
            'span_lt1':a.span_h<1,'span_1to6':(a.span_h>=1)&(a.span_h<6),'span_6to24':(a.span_h>=6)&(a.span_h<24)}
    out=[]
    for scale,f in [(900,x),(3600,h)]:
        for rid,ix in f.groupby('row_id',sort=False).indices.items():
            # Peak of surrogate N* = observed G* + same-segment B* mean on the very same windows.
            if len(ix)<2:continue
            z=f.iloc[ix]
            n=z.N_W.to_numpy();ii=z.i.to_numpy();ref=n.argmax()
            for cl in ['L','Z']:
                vals=z[cl].to_numpy();avg=vals.mean()
                err=avg-vals;est=n+err
                out.append(dict(row_id=rid,scale_s=scale,clock=cl,count=len(ii),discontinuous=bool(np.max(np.diff(ii))>1),
                    mean_Bstar_W=avg,min_Bstar_W=vals.min(),max_Bstar_W=vals.max(),negative_count=int((vals<0).sum()),
                    abs_W=np.abs(err).mean(),bias_W=err.mean(),worst_abs_W=np.abs(err).max(),abs_pct_Nstar=np.mean(abs(err)/n)*100,
                    Bstar_peak_miss_W=vals.max()-avg,Nstar_peak_W=n.max(),surrogate_peak_W=est.max(),peak_difference_W=est.max()-n.max(),
                    at_first_Nstar_peak_error_W=err[ref],at_first_Nstar_peak_miss_W=max(-err[ref],0),
                    first_true_peak_i=ii[ref],first_surrogate_peak_i=ii[est.argmax()],first_Bstar_peak_i=ii[vals.argmax()],
                    net_kWh=err.sum()*scale/3.6e6,sum_abs_kWh=np.abs(err).sum()*scale/3.6e6))
    seg=pd.DataFrame(out)
    assert len(seg[(seg.scale_s==900)&(seg.clock=='L')])==5307 and seg.net_kWh.abs().max()<1e-8
    out=[];loss=[]
    for tag,mask in strata.items():
        for auth,sub in [('all',a[mask]),('included',a[mask&(a.author_final==1)]),('omitted',a[mask&(a.author_final==0)])]:
            obs=sub[sub.common_q>0]
            out.append(dict(scope=tag,author_final=auth,records=len(sub),parents=sub.job.nunique(),codes=sub.host.nunique(),blocks=sub.block.nunique(),
                completed=(sub.state=='COMPLETED').sum(),timeout=(sub.state=='TIMEOUT').sum(),wall_h=sub.span_h.sum(),max_span_h=sub.span_h.max(),
                nominal_q=sub.nominal_q.sum(),L95=sub.L95.sum(),Lfull=sub.Lfull.sum(),paired_q=sub.common_q.sum(),paired_h4=sub.common_h.sum(),paired_records=len(obs),
                paired_parents=obs.job.nunique(),paired_blocks=obs.block.nunique(),paired_h=sub.common_obs_h.sum(),max_observed_h=sub.common_obs_h.max(),longest_chain_h=sub.max_continuous_h.max(),
                multi_q_records=(sub.common_q>=2).sum(),multi_h_records=(sub.common_h>=2).sum()))
            for (scale,cl),z in seg[seg.row_id.isin(sub.row_id)].groupby(['scale_s','clock']):
                for label,d in [('all',z),('continuous',z[~z.discontinuous])]:
                    if d.empty:continue
                    ids=sub[sub.row_id.isin(d.row_id)]
                    loss.append(dict(scope=tag,author_final=auth,scale_s=scale,clock=cl,paired_windows=label,records=len(d),windows=d['count'].sum(),parents=ids.job.nunique(),codes=ids.host.nunique(),blocks=ids.block.nunique(),
                        abs_W=d.abs_W.mean(),bias_W=d.bias_W.mean(),worst_abs_W=d.worst_abs_W.max(),abs_pct_Nstar=d.abs_pct_Nstar.mean(),
                        mean_Bstar_peak_miss_W=d.Bstar_peak_miss_W.mean(),worst_Bstar_peak_miss_W=d.Bstar_peak_miss_W.max(),
                        mean_peak_difference_W=d.peak_difference_W.mean(),mean_Nstar_peak_miss_W=d.at_first_Nstar_peak_miss_W.mean(),worst_Nstar_peak_miss_W=d.at_first_Nstar_peak_miss_W.max(),
                        shifted_peak_count=(d.first_surrogate_peak_i!=d.first_true_peak_i).sum(),mean_segment_abs_kWh=d.sum_abs_kWh.mean(),sum_net_kWh=d.net_kWh.sum()))
    aggregate=pd.DataFrame(out);loss=pd.DataFrame(loss)
    put(aggregate,'results/eagle_support.csv');put(loss,'results/eagle_shape.csv')
    put(a[['row_id','state','author_final','span_h','nominal_q','L95','Lfull','common_q','common_h','common_obs_h','max_continuous_h','common_fraction_of_span','tail_s']],'results/eagle_span.csv')
    put(seg,'results/eagle_segments.csv')
    put(seg[seg.row_id.isin(a[a.span_h>=24].row_id)].merge(a[['row_id','state','author_final','span_h','common_obs_h','max_continuous_h']],on='row_id'),'results/eagle_long.csv')
    save('audit/eagle.json',dict(exposed=len(k),excluded=k[k.reason!='sample_probe'].reason.value_counts().to_dict(),paired=len(x),paired_h4=len(h),
        neg_L=int((x.L<0).sum()),neg_Z=int((x.Z<0).sum()),window_max_delta_L_W=float((c.B_W-c.L).abs().max()),max_abs_net_kWh=float(seg.net_kWh.abs().max()),
        statement='Self mean per record and temporal scale. All shape measures diagnostic only.'))
    print(aggregate.query("author_final=='all' and scope in ['all','span_ge24','continuous_ge24']").to_string(index=False))
    print(loss.query("author_final=='all' and scope in ['all','span_ge24'] and paired_windows=='all'")[['scope','clock','scale_s','records','mean_Bstar_peak_miss_W','mean_Nstar_peak_miss_W']].round(2).to_string(index=False))
if __name__=='__main__':run()
