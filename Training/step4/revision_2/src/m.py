"""Compare the archived floating-point representative with exact median selection.
Work only on Step4's S01 H100 SD folds. Never train a forecasting model.
"""
from pathlib import Path
import argparse,csv,hashlib,importlib.util,json,math,os,random,statistics as st,sys
from collections import defaultdict,Counter
from decimal import Decimal
import numpy as np
METHODS=('constant','matched','blocks')
RULES=('frozen','corrected')
TIME=1e-6; W=1e-5; KWH=1e-9
def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f:yield from csv.DictReader(f)
def save(p,records):
    records=list(records)
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        out=csv.DictWriter(f,list(records[0]),lineterminator='\n')
        out.writeheader();out.writerows(records)
def dump(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def check(x,y,eps=W):
    assert abs(float(x)-float(y))<=eps,(x,y,eps)
def setup():
    global O,S,V,R,A,U,X,F,J,H,folds
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
    p.add_argument('--part',choices=['all','legacy','seal','view','score'],default='all')
    a=p.parse_args();O=a.out.resolve();R=a.repo.resolve()
    root=Path(__file__).resolve().parents[1]
    assert O==root or O.is_relative_to(root/'.runtime')
    S=R/'Training/step4';V=S/'revision';A=O/'audit';U=O/'results';X=U/'m';F=O/'figures'
    for d in (X,A,F):d.mkdir(parents=True,exist_ok=True)
    J={r['run_id']:r for r in read(S/'results/jobs.csv') if r['source']=='S01' and r['task']=='SD' and r['quality']=='full' and r['gpu']=='H100'}
    assert len(J)==len({z['group_id'] for z in J.values()})==25
    H={r['run_id']:r for r in read(S.parent/'step3/revision/results/jobs.csv') if r['run_id'] in J}
    folds=defaultdict(list)
    for r in read(S/'audit/splits.csv'):
        if r['protocol'] in ('same','prior') and r['source']=='S01':folds[r['split_id']].append(r)
    return a.part
FIELDS=['gpu','business','active_cards','group_id','cut']
def requests():
    for pr in ['same','prior']:
        for key,t in sorted(J.items()):
            sid=pr+'-'+key;fold=folds[sid]
            cut=t['start_local'] if pr=='prior' else ''
            assert [z['run_id'] for z in fold if z['role']=='test']==[key]
            ids=sorted(z['run_id'] for z in fold if z['role']=='train' and z['run_id'] in J)
            assert key not in ids and len(ids)==len(set(ids))
            assert ids==sorted(i for i,j in J.items() if j['group_id']!=t['group_id'] and j['business']==t['business'] and
                j['active_cards']==t['active_cards'] and j['gpu']==t['gpu'] and (not cut or j['end_local']<cut))
            req=dict(t,cut=cut)
            yield dict(protocol=pr,split_id=sid,run_id=key,group_id=t['group_id'],cards=int(t['active_cards']),cutoff=cut,
                       donor_ids='|'.join(ids),n_candidates=len(ids)),{f:req[f] for f in FIELDS},ids
def old_module():
    spec=importlib.util.spec_from_file_location('step4_archived',V/'src/r02.py')
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod
def legacy():
    old=old_module();locked={r['split_id']:r for r in read(V/'results/r02/locked.csv')}
    plan={(r['protocol'],r['run_id'],r['method']):r for r in read(V/'results/r02/plan.csv')}
    hist={k:dict(x,level=4*float(H[k]['per_card_full_W'])) for k,x in J.items()}
    T={};summary=[];ev=[];diags=[];weights=[]
    for pr,folder in [('same','transfer'),('prior','prior_transfer')]:
        T[pr]=defaultdict(list)
        for r in read(S/'results'/folder/'templates.csv'):
            if r['representative'] in J:
                T[pr][r['representative'],r['method']].append(tuple(float(r[f]) for f in ('start_s','end_s','power_W')))
    for info,req,ids in requests():
        sid=info['split_id'];pr=info['protocol'];key=info['run_id'];ref=locked[sid]
        obj=old.predict(req,{i:hist[i] for i in ids},ids,T[pr]);dg=old.digest(obj)
        assert obj['ids']==ids and ref['donor_ids']==info['donor_ids'] and dg==ref['digest']
        rep=obj.get('rep','');assert rep==ref['representative'] and obj['branch']==ref['branch']
        mid=float(np.median([hist[i]['level'] for i in ids])) if ids else None
        for i in ids:
            level=hist[i]['level'];dist=abs(level-mid)
            diags.append(dict(split_id=sid,donor=i,source_W_card=H[i]['per_card_full_W'],level_W4=level,
                level_hex=level.hex(),median_W4=mid,median_hex=mid.hex(),distance_W4=dist,distance_hex=dist.hex(),selected=int(i==rep)))
        for m in METHODS if ids else ():
            arr=obj['curves'][m];energy=sum((b-a)*v for a,b,v in arr)/3.6e6
            check(energy,plan[pr,key,m]['kWh4'],KWH)
            for j,(a,b,v) in enumerate(arr):
                ev.append(dict(protocol=pr,run_id=key,method=m,representative=rep,start_s=a,end_s=b,power_W4=v,
                               fallback=int(m!='constant' and j==len(arr)-1)))
        summary.append(dict(**info,frozen_rep=rep,frozen_branch=obj['branch'],frozen_median_W4=mid,
            frozen_level_W4=obj.get('level'),frozen_digest=dg,original_digest=ref['digest'],same_digest=1))
    assert len(summary)==len(locked)==50
    save(X/'legacy.csv',summary);save(X/'legacy_events.csv',ev);save(X/'legacy_distances.csv',diags)
    dump(A/'m_legacy.json',dict(entry='Training/step4/revision/src/r02.py:predict',source_sha256=sha(V/'src/r02.py'),
       old_prediction_digests_verified=len(summary),files={p.name:sha(p) for p in sorted(X.glob('legacy*.csv'))}))
    print('legacy origin matched',len(summary),'requests, forecasts',len(ev),'events',flush=True)

# Decimal is only used to parse text; products, distances and comparisons use integers.
def digits(value):
    if not isinstance(value,str):raise TypeError('use original decimal text')
    x=Decimal(value)
    if not x.is_finite() or x<0:raise ValueError('invalid power')
    _,ds,e=x.as_tuple()
    return int(''.join(str(d) for d in ds))*10**max(e,0),max(-e,0)
def fmt(n,s):
    if not s:return str(n)
    z=str(n).zfill(s+1)
    return (z[:-s]+'.'+z[-s:]).rstrip('0').rstrip('.')
def four(raw):
    n,s=digits(raw);return fmt(n*4,s)
def select(candidates):
    """Exact nearest-median representative. Receives one decimal level string per job."""
    if not candidates:return dict(branch='no_same_business_history',median_W4=None,min_distance_W4=None,tied_ids=[],representative=None)
    raw={x['run_id']:digits(x['level_W4']) for x in candidates}
    if len(raw)!=len(candidates):raise ValueError('duplicate donor identity')
    s=max(e for n,e in raw.values())
    scaled={i:n*10**(s-e) for i,(n,e) in raw.items()}
    v=sorted(scaled.values());n=len(v)
    mid2=v[(n-1)//2]+v[n//2]
    distances={i:abs(2*p-mid2) for i,p in scaled.items()}
    best=min(distances.values())
    tie=sorted(i for i,d in distances.items() if d==best)
    return dict(branch='exact',median_W4=fmt(mid2*5,s+1),min_distance_W4=fmt(best*5,s+1),tied_ids=tie,representative=tie[0])
def exercise():
    params={k:z for k,z in load(A/'inputs.json').items() if k.startswith('M')}
    records={};checks=[];rng=random.Random(2412)
    for key,bundle in params.items():
        data=bundle['candidates'];value=select(data);back=select(data[::-1])
        shuffled=data.copy();rng.shuffle(shuffled);alt=select(shuffled)
        assert value==alt==back
        records[key]=value
        dump(A/f'm_samples/{key}.json',dict(entry='src/m.py:select',version='corrected',inputs=bundle,result=value,
                                       reverse=back,shuffled_inputs=shuffled,shuffled_result=alt))
    assert len(records)==8
    dump(A/'m_actual.json',records)
    # Only after actual results have been saved: independently compare using rational arithmetic.
    from fractions import Fraction
    for k,z in params.items():
        r=records[k];d={v['run_id']:Fraction(v['level_W4']) for v in z['candidates']}
        if d:
            mid=st.median(d.values());dist=min(abs(v-mid) for v in d.values())
            ids=sorted(i for i,v in d.items() if abs(v-mid)==dist)
            assert Fraction(r['median_W4'])==mid and Fraction(r['min_distance_W4'])==dist
            assert r['representative']==ids[0] and r['tied_ids']==ids
            expected=ids[0]
        else:
            expected='no_same_business_history'
            assert not r['tied_ids'] and all(r[f] is None for f in ('median_W4','min_distance_W4','representative'))
        checks.append(dict(family='M',case_id=k,clock='',version='corrected',expected=expected,actual=r['representative'] or r['branch'],
          reason=r['branch'],identity_state='',n=len(d),valid_s='',mae_W='',group_W='',group_kWh='',unknown_card_h='',
          evidence=f'audit/m_samples/{k}.json',verdict='PASS'))
    save(A/'m_cases.csv',checks)
def shape(scale):
    for r in read(S/'results/shape/windows.csv'):
        if r['run_id'] in J and r['origin_s']=='0' and r['scale_s']==str(scale):yield r
def build_template(minutes,headless):
    assert all(float(z['start_s'])==i*60 and 0<float(z['end_s'])-i*60<=60+TIME for i,z in enumerate(minutes))
    cutoff=300*math.floor(float(minutes[-1]['end_s'])/300)
    assert cutoff>=600 and cutoff<86400
    levels=[];blocks=[]
    for i in range(0,cutoff//60,5):
        g=minutes[i:i+5]
        assert len(g)==5 and all(z['tail']=='False' and float(z['end_s'])-float(z['start_s'])==60 for z in g)
        support=[float(z['valid_s']) for z in g]
        assert all(0<=s<=60+TIME for s in support) and sum(support)>0
        w=math.fsum(float(z['actual_W'])*d for z,d in zip(g,support) if d>0)/math.fsum(support)
        levels.append(w);blocks.append(dict(start_s=i*60,end_s=i*60+300,valid_s=math.fsum(support),
                   min_minute_s=min(support),n_missing=sum(s==0 for s in support),level_W4=w))
    fallback=float(four(headless));plateau=st.fmean(levels[1:])
    end=(cutoff,86400,fallback)
    curved=[(j*300,j*300+300,v) for j,v in enumerate(levels)]+[end]
    flat=[curved[0],(300,cutoff,plateau),end]
    return dict(blocks=curved,matched=flat),blocks
def predict(req,hist,minutes):
    """All inputs are fold-local. Target observations never enter history or its selection."""
    ids=sorted(i for i,d in hist.items() if d['gpu']==req['gpu'] and d['business']==req['business']
             and d['active_cards']==req['active_cards'] and d['group_id']!=req['group_id'] and
             (not req['cut'] or d['end_local']<req['cut']))
    choices=[dict(run_id=i,level_W4=four(hist[i]['per_card_full_W'])) for i in ids]
    result=select(choices)
    if not ids:return dict(choice=result,options=choices,curves={},blocks=[])
    rep=result['representative']
    curves,blocks=build_template(minutes[rep],hist[rep]['per_card_headless_W'])
    F=float(np.mean([4*float(hist[i]['per_card_full_W']) for i in ids]))
    curves['constant']=[(0,604800,F)]
    return dict(choice=result,options=choices,curves=curves,blocks=blocks)
def seal():
    for name,h in load(A/'m_legacy.json')['files'].items():assert sha(X/name)==h
    exercise()
    olds={z['split_id']:z for z in read(X/'legacy.csv')}
    archived=defaultdict(list)
    for z in read(X/'legacy_events.csv'):archived[z['protocol'],z['run_id'],z['method']].append(z)
    allminutes=defaultdict(list)
    for r in shape(60):allminutes[r['run_id']].append(r)
    history=[];selected=[];events=[];iso=[];reorder=[];template={};profile={};plans=[]
    rng=random.Random(2412)
    for info,request,ids in requests():
        sid=info['split_id'];old=olds[sid];k=info['run_id'];pr=info['protocol']
        hist={i:dict(J[i],per_card_full_W=H[i]['per_card_full_W'],per_card_headless_W=H[i]['per_card_headless_W']) for i in ids}
        minutes={i:allminutes[i] for i in ids}
        assert k not in hist and k not in minutes
        req=dict(J[k],cut=info['cutoff'],power_W='held',mask='held',valley='held',label='held')
        normal=predict(req,hist,minutes);dg=digest(normal)
        for action in ['delete','replace']:
            other=dict(request)
            if action=='replace':other.update({field:'poison' for field in req if field not in FIELDS})
            after=digest(predict(other,hist,minutes));assert dg==after
            iso.append(dict(split_id=sid,mode=action,permitted='|'.join(FIELDS),masked='|'.join(sorted(set(req)-set(FIELDS))),
                    target_not_in_history=1,target_not_in_minute_input=1,digest=dg,masked_digest=after,passed=1))
        ch=normal['choice'];options=normal['options'];shuffled=options.copy();rng.shuffle(shuffled)
        assert [z['run_id'] for z in options]==ids
        for action,rr in [('reverse',options[::-1]),('shuffle',shuffled)]:
            checksel=select(rr);assert ch==checksel
            reorder.append(dict(split_id=sid,order=action,input_ids='|'.join(z['run_id'] for z in rr),tied_ids='|'.join(checksel['tied_ids']),
              representative=checksel['representative'],identical=1))
        rep=ch['representative'];changed=int(old['frozen_rep']!=(rep or ''))
        reason=('no_same_business_history' if not rep else 'binary_distance_split' if changed else
                'same_tie_winner' if len(ch['tied_ids'])>1 else 'unique_nearest')
        selected.append(dict(**info,median_W4=ch['median_W4'],nearest_W4=ch['min_distance_W4'],tied_ids='|'.join(ch['tied_ids']),
           frozen_rep=old['frozen_rep'],corrected_rep=rep,changed=changed,reason=reason,frozen_digest=old['frozen_digest'],corrected_digest=dg,
           evidence='results/m/history.csv',branch=ch['branch'],frozen_median_W4=old['frozen_median_W4']))
        if not rep:continue
        assert old['frozen_rep'] in ch['tied_ids'] and rep in ids
        for row in options:
            i=row['run_id']
            history.append(dict(split_id=sid,donor=i,group_id=J[i]['group_id'],cards=J[i]['active_cards'],ended_at=J[i]['end_local'],
                   cutoff=info['cutoff'],source_W_card=H[i]['per_card_full_W'],level_W4=row['level_W4'],body_W_card=H[i]['per_card_headless_W'],
                   constant_weight=1/len(ids),tied=int(i in ch['tied_ids']),frozen=int(i==old['frozen_rep']),corrected=int(i==rep)))
        curves=normal['curves'];bs=normal['blocks'];cut=bs[-1]['end_s']
        assert template.setdefault(rep,bs)==bs
        profile[rep]=dict(representative=rep,full_card_text=H[rep]['per_card_full_W'],headless_card_text=H[rep]['per_card_headless_W'],
           fallback_W4=curves['matched'][-1][2],n_blocks=len(bs),complete_s=cut,valid_block_s=math.fsum(z['valid_s'] for z in bs),
           min_minute_s=min(z['min_minute_s'] for z in bs),tail_s=float(minutes[rep][-1]['end_s'])-cut,
           fallback_plan_s=86400-cut,plateau_W4=curves['matched'][1][2],eligible_history='original time contiguous',
           in_old_same=int(any(z['protocol']=='same' and z['frozen_rep']==rep for z in olds.values())))
        energy={}
        for method in METHODS:
            curve=curves[method];prev=archived[pr,k,method]
            E=math.fsum((b-a)*p for a,b,p in curve)/3.6e6
            energy[method]=E
            if method=='constant':
                assert curve[0][2]==float(old['frozen_level_W4'])
            elif not changed:
                assert len(curve)==len(prev)
                for (a,b,p),z in zip(curve,prev):
                    check(a,z['start_s'],TIME);check(b,z['end_s'],TIME);check(p,z['power_W4'])
            for a,b,w in curve:
                events.append(dict(protocol=pr,run_id=k,method=method,representative=rep,start_s=a,end_s=b,power_W4=w,
                             fallback=int(method!='constant' and a==cut)))
            E0=math.fsum((float(r['end_s'])-float(r['start_s']))*float(r['power_W4']) for r in prev)/3.6e6
            p24=E/7 if method=='constant' else E
            if method=='constant' or not changed:check(E0,p24,KWH)
            plans.append(dict(split_id=sid,method=method,frozen_rep=old['frozen_rep'],corrected_rep=rep,changed=changed,
                   frozen_kWh4_24h=E0,corrected_kWh4_24h=p24,corrected_kWh4_168h=E if method=='constant' else None,
                   frozen_kWh4_168h=E0*7 if method=='constant' else None,corrected_group_kWh_24h=p24*info['cards']/4,
                   new_fallback_W4=curves[method][-1][2] if method!='constant' else None))
        check(energy['matched'],energy['blocks'],KWH)
    files={'selection.csv':selected,'m/history.csv':history,'m/plans.csv':plans,'m/events.csv':events,'m/profiles.csv':list(profile.values()),
           'm/templates.csv':[dict(representative=i,**z) for i,seq in sorted(template.items()) for z in seq]}
    for name,z in files.items():save(U/name,z)
    save(A/'m_isolation.csv',iso);save(A/'m_reorder.csv',reorder)
    dump(A/'m_lock.json',{p.relative_to(O).as_posix():sha(p) for p in [U/n for n in files]+[X/'legacy_events.csv',A/'m_isolation.csv',A/'m_reorder.csv']})
    print('M sealed',len(selected),'requests,',len(plans),'plans,',len(history),'candidates,',len(iso),'isolation checks',flush=True)

def locked():
    for p,h in load(A/'m_lock.json').items():assert sha(O/p)==h
def view():
    locked()
    events=defaultdict(dict)
    for rule,name in zip(RULES,['legacy_events','events']):
        for e in read(X/(name+'.csv')):
            a,b=map(float,[e['start_s'],e['end_s']]);assert a%60==b%60==0
            if e['method']=='constant':b=86400
            rec=events[rule,e['protocol'],e['run_id'],e['method']]
            for ts in range(int(a),int(b),60):
                assert ts not in rec
                rec[ts]=(float(e['power_W4']),int(e['fallback']))
    minutes=defaultdict(list)
    for z in shape(60):minutes[z['run_id']].append(z)
    quarter={(z['run_id'],int(z['start_s'])):z for z in shape(900)}
    window=[];plot=[];bytime={}
    for row in read(U/'selection.csv'):
        if not row['corrected_rep']:continue
        pr=row['protocol'];k=row['run_id'];cards=int(row['cards'])
        for n in range(0,len(minutes[k]),15):
            g=minutes[k][n:n+15];x=n*60;y=float(g[-1]['end_s']);orig=quarter[k,x]
            seconds=[float(v['valid_s']) for v in g];v=math.fsum(seconds)
            assert all(int(t['start_s'])==x+60*j for j,t in enumerate(g))
            complete=len(g)==15 and all(float(z['end_s'])-float(z['start_s'])==60 for z in g)
            ok=complete and min(seconds)>=57
            assert (orig['eligible']=='True')==ok;check(y,orig['end_s'],TIME);check(v,orig['valid_s'],TIME)
            def integ(seq):return math.fsum(h*w for h,w in zip(seq,seconds) if w)
            real=integ(float(z['actual_W']) if d else 0 for z,d in zip(g,seconds))/v if v else None
            if v:check(real,orig['actual_W'])
            mask=digest([(z['start_s'],z['end_s'],z['valid_s'],z['eligible']) for z in g])
            assert bytime.setdefault((k,x),(y,v,real,mask))==(y,v,real,mask)
            for m in METHODS:
                atom=dict(protocol=pr,run_id=k,cards=cards,method=m,origin_s=0,start_s=x,end_s=y,valid_s=v,
                  eligible=int(ok),reason='' if ok else 'tail' if not complete else 'coverage',actual_W4=real,
                  comparison_key=f'{k}@0:{x}-{y}',evidence='results/m/observed_prediction.csv',
                  support_digest=mask,min_minute_s=min(seconds),n_minutes=len(g))
                for r in RULES:
                    curve=events[r,pr,k,m]
                    pieces=[curve[int(z['start_s'])] for z in g]
                    atom[r+'_pred_W4']=integ(a for a,_ in pieces)/v if v else None
                    atom[r+'_fallback_s']=integ(flag for _,flag in pieces)
                    atom[r+'_rep']=row[r+'_rep']
                window.append(atom)
                if k in ['N10742993','N10742994','N10742995','N10742996'] and m=='blocks':plot.append(atom)
    save(X/'observed_prediction.csv',window);save(X/'plot.csv',plot)
    os.environ.setdefault('MPLCONFIGDIR',str(O/'.runtime/m_mpl'))
    import matplotlib as mpl
    mpl.use('Agg')
    from matplotlib import pyplot as plt,font_manager as fm
    fonts={x.name for x in fm.fontManager.ttflist}
    mpl.rcParams.update({'font.family':next(k for k in ['Microsoft YaHei','Noto Sans CJK SC','PingFang SC','SimHei'] if k in fonts),
       'font.size':11,'axes.unicode_minus':False,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,
       'axes.spines.bottom':False,'axes.axisbelow':True,'axes.labelcolor':'#20374b','text.color':'#193850',
       'xtick.color':'#4c677a','ytick.color':'#4c677a'})
    fig,ax=plt.subplots(2,2,figsize=(14.6,9.4))
    fig.subplots_adjust(top=.800,left=.065,right=.982,bottom=.12,wspace=.125,hspace=.45)
    fig.suptitle('32 卡扩散训练  /  等距时选择哪条历史，会怎样改变分段预测？',x=.026,y=.98,ha='left',size=20,weight='bold')
    fig.text(.026,.906,'S01 H100    ·    Stable Diffusion v2    ·    每节点四卡均值按 8 个节点还原为整组功率    ·    15 分钟平均值',fontsize=12)
    series=[('实测','same','actual_W4','#163b56','-',3.6),('原留一','same','frozen_pred_W4','#188a83',(0,(5,2)),2.5),
             ('修订留一','same','corrected_pred_W4','#c45123','-',2.3),('先结束','prior','corrected_pred_W4','#7359ab',(0,(2,2)),2.5)]
    for i,k in enumerate(sorted({r['run_id'] for r in plot})):
        a=ax.flat[i];h={pr:[r for r in plot if r['run_id']==k and r['protocol']==pr and r['eligible']] for pr in ('same','prior')}
        key=h['same'][0];p=h['prior'][0]
        a.text(0,1.135,k+('   ·   对照' if i==0 else ''),weight='bold',size=14,transform=a.transAxes)
        a.text(0,1.035,f"留一代表   {key['frozen_rep']}  →  {key['corrected_rep']}      先结束代表   {p['corrected_rep']}",transform=a.transAxes,size=10)
        for label,pr,field,color,sty,lw in series:
            for j,z in enumerate(h[pr]):
                x,y=z['start_s']/60,z['end_s']/60;w=z[field]*.008
                a.plot([x,y],[w,w],color=color,lw=lw,ls=sty,solid_capstyle='butt',label=label if j==0 else None)
                if j>0 and h[pr][j-1]['end_s']==z['start_s']:
                    a.plot([x,x],[h[pr][j-1][field]*.008,w],color=color,lw=lw*.65,ls=sty,alpha=.65)
        for x in range(0,60,15):
            if not any(z['start_s']==x*60 for z in h['same']):
                a.axvspan(x,x+15,color='#f1f4f8');a.text(x+7.5,15.75,'无完整窗',color='#60768c',ha='center',size=10)
        a.set_xlim(0,60);a.set_ylim(11.8,19.25);a.set_xticks(range(0,61,15));a.set_yticks(range(12,20));a.grid(axis='y',color='#dae4ec')
        if i%2==0:a.set_ylabel('32 卡整组（kW）')
        if i>=2:a.set_xlabel('距记录起点（分钟）')
    fig.legend(*ax.flat[0].get_legend_handles_labels(),loc='upper right',bbox_to_anchor=(.988,.956),frameon=False,ncol=4,columnspacing=1.4)
    fig.text(.026,.029,'灰区不进入主分。993 的两条留一预测重合。先结束与留一使用相同目标和合格窗口，先结束不保证当时可读取。',size=10,color='#4c677a')
    img=F/'m_common32.png';fig.savefig(img,dpi=160,metadata={'Software':'Step4 revision 2'});plt.close(fig)
    dump(A/'m_view.json',{p.relative_to(O).as_posix():sha(p) for p in (X/'observed_prediction.csv',X/'plot.csv',img)})
    print('M view ready',len(plot),'rows including tails',flush=True)

def score():
    locked()
    for p,h in load(A/'m_view.json').items():assert sha(O/p)==h
    def series(data):return {(r['protocol'],r['run_id'],r['method']):r for r in data if r['cohort']!='same11'}
    oldjobs=series(read(V/'results/r02_jobs.csv'))
    oldwin={(r['protocol'],r['run_id'],r['method'],float(r['start_s'])):r for r in read(V/'results/r02_windows.csv') if r['cohort']!='same11'}
    window=[];groups=defaultdict(list);checks=[];keys={}
    for r in read(X/'observed_prediction.csv'):
        pr,k,m=r['protocol'],r['run_id'],r['method'];g=pr,k,m
        den=int(r['cards'])/14400000;v=float(r['valid_s']);eligible=int(r['eligible'])
        wkey=(*g,float(r['start_s']));ref=oldwin[wkey]
        check(r['end_s'],ref['end_s'],TIME);check(v,ref['valid_s'],TIME)
        assert r['eligible']==ref['eligible'] and r['reason']==ref['reason'] and r['frozen_rep']==ref['representative']
        if v:
            y=float(r['actual_W4']);check(y,ref['actual_W4']);check(r['frozen_pred_W4'],ref['predicted_W4'])
            check(r['frozen_fallback_s'],ref['fallback_s'],TIME)
        for version in RULES:
            err=float(r[version+'_pred_W4'])-y if v else None
            r[version+'_abs_W4']=abs(err) if v else None
            r[version+'_abs_group_kWh']=abs(err)*v*den if v else None
            r[version+'_group_abs_kWh']=r[version+'_abs_group_kWh']  # Template spelling, same non-additive quantity
            r[version+'_signed_group_kWh']=err*v*den if v else None
        if v:check(r['frozen_signed_group_kWh'],ref['signed_group_kWh'],KWH)
        r['evidence']='results/m/observed_prediction.csv'
        vals=(v,eligible,r['actual_W4'],r['support_digest'])
        assert keys.setdefault(r['comparison_key'],vals)==vals
        window.append(r);groups[g].append(r)
    assert len(window)==len(oldwin)
    save(U/'paired_windows.csv',window)
    jobs=[];common=sorted(k for pr,k,m in groups if pr=='prior' and m=='blocks')
    for (pr,k,m),seq in groups.items():
        good=[z for z in seq if int(z['eligible'])];v=math.fsum(float(z['valid_s']) for z in good)
        a=seq[0];n=int(a['cards']);old=oldjobs[pr,k,m]
        r=dict(protocol=pr,run_id=k,cards=n,common11=int(k in common),method=m,n_windows=len(good),valid_s=v,
            frozen_rep=a['frozen_rep'],corrected_rep=a['corrected_rep'],comparison_key=k+'@0/'+m,
            common_window_digest=digest([(z['comparison_key'],z['valid_s'],z['actual_W4'],z['support_digest']) for z in good]))
        for rule in RULES:
            mae=math.fsum(z[rule+'_abs_W4']*float(z['valid_s']) for z in good)/v
            e=math.fsum(z[rule+'_abs_group_kWh'] for z in good)
            r[rule+'_mae_W4']=mae;r[rule+'_group_mae_kW']=mae*n/4000
            r[rule+'_group_abs_kWh']=e
            r[rule+'_group_net_abs_kWh']=abs(math.fsum(z[rule+'_signed_group_kWh'] for z in good))
            r[rule+'_group_visible_abs_kWh']=abs(math.fsum(z[rule+'_signed_group_kWh'] for z in seq if z[rule+'_signed_group_kWh'] is not None))
            r[rule+'_fallback_s']=math.fsum(float(z[rule+'_fallback_s']) for z in good)
            check(mae*n*v/14400000,e,KWH)
        r['delta_new_minus_old_W4']=r['corrected_mae_W4']-r['frozen_mae_W4']
        r['rep_changed']=int(r['frozen_rep']!=r['corrected_rep'])
        r['delta_new_minus_old_group_kWh']=r['corrected_group_abs_kWh']-r['frozen_group_abs_kWh']
        if m=='constant' or not r['rep_changed']:
            check(r['delta_new_minus_old_W4'],0);check(r['delta_new_minus_old_group_kWh'],0,KWH)
        assert r['n_windows']==int(old['n_windows'])
        check(v,old['valid_s'],TIME);check(r['frozen_mae_W4'],old['mae_A_W4']);check(r['frozen_group_abs_kWh'],old['sum_abs_kWh'],KWH)
        check(r['frozen_group_mae_kW']*1000/n*4, float(old['group_mae_kW'])*1000/n*4)
        checks.append(dict(protocol=pr,run_id=k,method=m,old_n_windows=old['n_windows'],derived_n_windows=len(good),
             old_mae_W4=old['mae_A_W4'],derived_mae_W4=r['frozen_mae_W4'],old_abs_kWh=old['sum_abs_kWh'],
             derived_abs_kWh=r['frozen_group_abs_kWh'],delta_W4=r['frozen_mae_W4']-float(old['mae_A_W4']),
             delta_kWh=r['frozen_group_abs_kWh']-float(old['sum_abs_kWh']),verdict='PASS'))
        jobs.append(r)
    save(U/'paired_jobs.csv',jobs);save(A/'m_legacy_scores.csv',checks)
    jmap={(r['protocol'],r['run_id'],r['method']):r for r in jobs}
    for k in common:
        for m in METHODS:
            assert jmap['same',k,m]['common_window_digest']==jmap['prior',k,m]['common_window_digest']
    summarize(jobs,jmap,common)
def summarize(jobs,Jmap,common):
    def level(version,pr,k,m='blocks'):return Jmap[pr,k,m][version+'_mae_W4']
    def mean(values):return st.fmean(values)
    def sels(cohort):
        return [r for r in jobs if r['protocol']==('prior' if cohort=='prior11' else 'same') and (cohort=='same25' or r['common11'])]
    co=[];reps=[];contrast=[];decomp=[];catalog=[]
    for rule in RULES:
        for cohort in ['same25','same11','prior11']:
            sample=sels(cohort);pr=sample[0]['protocol']
            ids=[r['run_id'] for r in sample if r['method']=='blocks']
            buckets=defaultdict(list)
            for k in ids:buckets[Jmap[pr,k,'blocks'][rule+'_rep']].append(k)
            gain={k:level(rule,pr,k,'matched')-level(rule,pr,k) for k in ids}
            def avg(d,weight):
                if weight=='job':return mean(d.values())
                return mean(mean(d[k] for k in sub) for sub in buckets.values())
            for rep,targets in buckets.items():
                reps.append(dict(rule=rule,cohort=cohort,representative=rep,n_jobs=len(targets),target_ids='|'.join(targets),
                    n_windows=sum(Jmap[pr,k,'blocks']['n_windows'] for k in targets),
                    matched_W4=mean(level(rule,pr,k,'matched') for k in targets),blocks_W4=mean(level(rule,pr,k) for k in targets),
                    gain_W4=mean(gain[k] for k in targets)))
            for weighting in ['job','representative']:
                for m in METHODS:
                    g=[r for r in sample if r['method']==m]
                    def weighted(field):return avg({z['run_id']:z[rule+field] for z in g},weighting)
                    co.append(dict(rule=rule,cohort=cohort,weighting=weighting,method=m,n_jobs=len(ids),n_windows=sum(z['n_windows'] for z in g),
                        n_reps=len(buckets),mae_W4=weighted('_mae_W4'),group_mae_kW=weighted('_group_mae_kW'),
                        sum_abs_group_kWh=math.fsum(z[rule+'_group_abs_kWh'] for z in g),matched_minus_blocks_W4=avg(gain,weighting),
                        wins=sum(d>W for d in gain.values()),ties=sum(abs(d)<=W for d in gain.values()),
                        losses=sum(d< -W for d in gain.values()),median_gain_W4=st.median(gain.values()),evidence='results/paired_jobs.csv',
                        valid_s=math.fsum(z['valid_s'] for z in g),wtl_basis='jobs, matched minus blocks',max_loss_W4=max(0,-min(gain.values()))))
        for key in common:
            a=Jmap['same',key,'blocks'];p=Jmap['prior',key,'blocks']
            contrast.append(dict(rule=rule,run_id=key,cards=a['cards'],n_windows=a['n_windows'],valid_s=a['valid_s'],
                same_rep=a[rule+'_rep'],prior_rep=p[rule+'_rep'],same_blocks_W4=level(rule,'same',key),prior_blocks_W4=level(rule,'prior',key),
                prior_minus_same_W4=level(rule,'prior',key)-level(rule,'same',key),
                same_gain_W4=level(rule,'same',key,'matched')-level(rule,'same',key),
                prior_gain_W4=level(rule,'prior',key,'matched')-level(rule,'prior',key),common_window_digest=a['common_window_digest']))
        focus={'N10742994','N10742995','N10742996'}
        for name,sub in [('994-996',focus),('others',set(common)-focus),('common11',set(common))]:
            ids=sorted(sub)
            old=mean(level(rule,'same',i) for i in ids);new=mean(level(rule,'prior',i) for i in ids)
            decomp.append(dict(rule=rule,subgroup=name,ids='|'.join(ids),n_jobs=len(ids),weight=len(ids)/len(common),
                same_blocks_W4=old,prior_blocks_W4=new,prior_minus_same_W4=new-old,contribution_W4=(new-old)*len(ids)/len(common)))
        check(decomp[-3]['contribution_W4']+decomp[-2]['contribution_W4'],decomp[-1]['contribution_W4'])
    for row in read(V/'registry/models.csv'):
        if row['task_type']!='SD' or row['method'] not in ('matched','blocks'):continue
        c=int(row['group_size']);m=row['method']
        g=[r for r in sels('same25') if r['cards']==c and r['method']==m]
        old=mean(r['frozen_mae_W4'] for r in g);new=mean(r['corrected_mae_W4'] for r in g)
        check(old,row['metric'].split()[-1])
        assert row['status']=='offline'
        catalog.append(dict(model_id=row['model_id'],cards=c,method=m,n_jobs=len(g),n_windows=sum(z['n_windows'] for z in g),
            old_mae_W4=old,new_mae_W4=new,changed=int(abs(new-old)>W),status='offline',evidence='results/paired_jobs.csv',
            delta_new_minus_old_W4=new-old,changed_targets='|'.join(z['run_id'] for z in g if z['rep_changed']),old_catalog_text=row['metric']))
    assert len(catalog)==10
    save(U/'catalog_delta.csv',catalog);save(U/'cohorts.csv',co)
    save(X/'representatives.csv',reps);save(X/'contrast.csv',contrast);save(X/'contributions.csv',decomp)
    print('M score',len(jobs),len(co),len(catalog),flush=True)
if __name__=='__main__':
    part=setup()
    for action in [legacy,seal,view,score]:
        if part in ('all',action.__name__):action()
