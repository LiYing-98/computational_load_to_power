"""R04–R05 stage support and mechanism audit. Historical readers are imported read-only."""
import argparse, csv, hashlib, os, sys, math, json, zipfile, subprocess
from collections import defaultdict, Counter
from pathlib import Path
from itertools import combinations
from statistics import mean,median
for s in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[s]='1'
import numpy as np
import pandas as pd
from scipy.signal import periodogram,detrend

ML='10786e3c3b844c1138d6a702fc6c8ba1d376c7bb'
WX='e7d28b8af20d0e3ab7002d47cb5a57da2ca6d0f5'
MLE='https://raw.githubusercontent.com/mlcommons/training/'+ML+'/stable_diffusion/'
WXE='https://raw.githubusercontent.com/systems-power-review/AI-power-trace-explorer/'+WX+'/'
FETCH=[
 "https://raw.githubusercontent.com/mlcommons/training/10786e3c3b844c1138d6a702fc6c8ba1d376c7bb/stable_diffusion/ldm/data/tsv.py",
 "https://raw.githubusercontent.com/mlcommons/training/10786e3c3b844c1138d6a702fc6c8ba1d376c7bb/stable_diffusion/ldm/data/composable_data_module.py",
 "https://raw.githubusercontent.com/mlcommons/training/10786e3c3b844c1138d6a702fc6c8ba1d376c7bb/stable_diffusion/ldm/models/diffusion/ddim.py",
 "https://raw.githubusercontent.com/mlcommons/training/10786e3c3b844c1138d6a702fc6c8ba1d376c7bb/stable_diffusion/scripts/datasets/coco2014-validation-download-prompts.sh",
 "https://raw.githubusercontent.com/mlcommons/training/10786e3c3b844c1138d6a702fc6c8ba1d376c7bb/stable_diffusion/scripts/slurm/srun.sh",
 "https://raw.githubusercontent.com/systems-power-review/AI-power-trace-explorer/e7d28b8af20d0e3ab7002d47cb5a57da2ca6d0f5/backend/adapters/legacy.py",
 "https://raw.githubusercontent.com/systems-power-review/AI-power-trace-explorer/e7d28b8af20d0e3ab7002d47cb5a57da2ca6d0f5/backend/adapters/trace2flex.py",
 "https://raw.githubusercontent.com/systems-power-review/AI-power-trace-explorer/e7d28b8af20d0e3ab7002d47cb5a57da2ca6d0f5/backend/build_catalog.py",
 "https://raw.githubusercontent.com/systems-power-review/AI-power-trace-explorer/e7d28b8af20d0e3ab7002d47cb5a57da2ca6d0f5/backend/quality.py",
 "https://raw.githubusercontent.com/systems-power-review/AI-power-trace-explorer/e7d28b8af20d0e3ab7002d47cb5a57da2ca6d0f5/scripts/catalog_inventory.py",
 "https://raw.githubusercontent.com/systems-power-review/AI-power-trace-explorer/e7d28b8af20d0e3ab7002d47cb5a57da2ca6d0f5/README.md"
]
EP_RULES=[('short60',60,False,False),('short120',120,False,False),('short_clean',60,True,False),
          ('short_block',60,False,True),('short_clean_block',60,True,True),('long60',60,False,False),('long120',120,False,False),('long120_body',120,False,False)]
def safe(a,b):
    return a/b if b>1e-8 else np.nan
def med(arr):
    return np.median(arr) if len(arr) else np.nan
def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def digest(f):
    with f.open('rb') as src:return hashlib.file_digest(src,'sha256').hexdigest()
def dump(path,r):
    path.parent.mkdir(parents=True,exist_ok=True)
    data=pd.DataFrame(r)
    data.to_csv(path,index=False,encoding='utf-8-sig',lineterminator='\n',float_format='%.12g')
def groups(rows,cols):
    d=defaultdict(list)
    for r in rows:d[tuple(r[c] for c in cols.split())].append(r)
    return d

def sources(repo,Z,out):
    hist=repo/'Training/step3'
    needs=['Training/step3/src/traces.py','Training/step3/src/diagnostics.py','Training/step3/src/curves.py',
           'Training/step3/audit/protocol.md','Training/step3/audit/issues.csv','Training/step3/audit/up_mech.csv',
           'Training/step3/reports/mechanism.md','Training/step3/reports/final_report.md',
           'Training/step2/nlr/jobs.csv','Training/step2/survey/x04_runs.csv','Training/step2/survey/x04_curves.csv','Training/step2/extension/quality.csv',
           'Training/step1/sources/nlr_map.csv','Training/step1/sources/nlr_artifacts.csv','CPU/step2/01_data/archive_inventory.csv',
           'Training/step1/.runtime/survey/X04_tree','Training/step2/revision/results/z35/settings.csv','Training/step2/.runtime/survey/X04_catalog',
           'Training/step3/.runtime/mech/v40.zip','Training/step3/.runtime/mech/build_representative_v2_public_release.py']
    needs+=['Training/step3/results/'+k+'.csv' for k in ['detection','parameters','observed','local_dips','dips','runs','edges','mech/s01_scale','mech/x04_semantics','export_check']]
    trace=[]
    for n in needs:
        f=repo/n; trace.append(dict(path=n,sha256=digest(f),bytes=f.stat().st_size,role='本地历史只读'))
    def add_external(path,f,sha):
        raw=f.read_bytes()
        assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==sha
        trace.append(dict(path=path,sha256=digest(f),bytes=len(raw),role='同版增查，Git blob='+sha,
                     locator='.runtime/stage/'+f.name))
    tree=json.loads((repo/'Training/step1/.runtime/survey/X04_tree').read_text(encoding='utf-8-sig'))
    assert tree['sha']==WX
    wxid={x['path']:x['sha'] for x in tree['tree']}
    for u in FETCH:
        name=u.rsplit('/',1)[-1]
        if u.startswith(MLE):
            k='stable_diffusion/'+u[len(MLE):]
            blob=subprocess.check_output(['git','--git-dir='+str(hist/'.runtime/mech/training.git'),'rev-parse',ML+':'+k],env={**os.environ,'GIT_NO_LAZY_FETCH':'1'}).decode().strip()
        else:blob=wxid[u[len(WXE):]]
        add_external(u,Z/'.runtime/stage'/name,blob)
    inv=read(repo/'CPU/step2/01_data/archive_inventory.csv')
    refs=[r['member'] for r in inv if r['directory']=='0' and 'train' in r['member'].lower() and not r['member'].startswith('.git/')]
    archive=[dict(domain='S01',version='NLR312',path='CPU/step2/01_data/archive_inventory.csv',search_key='train 路径下 '+k,records=n,
             anchor='仪表帧相对首点，未找到应用时钟',finding='未辨认出逐作业训练入口、事件和时钟映射') for k,n in sorted(Counter(Path(m).suffix for m in refs).items())]
    with zipfile.ZipFile(hist/'.runtime/mech/v40.zip') as z:
        def line(p,i):return z.read('stable_diffusion/'+p).decode().splitlines()[i-1].strip()
        assert '30,000' in line('README.md',119) and '512,000' in line('README.md',248)
        assert 'batch_size: 8' in line('configs/train_32x08x02.yaml',126)
        assert 'default=10' in line('main.py',181) and 'validation_log_interval=opt.validation_log_interval' in line('main.py',584)
        assert 'validation_log_interval=1' in line('mlperf_logging_utils.py',81)
    for u in FETCH:
        loc=Z/'.runtime/stage'/u.rsplit('/',1)[-1]
        text=loc.read_text(encoding='utf-8-sig')
        keys=('validation','validation_log_interval','batch_size','val2014','timesteps') if u.startswith(MLE) else ('checkpoint_interval','ckpt_every','save_steps','parallelism','tensor_parallel_size')
        matches=[str(i+1) for i,s in enumerate(text.splitlines()) if any(k in s for k in keys)]
        archive.append(dict(domain='S01' if u.startswith(MLE) else 'X04',version=ML if u.startswith(MLE) else WX,path=u,
             search_key='|'.join(keys),records=len(matches),lines='|'.join(matches),anchor='参考实现，无运行时钟',
             finding='读取验证数据或采样代码，未取得NLR执行日志' if u.startswith(MLE) else '目录适配或发布说明，无本次训练按步写盘日志'))
    return trace,archive

def regroup(x,r,rule,limit,no_cut,strict):
    a,b=r.i,r.j
    start,end=x.e[a],x.e[b]
    idx=(end-start<5) if rule.startswith('short') else np.ones(len(a),bool)
    cens=(a==0)|(b==len(x.ok))|~x.ok[(a-1).clip(0)]|~x.ok[b.clip(max=len(x.ok)-1)]
    if no_cut:idx&=~cens
    if rule.endswith("_body"):idx&=(start>=300)&(end<=x.end-60)
    q=np.flatnonzero(idx)
    if not len(q):return [],cens
    change=np.diff(start[q])>limit
    if strict:change|=np.diff(x.block[a[q]])>0
    cuts=np.r_[0,np.flatnonzero(change)+1,len(q)]
    return [q[i:j] for i,j in zip(cuts[:-1],cuts[1:])],cens

def wave(y,lo,hi,t):
    # 0.5 s means integrated from the original linear signal. Longest gap-free block only.
    a=max(0,math.ceil(2*lo));b=min(len(y),math.floor(2*hi))
    cut=np.r_[a,np.flatnonzero(np.diff(np.isfinite(y[a:b])))+1+a,b]
    l,h=max(((i,j) for i,j in zip(cut[:-1],cut[1:]) if i<j and np.isfinite(y[i])),key=lambda z:z[1]-z[0],default=(a,a))
    v=y[l:h]
    ans=dict(raw_start_s=l/2,raw_end_s=h/2,grid_s=.5,grid_n=len(v))
    if len(v)<16 or np.ptp(v)<1e-5:return dict(**ans,wave_state='连续块不足或恒定')
    z=detrend(v)
    f,p=periodogram(z,fs=2.,window='hann')
    select=(f>=6/len(v))&(f<=.5)
    if not select.any():return dict(**ans,wave_state='分辨率不足')
    pk=np.argmax(p*select)
    ans.update(peak_T_s=1/f[pk],peak_share=p[pk]/p.sum())
    if not np.isfinite(t) or t>len(v)/6 or t<2:return dict(**ans,wave_state='无完整锚点或连续窗不足三周期')
    for factor,lab in [(.5,'half'),(1,'base'),(2,'double')]:
        d=int(round(2*factor*t))
        if d>=2 and d<=len(z)//3:ans['ACF_'+lab]=np.corrcoef(z[d:],z[:-d])[0,1]
    k=np.argmin(abs(f-1/t));ans['power_near_T']=p[max(1,k-1):k+2].sum()/p.sum()
    return dict(**ans,wave_state='独立功率路径，非独立作业')

def state_prefix(x,r):
    return {k:(np.r_[0,(x.v*m).cumsum()],np.r_[0,(x.p*x.v*m).cumsum()]) for k,m in [('H',r.high),('L',r.low),('X',~(r.low|r.high))]}

def episode(x,r,st,idx,cens,rule,no,previous,y):
    u,z=r.i[idx],r.j[idx]
    start=x.e[u];end=x.e[z]
    l,h=u[0],z[-1]
    a,b=x.e[l],x.e[h]
    s=x.V[h]-x.V[l];J=x.J[h]-x.J[l]
    ar=np.diff(start)
    clean=(~cens[idx[:-1]])&(~cens[idx[1:]])&(np.diff(x.block[u])==0)
    # A skipped eligible anchor is never counted as a complete cycle between retained anchors.
    ok=clean&(np.diff(idx)==1)&(ar>=4*x.dt-1e-9)&(np.diff(st['H'][0][u])>1e-7)
    cuts=np.flatnonzero(np.diff(np.r_[False,ok,False]))
    chain=max([(j-i,i,j) for i,j in zip(cuts[::2],cuts[1::2])],key=lambda x:x[0],default=(0,0,0))
    n,i,j=chain
    fields={}
    for lab,(W,E) in st.items():
        t=W[h]-W[l];fields[lab+'_s']=t;fields['P'+lab+'_W']=safe(E[h]-E[l],t)
    PP=sum(fields[k+'_s']*fields['P'+k+'_W'] for k in 'HLX' if fields[k+'_s']>1e-8)
    assert abs(PP-J)<.001,(x.key,a,PP-J)
    t=med(ar[ok])
    c_d=1-safe((end[:-1]-start[:-1])[ok].sum(),ar[ok].sum())
    summary=dict(run_id=x.key,rule=rule,episode_id=f'{x.key}:{rule}:{no:02d}',cards=x.n*4,start_s=a,end_s=b,valid_s=s,gap_s=max(0,b-a-s),
      n_valleys=len(idx),n_cycles=int(ok.sum()),T_s=t,D=safe(fields['H_s'],s),low_width_s=np.median(end-start),stage_W=J/s,recurrence_s=a-previous if previous is not None else None,
      censored=int(cens[idx].sum()),support='S01全窗；密集段与严格周期分列',evidence='../results/local_dips.csv' if rule.startswith('short') else '../results/dips.csv',
      span_s=b-a,span_fraction=(b-a)/x.end,valid_fraction=s/x.sec,energy4_kWh=J/3.6e6,energy_group_kWh=J*x.n/3.6e6,card_W=J/s/4,
      n_intervals=len(ar),median_spacing_s=med(ar),gap_pairs=int(np.count_nonzero(np.diff(x.block[u])>0)),strict_chain_n=n,
      strict_chain_fraction=(start[j]-start[i])/s if n else 0,qualifies_3=n>=3,strict_coverage=ar[ok].sum()/s,
      complete_two_state_D=c_d,card_valleys=x.n*4*len(idx),closure_J=PP-J,**fields)
    summary['amplitude_fraction']=safe(fields['PH_W']-fields['PL_W'],summary['stage_W'])
    wf=wave(y,a,b,t)
    warn=[]
    if not np.isfinite(summary['amplitude_fraction']):warn.append('缺高/低态')
    elif summary['amplitude_fraction']<.1:warn.append('幅差不足均值10%')
    if summary['censored']:warn.append('有截断谷')
    if summary['gap_s']>1e-6:warn.append('缺口')
    if a<300 or b>x.end-60:warn.append('触及边界区')
    if n<3:warn.append('连续链不足3周期')
    if summary['low_width_s']<1:warn.append('0.5秒网格窄谷欠采样风险')
    if np.isfinite(t) and np.isfinite(wf.get('peak_T_s',np.nan)):
        if abs(wf['peak_T_s']/t-1)>.15:warn.append('主谱峰异于谷距，查谐波或混叠')
    return {**summary,**wf,'watch':'|'.join(warn) or '无上述标志，原生刷新未知'}

def region_masks(x,sections,long):
    # Build a disjoint partition. Stage overlap counts in the union only once.
    cuts=[0.,300.,x.end-60,x.end]
    for r in sections:cuts.extend([r['start_s'],r['end_s']])
    for a,b in zip(x.e[long.i],x.e[long.j]):
        if a<300 or b>x.end-60:cuts.extend([a,b])
    cuts=np.unique(cuts)
    t,y=x.sums(cuts[:-1],cuts[1:])
    mid=.5*(cuts[1:]+cuts[:-1])
    short=np.zeros(mid.shape,bool);length=short.copy()
    for r in sections:
        inside=(mid>=r['start_s'])&(mid<r['end_s'])
        if r['rule']=='short60':short|=inside
        else:length|=inside
    edge=(mid<300)|(mid>=x.end-60)
    omitted=edge&(np.searchsorted(x.e[long.i],mid)>np.searchsorted(x.e[long.j],mid))
    each={'front':mid<300,'short':~edge&short&~length,'long':~edge&length&~short,
          'intersection':~edge&short&length,'outside':~edge&~short&~length,'rear':mid>=x.end-60}
    assert np.all(sum(each.values())==1)
    union={'front':mid<300,'dense':~edge&(short|length),'outside':each['outside'],'rear':each['rear']}
    rows=[]
    for name,masks in [('partition',each),('all',union),('omitEdges',union)]:
        keep=~omitted if name=='omitEdges' else np.ones_like(edge)
        den=t[keep].sum()
        P=y[keep].sum()/den
        line=dict(run_id=x.key,cards=4*x.n,scheme=name,mean_card_W=P/4,valid_s=den,group_kWh=y[keep].sum()*x.n/3.6e6)
        total=0.
        for label,m in masks.items():
            v=t[m&keep].sum();j=y[m&keep].sum()
            line[label+'_s']=v;line[label+'_share']=v/den;line[label+'_W']=safe(j,v)/4
            line[label+'_contribution_W']=j/den/4
            total+=line[label+'_contribution_W']
        line['residual_W']=total-P/4
        assert abs(total-P/4)<1e-7
        rows.append(line)
    return rows

def decomposition(regions):
    result=[]
    for (cards,scheme),g in groups(regions,'cards scheme').items():
        if scheme=='partition':continue
        for a,b in combinations(g,2):
            row=dict(cards=cards,scheme=scheme,first=a['run_id'],second=b['run_id'],delta_W=b['mean_card_W']-a['mean_card_W'])
            power=dwell=unknown=0.
            for k in ['front','dense','outside','rear']:
                u,v=a[k+'_share'],b[k+'_share']
                d=b[k+'_contribution_W']-a[k+'_contribution_W']
                if min(a[k+'_s'],b[k+'_s'])>1e-8:
                    s,t=a[k+'_W'],b[k+'_W']
                    p=.5*(u+v)*(t-s);w=.5*(v-u)*(s+t);n=0.
                    power+=p;dwell+=w
                else:
                    p=w=np.nan;n=d;unknown+=n
                row.update({k+'_level_W':p,k+'_dwell_W':w,k+'_unpaired_W':n,k+'_sum_W':d})
            err=row['delta_W']-power-dwell-unknown
            assert abs(err)<1e-7
            result.append(dict(**row,level_W=power,dwell_W=dwell,unpaired_W=unknown,residual_W=err))
    return result

def bin_details(x,ep,stage):
    ans=[];summary=[]
    starts=np.array([r['start_s'] for r in ep]);ends=np.array([r['end_s'] for r in ep])
    for shift,rate in [(0,.95),(30,.95),(0,.99)]:
        # No duration padded to a complete bin.
        u=np.arange(shift,x.end,60.)
        v=np.minimum(u+60,x.end)
        s,J=x.sums(u,v)
        keep=(s>=rate*60-1e-7)&(v-u>=60-1e-7)
        common=np.zeros(len(u),bool)
        n=len(u)//15
        common[:15*n]=np.repeat(keep[:n*15].reshape(-1,15).all(axis=1),15)
        for scale,start,finish,chosen in [(60,u,v,common),(900,u[::15],np.minimum(u[::15]+900,x.end),common[::15])]:
            sec,work=x.sums(start,finish)
            match=(start[:,None]<ends)&(finish[:,None]>starts)
            inside=((start[:,None]>=starts)&(finish[:,None]<=ends)).any(axis=1)
            classes=np.select([(finish-start)<scale-1e-7,(start<300)|(finish>x.end-60),inside,match.any(axis=1)],
                              ['tail','edges','inside','cross'],default='outside')
            subject=np.array([x.key,stage,str(shift),str(rate),str(scale)])
            base=dict(run_id=x.key,cards=x.n*4,rule=stage,origin_s=shift,min_coverage=rate,scale_s=scale)
            valid=keep if scale==60 else chosen
            if shift==0 and rate==.95:
                for i in range(len(start)):
                    ans.append(dict(**base,start_s=start[i],end_s=finish[i],position=classes[i],valid_s=sec[i],actual4_W=safe(work[i],sec[i]),actual_group_kWh=work[i]*x.n/3.6e6,primary=bool(chosen[i]),eligible=bool(valid[i])))
            for scope,mask in [('common',chosen)]+([('all60',keep)] if scale==60 else []):
                r=dict(**base,scope=scope,total=len(start),qualified=int(mask.sum()),drop=int((~mask).sum()))
                for label in ('tail','edges','inside','cross','outside'):
                    idx=(classes==label)&mask
                    r[label+'_n']=int(idx.sum())
                    r[label+'_s']=sec[idx].sum()
                    r[label+'_card_W']=safe(work[idx].sum(),sec[idx].sum())/4
                r['inside_minus_outside_W']=r['inside_card_W']-r['outside_card_W']
                if not len(ep):r['limits']='无合格段'
                elif not r['inside_n']:r['limits']='无合格纯段内箱'
                elif not r['outside_n']:r['limits']='无合格纯段外箱'
                else:r['limits']='同作业内外对照，单箱仅核水平'
                summary.append(r)
    return ans,summary

def chain_summary(x,M,local,main,old):
    rec={}
    for name,r in [('local70',local),('main',main)]:
        packs=M.packs(x,r)
        shape=M.shape(x,packs)
        chosen=M.best(packs)
        hist=old[name]
        if chosen is None:
            assert not hist['T_s']
            rec.update({name+'_T_s':np.nan,name+'_n':0,name+'_stable':False,name+'_drift':np.nan,name+'_class':'未检出链',
                        name+'_start_s':None,name+'_end_s':None,name+'_fraction':0.,name+'_under5':0,name+'_mixed':False})
            continue
        period=np.median(chosen.T)
        assert abs(float(hist['T_s'])-period)<1e-6
        assert shape['chain_stable']==(hist['chain_stable']=='True')
        short=int(np.count_nonzero(chosen.L<5))
        mixed=0<short<len(chosen.T)
        state='稳定' if shape['chain_stable'] else ('漂移' if np.isfinite(shape['half_drift']) and abs(shape['half_drift'])>.2 else '不可判' if len(chosen.T)<6 else '波动不稳')
        rec.update({name+'_T_s':period,name+'_n':len(chosen.T),name+'_stable':shape['chain_stable'],name+'_drift':shape['half_drift'],name+'_class':state,
                    name+'_start_s':chosen.lo,name+'_end_s':chosen.hi,name+'_fraction':(chosen.hi-chosen.lo)/x.sec,name+'_under5':short,name+'_mixed':mixed})
    return rec

def analyze(x,M,old,tab,seen):
    x.q=M.wq(x.p,x.v,[.05,.5,.95]);x.block=np.cumsum(~x.ok)
    a=M.getlow(x,'local70');b=M.getlow(x,'main')
    c=chain_summary(x,M,a,b,old)
    av=state_prefix(x,a);bv=state_prefix(x,b)
    y=x.grid(.5)
    segments=[]
    local_count=np.sum(x.e[a.j]-x.e[a.i]<5)
    prev={}
    for rule,limit,no_cut,strict in EP_RULES:
        r,st=(a,av) if rule.startswith('short') else (b,bv)
        gs,cens=regroup(x,r,rule,limit,no_cut,strict)
        dense=[g for g in gs if len(g)>=10]
        key=x.key
        E=[]
        for k,g in enumerate(dense):
            row=episode(x,r,st,g,cens,rule,k+1,prev.get(rule),y)
            prev[rule]=row['start_s']
            E.append(row)
            tab['episodes'].append(row)
        rec=dict(run_id=key,cards=x.n*4,rule=rule,n_events=sum(map(len,gs)),n_clusters=len(gs),episodes=len(E),valleys=sum(e['n_valleys'] for e in E),
                 censored=sum(e['censored'] for e in E),strict_cycles=sum(e['n_cycles'] for e in E),max_chain=max((e['strict_chain_n'] for e in E),default=0),
                 start_s='|'.join('%.6f'%e['start_s'] for e in E),span_s=sum(e['span_s'] for e in E),
                 valid_s=sum(e['valid_s'] for e in E),gap_s=sum(e['gap_s'] for e in E),
                 workload='SD',measurable=bool(2*x.dt<5 and x.sec>=60 and x.sec/x.end>=.95))
        for j in ('n_valleys','card_valleys','span_s','T_s','D','low_width_s','median_spacing_s','card_W','recurrence_s','n_cycles','strict_chain_n'):
            rec['med_'+j]=med([r[j] for r in E if r[j] is not None and np.isfinite(r[j])])
        rec['selection']='有段' if len(E) else ('可辨零段' if rec['measurable'] else '不可判')
        rec['interval_s']='|'.join('%.6f'%e['recurrence_s'] for e in E[1:])
        tab['selection'].append(rec)
        if rule not in ['short60','long60']:continue
        segments+=E
        for k in ('episodes','n_events','max_chain','selection','valleys'):
            c[rule+'_'+k]=rec[k]
        arr,summ=bin_details(x,E,rule)
        tab['bins']+=arr;tab['bin_jobs']+=summ
    z=region_masks(x,segments,b)
    tab['regions']+=z
    p=seen[x.key]
    kind=c['local70_class']
    if c['local70_mixed'] or (c['long60_episodes'] and c['short60_episodes']):kind='混合'
    if not rec['measurable']:kind='不可判'
    style='无链' if not c['local70_n'] else '短谷主体链' if c['local70_under5']>c['local70_n']/2 else '长谷主体链'
    c['drift_flag']='不可判' if not np.isfinite(c['local70_drift']) else ('超20%' if abs(c['local70_drift'])>.2 else '未超20%')
    c['rhythm']= '无链' if not c['local70_n'] else '短谷主体' if style.startswith('短') else '长谷主体'
    c['visual_delta_short']=c['short60_episodes']-p['count']
    c['visual_delta_long']=c['long60_episodes']-p['count']
    tab['jobs'].append(dict(run_id=x.key,cards=x.n*4,valid_s=x.sec,span_s=x.end,dt_s=x.dt,support=x.sec/x.end,
        visual_candidates=p['count'],visual_note=p['note'],figure=p['figure'],classification=kind,anchor_class=style,
        local_events=len(a.i),short_events=local_count,long_events=len(b.i),mean_card_W=x.mu/4,body_card_W=z[-1]['mean_card_W'],
        all_share=z[1]['dense_share'],body_share=z[2]['dense_share'],**c))

def run(repo,out):
    import raw
    Z=Path(__file__).resolve().parents[1]
    H=repo/'Training/step3';P=out/'results'
    M=raw.setup(repo)
    tab=defaultdict(list)
    tab['inputs'],tab['search']=sources(repo,Z,out)
    runs=read(H/'results/runs.csv')
    old=read(H/'results/detection.csv')
    param=read(H/'results/parameters.csv')
    seen={r['run_id']:dict(figure=r['figure_id'],note=r['visible_pattern']) for r in read(P/'observations.csv') if r['level']=='full'}
    # Visual impression transcribed before counting, not derived from the event table.
    obs={933:5,935:5,937:5,938:5,939:5,951:5,971:5,974:5,976:6,977:5,978:4,981:3,982:3,983:3,986:3,988:3,992:2,993:2,994:2,995:2,996:2,1000:1,1001:1,1003:1,1005:1}
    for k,n in obs.items():seen['N'+str(10742000+k)]['count']=n
    for item in runs:
        if item['task']!='SD':continue
        key=item['run_id']
        x=raw.load(out,key,repo)
        analyze(x,M,{r['rule']:r for r in old if r['run_id']==key},tab,seen)
    tab['contrasts']=decomposition(tab['regions'])
    if 'extra' in globals():extra(tab,runs,old,param,repo,out)
    for k,data in tab.items():
        if data:dump(P/(k+'.csv') if k in ('episodes','mechanisms') else P/'stage'/(k+'.csv'),data)
    print('R04/R05',[(k,len(v)) for k,v in tab.items()])
    if 'plot' in globals():plot(tab,out)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--repo',type=Path,default=Path('../../..'))
    p.add_argument('--out',type=Path,default=Path('.'))
    a=p.parse_args()
    run(a.repo.resolve(),a.out.resolve())

def quant(v,tag):
    a=[x for x in v if x is not None and np.isfinite(x)]
    z=dict()
    for key,prob in [('min',0),('q25',.25),('median',.5),('q75',.75),('max',1)]:
        z[tag+'_'+key]=np.quantile(a,prob) if a else None
    z[tag+'_n']=len(a)
    z[tag+'_mean']=mean(a) if a else None
    return z

def extra(t,runs,old,param,repo,out):
    peer={4:5,8:5,16:3,32:2,64:1}
    det={(r['run_id'],r['rule']):r for r in old}
    prs={(r['run_id'],r['method']):r for r in param if r['protocol']=='A'}
    ej=groups(t['episodes'],'rule cards')
    cases={r['run_id']:r for r in t['jobs']}
    for (rule,cards),jobs in groups(t['selection'],'rule cards').items():
        e=ej[(rule,cards)]
        good=[r for r in jobs if r['measurable']]
        pos=[r for r in good if r['episodes']]
        paper=peer[cards]
        medval=med([r['n_valleys'] for r in e])
        val_batches=math.ceil(30000/(cards*8))
        d=dict(rule=rule,cards=cards,jobs=len(jobs),measurable=len(good),unknown=len(jobs)-len(good),detectable_zero=len(good)-len(pos),positive=len(pos),
               stages=len(e),mean_incl_zero=safe(len(e),len(good)),mean_positive=safe(len(e),len(pos)),paper_mean=paper,
               visual_n=len(jobs),visual_mean=mean(cases[v['run_id']]['visual_candidates'] for v in jobs),
               with_gap=sum(r['gap_s']>1e-6 for r in e),censored=sum(r['censored']>0 for r in e),chain3=sum(bool(r['qualifies_3']) for r in e),
               reference_prompts=30000,reference_local_batch=8,reference_batches=val_batches,
               median_valleys_minus_batches=medval-val_batches,median_valleys_per_batch=medval/val_batches)
        for k in ['n_valleys','span_s','card_valleys','T_s','D','low_width_s','median_spacing_s','card_W','recurrence_s','n_cycles','strict_chain_n']:
            for unit,arr in [('ep',[r[k] for r in e]),('run',[r['med_'+k] for r in pos])]:
                z=quant(arr,unit+'_'+k)
                d.update({a:b for a,b in z.items() if a.endswith(('_median','_mean','_n')) or k in ('n_valleys','card_valleys','span_s')})
        t['scale'].append(d)
    for (cards,style),arr in groups(t['jobs'],'cards rhythm').items():
        d=dict(cards=cards,style=style,n=len(arr),keys='|'.join(a['run_id'] for a in arr))
        for k in ['local70_T_s','local70_fraction','mean_card_W','body_card_W','all_share','body_share']:
            d.update(quant([a[k] for a in arr],k))
        t['by_type'].append(d)
    for (rule,origin,rate,scale,scope),items in groups(t['bin_jobs'],'rule origin_s min_coverage scale_s scope').items():
        for cards in [0,*peer]:
            g=[a for a in items if not cards or a['cards']==cards]
            both=[a for a in g if np.isfinite(a['inside_minus_outside_W'])]
            d=dict(rule=rule,origin_s=origin,min_coverage=rate,scale_s=scale,scope=scope,cards=cards or 'ALL',jobs=len(g),
                 qualified=sum(a['qualified']>0 for a in g),paired=len(both),
                 no_stage=sum(a['limits']=='无合格段' for a in g),no_inside=sum(a['limits']=='无合格纯段内箱' for a in g),
                 no_outside=sum(a['limits']=='无合格纯段外箱' for a in g),all_bins=sum(a['total'] for a in g),
                 keep_bins=sum(a['qualified'] for a in g),lost_bins=sum(a['drop'] for a in g),
                 paired_ids='|'.join(a['run_id'] for a in both))
            for c in ['tail','edges','inside','outside','cross']:
                d[c+'_n']=sum(a[c+'_n'] for a in g)
                d[c+'_jobs']=sum(a[c+'_n']>0 for a in g)
                d[c+'_paired_n']=sum(a[c+'_n'] for a in both)
                d[c+'_paired_W']=med([a[c+'_card_W'] for a in both if a[c+'_n']])
            d.update(quant([a['inside_minus_outside_W'] for a in both],'delta_W'))
            t['bin_groups'].append(d)
    for item in runs:
        key=item['run_id']
        if item['quality']=='PASS_LIMITED':continue
        for rule,method in [('main','M2'),('local70','M2L')]:
            a=det[key,rule];p=prs[key,method]
            if a['T_s']:assert abs(float(a['T_s'])-float(p['T_s']))<1e-6
            assert bool(a['T_s'])==(p['feasible']=='True')
            t['chains'].append(dict(run_id=key,source=item['source'],task=item['task'],quality=item['quality'],cards=int(item['cards']),
               dt_s=float(item['sample_median_s']),rule=rule,method=method,dips=int(a['count']),min_s=float(a['minimum_s']),chains=int(a['chains']),
               max_chain=int(a['max_chain']),n_cycles=int(p['n_cycles']),T_s=p['T_s'],D=p['D'],feasible=p['feasible'],stable=a['chain_stable'],
               half_drift=a['half_drift'],shape=a['shape'],limits='相对时钟，局部最长链' if item['source']=='S01' else '抽点输出，原始阶段和间隔不可反推'))
    mechanisms(t,repo,det)

def mechanisms(t,repo,det):
    R=repo/'Training';H=R/'step3'
    pick=lambda q:{a['run_id']:a for a in read(q)}
    z=pick(R/'step2/revision/results/z35/settings.csv')
    sem=pick(H/'results/mech/x04_semantics.csv')
    exp=pick(H/'results/export_check.csv')
    w={hashlib.sha256(r['run_id'].encode()).hexdigest():r for r in json.loads((R/'step2/.runtime/survey/X04_catalog').read_text('utf-8-sig'))}
    seq={(r['run_id'],r['rule']):r for r in t['selection']}
    for v in t['jobs']:
        key=v['run_id'];cards=v['cards']
        st=seq[(key,'short60')];lg=seq[(key,'long60')]
        for label,d in [('短谷',st),('长谷',lg)]:
            n=d['episodes'];tp=d['med_T_s']
            note=f'{label}段{n}个，目视候选{v["visual_candidates"]}个，均未核活动身份'
            alt='预热或尾段、通信等待、数据和计算重叠、分段漏检或误并'
            evidence='results/stage/selection.csv|'+key+'|'+d['rule']
            match=f'起点顺序见selection.start_s，{max(n-1,0)}个间距，未与应用时钟对齐'
            for level,event,timing,missing,rebut in [
              ('阶段触发','训练样本达到门槛后评估',match,'当次入口及覆盖参数、样本累计、日志步与有效更新、评估起止及各秩时钟锚点','实际评估不在候选段或同配置段数不随评估改变'),
              ('段内活动','分批生成和去噪循环',('连续合格周期间隔中位数按段中位%.3f秒'%tp if np.isfinite(tp) else '无可用周期中位数')+'，无批对时','逐秩生成批次、提示条数、尾批策略、DDIM迭代及批号时间戳','批数或时点不符、段外交替同样强；每谷一批需先解释数量差'),
              ('功率响应','同步等待或负荷切换',match,'逐卡原始时钟、通信/内核及队列等待区间、同步误差','候选时段无等待，或错位窗反应同等强')]:
                t['mechanisms'].append(dict(claim_id=f'P04-3-{key}-{d["rule"]}-{level}',source='S01',run_id=key,activity=event,level=level,
                   occurrence=note,timing=timing,power_response=('阶段观测中位 %.2f W/卡，活动归因未知'%d['med_card_W'] if n else '未检出同规则段，不推断无响应'),
                   alternative=alt,falsifier=rebut,grade='四级，未知' if level=='功率响应' or not n else '三级，假设',status='BLOCKED',
                   evidence=evidence,limits='无同次活动时标，不计命中、漏配、多余和时滞',missing=missing))
    for a in read(R/'step2/survey/x04_runs.csv'):
        k=a['run_id'];c=w[a['source_run_sha256']];d=det[k,'main'];m=sem[k]
        assert c['method']==m['method']==z[k]['method']
        assert m['stages']==exp[k]['stage_points']=='0' and c.get('has_stage_labels') in [False,None]
        tok=str(c.get('checkpoint_interval') or '')
        try:tag=int(float(tok))
        except (ValueError,TypeError):tag=None
        assert tag==(int(float(m['save'])) if m['save'] else None),(k,tag,m['save'])
        q='主例' if k in ['X04_083','X04_025'] else '其余'
        if m['quality']=='PASS_MAIN' and m['gpu']=='H200' and m['method'] in ['qlora','full'] and not int(d['count']):
            q='083同方法同卡型零谷' if m['method']=='qlora' else '025同方法同卡型零谷'
        role=('025同计划标签，方法或模型异' if q=='其余' and tag==20 and m['quality']=='PASS_MAIN' else q)
        t['x04'].append(dict(run_id=k,role=role,source='X04',quality=m['quality'],method=m['method'],gpu=m['gpu'],model=m['model'],
           cards=m['cards'],training_label=c.get('parallelism'),training_tp_verified='未知',inference_field_present=('tensor_parallel_size' in c),
           global_batch=c.get('global_batch_size'),microbatch=m['batch'],accum=m['accum'],seq=z[k]['sequence_length'],save_plan=tag,save_semantics=m['meaning'],
           has_stage_labels=c.get('has_stage_labels'),stage_points=m['stages'],planned_dt_s=exp[k]['nominal_dt_s'],export_dt_s=exp[k]['dt_med_s'],
           main_events=d['count'],min_detect_s=d['minimum_s'],T_s=d['T_s'],D=d['D'],stable=d['chain_stable'],local_events=det[k,'local70']['count'],
           save_observed='未知',sync_stall='未知',source_run_sha256=a['source_run_sha256']))
        if role=='其余':continue
        for level,event,req in [('阶段触发','保存计划执行','实际启动参数、计数器语义、日志步、有效更新、保存请求及开始/结束'),
                                ('段内活动','序列化和写盘','逐秩文件大小、异步队列、分片策略、写回及屏障完成时戳'),
                                ('功率响应','阻塞导致功率下降','原生逐卡功率时标与同步误差、训练切分和通信/内核重叠事件')]:
            t['mechanisms'].append(dict(claim_id=f'P04-4-{k}-{level}',source='X04',run_id=k,activity=event,level=level,
                occurrence=f'保存标签{tag}；无逐次记录',timing=f"导出间隔中位{exp[k]['dt_med_s']}秒，未与应用对时",
                power_response=f"主规则{d['count']}谷，缺少可归因功率",
                alternative='非阻塞保存、重叠通信、加载等待、抽样遗漏或伪周期',
                falsifier='保存无阻塞、谷与写盘不重合、等长错位窗同样反应',grade='三级，假设' if level=='阶段触发' and tag==4 else '四级，未知',
                status='BLOCKED',evidence='results/stage/x04.csv|'+k,limits='训练标签待核，未用推理切分，不能由无谷断言未保存',missing=req))
    for sid,v,loc,term,anchor,result in [
        ('S01',ML,'Training/step3/.runtime/mech/v40.zip','stable_diffusion/main.py:179–181,584；mlperf_logging_utils.py:81,145–156','无本次日志','参考入口覆盖库默认，每10批索引条件记录，非本次批时钟'),
        ('S01',ML,'Training/step3/.runtime/mech/v40.zip','stable_diffusion/README.md:119,248；configs/train_32x08x02.yaml:26–28,114,121–141','参考配置，缺实测覆盖参数','提示、训练图像、验证每卡批及推理步数分层'),
        ('S01','NLR312','Training/step1/sources/nlr_map.csv','运行号、时标与归档通道','NVML/RAPL，非应用钟','未见实际训练计数和验证事件文件'),
        ('X04',WX,'Training/step2/.runtime/survey/X04_catalog','run_id SHA-256匹配、checkpoint_interval、parallelism、阶段标签','导出相对首点，无法映射写盘时钟','251次四卡，目录保存标签不等于执行记录'),
        ('X04',WX,'Training/step3/.runtime/mech/build_representative_v2_public_release.py','24–28,94–110 行','压缩抽点，非事件时间','训练与推理标签分列，原生数据不可由抽样恢复'),
        ('S01','Vercellino et al. v1','https://arxiv.org/pdf/2604.07345v1#page=20','Table 2、图6、评估说明','组均，非本次时钟','各规模重复次数口径不同'),
        ('X04','Wang et al. v1','https://arxiv.org/pdf/2610.38315v1#page=15','保存主计划与扫描','无个体时钟','标签20不在主扫描')]:
        t['search'].append(dict(domain=sid,version=v,path=loc,search_key=term,anchor=anchor,finding=result))

def plot(t,out):
    os.environ['MPLCONFIGDIR']=str(out/'.runtime/stage/mpl')
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import pyplot as plt
    from matplotlib.font_manager import fontManager
    f=next((k for k in ('Microsoft YaHei','Noto Sans CJK SC','Source Han Sans CN','SimHei') if k in {x.name for x in fontManager.ttflist}),None)
    if f is None:raise RuntimeError('需要可显示简体中文的字体')
    plt.rcParams.update({'font.family':f,'axes.unicode_minus':False,'font.size':10.5,'figure.facecolor':'#fafbfb',
        'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#b5c3c3','axes.titlepad':10,'axes.titlelocation':'left',
        'text.color':'#142c39','axes.labelcolor':'#273e48','axes.titleweight':'bold','axes.titlesize':12.5,'legend.frameon':False,
        'xtick.color':'#38505b','ytick.color':'#38505b','grid.color':'#d9e3e4','grid.linewidth':.6,'axes.axisbelow':True})
    F=out/'figures';F.mkdir(parents=True,exist_ok=True)
    def head(fig,title,note):
        fig.text(.058,.936,title,fontsize=18,weight='bold')
        fig.text(.058,.894,note,fontsize=11,color='#47616d')
    def save(fig,name,foot):
        fig.text(.058,.032,foot,color='#47616d',fontsize=9.5)
        fig.savefig(F/('stage_'+name+'.png'),dpi=155,metadata={'Software':'Training Step3 R04–05'})
        plt.close(fig)
    teal='#007873';rust='#c55427';navy='#284c77';muted='#687d90'
    names=['4','8','16','32','64'];xs=np.arange(5)
    s=[a for a in t['scale'] if a['rule']=='short60']
    fig,axes=plt.subplots(2,2,figsize=(13.8,8.7))
    fig.subplots_adjust(left=.08,right=.97,bottom=.124,top=.807,wspace=.21,hspace=.56)
    head(fig,'同样按短谷划段，计数受样本选择影响','S01 扩散训练 25 次观察   /   60 秒断组，至少 10 谷   /   20 次有段，5 次检出零段')
    a,b,c,d=axes.ravel()
    for ax in axes.ravel():
        ax.grid(axis='y')
        ax.set_xticks(xs,names);ax.set_xlabel('参与卡数')
    a.set_title('A   每作业平均段数与论文平均评估次数')
    for off,col,key,lab in [(-.18,teal,'mean_incl_zero','含可辨零段'),(.18,'#cedbdd','mean_positive','仅有段')]:
        a.bar(xs+off,[v[key] for v in s],.34,color=col,label=lab)
    a.scatter(xs,[v['paper_mean'] for v in s],marker='x',s=58,color=rust,zorder=5,label='论文表 2')
    for i,v in enumerate(s):a.text(i,v['paper_mean']+.23,str(v['positive'])+'/'+str(v['jobs']),ha='center',fontsize=10)
    a.set_ylim(0,6.7);a.legend(loc='upper right',fontsize=9)
    b.set_title('B   各段跨度（分钟）')
    c.set_title('C   卡数 × 段内谷数')
    for i,v in enumerate(s):
        e=[z for z in t['episodes'] if z['rule']=='short60' and z['cards']==v['cards']]
        for a1,k,unit in [(b,'span_s',60),(c,'card_valleys',1)]:
            arr=[z[k]/unit for z in e]
            a1.scatter(i+np.linspace(-.21,.21,len(arr)),arr,c=teal,s=20,alpha=.65)
            a1.plot([i-.26,i+.26],[med(arr)]*2,lw=2,c=navy)
            if k=='span_s':a1.text(i,max(arr)+2.8,'%.1f'%med(arr),ha='center')
    b.set_ylim(0,61);c.set_ylim(850,1190)
    d.set_title('D   每段中位谷数与参考配置批数')
    for key,lab,col in [('reference_batches','参考批数',rust),('ep_n_valleys_median','观测谷数中位',teal)]:
        yy=[r[key] for r in s];d.plot(xs,yy,'o-',label=lab,color=col)
        for i,q in enumerate(yy):d.annotate('%g'%q,(i,q),xytext=(2,7),textcoords='offset points',ha='center',color=col,fontsize=9.5)
    d.set_yscale('log',base=2);d.set_yticks([16,32,64,128,256,512,1024],['16','32','64','128','256','512','1024'])
    d.set_ylim(11,1750);d.legend(loc='upper right',fontsize=9)
    save(fig,'scale','A 数字为有段作业 / 全部。B、C 散点为 75 段，短线为段中位。D 对数轴，参考 30,000 条提示、每卡批 8，未核同次配置。数据见 results/stage/scale.csv。')
    fig,axes=plt.subplots(2,2,figsize=(13.8,8.7))
    fig.subplots_adjust(left=.093,right=.97,bottom=.125,top=.825,wspace=.22,hspace=.55)
    head(fig,'同卡数可以出现相反的功率变化','S01 扩散训练   /   比较同一作业内密集段与其余时段   /   纵轴均为 W/卡')
    a,b,c,d=axes.ravel()
    for ax in axes.ravel():ax.grid(axis='y')
    for ax,count in [(a,16),(b,32)]:
        ax.set_title(f'{count} 卡   每作业全窗与去首尾长谷后均值')
        q=[e for e in t['jobs'] if e['cards']==count]
        ax.set_xticks(range(len(q)),[e['run_id'][-3:] for e in q])
        ax.set_xlabel('作业号末三位（前缀 N10742）')
        for i,e in enumerate(q):
            col=teal if e['rhythm']=='短谷主体' else rust
            ax.plot([i,i],[e['mean_card_W'],e['body_card_W']],lw=3,c=col)
            ax.scatter([i,i],[e['mean_card_W'],e['body_card_W']],s=48,c=[col,'white'],edgecolor=col,zorder=3)
            ax.text(i,e['body_card_W']+8,'%.1f'%e['body_card_W'],ha='center',color=col)
        ax.set_ylim(415,620);ax.set_xlim(-.6,4.6)
    c.set_title('纯段内减纯段外的功率差')
    n=0
    for rule,col in [('short60',teal),('long60',rust)]:
        for scale in [60,900]:
            q=[r['inside_minus_outside_W'] for r in t['bin_jobs'] if r['rule']==rule and r['scale_s']==scale and r['origin_s']==0 and r['min_coverage']==.95 and r['scope']=='common' and np.isfinite(r['inside_minus_outside_W'])]
            if q:
                c.scatter(n+np.linspace(-.14,.14,len(q)),sorted(q),s=28,c=col,alpha=.68)
                c.plot([n-.2,n+.2],[med(q)]*2,color=navy,lw=2)
            else:c.text(n,20,'无配对',ha='center',color=muted)
            n+=1
    c.set_xlim(-.5,3.5);c.axhline(0,c=muted,lw=.8)
    c.set_xticks(range(4),['短谷·分钟','短谷·刻钟','长谷·分钟','长谷·刻钟'])
    d.set_title('全窗均值差分解（前者减后者）')
    dif=[v for v in t['contrasts'] if v['scheme']=='all' and (v['first'][-3:],v['second'][-3:]) in [('981','982'),('992','994'),('993','994')]]
    for j,(key,col,lab) in enumerate([('level_W',navy,'各区水平'),('dwell_W','#dba339','驻留份额'),('delta_W','#8dabc7','全窗合计')]):
        d.bar(np.arange(3)+(j-1)*.24,[k[key] for k in dif],.225,color=col,label=lab)
    d.set_xticks(range(3),[r['second'][-3:]+'－'+r['first'][-3:] for r in dif])
    d.set_ylim(-15,135);d.legend(loc='upper right',ncols=3,fontsize=9)
    save(fig,'contrast','实心点为全窗，空心点去首尾主规则长谷。青色为短谷，橙色为长谷。左下仅完整刻钟内的共同分钟及刻钟，密集段类型为事后判读。详见 stage/contrasts.csv。')

if __name__=='__main__':
    main()
