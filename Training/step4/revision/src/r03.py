"""X04 pair manifest, pre-job grouped predictions, blinded figure pass, evaluation."""
from pathlib import Path
import csv, argparse, json, hashlib, collections, math, statistics as st, os
from itertools import chain
S=Path(__file__).resolve().parents[1]
MATCH='gpu active_cards model batch microbatch accum seq_or_resolution dp tp pp'.split()
FEATURES=['method','size_B','model','precision','batch','microbatch','accum','seq_or_resolution','dp','tp','pp','save_rule','eval_step']
KEYS={'B0':[],'B1':['business'],'add_method':['business','method'],'B2':['business']+FEATURES[:4],'B3':['business']+FEATURES}
def read(p):
    with p.open('r',encoding='utf-8-sig',newline='') as f:yield from csv.DictReader(f)
def write(p,data,locked=False):
    fields=list(data[0])
    if locked and p.exists():
        assert list(read(p))==[{k:str(r[k]) for k in fields} for r in data],str(p)
        return
    p.parent.mkdir(exist_ok=True,parents=True)
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fields,lineterminator='\n');writer.writeheader();writer.writerows(data)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def status(a,b):
    return ('same' if a==b else 'different') if a and b else 'lora_missing' if b else 'qlora_missing' if a else 'both_unknown'
def lock():
    # Allowlist only. No span, quality response, observation, mask, power or temporal metadata.
    fields='run_id group_id gpu active_cards business method precision save_rule'.split()+MATCH+FEATURES
    J={r['run_id']:{f:r[f] for f in fields} for r in read(D/'results/jobs.csv') if r['source']=='X04' and r['quality']=='PASS_MAIN'}
    assert len(J)==len({r['group_id'] for r in J.values()}) and all(r['active_cards']=='4' for r in J.values())
    assert all(r['group_id'] and r['model'] for r in J.values())
    bykey=collections.defaultdict(lambda:collections.defaultdict(list))
    for k,r in J.items():
        if r['method'] not in ('lora','qlora'):continue
        key=tuple(r[f] for f in MATCH)
        if all(key):bykey[key][r['method']].append(k)
    pairs=[];ids={}
    for key,m in sorted(bykey.items()):
        assert len(m['lora'])<=1 and len(m['qlora'])<=1,'multiple candidates, inspect grouping'
        if not(m['lora'] and m['qlora']):continue
        a=m['lora'][0];b=m['qlora'][0]
        pid='P%02d'%(len(pairs)+1)
        row=dict(pair_id=pid,**dict(zip(MATCH,key)),run_lora=a,run_qlora=b,precision_status=status(J[a]['precision'],J[b]['precision']),save_status=status(J[a]['save_rule'],J[b]['save_rule']))
        pairs.append(row);ids[a]=ids[b]=pid
    obj=[]
    for k,r in J.items():
        reason='' if k in ids else 'full_control' if r['method']=='full' else 'missing_key' if not all(r[f] for f in MATCH) else 'no_exact_counterpart'
        obj.append(dict(**r,pair_id=ids.get(k,''),exclusion=reason))
    folds=collections.defaultdict(list);test=collections.defaultdict(list)
    for row in read(D/'audit/splits.csv'):
        if row['source']!='X04' or row['protocol']!='same':continue
        k=row['run_id'];target=row['split_id'][5:]
        if row['role']=='train':folds[target].append(k)
        if row['role']=='test':test[target].append(k)
    splits=[]
    for k,r in J.items():
        assert test[k]==[k]
        hist=sorted(folds[k])
        assert hist==sorted(j for j,z in J.items() if z['group_id']!=r['group_id'] and z['gpu']==r['gpu'] and z['active_cards']==r['active_cards'])
        for protocol in ('same','exclude_model'):
            removed=[j for j in hist if protocol=='exclude_model' and J[j]['model']==r['model']]
            kept=[j for j in hist if j not in removed]
            splits.append(dict(split_id=protocol+'-'+k,run_id=k,group_id=r['group_id'],protocol=protocol,gpu=r['gpu'],original_candidates='|'.join(hist),
                removed='|'.join(removed),candidates='|'.join(kept),n=len(kept),sha256=digest([k,protocol,kept])))
    files=[(B/'objects.csv',obj),(B/'manifest.csv',pairs),(B/'folds.csv',splits)]
    for f,rows in files:write(f,rows,True)
    write(A/'r03_lock.csv',[dict(file=f.name,rows=len(rows),sha256=sha(f)) for f,rows in files],True)
    print('config only',len(J),'pairs',len(pairs),'folds',len(splits),'lock',sha(A/'r03_lock.csv'),flush=True)
    return J,pairs,splits
def main():
    global A,D,B,O,R
    parser=argparse.ArgumentParser()
    parser.add_argument('--repo',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--lock',action='store_true');parser.add_argument('--seal',action='store_true');parser.add_argument('--visual',action='store_true')
    a=parser.parse_args();R=a.repo.resolve();O=a.out.resolve()
    assert O==S or (S/'.runtime') in O.parents
    D=R/'Training/step4';A=O/'audit';B=O/'results/r03'
    J,pairs,splits=lock()
    if a.lock:return
    os.environ.setdefault('MPLCONFIGDIR',str(O/'.runtime/r03mpl'))
    forecast=seal(J,splits)
    if a.seal:return
    measured=observed(J)
    pts,table=pair_windows(pairs,measured);plots(pts,table)
    if a.visual:return
    summarize(table)
    score(J,forecast,measured)



def ids(z):return z.split('|') if z else []
def project(history,plan,tier):
    # History is already filtered by hardware and group outside the model.
    donor=list(history);path=[];fallback=[];actual=[]
    for f in KEYS[tier]:
        hit=[j for j in donor if plan[f] and plan[f]==history[j][0][f]]
        if hit:donor=hit;actual.append(f)
        else:fallback.append(f+('=empty' if plan[f] else '=missing'))
        path.append(f+'='+str(len(hit)))
    mu=st.fmean(history[j][1] for j in donor) if donor else ''
    return dict(branch=tier,actual_keys='|'.join(actual),path='|'.join(path),fallback='|'.join(fallback),
                donor_ids='|'.join(donor),weight_each=1/len(donor) if donor else '',n=len(donor),level_W4=mu,
                start_s=0,end_s=168*3600,plan_kWh=168*mu/1000 if donor else '',abstain='' if donor else 'empty_pool')
def seal(J,splits):
    all_hist={r['run_id']:float(r['full_W']) for r in read(D/'results/shape/branches.csv') if r['method']=='F' and r['run_id'] in J}
    assert set(J)==set(all_hist)
    fixed=[];attest=[]
    for s in splits:
        k=s['run_id'];pool=ids(s['candidates']);allowed=KEYS if s['protocol']=='same' else ['B0','B1','add_method']
        for spec in allowed:
            allow=['gpu','active_cards']+KEYS[spec]
            def predict(record,source):
                hist={j:(J[j],source[j]) for j in pool}
                inp={e:record[e] for e in allow}
                assert k not in hist and all(J[j]['group_id']!=s['group_id'] for j in hist)
                return project(hist,inp,spec)
            pred=predict(J[k],all_hist)
            hostile={**J[k],**{f:'!' for f in J[k] if f not in allow},'power':-9,'duration':0,'end':'2127','valley':-1,'mask':'false','shape':'X'}
            clean=predict({f:J[k][f] for f in allow},{j:all_hist[j] for j in pool})
            bad=predict(hostile,{**all_hist,k:-9})
            code=digest(pred);masked=digest(clean)
            assert code==masked==digest(bad)
            fixed.append(dict(split_id=s['split_id'],protocol=s['protocol'],run_id=k,group_id=s['group_id'],gpu=s['gpu'],candidates=s['candidates'],
                 removed=s['removed'],n_pool=s['n'],**pred,digest=code))
            attest.append(dict(protocol=s['protocol']+'.'+spec,split_id=s['split_id'],target_group=s['group_id'],permitted_fields='|'.join(allow),
                     donor_ids=pred['donor_ids'],history_cutoff='internal_no_clock',masked_fields='power|duration|end|valley|mask|shape|'+'|'.join(sorted(set(J[k])-set(allow))),
                     original_digest=code,masked_digest=masked,same_output=1,failure_reason='',evidence='results/r03/sealed.csv'))
    write(B/'sealed.csv',fixed,True);write(A/'r03_isolation.csv',attest,True)
    write(A/'r03_seal.csv',[dict(file=f.name,sha256=sha(f)) for f in [B/'sealed.csv',A/'r03_isolation.csv']],True)
    print('sealed',len(fixed),sha(B/'sealed.csv'),flush=True)
    # Only now open the original predicted levels and audit the original paths.
    catalog={r['prediction_id']:r for r in read(D/'results/predictions.csv') if r['target_key'] in J and r['protocol']=='same' and r['requested_method']=='F' and r['tier'] in KEYS}
    registry={r['registry_id']:r for r in read(D/'results/fit/registry.csv') if r['registry_id'] in catalog}
    ref=collections.defaultdict(list)
    for r in read(D/'results/donors.csv'):
        if r['eligible']=='1' and r['target_key'] in J:ref[r['prediction_id']].append(r['run_id'])
    audit=[]
    for row in fixed:
        if row['protocol']!='same':continue
        tag=row['split_id']+'-'+row['branch']+'-F';pr=catalog[tag];old=registry[pr['registry_id']]
        dw=row['level_W4']-float(pr['level_W'])
        assert abs(dw)<1e-6 and sorted(ids(row['donor_ids']))==sorted(ref[pr['donors_key']])==sorted(ids(old['donor_ids']))
        assert all(row[f]==old[f] for f in ('actual_keys','fallback','path'))
        audit.append(dict(prediction_id=tag,run_id=row['run_id'],branch=row['branch'],windows_key=pr['windows_key'],donors_key=pr['donors_key'],
                original_W4=pr['level_W'],recomputed_W4=row['level_W4'],difference_W4=dw,donors_agree=1,actual_path_agrees=1))
    write(B/'reference.csv',audit)
    return fixed
def observed(J):
    # Recover one underlying observed record per original relative window.
    links={r['windows_key']:r['run_id'] for r in read(B/'reference.csv') if r['branch']=='B0'}
    assert len(links)==len(J)
    out=collections.defaultdict(dict)
    for r in read(D/'results/windows.csv'):
        if r['prediction_id'] not in links or r['origin_s']!='0' or r['scale_s']!='900':continue
        k=links[r['prediction_id']];assert k==r['target_key'] and r['domain']=='export4'
        l,h=float(r['start_s']),float(r['end_s'])
        assert l not in out[k]
        v=float(r['valid_s']);full='primary' in r['slice'].split('|') and r['eligible']=='1'
        if full:assert h-l==900 and abs(v-900)<1e-6 and float(r['min_minute_s'])>=57-1e-6
        out[k][l]=dict(start_s=l,end_s=h,valid_s=v,actual_W4=float(r['actual_W']) if v>0 else '',eligible=int(full),tail=int(r['tail']),window_id=r['window_id'])
    assert set(out)==set(J)
    for a in out.values():
        z=list(a.values());assert z[0]['start_s']==0 and all(i['end_s']==j['start_s'] for i,j in zip(z,z[1:]))
    return out
def common(l,r):
    return sorted(a for a in set(l)&set(r) if l[a]['eligible'] and r[a]['eligible'] and l[a]['end_s']==r[a]['end_s'])
def pair_windows(pairs,truth):
    pts=[];jobs=[]
    for p in pairs:
        a,b=(truth[p[k]] for k in ['run_lora','run_qlora'])
        keep=common(a,b)
        for l in sorted(set(a)|set(b)):
            ends=sorted(set(j[l]['end_s'] for j in [a,b] if l in j))
            for h in ends:
                rec=[j[l] if l in j and j[l]['end_s']==h else {} for j in [a,b]]
                i,j=rec; ok=l in keep
                why='' if ok else 'tail' if h-l<900 else 'outside_record' if not i or not j else 'minute_coverage'
                pts.append(dict(pair_id=p['pair_id'],origin_s=0,start_s=l,end_s=h,eligible=int(ok),left_valid_s=i.get('valid_s',''),right_valid_s=j.get('valid_s',''),
                      lora_W4=i.get('actual_W4',''),qlora_W4=j.get('actual_W4',''),diff_W4=j['actual_W4']-i['actual_W4'] if ok else '',first_common=int(ok and l==keep[0]),reason=why))
        for remove in (0,1):
            kk=keep[remove:]
            v=math.fsum(a[l]['valid_s'] for l in kk)
            mean=lambda z:math.fsum(z[l]['valid_s']*z[l]['actual_W4'] for l in kk)/v if v else ''
            assert all(abs(a[l]['valid_s']-b[l]['valid_s'])<1e-7 for l in kk)
            jobs.append(dict(**p,common_windows=len(kk),valid_s=v,mean_lora_W4=mean(a),mean_qlora_W4=mean(b),
                diff_W4=mean(b)-mean(a) if kk else '',first_removed=remove,exclusion='' if kk else 'no_remaining_common_quarter'))
    write(B.parent/'r03_windows.csv',pts);write(B.parent/'r03_pairs.csv',jobs)
    return pts,jobs


def graphics():
    import matplotlib as mpl
    mpl.use('Agg')
    from matplotlib import pyplot as plt,font_manager
    fp=Path('C:/Windows/Fonts/msyh.ttc')
    if fp.exists():
        font_manager.fontManager.addfont(str(fp));mpl.rcParams['font.family']=font_manager.FontProperties(fname=str(fp)).get_name()
    mpl.rcParams.update({'font.size':9.5,'axes.spines.right':False,'axes.spines.top':False,'axes.edgecolor':'#b3c1c9','axes.unicode_minus':False,
                        'text.color':'#153952','axes.labelcolor':'#345062','axes.titlecolor':'#17304b','axes.grid':True,'axes.axisbelow':True,
                        'grid.alpha':.2,'grid.linewidth':.65,'axes.titlelocation':'left','axes.titleweight':'bold','savefig.dpi':132})
    (O/'figures').mkdir(exist_ok=True)
    return plt
C=['#137594','#ca5322','#687488','#169479']
def plots(points,jobs):
    from matplotlib.lines import Line2D
    plt=graphics()
    rows=[r for r in jobs if not r['first_removed']]
    for i in range(0,len(rows),8):
        page=rows[i:i+8];fig,ax=plt.subplots(len(page),2,figsize=(13.8,len(page)*1.7+1.9),squeeze=False,gridspec_kw={'width_ratios':[1.6,1]})
        H=fig.get_figheight()
        for j,r in enumerate(page):
            z=[p for p in points if p['pair_id']==r['pair_id'] and p['eligible']]
            a,b=ax[j];end=max((p['end_s']/60 for p in z),default=15)
            for p in z:
                t=p['start_s']/60;d=p['diff_W4']
                for col,key in enumerate(('lora_W4','qlora_W4')):
                    a.hlines(p[key],t,t+15,color=C[col],lw=2.15 if col==0 else 1.65,linestyles='-' if col==0 else '--')
                b.bar(t+7.5,d,width=13.8,color=C[1] if d>0 else C[0],alpha=.86)
            name=r['model'].split('/')[-1]
            lab=f"{r['pair_id']}  {r['gpu']}  ·  {name}    |    {r['run_lora']} / {r['run_qlora']}"
            a.set_title(lab,fontsize=9.1,pad=3)
            b.axhline(0,color='#365064',linewidth=.7);b.set_title(f"{len(z)} 个共同刻钟    |    均差 {r['diff_W4']:+.2f} W" if z else '无共同窗',pad=3,fontsize=9.6)
            for c in (a,b):
                c.set_xlim(0,end);c.set_xticks(range(0,int(end)+1,15 if end<160 else 30));c.tick_params(labelsize=7.8,pad=2)
            a.set_ylabel('四卡 W');b.set_ylabel('差值 W')
        for c in ax[-1]:c.set_xlabel('相对导出起点（分钟）')
        fig.text(.06,1-.44/H,'X04 微调配对   /   同一时轴上的合格刻钟与差值',fontsize=16,fontweight='bold')
        fig.text(.06,1-.78/H,'左图为完整共同窗内的两条四卡平均功率，右图为 QLoRA 减 LoRA。横轴保留原始相对位置，跨行纵轴独立。',fontsize=10)
        fig.legend(handles=[Line2D([0],[0],color=C[0],lw=2,label='LoRA'),Line2D([0],[0],color=C[1],lw=2,ls='--',label='QLoRA')],loc='upper right',bbox_to_anchor=(.98,1-.20/H),ncol=2,frameon=False)
        fig.subplots_adjust(left=.075,right=.968,top=1-1.25/H,bottom=.64/H,wspace=.23,hspace=.9)
        fig.savefig(O/f'figures/r03_pairs_{1+i//8:02}.png');plt.close(fig)
    print('all pair curves drawn before cross-pair summary',flush=True)
def quant(x,p):
    if not x:return ''
    z=sorted(x);t=(len(z)-1)*p;i=int(t)
    return z[i]+(t-i)*(z[min(i+1,len(z)-1)]-z[i])
def weighted(v,w):
    if not v:return ''
    return math.fsum(x*y for x,y in zip(v,w))/math.fsum(w)
def summarize(table):
    result=[]
    for remove in (0,1):
        pop=[r for r in table if r['first_removed']==remove]
        for by in ['all','gpu','precision_status','save_status']:
            groups=collections.defaultdict(list)
            for r in pop:groups[r.get(by,'all')].append(r)
            for name,g in groups.items():
                obs=[v for v in g if v['common_windows']]
                diff=[v['diff_W4'] for v in obs]
                counts=collections.Counter(v['model'] for v in obs)
                result.append(dict(first_removed=remove,by=by,category=name,total_pairs=len(g),n_scored=len(obs),n_models=len(counts),
                     n_windows=sum(v['common_windows'] for v in obs),seconds=sum(v['valid_s'] for v in obs),
                     mean_W4=st.fmean(diff) if diff else '',median_W4=quant(diff,.5),q25_W4=quant(diff,.25),q75_W4=quant(diff,.75),
                     positive=sum(x>1e-5 for x in diff),ties=sum(abs(x)<=1e-5 for x in diff),negative=sum(x< -1e-5 for x in diff),
                     seconds_weight_W4=weighted(diff,[v['valid_s'] for v in obs]),model_equal_W4=weighted(diff,[1/counts[v['model']] for v in obs]),
                     min_W4=min(diff,default=''),max_W4=max(diff,default='')))
    write(B/'pair_summary.csv',result)
    print('pair summaries',[(r['n_scored'],r['n_windows'],r['mean_W4'],r['positive']) for r in result if r['by']=='all'])



METRICS=['mae_W4','sum_abs_kWh','net_abs_kWh','visible_abs_kWh']
def score(J,fixed,truth):
    sk=[];details=[];smap={};members={};keyset=[];refs=collections.defaultdict(set)
    for pred in fixed:
        k=pred['run_id'];spec=pred['branch'];pr=pred['protocol'];W=pred['level_W4']
        dat=[];obs=list(truth[k].values())
        for v in obs:
            usable=bool(v['valid_s']) and W!=''
            err=W-v['actual_W4'] if usable else ''
            r=dict(protocol=pr,run_id=k,branch=spec,**v,predicted_W4=W,error_W4=err,
                  signed_kWh=err*v['valid_s']/3.6e6 if usable else '')
            details.append(r)
            if usable and v['eligible']:dat.append(r)
        vis=[r for r in obs if r['valid_s']>0]
        sec=sum(r['valid_s'] for r in dat)
        vissec=math.fsum(r['valid_s'] for r in vis)
        absJ=math.fsum(abs(r['error_W4'])*r['valid_s'] for r in dat)
        Jdiff=math.fsum(r['error_W4']*r['valid_s'] for r in dat)
        act=math.fsum(r['actual_W4']*r['valid_s'] for r in dat)
        allE=math.fsum(r['actual_W4']*r['valid_s'] for r in vis)/3.6e6
        full=vissec*W/3.6e6 if vis and W!='' else ''
        row=dict(protocol=pr,run_id=k,branch=spec,gpu=J[k]['gpu'],method=J[k]['method'],model=J[k]['model'],n_windows=len(dat),valid_s=sec,
                  card_h=sec/900,visible_s=vissec,visible_h4=vissec/900,tail_s=sum(r['valid_s'] for r in vis if r['tail']),n_history=pred['n'],
                  fallback=pred['fallback'],abstain=pred['abstain'],actual_W4=act/sec if sec else '',pred_W4=W,mae_W4=absJ/sec if sec else '',
                  bias_W4=Jdiff/sec if sec else '',actual_kWh=act/3.6e6 if sec else '',sum_abs_kWh=absJ/3.6e6 if sec else '',
                  net_abs_kWh=abs(Jdiff)/3.6e6 if sec else '',signed_kWh=Jdiff/3.6e6 if sec else '',
                  visible_obs_kWh=allE if vis else '',visible_pred_kWh=full,visible_abs_kWh=abs(full-allE) if full!='' else '',
                  wape_pct=absJ*100/act if act else '',worst_window=max(dat,key=lambda x:abs(x['error_W4']))['window_id'] if dat else '',
                  window_set=digest([(r['start_s'],r['end_s'],r['valid_s']) for r in dat]))
        sk.append(row);smap[pr,k,spec]=row;members[pr,k,spec]=pred
        for j in ids(pred['donor_ids']):refs[pr,spec,j].add(k)
    write(B/'scores.csv',sk);write(B/'prediction_windows.csv',details)
    write(B/'shared.csv',[dict(protocol=pr,branch=spec,donor=j,donor_gpu=J[j]['gpu'],donor_method=J[j]['method'],n_targets=len(ks),
            n_peft_targets=sum(J[u]['method']!='full' for u in ks),target_ids='|'.join(sorted(ks))) for (pr,spec,j),ks in sorted(refs.items())])
    paired={r['run_id']:bool(r['pair_id']) for r in read(B/'objects.csv')}
    compare=[];methods=[];loo=[];figdata=[]
    for mode in ['same','exclude_model']:
        for b,c in [('B0','B1'),('B1','add_method')]+([('B2','B3'),('add_method','B2')] if mode=='same' else []):
            aligned={}
            for k,r in J.items():
                pred=members[mode,k,c];base=members[mode,k,b];a=smap[mode,k,b];d=smap[mode,k,c]
                ok=bool(a['valid_s'] and d['valid_s']);gain=a['mae_W4']-d['mae_W4'] if ok else ''
                if ok:assert a['window_set']==d['window_set']
                methods.append(dict(split_id=pred['split_id'],run_id=k,group_id=r['group_id'],gpu=r['gpu'],target_method=r['method'],model=r['model'],
                             protocol=mode,baseline=b,candidate=c,excluded_model=r['model'] if mode=='exclude_model' else '',
                             candidates_before=pred['candidates'],donors_before=base['donor_ids'],donors_after=pred['donor_ids'],fallback=pred['fallback'],
                             scored=int(ok),n_windows=d['n_windows'] if ok else 0,mae_ref_W4=a['mae_W4'],mae_new_W4=d['mae_W4'],gain_W4=gain,
                             ref_abs_kWh=a['sum_abs_kWh'],new_abs_kWh=d['sum_abs_kWh'],evidence='results/r03/scores.csv'))
                aligned[k]=a,d
                if b=='B1' and r['method']!='full':
                    figdata.append(dict(protocol=mode,run_id=k,method=r['method'],gpu=r['gpu'],mae_ref_W4=a['mae_W4'],mae_new_W4=d['mae_W4'],gain_W4=gain,paired=int(paired[k])))
            buckets=collections.defaultdict(list)
            for k,r in J.items():
                names=[r['method'],'all']
                if r['method']!='full':
                    names+=['peft', 'peft_paired' if paired[k] else 'peft_unpaired']
                    if not aligned[k][0]['fallback'] and not aligned[k][1]['fallback'] and not aligned[k][1]['abstain']:names+=['peft_match_only']
                for cohort in names:
                    for group in ['all',r['gpu']]:buckets[cohort,group].append(k)
            for (cohort,group),allkeys in buckets.items():
                for metric in METRICS:
                    unit='W4' if metric=='mae_W4' else 'kWh'
                    tolerance=1e-5 if unit=='W4' else 1e-9
                    ref=[k for k in allkeys if aligned[k][0][metric]!='']
                    new=[k for k in allkeys if aligned[k][1][metric]!='']
                    keys=[k for k in ref if k in new]
                    v=[aligned[k][0][metric] for k in keys];w=[aligned[k][1][metric] for k in keys];gain=[x-y for x,y in zip(v,w)]
                    for wt in (['job','card_h'] if unit=='W4' else ['job']):
                        weights=[1 if wt=='job' else aligned[k][0]['card_h'] for k in keys]
                        wl=min(gain) if gain else ''
                        compare.append(dict(task='R03',protocol=mode,cohort=cohort,group=group,domain='export4',scale_s=0 if metric=='visible_abs_kWh' else 900,
                             metric=metric,unit=unit,reference=b,candidate=c,weighting=wt,n_total=len(allkeys),n_reference=len(ref),n_candidate=len(new),n_common=len(keys),
                             n_common_windows=sum(aligned[k][0]['n_windows'] for k in keys) if metric!='visible_abs_kWh' else len(keys),
                             n_fallback=sum(bool(aligned[k][1]['fallback']) and not aligned[k][1]['abstain'] for k in allkeys),n_abstain=sum(bool(aligned[k][1]['abstain']) for k in allkeys),
                             mean_ref=weighted(v,weights),mean_candidate=weighted(w,weights),mean_gain=weighted(gain,weights),median_gain=quant(gain,.5),
                             q25_gain=quant(gain,.25),q75_gain=quant(gain,.75),wins=sum(x>tolerance for x in gain),ties=sum(abs(x)<=tolerance for x in gain),
                             losses=sum(x< -tolerance for x in gain),worst_id=keys[gain.index(wl)] if gain and wl< -tolerance else '',
                             worst_loss=-wl if gain and wl< -tolerance else 0 if gain else '',evidence='results/r03_method.csv' if unit=='W4' else 'results/r03/scores.csv'))
                if b=='B1' and cohort in ('lora','qlora','peft') and group=='all':
                    for model in sorted({J[k]['model'] for k in allkeys}):
                        hold=[k for k in allkeys if J[k]['model']==model and aligned[k][1]['mae_W4']!='']
                        rest=[k for k in allkeys if k not in hold and aligned[k][1]['mae_W4']!='']
                        mg=lambda z:st.fmean(aligned[k][0]['mae_W4']-aligned[k][1]['mae_W4'] for k in z) if z else ''
                        loo.append(dict(protocol=mode,cohort=cohort,model=model,n_targets=len(hold),targets='|'.join(hold),model_gain_W4=mg(hold),rest_n=len(rest),rest_gain_W4=mg(rest)))
    write(B.parent/'r03_method.csv',methods);write(B.parent/'r03_comparisons.csv',compare)
    write(B/'model_sensitivity.csv',loo);write(B/'gain.csv',figdata);plot_gains(figdata)
    print('method results',[(r['protocol'],r['cohort'],r['mean_ref'],r['mean_candidate'],r['mean_gain']) for r in compare
        if r['cohort'] in ('peft','full','all','lora','qlora') and r['reference']=='B1' and r['group']=='all' and r['metric']=='mae_W4' and r['weighting']=='job'])
def plot_gains(data):
    plt=graphics()
    fig,ax=plt.subplots(2,1,figsize=(14.8,7.6));fig.subplots_adjust(top=.8,bottom=.16,left=.074,right=.98,hspace=.6)
    fig.text(.06,.924,'已知微调方法的刻钟误差变化，逐作业对照',fontsize=17,weight='bold',color='#17304b')
    fig.text(.06,.87,'X04 导出四卡   /   相对起点完整刻钟 MAE   /   正值表示误差下降，负值表示误差上升。每组保持同一目标顺序。',fontsize=11,color='#3b586b')
    from matplotlib.lines import Line2D
    for c,method in zip(ax,['lora','qlora']):
        a=sorted([r for r in data if r['method']==method and r['protocol']=='same'],key=lambda z:(z['gpu'],z['run_id']))
        b={r['run_id']:r for r in data if r['protocol']=='exclude_model'}
        c.set_title('LoRA' if method=='lora' else 'QLoRA',loc='left');c.axhline(0,color='#38536d',lw=.7);c.set_ylabel('MAE 改善（W）')
        c.set_xticks(range(len(a)),[r['run_id'][-3:] for r in a],rotation=60,fontsize=8)
        c.set_xlim(-.65,len(a)-.35)
        for i,r in enumerate(a):
            v=r['gain_W4'];w=b[r['run_id']]['gain_W4']
            if not i or a[i-1]['gpu']!=r['gpu']:
                c.text(i-.35,.91,r['gpu'],transform=c.get_xaxis_transform(),weight='bold',size=8.5)
                if i:c.axvline(i-.5,color='#9da9bb',ls='--',lw=.7)
            if v!='' and w!='':
                c.plot([i-.14,i+.14],[v,w],lw=1,color='#7d98a8')
                c.scatter(i-.14,v,s=22,color=C[0],zorder=3);c.scatter(i+.14,w,s=22,color=C[1],marker='D',zorder=3)
        c.set_ylim(-140,160)
    ax[1].set_xlabel('X04 作业编号后 3 位（按硬件和编号排列）')
    fig.legend(handles=[Line2D([0],[0],marker=mr,color=C[j],lw=0,label=label) for j,(mr,label) in enumerate([('o','同档整组留一'),('D','再排除完整同名模型')])],loc='upper right',bbox_to_anchor=(.98,.964),ncol=2,frameon=False)
    fig.savefig(O/'figures/r03_method.png');plt.close(fig)
if __name__=='__main__':main()
