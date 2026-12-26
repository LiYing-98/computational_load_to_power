"""R04. Rebuild fixed-order history filters. The estimator never sees target outcomes."""
from preflight import rows,save,sha,dump,Path,collections,json,hashlib,argparse
import math,statistics as st,numpy as np,csv
mean=st.fmean
FIELDS='business method size_B model precision batch microbatch accum seq_or_resolution dp tp pp save_rule eval_step'.split()
LEVEL={'B0':0,'B1':1,'B2':5,'before_save':12,'B3_plan':13,'B3':14}
def project(r):return {k:r[k] for k in ['gpu','active_cards']+FIELDS}
def hash_obj(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def values(ids,history):
    return mean(history[i][1] for i in ids) if ids else None
def estimate(raw,hist):
    t=project(raw);chosen=list(hist);keys=[];skip=[];path=[];steps=[];levels={}
    assert all(hist[i][0]['gpu']==t['gpu'] and hist[i][0]['active_cards']==t['active_cards']=='4' for i in chosen)
    def snapshot(code):
        levels[code]=dict(tier=code,actual_keys='|'.join(keys),skipped='|'.join(skip),path='|'.join(path),
            history_count=len(chosen),donor_ids='|'.join(chosen),weight=1/len(chosen) if chosen else None,predicted_mean_W4=values(chosen,hist),plan_s=604800,
            complete=int(all(t[f] for f in FIELDS[:LEVEL[code]])),all_matched=int(not skip and bool(chosen)))
    snapshot('B0')
    for pos,f in enumerate(FIELDS,1):
        before=chosen.copy();val=t[f];same=[];other=[];miss=[]
        if val:
            for j in before:
                x=hist[j][0][f]
                (miss if not x else same if x==val else other).append(j)
            assert len(same)+len(other)+len(miss)==len(before)
        if same:chosen=same;keys.append(f)
        else:skip.append(f+('=empty' if val else '=missing'))
        path.append(f+'='+str(len(same)))
        availability=[j for j in before if val and hist[j][0][f]]
        step=dict(field_order=pos,field_name=f,reported=int(bool(val)),target_value=val,n_in=len(before),
           n_same=len(same) if val else None,n_other=len(other) if val else None,n_missing=len(miss) if val else None,
           n_removed_other=len(other) if same else 0,n_removed_missing=len(miss) if same else 0,n_out=len(chosen),
           n_matched_action=len(same) if same else None,fallback_reason='' if same else skip[-1],
           action=('shrink' if len(same)<len(before) else 'match_unchanged') if same else ('no_equal' if val else 'target_missing'),
           actual_keys='|'.join(keys),donor_ids='|'.join(chosen),before_ids='|'.join(before),removed_ids='|'.join(other+miss) if same else '',
           missing_ids='|'.join(miss) if val else '',other_ids='|'.join(other) if val else '',before_W4=values(before,hist),after_W4=values(chosen,hist),
           available_ids='|'.join(availability),available_W4=values(availability,hist))
        assert step['n_in']-step['n_removed_other']-step['n_removed_missing']==step['n_out']
        steps.append(step)
        for code,n in LEVEL.items():
            if n==pos:snapshot(code)
    return steps,levels
def seal(s,o):
    jobs={r['run_id']:r for r in rows(s/'results/jobs.csv') if r['source']=='X04' and r['quality']=='PASS_MAIN'}
    folds=collections.defaultdict(list)
    for r in rows(s/'audit/splits.csv'):
        if r['protocol']=='same' and r['source']=='X04' and r['role']=='train':folds[r['split_id']].append(r['run_id'])
    cal={r['run_id']:float(r['full_W']) for r in rows(s/'results/shape/branches.csv') if r['method']=='F' and r['run_id'] in jobs}
    assert len(cal)==len(jobs)==122
    fields=[];pred=[];tests=[]
    for k,j in jobs.items():
        fid='same-'+k
        assert k not in folds[fid] and len(folds[fid])==len(set(folds[fid]))
        history={i:(project(jobs[i]),cal[i]) for i in folds[fid]}
        base=dict(run_id=k,split_id=fid,gpu=j['gpu'],method=j['method'],model=j['model'],group_id=j['group_id'])
        flow,levels=estimate(j,history)
        blocked=(set(j)-set(project(j)))|set('power_W full_W actual_W mask head_valley_s activity end valley'.split())
        for mode,alternate in [('delete',project(j)),('replace',dict(j,**{b:'POISON' for b in blocked}))]:
            d1,d2=hash_obj([flow,levels]),hash_obj(estimate(alternate,history))
            assert d1==d2
            tests.append(dict(protocol='same_'+mode,split_id=fid,target_group=j['group_id'],permitted_fields='|'.join(project(j)),
                donor_ids=levels['B3']['donor_ids'],history_cutoff='internal',masked_fields='|'.join(sorted(blocked)),original_digest=d1,masked_digest=d2,
                same_output=1,failure_reason='',evidence='results/r04_sealed.csv'))
        pred.extend([{**base,**p} for p in levels.values()])
        for tier,n in LEVEL.items():
            if tier=='before_save':continue
            fields.extend([dict(**base,tier=tier,spec='plan' if tier=='B3_plan' else 'implementation',**z) for z in flow[:n]])
    a=o/'audit';b=o/'results';a.mkdir(parents=True,exist_ok=True);b.mkdir(parents=True,exist_ok=True)
    save(a/'r04_isolation.csv',tests);save(b/'r04_sealed.csv',pred);save(b/'r04_flow.csv',fields)
    dump(a/'r04_lock.json',{p.name:sha(p) for p in [b/'r04_sealed.csv',b/'r04_flow.csv',a/'r04_isolation.csv']})
    print('sealed',len(pred),len(fields),len(tests),flush=True)
def source(p):
    with p.open(encoding='utf-8-sig',newline='') as f:yield from csv.DictReader(f)
def close(x,y,eps=1e-5):
    assert abs(float(x)-float(y))<=eps,(x,y)
def score(s,o):
    b=o/'results';a=o/'audit';q=s/'results'
    for p,h in json.loads((a/'r04_lock.json').read_text()).items():assert sha((a if 'isolation' in p else b)/p)==h
    blind=rows(b/'r04_sealed.csv');flow=rows(b/'r04_flow.csv')
    jobs={z['run_id']:z for z in rows(q/'jobs.csv') if z['quality']=='PASS_MAIN'}
    M={(z['run_id'],z['tier']):z for z in blind}
    preds={z['prediction_id']:z for z in rows(q/'predictions.csv') if z['target_key'] in jobs and z['protocol']=='same' and z['requested_method']=='F'}
    reg={z['registry_id']:z for z in rows(q/'fit/registry.csv') if z['registry_id'] in preds}
    ds=collections.defaultdict(dict);ws=collections.defaultdict(list);sc={}
    for z in source(q/'donors.csv'):
        if z['prediction_id'] in preds and z['eligible']=='1':ds[z['prediction_id']][z['run_id']]=float(z['weight'])
    for z in source(q/'windows.csv'):
        if z['target_key'] in jobs and z['origin_s']=='0' and z['scale_s']=='900' and 'primary' in z['slice'].split('|') and z['eligible']=='1':
            ws[z['prediction_id']].append(z)
    for z in source(q/'scores.csv'):
        if z['prediction_id'] in preds and z['metric']=='MAE' and (z['scale_s'],z['slice']) in [('900','primary'),('0','full')]:sc[z['prediction_id'],z['slice']]=z
    obs={};link=[];errors=[];seen={}
    def mae(k,v):
        return sum(abs(v-y)*d for _,d,y in obs[k])/sum(d for _,d,y in obs[k])
    exposure=collections.Counter(z['donor_ids'] for z in blind if z['tier']=='B3')
    for z in blind:
        k=z['run_id'];tier=z['tier'];j=jobs[k];pid=z['split_id']+'-'+{'B3_plan':'seq_save_rule','before_save':'seq_pp'}.get(tier,tier)+'-F'
        p=preds[pid];r=reg[p['registry_id']];w=ws[p['windows_key']];d=ds[p['donors_key']]
        assert len(w)==len(set(v['start_s'] for v in w))>0 and all(v['target_key']==k for v in w)
        assert all(r[f]==z[f] for f in ['actual_keys','path','donor_ids']) and r['fallback']==z['skipped'] and r['known_all']==z['complete'] and r['matched_all']==z['all_matched'],(k,tier,r,z)
        assert set(z['donor_ids'].split('|'))==set(d)
        for weight in d.values():close(weight,z['weight'],1e-12)
        v=float(z['predicted_mean_W4']);close(v,r['full_W']);close(v,p['level_W'])
        actual=sorted((float(e['start_s']),float(e['valid_s']),float(e['actual_W'])) for e in w)
        for e in w:close(e['predicted_W'],v)
        assert obs.setdefault(k,actual)==actual
        secs=sum(x[1] for x in actual);energy=sum(d*y for _,d,y in actual);err=v*secs-energy
        m=mae(k,v);arch=sc[pid,'primary'];close(m,arch['value'])
        full=sc[pid,'full'];vis_s=float(j['valid_s'])
        if not seen:seen.update({r['run_id']:float(r['full_W']) for r in rows(q/'shape/branches.csv') if r['method']=='F'})
        visible=(v-seen[k])*vis_s/3.6e6;close(visible,full['signed_kWh'],1e-9)
        close(m*secs/3.6e6,arch['sum_abs_kWh'],1e-9)
        relative=100*m*secs/energy if energy else None
        if relative is not None:
            close(100*err/energy,arch['relative_pct']);close(relative,100*float(arch['sum_abs_kWh'])/float(arch['actual_kWh']))
        partner=z['donor_ids'] if len(d)==1 else ''
        errors.append(dict(**z,prediction_id=pid,windows_key=p['windows_key'],donors_key=p['donors_key'],n_windows=len(w),valid_s=secs,card_h=secs/900,
              actual_mean_W4=energy/secs,mae_W4=m,signed_bias_W4=err/secs,wape_pct=relative,comparable_windows=len(w),
              fallback_share=int(bool(z['skipped'])),explanation='equal history mean; skipped fields retain prior pool' if z['skipped'] else 'matched',
              sum_abs_kWh=m*secs/3.6e6,signed_kWh=err/3.6e6,net_abs_kWh=abs(err)/3.6e6,visible_s=vis_s,visible_signed_kWh=visible,
              visible_abs_kWh=abs(visible),tail_or_ineligible_s=vis_s-secs,other_signed_kWh=visible-err/3.6e6,
              worst_W4=max(abs(v-y) for _,_,y in actual),singleton=bool(partner),reciprocal=bool(partner and M[partner,tier]['donor_ids']==k),
              B3_pool_reuse=exposure[z['donor_ids']] if tier=='B3' else None,archived_MAE_W4=arch['value']))
        link.extend([dict(run_id=k,tier=tier,prediction_id=pid,donors_key=p['donors_key'],window_id=e['window_id'],start_s=e['start_s'],end_s=e['end_s'],
             valid_s=e['valid_s'],actual_W4=e['actual_W'],predicted_W4=v,signed_kWh=(v-float(e['actual_W']))*float(e['valid_s'])/3.6e6) for e in w])
    save(b/'r04_errors.csv',errors);save(b/'r04_windows.csv',link)
    for z in flow:
        for prefix in ['before','after','available']:
            v=z[prefix+'_W4'];z[prefix+'_mae_W4']=mae(z['run_id'],float(v)) if v else None
    save(b/'r04_fields.csv',flow)
    print('archive match',len(errors),len(link),flush=True)
    summarize(b,errors,flow,obs,seen,jobs)
    ties(q,b,jobs,obs)
    plots(b,o/'figures')

def summarize(b,E,flow,obs,cal,jobs):
    M={(z['run_id'],z['tier']):z for z in E};G=[k for k,t in M if t=='B3']
    def sub(ids,f):return [k for k in ids if f(k)]
    B={k:M[k,'B3'] for k in G};single=sub(G,lambda k:B[k]['singleton'])
    filt=[z for z in flow if z['tier']=='B3']
    A={z['run_id']:z for z in filt if z['field_name']=='save_rule'}
    strata={'all':G,'single':single,'multiple':sub(G,lambda k:k not in single)}
    strata.update({h:sub(G,lambda k:B[k]['gpu']==h) for h in sorted({z['gpu'] for z in B.values()})})
    strata.update({'tail_gt'+str(h):sub(G,lambda k:B[k]['wape_pct']>h) for h in [20,30]})
    out=[];compare=[]
    for tier in LEVEL:
        for name,ids in strata.items():
            g=[M[k,tier] for k in ids];ch=sum(z['card_h'] for z in g)
            out.append(dict(tier=tier,group=name,n_total=len(ids),n_windows=sum(z['n_windows'] for z in g),
               filled=sum(int(z['complete']) for z in g),all_matched=sum(int(z['all_matched']) for z in g),estimated=len(g),fallback=sum(bool(z['skipped']) for z in g),
               abstain=0,card_h=ch,mean_mae_W4=mean(z['mae_W4'] for z in g),card_h_weighted_W4=sum(z['card_h']*z['mae_W4'] for z in g)/ch,
               mean_wape_pct=mean(z['wape_pct'] for z in g),median_wape_pct=st.median(z['wape_pct'] for z in g),mean_bias_W4=mean(z['signed_bias_W4'] for z in g),
               **{f:sum(z[f] for z in g) for f in ['sum_abs_kWh','net_abs_kWh','signed_kWh','visible_abs_kWh','visible_signed_kWh']}))
    def comp(name,ids,lo,hi,field='mae_W4',dct=M):
        n=len(ids);u=[dct[i,lo][field] for i in ids];v=[dct[i,hi][field] for i in ids]
        d=np.array(u)-np.array(v);eps=1e-5 if field.endswith('W4') else 1e-9
        compare.append(dict(task='R04',protocol='same',cohort='X04',group=name,domain='export4',scale_s=0 if field.startswith('visible') else 900,
          metric=field,unit='W4' if eps==1e-5 else 'kWh',reference=lo,candidate=hi,weighting='job',n_total=n,n_reference=n,n_candidate=n,
          n_common=n,n_common_windows=sum(B[k]['n_windows'] for k in ids) if not field.startswith('visible') else n,
          n_fallback=sum(bool(dct[i,hi].get('skipped')) for i in ids),n_abstain=0,mean_ref=mean(u) if n else None,mean_candidate=mean(v) if n else None,
          mean_gain=mean(d) if n else None,median_gain=np.median(d) if n else None,q25_gain=np.quantile(d,.25) if n else None,q75_gain=np.quantile(d,.75) if n else None,
          wins=sum(d>eps),ties=sum(abs(d)<=eps),losses=sum(d< -eps),worst_id=ids[np.argmin(d)] if n and min(d)<-eps else '',
          worst_loss=max(0,-min(d)) if n else None,evidence='results/r04_fields.csv' if dct is not M else 'results/r04_errors.csv'))
    for name,ids in strata.items():
        for lo,hi in [('B0','B1'),('B1','B2'),('B2','B3'),('before_save','B3_plan'),('B3_plan','B3')]:
            for f in ['mae_W4','sum_abs_kWh','net_abs_kWh','visible_abs_kWh']:comp(name,ids,lo,hi,f)
    save(b/'r04_summary.csv',out)
    counter={};logs=[];use=[]
    for k,z in A.items():
        for key in ['before','available','after']:
            counter[k,key]=dict(mae_W4=z[key+'_mae_W4'],skipped=M[k,'before_save']['skipped'])
        logs.append(dict(run_id=k,reported=z['reported'],nominal_save_step=z['target_value'],observed_save_event='',event_evidence='P04-4 unresolved',
             action=z['action'],n_before=z['n_in'],n_after=z['n_out'],n_available=len(z['available_ids'].split('|')) if z['available_ids'] else None,
             availability_supported=bool(z['available_ids']),value_contrast_supported=bool(z['available_ids'] and z['n_other']!='0' and z['n_same']!='0'),
             before_mae=z['before_mae_W4'],availability_mae=z['available_mae_W4'],actual_after_mae=z['after_mae_W4'],
             availability_gain=z['before_mae_W4']-z['available_mae_W4'] if z['available_ids'] else None,
             changed=z['action']=='shrink',removed_ids=z['removed_ids']))
        for j in z['removed_ids'].split('|') if z['removed_ids'] else []:use.append(dict(target=k,removed=j,value=jobs[j]['save_rule'],why='unreported' if not jobs[j]['save_rule'] else 'different'))
    save(b/'r04_save.csv',logs);save(b/'r04_exits.csv',use)
    for name,sset in [('reported_supported',[z['run_id'] for z in logs if z['availability_supported']]),('changed',[z['run_id'] for z in logs if z['changed']]),('known_value_contrast',[z['run_id'] for z in logs if z['value_contrast_supported']])]:
        for lo,hi in [('before','available'),('available','after')]:comp(name,sset,lo,hi,dct=counter)
    save(b/'r04_comparisons.csv',compare)
    field_stats=[]
    for f in FIELDS:
        g=[z for z in filt if z['field_name']==f]
        act=collections.Counter(z['action'] for z in g)
        field_stats.append(dict(field=f,n=len(g),filled=sum(int(z['reported']) for z in g),
           **{key:act[key] for key in ['target_missing','no_equal','match_unchanged','shrink']},
           **{key:sum(int(z[key]) for z in g) for key in ['n_in','n_out','n_removed_other','n_removed_missing']},
           mean_gain_W4=mean(z['before_mae_W4']-z['after_mae_W4'] for z in g)))
    save(b/'r04_field_stats.csv',field_stats)
    edges=[];ct=collections.Counter(j for z in B.values() for j in z['donor_ids'].split('|'))
    for k,z in B.items():
        for j in z['donor_ids'].split('|'):
            edges.append(dict(target=k,group_id=z['group_id'],gpu=z['gpu'],model=z['model'],method=z['method'],target_wape=z['wape_pct'],donor=j,donor_group=jobs[j]['group_id'],
                donor_model=jobs[j]['model'],donor_full_W4=cal[j],weight=z['weight'],donor_targets=ct[j],donor_is_target=True,
                sole_reciprocal=z['reciprocal'],bidirectional=k in B[j]['donor_ids'].split('|'),source='X04',hardware_identity='not established'))
    save(b/'r04_edges.csv',edges)
    print('exits',len(use),len(set(z['removed'] for z in use)),'reused',ct.most_common(3))
def ties(q,b,jobs,obs):
    S=rows(q/'transfer/sealed.csv');D=collections.defaultdict(list);logs=[];detail=[]
    for r in rows(q/'transfer/templates.csv'):
        if r['method'] in ['matched','blocks']:D[r['representative'],r['method']].append(tuple(float(r[x]) for x in ['start_s','end_s','power_W']))
    score={(r['run_id'],r['method']):float(r['offset0_mae_W']) for r in rows(q/'transfer/scores.csv') if r['scale_s']=='900' and r['method'] in ['matched','blocks'] and r['offset0_mae_W']}
    for z in S:
        k=z['run_id'];rep=z['representative']
        if k not in jobs or jobs[k]['method']!='qlora':continue
        t=D[rep,'blocks'];end=t[-1][0]
        assert rep!=k and rep in z['donors'].split('|') and float(z['plan_s'])==86400
        assert all(y-x==300 for x,y,_ in t[:-1]) and t[-1][1]==86400
        def integrate(method,x,y):
            return math.fsum(max(0,min(y,r)-max(x,l))*v for l,r,v in D[rep,method])/(y-x)
        m=[];bb=[];seconds=0
        for x,d,y in obs[k]:
            close(d,900);p=integrate('matched',x,x+d);v=integrate('blocks',x,x+d)
            seconds+=max(0,x+d-max(end,x))
            detail.append(dict(run_id=k,representative=rep,start_s=x,valid_s=d,actual_W4=y,matched_W4=p,blocks_W4=v,delta_W4=v-p,different=abs(v-p)>1e-5))
            m.append(abs(p-y));bb.append(abs(v-y))
        close(mean(m),score[k,'matched']);close(mean(bb),score[k,'blocks'])
        logs.append(dict(run_id=k,gpu=jobs[k]['gpu'],representative=rep,n_complete_blocks=len(t)-1,last_cut_s=end,
           first_delta_Wh4=(integrate('blocks',0,900)-integrate('matched',0,900))/4,plan_fallback_s=86400-end,
           eligible_fallback_s=seconds,visible_fallback_s=max(0,float(jobs[k]['valid_s'])-end),n_windows=len(m),
           different_windows=sum(z['different'] for z in detail if z['run_id']==k),matched_mae_W4=mean(m),blocks_mae_W4=mean(bb),gain_W4=mean(m)-mean(bb),
           dt_s=jobs[k]['dt_s'],thin_gate=jobs[k]['thin_dip_sampling_gate']))
    save(b/'r04_ties.csv',logs);save(b/'r04_tie_windows.csv',detail)
    assert len(logs)==47

def plots(b,f):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    av={x.name for x in font_manager.fontManager.ttflist}
    plt.rcParams.update({'font.family':next(x for x in ['Microsoft YaHei','Noto Sans CJK SC','SimHei','PingFang SC'] if x in av),
        'axes.unicode_minus':False,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,
        'axes.spines.bottom':False,'axes.labelcolor':'#32475E','text.color':'#132D46','xtick.color':'#3E5468','ytick.color':'#3E5468','font.size':11})
    f.mkdir(exist_ok=True,parents=True)
    fig=plt.figure(figsize=(14,8.8),layout='constrained');gs=fig.add_gridspec(2,2,width_ratios=[1.12,1])
    ax=fig.add_subplot(gs[:,0]);FS=rows(b/'r04_field_stats.csv')
    names=['业务','方法','名义规模','完整模型','精度','全局批量','微批','梯度累积','序列长度','数据并行','张量并行','流水并行','标称保存间隔','验证间隔']
    base=np.zeros(len(names))
    for key,label,col in [('shrink','收窄','#157E7F'),('match_unchanged','命中未变','#98CAD3'),('no_equal','无同值','#D88147'),('target_missing','目标缺报','#DFE5EA')]:
        width=np.array([int(z[key]) for z in FS]);ax.barh(names,width,left=base,label=label,color=col,height=.65)
        for i,v in enumerate(width):
            if v>=9:ax.text(base[i]+v/2,i,str(v),ha='center',va='center',fontsize=10,color='white' if key=='shrink' else '#172839')
        base+=width
    ax.invert_yaxis();ax.set_xlim(0,122);ax.set_xlabel('同档留一目标数（份） ·  按原字段顺序筛选');ax.set_xticks([0,30,60,90,122])
    ax.legend(ncol=4,loc='lower center',bbox_to_anchor=(.5,1),frameon=False,fontsize=10,columnspacing=1.0)
    w=rows(b/'r04_windows.csv');e=rows(b/'r04_edges.csv')
    for i,k in enumerate(['X04_100','X04_145']):
        ax=fig.add_subplot(gs[i,1]);g=[z for z in w if z['tier']=='B3' and z['run_id']==k]
        hist=[float(z['donor_full_W4']) for z in e if z['target']==k]
        for j,z in enumerate(g):
            x,y=float(z['start_s'])/60,float(z['end_s'])/60
            for key,label,col in [('actual_W4','实测','#157E7F'),('predicted_W4','B3','#CF6229')]:
                ax.plot([x,y],[float(z[key])]*2,color=col,lw=3.3,solid_capstyle='butt',label=label if j==0 else None)
        ax.scatter([y+6]*len(hist),hist,s=46,color='#273E64',label='参照全窗',marker='x')
        ax.set(xlim=(-1,149),ylim=(400,1190),xlabel='距导出起点（分钟）',ylabel='导出四卡刻钟均值（W）')
        ax.set_title(k+'    '+('高估 471.30 W  ·  2 份参照' if not i else '低估 465.01 W  ·  5 份参照'),loc='left',fontsize=13)
        ax.set_xticks(range(0,136,15));ax.grid(axis='y',color='#E5EBF0');ax.legend(frameon=False,ncol=3,fontsize=10,loc='center left')
    fig.suptitle('X04   /   122 份导出均有估值，完整模型均无同值参照',fontsize=18,x=.02,ha='left',weight='bold')
    fig.savefig(f/'r04_filters.png',dpi=150);plt.close(fig)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--part',choices=['seal','score','all'],default='all')
    a=p.parse_args();s=a.repo.resolve()/'Training/step4';o=a.out.resolve()
    if a.part!='score':seal(s,o)
    if a.part!='seal':score(s,o)
