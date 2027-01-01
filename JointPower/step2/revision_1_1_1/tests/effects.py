"""Offline, standard-library only. Reconstruct exposure and compare all formal tracks.
Run from REV with python -I -S -B -X utf8 tests/effects.py --record
Omit --record for read-only verification. No production imports or prediction calls.
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
import csv,gzip,json,io,hashlib,math,argparse,sys
from collections import Counter,defaultdict
from datetime import datetime,timedelta
from pathlib import Path
N=Path(__file__).resolve().parents[1]
OUT=N/'audit/effects'
PLAN=N/'JointPower_step2_revision_执行包/reference/tracks.csv'
BASE='compat750';LOW='stress_low750';HIGH='stress_high750';RATED='rated'
GROUPS=('above','below','exact','interpolation','not_above','all')
LABEL=dict(above='超上界借档',below='低于下界借档',exact='精确命中',interpolation='档间插值',not_above='未超上界合计',all='全部训练')
ENERGY='infer_pre train_pre infer_gpu train_gpu infer_cpu train_cpu infer_residual train_residual cpu_split residual_split bare whole direct server shared it cooling aux loss center'.split()
SUMMARY=[k+'_kWh' for k in ENERGY]+['mean_kW','pue','load_factor','peak_15m_kW','peak_15m_at','peak_15m_ties','min_15m_kW',
    'p50_15m_kW','p95_15m_kW','p99_15m_kW','peak_hour_kW','peak_hour_at','peak_hour_ties','min_hour_kW',
    'p50_hour_kW','p95_hour_kW','p99_hour_kW','DX_s','FC_s','switches','unmet_s','shortfall_kWh','out_band_s']
def need(x,why):
    if not x:raise ValueError(why)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_bytes())
def table(p):
    with (gzip.open if p.suffix=='.gz' else open)(p,'rt',encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)
def exact(x,y,at):need(x==y,at+f' actual={x!r} expected={y!r}')
def close(x,y,at,ratio=False):
    if not math.isclose(float(x),float(y),abs_tol=1e-10 if ratio else 1e-6,rel_tol=1e-10 if ratio else 1e-9):
        raise ValueError(at+f' actual={x!r} expected={y!r}')
def add(test,group,name,want,got,proof,meta,**evidence):
    test.append(dict(id='effects.'+name,criterion=group,entry='independent offline reconstruction',raw=meta,
        expected=want,actual=got,status='PASS',negative=False,exit=0,
        command=['python','-I','-S','-B','-X','utf8','tests/effects.py','--record'],
        evidence=proof.relative_to(N).as_posix(),sha256=sha(proof),**evidence))

def training(d,t,z,cap,factor,unit):
    """Obtain seconds by clipping physical job intervals. Reapply transfer, tier and cap
    without reading the training statistics until after reconstruction."""
    groups=defaultdict(Counter)
    start=datetime.fromisoformat(z['start']);end=datetime.fromisoformat(z['end'])
    by_size={};seen=set()
    for k,r in t['table'].items():
        n=int(k);lo=r['lower_cards'];hi=r['upper_cards']
        op='above' if n>hi else 'below' if n<lo else 'exact' if lo==hi else 'interpolation'
        need(r['N']==n and r['method']==op and (op=='above')==(n>64) and (op=='below')==(n<4),'training selector '+k)
        if op=='above':need(lo==hi==64,'upper source tier')
        if op=='below':need(lo==hi==4,'lower source tier')
        w=(n-lo)/(hi-lo) if hi!=lo else 0
        close(r['weight'],w,'interpolation '+k)
        card=r['lower']['W']*(1-w)+r['upper']['W']*w
        ratio=unit['gpu_tdp_W']/r['source_gpu_tdp_W'] if r['gpu_policy']=='ratio' else 1.
        migrated=card*ratio
        multiple=factor if op=='above' else 1.
        pre=migrated*multiple;used=min(cap,pre)
        need(r['limit_W']==cap and r['factor']==multiple and r['scenario_capped']==(used<pre),'factor/cap '+k)
        for key,value in [('card_W',card),('precap_W',migrated),('scenario_pre_W',pre),('scenario_W',used)]:
            close(r[key],value,key+' '+k)
        by_size[n]=dict(N=n,method=op,tier_lo=lo,tier_hi=hi,source_W=card,migrated_W=migrated,
                        factor=multiple,pre_W=pre,used_W=used,capped=used<pre,cpu_W=r['Cp_W'])
    for r in table(d/'training.csv.gz'):
        jid=r['job_id'];n=int(r['N']);p=by_size[n];h=int(r['nodes'])
        need(jid not in seen and r['method']==p['method'] and h>0,'job '+jid)
        seen.add(jid)
        dt=(min(end,datetime.fromisoformat(r['end']))-max(start,datetime.fromisoformat(r['start']))).total_seconds()
        need(dt>0 and dt.is_integer(),'nonpositive or fractional duration '+jid)
        card=int(dt)*n;host=int(dt)*h
        fact=dict(jobs=1,card_s=card,host_s=host,capped_card_s=card*int(p['capped']),pre_kWh=card*p['pre_W']/36e5,
                  kWh=card*p['used_W']/36e5,cpu_kWh=host*p['cpu_W']/36e5)
        for key,value in fact.items():
            if type(value)==int:exact(int(r[key]),value,key+' '+jid)
            else:close(r[key],value,key+' '+jid)
        for g in (n,p['method'],'all'):groups[g].update(fact)
        if p['method']!='above':groups['not_above'].update(fact)
    all_jobs=groups['all'];result={}
    need(set(by_size)=={n for n in groups if type(n)==int},'tier without active job')
    for g in [*GROUPS,*sorted(by_size)]:
        row=groups[g];sec=row['card_s'];name='N='+str(g) if type(g)==int else 'N<=64' if g=='not_above' else g
        control=t['statistics'].get(name,{})
        for k in ('jobs','card_s','host_s','capped_card_s'):exact(control.get(k,0),row[k],name+' '+k)
        for k in ('pre_kWh','kWh','cpu_kWh'):close(control.get(k,0),row[k],name+' '+k)
        result[g]=dict(jobs=row['jobs'],card_h=sec/3600,host_h=row['host_s']/3600,
                       card_h_share=sec/all_jobs['card_s'],capped_card_h=row['capped_card_s']/3600,
                       mean_pre_W=row['pre_kWh']*36e5/sec if sec else None,mean_used_W=row['kWh']*36e5/sec if sec else None,
                       pre_kWh=row['pre_kWh'],used_kWh=row['kWh'],cut_kWh=row['pre_kWh']-row['kWh'],cpu_kWh=row['cpu_kWh'])
        if type(g)==int:result[g].update(by_size[g])
    for k,zkey in [('card_s','active_gpu_s'),('host_s','active_node_s'),('capped_card_s','train_capped_s')]:
        exact(all_jobs[k],z[zkey],zkey)
    for k,zkey in [('pre_kWh','train_pre_kWh'),('kWh','train_gpu_kWh'),('cpu_kWh','train_cpu_kWh')]:
        close(all_jobs[k],z[zkey],zkey)
    return result

def inference(d,z,cap,origin):
    cards=hits=0;peak=0.;pre=used=raw=0.;hours=Counter()
    for r in table(d/'inference.csv.gz'):
        k=r['group'];stratum=int(r['stratum']);hours[k,stratum]+=1
        m=int(r['instances']);n=int(r['cards']);dt=int(r['duration_s'])
        need(m>0 and n>0 and dt==3600,'invalid stratum '+k)
        v=json.loads(r['sample_meter']);exact(len(v),n,'slot count')
        factor=1. if r['endpoint']=='True' else float(r['k_raw'])
        close(r['k_used'],factor,'endpoint')
        raw+=float(r['ref_W'])*float(r['k_raw'])*m*dt/36e5
        w=float(r['ref_W'])*factor/n;u=min(w,cap)
        close(r['precap_W'],w*n,'instance before clipping')
        close(r['used_W'],u*n,'instance after clipping')
        exact(int(r['capped']),n*int(w>cap),'instance hits')
        for x in v:
            need(x['limit_W']==cap and x['limit_source']==origin and x['capped']==(w>cap),'per-card bound')
            close(x['precap_W'],w,'sample precap');close(x['used_W'],u,'sample used')
        peak=max(peak,w);cards+=m*n*dt;hits+=m*n*dt*int(w>cap);pre+=w*n*m*dt/36e5;used+=u*n*m*dt/36e5
    need(hours and set(hours.values())=={z['hours']},'missing inference rows')
    exact(cards,z['inference_gpu_s'],'inference seconds')
    exact(hits,z['infer_capped_s'],'inference cap seconds')
    close(pre,z['infer_pre_kWh'],'inference pre');close(used,z['infer_gpu_kWh'],'inference used')
    close(raw,z['infer_model_kWh'],'inference raw')
    return dict(infer_rows=sum(hours.values()),infer_max_pre_W=peak,infer_card_h=cards/3600,infer_cap_card_h=hits/3600,
                infer_mean_pre_W=pre*36e5/cards,infer_mean_used_W=used*36e5/cards,infer_cut_kWh=pre-used)

def peaks(d,z,label,step,file):
    values=[];stamp=[];cursor=datetime.fromisoformat(z['start'])
    for r in table(d/file):
        exact(r['start'],cursor.isoformat(),'window start');cursor+=timedelta(seconds=step)
        need(r['end']==cursor.isoformat() and int(r['duration_s'])==step and float(r['center_valid_s'])==step,'window end/complete')
        values.append(float(r['center_kWh'])*(3600//step));stamp.append(r['start'])
    exact(cursor.isoformat(),z['end'],'window period')
    close(math.fsum(values)*step/3600,z['center_kWh'],'window integral')
    rank=sorted(values);n=len(values)
    ties=[stamp[i] for i,x in enumerate(values) if x==rank[-1]]
    exact(ties[0],z['peak_'+label+'_at'],'first peak')
    exact(len(ties),z['peak_'+label+'_ties'],'peak count')
    close(rank[-1],z['peak_'+label+'_kW'],'peak')
    close(rank[0],z['min_'+label+'_kW'],'minimum')
    for p in (50,95,99):
        pos=(n-1)*(p/100);lo=int(pos);fraction=pos-lo
        v=rank[lo]*(1-fraction)+rank[math.ceil(pos)]*fraction
        close(v,z[f'p{p}_{label}_kW'],'quantile')
    return ties

def events(d,z):
    ns=0;seconds=0;low=math.inf;high=-math.inf;unmet=out=dx=fc=short=0.;count=0
    for r in table(d/'segments.csv.gz'):
        ns+=1;duration=int(r['duration_s']);seconds+=duration
        need(duration==float(r['valid_s'])==float(r['center_valid_s']),'invalid event coverage')
        low=min(low,float(r['T_min_C']));high=max(high,float(r['T_max_C']))
        u=float(r['unmet_s']);count+=int(u>0);unmet+=u
        short+=float(r['shortfall_kWh']);out+=float(r['out_band_s']);dx+=float(r['DX_s']);fc+=float(r['FC_s'])
    exact(seconds,z['duration_s'],'event duration')
    for k,v in [('unmet_s',unmet),('out_band_s',out),('DX_s',dx),('FC_s',fc),('shortfall_kWh',short)]:
        close(z[k],v,k)
    need(z['cooling_satisfied']==(unmet==0) and z['within_band']==(out==0) and z['thermal_complete'],'thermal classifications')
    return dict(events=ns,unmet_segments=count,T_min_C=low,T_max_C=high,off_s_thermal=seconds-dx-fc,
                cooling_satisfied=not unmet,within_band=not out)
def audit(row,tests):
    case=row['case'];track=row['track'];d=N/'results'/case/track;tag=case+'.'+track
    seal=read(d/'seal.json');receipt=read(d/'complete.json')
    need(sha(d/'seal.json')==receipt['seal'] and receipt['energy_complete'],tag+' seal')
    required='summary.json binding.json training.json training.csv.gz inference.csv.gz segments.csv.gz quarter.csv hour.csv'.split()
    for fn in required:exact(sha(d/fn),seal[fn],tag+' content '+fn)
    z=read(d/'summary.json');b=read(d/'binding.json');t=read(d/'training.json');lim=b['rates']
    need(z['run_id']==receipt['run_id']==b['lock']['id'] and z['run']==track and not z['formal'] and z['scope']=='planning' and z['source']=='synthetic',tag+' identity')
    need(z['hours']==int(row['hours']) and z['energy_complete'] and z['duration_s']==3600*z['hours'],tag+' coverage')
    rated=row['cap_input']=='omitted'
    cap=lim['gpu_tdp_W'] if rated else float(row['cap_input'].split()[0])
    source='TDP' if rated else 'actual_limit'
    need(z['limit_origin']==('omitted' if rated else 'explicit') and cap==z['limit_W']==lim['limit_W'] and source==lim['limit_source'],tag+' limit')
    design=b['lock']['design'];tier=row['experiment']
    factor={'none':1.,'low':.9,'high':1.1}[tier]
    need(factor==t['factor'] and ((design is None and z['stress'] is None) if tier=='none' else
         (design['tier']==tier==z['stress'] and design['factor']==factor and design['parameters']['only_above']==64)),tag+' stress')
    train=training(d,t,z,cap,factor,lim)
    infer=inference(d,z,cap,source)
    temp=events(d,z)
    times=peaks(d,z,'15m',900,'quarter.csv');hours=peaks(d,z,'hour',3600,'hour.csv')
    close(z['pue'],z['center_kWh']/z['it_kWh'],tag+' PUE',True)
    close(z['load_factor'],z['center_kWh']/z['hours']/z['peak_15m_kW'],tag+' LF',True)
    site=b['site']
    check=z['it_kWh']/site['eta_IT']+(z['cooling_kWh']+z['aux_kWh'])/site['eta_nonIT']
    close(check,z['center_kWh'],tag+' branches')
    close(z['center_kWh'],sum(z[k+'_kWh'] for k in ('server','shared','cooling','aux','loss')),tag+' components')
    group=train['all'];above=train['above']
    mx=max(r['pre_W'] for g,r in train.items() if type(g)==int)
    if tier=='none':need(mx<lim['gpu_tdp_W'] and infer['infer_max_pre_W']<lim['gpu_tdp_W'],tag+' precap at or above rating')
    values=dict(case=case,track=track,run_id=z['run_id'],hours=z['hours'],limit_W=cap,origin=z['limit_origin'],factor=factor,
        train_jobs=group['jobs'],train_card_h=group['card_h'],above_jobs=above['jobs'],above_card_h=above['card_h'],
        above_share=above['card_h_share'],train_cap_card_h=group['capped_card_h'],train_cut_kWh=group['cut_kWh'],
        train_max_pre_W=mx,train_mean_pre_W=group['mean_pre_W'],train_mean_used_W=group['mean_used_W'],
        **infer,**temp,**{k:z[k] for k in SUMMARY})
    meta=dict(track=tag,seal=receipt['seal'],run_id=z['run_id'],inputs={k:seal[k] for k in required})
    add(tests,'R7.05',tag,'physical card exposure, bound projection, thermal duration, percentiles, ties, two branch balances',
        values,d/'summary.json',meta)
    return values,train,times,hours

def difference(base,variant,tests):
    a,x,ta,ha=base;b,y,tb,hb=variant
    case=a['case'];track=b['track']
    name=case+'.'+track+'.contrast'
    stress=track in (LOW,HIGH)
    for k in ('case','hours','train_jobs','train_card_h','above_jobs','above_card_h','infer_card_h','infer_rows'):
        exact(a[k],b[k],name+' '+k)
    for k in ('infer_cpu','train_cpu','infer_residual','train_residual','cpu_split','residual_split','bare','whole','direct','shared','aux'):
        close(a[k+'_kWh'],b[k+'_kWh'],name+' protected '+k)
    close(a['infer_pre_kWh'],b['infer_pre_kWh'],name+' inference')
    need(set(x)==set(y) and a['run_id']!=b['run_id'],name+' configurations')
    for n in x:
        for k in ('card_h','jobs','host_h'):
            exact(x[n][k],y[n][k],name+' '+str(n)+' '+k)
        if type(n)==int:
            close(x[n]['migrated_W'],y[n]['migrated_W'],name+' migration')
            close(y[n]['pre_W'],x[n]['pre_W']*(b['factor'] if n>64 else 1.),name+' changed tier')
    if stress:
        for key in ('infer_gpu_kWh','infer_cap_card_h','infer_cut_kWh','limit_W'):close(a[key],b[key],name+' '+key)
        close(x['not_above']['used_kWh'],y['not_above']['used_kWh'],name+' non-upper energy')
        close(x['above']['pre_kWh']*b['factor'],y['above']['pre_kWh'],name+' stress energy')
    else:
        exact(track,RATED,name+' tier')
        close(a['train_pre_kWh'],b['train_pre_kWh'],name+' unchanged precap')
        exact(b['train_cap_card_h']+b['infer_cap_card_h'],0,name+' uncapped')
    delta={k:b[k]-a[k] for k in [q+'_kWh' for q in ENERGY]+['mean_kW','pue','load_factor','peak_15m_kW',
        'peak_hour_kW','unmet_s','out_band_s','DX_s','FC_s','shortfall_kWh','train_cap_card_h','infer_cap_card_h','train_cut_kWh','infer_cut_kWh']}
    close(delta['train_gpu_kWh'],delta['train_pre_kWh']-delta['train_cut_kWh'],name+' clipping')
    close(delta['infer_gpu_kWh'],-delta['infer_cut_kWh'],name+' uncapping')
    close(delta['server_kWh'],delta['train_gpu_kWh']+delta['infer_gpu_kWh'],name+' server')
    close(delta['center_kWh'],delta['server_kWh']+delta['cooling_kWh']+delta['loss_kWh'],name+' station')
    sub=dict(case=case,baseline=a['track'],variant=track,factor=b['factor'],limit_W=b['limit_W'],
        baseline_peak_at=a['peak_15m_at'],variant_peak_at=b['peak_15m_at'],peak_ties_equal=ta==tb,
        above_pre_delta_kWh=y['above']['pre_kWh']-x['above']['pre_kWh'],
        above_used_delta_kWh=y['above']['used_kWh']-x['above']['used_kWh'],
        other_train_delta_kWh=y['not_above']['used_kWh']-x['not_above']['used_kWh'],
        relative_center_pct=100*delta['center_kWh']/a['center_kWh'],**{'delta_'+k:v for k,v in delta.items()})
    add(tests,'R7.06',name,'same exposure and non-GPU, changes restricted to selected tier or limit, AC deltas reconcile',
        sub,N/'results'/case/track/'summary.json',dict(base=a['run_id'],variant=b['run_id']))
    return sub

def document(tracks,pairs):
    lines=['# 限值、超档倍率和全站响应复核','',
      '结果均为合成规划情景。A 覆盖 2025 年，B 覆盖 2040 闰年，C 和 D 仅覆盖各自期初连续 72 小时。每行只在同一业务安排下对比。跨进程恢复轨迹另列在轨迹表，不重复计入对照或合计。','',
      '## 训练与推理暴露','',
      '卡时按真实作业与计算期的交叠秒数乘实际卡数计算。超过 64 卡且取上端档的作业计作超档。未超档合计包含精确命中、插值和低于下界借档。表中触限按限前功率严格大于单卡限值计，截去电量为限前减限后。','',
      '|场景|作业数|训练卡时|超档卡时份额|训练触限卡时|推理触限卡时|训练截去 kWh|推理截去 kWh|',
      '|---|---:|---:|---:|---:|---:|---:|---:|']
    cases=sorted(set(c for c,t in tracks))
    for c in cases:
        a=tracks[c,BASE][0]
        lines.append(f"|{c}|{a['train_jobs']:,}|{a['train_card_h']:,.3f}|{a['above_share']:.4%}|{a['train_cap_card_h']:,.3f}|{a['infer_cap_card_h']:,.3f}|{a['train_cut_kWh']:,.3f}|{a['infer_cut_kWh']:,.3f}|")
    lines+=['','## 省略限值，相对显式 750 W 的变化','',
        '各配置的硬件额定值均为 1,000 W。四组基准均逐作业档位、逐实例组检查单卡限前值。限值源从显式上限切换为实际档案额定值时，原有截去电量恢复。训练与推理服务器 CPU、Residual、机内余卡和整机状态电量保持不变。','',
        '|场景|推理 GPU ΔkWh|训练 GPU ΔkWh|制冷 ΔkWh|损耗 ΔkWh|入口 ΔkWh|入口变化|15 分钟峰值 ΔkW|PUE 变化|',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for d in pairs:
        if d['variant']!=RATED:continue
        lines.append(f"|{d['case']}|{d['delta_infer_gpu_kWh']:+,.4f}|{d['delta_train_gpu_kWh']:+,.4f}|{d['delta_cooling_kWh']:+,.4f}|{d['delta_loss_kWh']:+,.4f}|{d['delta_center_kWh']:+,.4f}|{d['relative_center_pct']:+.6f}%|{d['delta_peak_15m_kW']:+,.4f}|{d['delta_pue']:+.8f}|")
    lines+=['']
    for c in cases:
        a=tracks[c,BASE][0];b=tracks[c,RATED][0]
        which=('两类' if a['train_cap_card_h'] and a['infer_cap_card_h'] else '仅训练' if a['train_cap_card_h'] else '仅推理' if a['infer_cap_card_h'] else '两类均未')
        note=(which+'触限。' if which=='两类均未' else which+'触限，解除该约束会增加服务器用电。')
        lines.append(f"- **{c}**　训练与推理最高限前单卡值分别为 {a['train_max_pre_W']:.3f} W、{a['infer_max_pre_W']:.3f} W。{note}入口电量从 {a['center_kWh']:,.4f} 变为 {b['center_kWh']:,.4f} kWh。15 分钟首峰从 {a['peak_15m_at']} 变为 {b['peak_15m_at']}，并列数 {a['peak_15m_ties']} → {b['peak_15m_ties']}。")
    lines+=['','## 保留 750 W 的超档倍率试验','',
       '倍率只改变超上界训练卡的迁移后、限功前功率。未超档、推理工作负荷及持续时间均固定。下表相对于各自 750 W 基准。','',
       '|场景|倍率|超档限前 ΔkWh|超档限后 ΔkWh|非超档训练 ΔkWh|入口 ΔkWh|入口变化|供冷不足 Δs|',
       '|---|---:|---:|---:|---:|---:|---:|---:|']
    for d in pairs:
        if d['variant'] not in (LOW,HIGH):continue
        lines.append(f"|{d['case']}|{d['factor']:.2f}|{d['above_pre_delta_kWh']:+,.3f}|{d['above_used_delta_kWh']:+,.3f}|{d['other_train_delta_kWh']:+,.3f}|{d['delta_center_kWh']:+,.3f}|{d['relative_center_pct']:+.5f}%|{d['delta_unmet_s']:+g}|")
    lines+=['']
    for c in cases:
        if (c,HIGH) not in tracks:continue
        low,mid,high=[tracks[c,k][1]['above'] for k in (LOW,BASE,HIGH)]
        lines.append(f"- {c} 的超档平均单卡功率在低、基准、高三档下，限前分别为 {low['mean_pre_W']:.3f}、{mid['mean_pre_W']:.3f}、{high['mean_pre_W']:.3f} W，限后分别为 {low['mean_used_W']:.3f}、{mid['mean_used_W']:.3f}、{high['mean_used_W']:.3f} W。上调时超出上限的部分被截去，因而正、负倍率对应的电量响应不对称。")
    lines+=['','## 供冷与室温','',
      '|场景|轨迹|DX h|FC h|供冷不足 s|短缺热量 kWh 热|室温范围 ℃|越带 s|',
      '|---|---|---:|---:|---:|---:|---:|---:|']
    for (c,k),(a,*_) in tracks.items():
        if k.endswith('_resume'):continue
        lines.append(f"|{c}|{k}|{a['DX_s']/3600:.4f}|{a['FC_s']/3600:.4f}|{a['unmet_s']:g}|{a['shortfall_kWh']:.7f}|{a['T_min_C']:.5f}～{a['T_max_C']:.5f}|{a['out_band_s']:g}|")
    lines+=['','制冷和供配电重新响应站内负荷。入口增量应按服务器、制冷和损耗共同核对。供冷请求未满足的秒数与短缺热量分别计量。入口电量完整不能保证供冷无短缺。专业动作和热态保持原有逻辑，设备爬坡与余步时长见 [B 事件回放](../site/shortage/)。',
      '','## 数据和解释边界','',
      '本表按实际训练作业区间、实例卡组、事件段、刻钟和小时导出独立汇总。未重新训练任何模型。限功不反馈到作业时长。压力试验是固定工期下的参数敏感性，不能外推为实测精度、可实现的节能量、训练速度变化或可调容量。电量单位 kWh，短缺热量为 kWh 热，平均单卡功率按卡秒加权。首峰和全部并列窗口按未舍入功率精确识别。','',
      '原始数据表见 [轨迹](tracks.csv)、[逐档训练](training_by_size.csv)、[分组暴露](training_exposure.csv)、[对照差额](contrasts.csv) 和 [全体并列峰](peaks.csv)。组别 all、not_above 是重叠小计，禁止与四个互斥档别相加。','']
    return '\n'.join(lines)
def as_csv(rows):
    buf=io.StringIO(newline='')
    w=csv.DictWriter(buf,fieldnames=list(rows[0]),lineterminator='\n')
    w.writeheader();w.writerows(rows)
    return buf.getvalue().encode('utf-8-sig')

def run(plan):
    tracks={};tests=[]
    for row in plan:
        key=row['case'],row['track']
        need(key not in tracks,'duplicate '+str(key))
        tracks[key]=audit(row,tests)
        print('checked',*key,flush=True)
    need(len({a['run_id'] for a,*_ in tracks.values()})==len(tracks),'reused identity')
    pairs=[];summary=[];groups=[];by_size=[];times=[]
    for (c,k),(a,g,times_q,times_h) in tracks.items():
        summary.append(a)
        for n,v in g.items():
            if type(n)==int:by_size.append(dict(case=c,track=k,**v))
            else:groups.append(dict(case=c,track=k,method=n,definition=LABEL[n],**v))
        for period,stamps in [('15m',times_q),('hour',times_h)]:
            for i,t in enumerate(stamps,1):times.append(dict(case=c,track=k,period=period,ordinal=i,start=t,peak_kW=a['peak_'+period+'_kW']))
        if k in (LOW,HIGH,RATED):pairs.append(difference(tracks[c,BASE],tracks[c,k],tests))
        if k.endswith('_resume'):
            x,y,u,v=tracks[c,k.removesuffix('_resume')]
            for field in a:
                if field in ('run_id','track'):continue
                if type(a[field])==float:close(a[field],x[field],'restart '+field,field in ('pue','load_factor'))
                else:exact(a[field],x[field],'restart '+field)
            exact(g,y,'restart training by tier');exact(times_q,u,'restart all quarter peaks');exact(times_h,v,'restart all hour peaks')
    exports={'tracks.csv':as_csv(summary),'training_exposure.csv':as_csv(groups),'training_by_size.csv':as_csv(by_size),
             'peaks.csv':as_csv(times),'contrasts.csv':as_csv(pairs),'effects.md':document(tracks,pairs).encode('utf8')}
    report=dict(status='PASS',n=len(tests),tests=tests,negative=0,plan_sha256=sha(PLAN),
        n_tracks=len(tracks),contrasts=len(pairs),script_sha256=sha(Path(__file__)),
        tolerance=dict(abs_kWh=1e-6,relative=1e-9,ratio_abs=1e-10,ratio_relative=1e-10),
        files={k:hashlib.sha256(v).hexdigest() for k,v in exports.items()})
    return exports,report

def main():
    ap=argparse.ArgumentParser()
    mode=ap.add_mutually_exclusive_group()
    mode.add_argument('--record',action='store_true')
    mode.add_argument('--probe-short',action='store_true',help='C/D read-only developer test, no export')
    args=ap.parse_args()
    plan=list(table(PLAN))
    need(len(plan)==16 and {r['case'] for r in plan}==set('ABCD'),'expected complete 16-track plan')
    if args.probe_short:
        files,report=run([r for r in plan if r['case'] in 'CD'])
        print('C/D development checks only',report['n'])
        print(files['contrasts.csv'].decode('utf-8-sig'))
        return
    files,report=run(plan)
    need(report['n']==24 and report['n_tracks']==16 and report['contrasts']==8,'incomplete contrasts')
    if args.record:
        OUT.mkdir(exist_ok=True,parents=True)
        for k,v in files.items():stable111.atomic(OUT/k,v)
        stable111.save_text(OUT/'check.json',json.dumps(report,ensure_ascii=False,indent=1,allow_nan=False),'utf8')
    need(report==read(OUT/'check.json'),'stale effect receipt')
    for k,v in files.items():need((OUT/k).read_bytes()==v,'changed '+k)
    print('PASS',report['n_tracks'],'tracks',report['contrasts'],'paired contrasts')
if __name__=='__main__':main()

