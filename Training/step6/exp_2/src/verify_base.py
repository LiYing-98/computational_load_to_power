"""Separate validation path. No import of the production, analysis or kit code."""
import csv,json,hashlib,math,itertools,sys,statistics
from pathlib import Path
from collections import Counter,defaultdict
from decimal import Decimal as D,getcontext,ROUND_FLOOR,ROUND_CEILING
getcontext().prec=60
P=Path(__file__).resolve().parents[1]
def readtab(k):
    with (P/k).open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def A(k):return readtab('audit/'+k+'.csv')
def T(k):return readtab('results/'+k+'.csv')
def ri(p):return json.loads((P/p).read_bytes(),parse_float=D)
def sha(p):return hashlib.sha256((P/p).read_bytes()).hexdigest()
def group(a,*keys):
    d=defaultdict(list)
    for x in a:
        k=tuple(x[k]for k in keys)
        d[k[0] if len(k)==1 else k].append(x)
    return d
def key(a,*keys):
    d=group(a,*keys);assert all(len(t)==1 for t in d.values())
    return {k:v[0]for k,v in d.items()}
def avg(xs):return statistics.mean(list(xs))
def median(xs):return statistics.median(list(xs))
def weighted(xs,weights):
    return sum(a*b for a,b in zip(xs,weights))/sum(weights)
def floor(x):return (D(x)*100).to_integral_value(rounding=ROUND_FLOOR)/100
def ceil(x):return (D(x)*100).to_integral_value(rounding=ROUND_CEILING)/100
def bit(a):return str(bool(a)).lower()
def nz(x):return None if x in ('',None)else D(x)
def blank(x):return x is None or x==''
checks=Counter();big=defaultdict(D);failures=[];out={}
def test(k,ok,loc=''):
    checks[k]+=1
    if not ok:
        failures.append((k,str(loc)[:350]))
        if len(failures)<6:print('FAIL',k,loc)
def near(k,val,goal,at='',tol='1e-8'):
    if blank(val)or blank(goal):
        test(k,blank(val)and blank(goal),(at,val,goal));return
    gap=abs(D(val)-D(goal));big[k]=max(big[k],gap)
    test(k,gap<=D(tol),(at,val,goal))
def fields(k,w,vals,tol='1e-8'):
    for field,value in vals.items():
        if type(value)in (D,int)or value is None:near(k,w[field],value,field,tol)
        elif type(value)is bool:test(k,w[field]is value or w[field]==bit(value),(field,w[field],value))
        else:test(k,w[field]==value,(field,w[field],value))
def emit(write):
    summary=[dict(section=k,comparisons=v,max_numeric_difference=big[k],failed=sum(a[0]==k for a in failures))for k,v in checks.items()]
    out['tests/crosscheck.csv']=summary
    print('comparisons',sum(checks.values()),'groups',len(summary),'failures',len(failures))
    if failures:raise AssertionError(failures[:5])
    if write:
        for name,rows in out.items():
            with (P/name).open('x',encoding='utf-8-sig',newline='')as f:
                w=csv.DictWriter(f,list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    else:
        for name,items in out.items():
            if (P/name).is_file():
                assert [{k:str(v) if v is not None else '' for k,v in r.items()}for r in items]==readtab(name),name
def dc_table():
    a=key(A('g_table'),'business','cards');b=key(A('c_table'),'business')
    v=key(A('prior_profiles'),'configuration');fg=key(T('frozen'),'configuration')
    base=key(A('ref_K'),'configuration');wire=key(A('psu_input'),'case')['min_10']
    test('frozen.boundary',len(a)==len(v)==len(base)==len(fg)==9 and len(b)==2)
    full={}
    for cfg,r in v.items():
        workload=cfg.split('-')[0];nodes=int(r['nodes'])
        gref=a[workload,str(4*nodes)];cref=b[workload];g=4*D(gref['value']);c=D(cref['value'])
        if cfg=='SD-01':
            near('frozen.wire',g,wire['G_dc_W']);near('frozen.wire',c,wire['C_proxy_dc_W'])
            g=D(wire['G_dc_W']);c=D(wire['C_proxy_dc_W'])
        near('frozen.wire',g+c,base[cfg]['frozen_W'])
        fields('frozen.boundary',fg[cfg],dict(G_W=g,Cp_W=c,K_W=g+c,g_id=gref['registry_id'],
               cp_id=cref['params_id'],installed=4,active=4,job_nodes=nodes,total_cards=4*nodes,card_W=D(gref['value']),
               cpu_domain='RAPL_top0+2_proxy',finished=int(r['completed']),cancelled=int(r['cancelled'])),tol='0')
        full[cfg]=(g,c,nodes)
    return full

def controls(frozen):
    j=key(A('history_jobs'),'run_id');logs=key(A('raw_prior'),'run_id');raw=key(A('raw_jobs'),'run_id')
    runs=key(A('prior_runs'),'run_id');profiles=key(A('prior_profiles'),'configuration')
    q=group(A('quarter'),'run_id');hq=group(A('host_q'),'run_id','i')
    sd=[];cancel=[];qual=[];runview={};allstats=key(T('runs'),'run_id')
    test('support.identity',len(j)==46 and j.keys()==logs.keys()==runs.keys()==q.keys()==raw.keys()==allstats.keys())
    streams=A('raw_channels');chk=readtab('tests/raw_host_check.csv');receipt=ri('tests/raw.json')
    fields('support.replay',receipt,dict(records=sum(int(x['rows'])for x in streams),streams=len(streams),host_codes=len(set(x['host']for x in streams)),
            jobs=len(raw),windows=sum(map(len,hq.values())),mask_match=sum(z['mask_identical']=='True' for z in chk),N_available=0))
    test('support.replay',len(chk)==sum(map(len,hq.values()))==1312)
    for z in chk:
        near('support.replay_W',z['delta_Cp_W'],0);near('support.replay_W',z['delta_G_W'],0)
        test('support.replay',z['mask_identical']=='True')
    for rid,u in j.items():
        log=logs[rid];v=runs[rid];y=raw[rid];arr=sorted(q[rid],key=lambda a:int(a['i']))
        cfg=v['configuration'];m=int(u['hosts'])
        test('support.identity',v['state']==log['state']==u['state']==y['state'] and m==int(v['job_nodes'])==int(log['hosts'])==frozen[cfg][2])
        test('support.no_invention',u['eligible_N']==v['eligible_ac']==log['ng_verified']=='False' and
             not any((u['consumed_energy_raw_J'],u['raw_Wh'],log['raw_J'],log['raw_Wh'],y['raw_J'],y['raw_Wh'])))
        if u['eligible_N']=='True' and log['ng_verified']=='True' and v['eligible_ac']=='True':qual.append(rid)
        if cfg=='SD-01'and u['state']=='COMPLETED':sd.append(rid)
        if cfg in ('LoRA-02','LoRA-08')and v['state']=='CANCELLED':cancel.append(rid)
        sec=gj=cj=D(0);valid=0
        for i,r in enumerate(arr):
            a=hq[rid,str(i)];t=D(r['GC_proxy_us'])/1000000
            valid+=r['status']=='candidate'
            test('support.identity',len(a)==m and int(r['i'])==i and int(r['start_us'])==i*900000000 and
                 all(h['GC_proxy_us']==r['GC_proxy_us'] for h in a))
            test('support.no_invention',r['N_W']==r['NG_us']==''and r['matched_meter_nodes']=='0')
            g=avg(D(z['G_W'])for z in a);c=avg(D(z['C_proxy_W'])for z in a)
            near('support.host_mean_W',g,r['G_W_per_node']);near('support.host_mean_W',c,r['C_proxy_W_per_node'])
            gj+=g*t;cj+=c*t;sec+=t
        near('support.seconds',sec*10**6,y['valid_us'],tol='0')
        fields('support.run',allstats[rid],dict(valid_s=sec,observed_node_h=sec*m/3600,G_W_per_node=gj/sec,
            Cp_W_per_node=cj/sec,K_W_per_node=(gj+cj)/sec,group_known_kWh=(gj+cj)*m/3600000,qual_q=valid,eligible=False))
        runview[rid]=(gj/sec,cj/sec,(gj+cj)/sec,sec*m)
    for cfg,p in profiles.items():
        ids=[k for k in j if runs[k]['configuration']==cfg]
        fields('support.profile',p,dict(runs=len(ids),completed=sum(j[k]['state']=='COMPLETED' for k in ids),
              cancelled=sum(j[k]['state']=='CANCELLED' for k in ids),eligible=0))
        for ix,target in enumerate(['G','Cp','K']):
            data=[runview[k][ix]for k in ids];times=[runview[k][3]for k in ids];g,c,m=frozen[cfg]
            pred=[g,c,g+c][ix];est=[pred-a for a in data]
            f=key(T('profile_stats'),'configuration','target')[cfg,target]
            qs=statistics.quantiles(data,n=10,method='inclusive')
            fields('support.profile',f,dict(n=len(data),mean_W=avg(data),median_W=median(data),min_W=min(data),max_W=max(data),
                   p10_W=qs[0],p90_W=qs[-1],sd_pop_W=statistics.pstdev(data),weighted_W=weighted(data,times),node_h=sum(times)/3600,
                   diagnostic_mae_W=avg(map(abs,est)),diagnostic_mape_pct=avg(abs(d/z)*100 for d,z in zip(est,data)),diagnostic_bias_W=avg(est)))
    test('support.profile',len(sd)==int(profiles['SD-01']['completed']) and len(cancel)==sum(int(profiles[f'LoRA-0{n}']['cancelled']) for n in (2,8)))
    test('support.identity',sum(r['status']=='candidate' for r in A('quarter'))==334 and sum(r['status']=='candidate' for r in A('host_q'))==1013)
    g,c,_=frozen['SD-01'];win={'frozen':[('SD-01','',g,c,None)]}
    for name in ['full','hour','rolling','q15','all_q']:win[name]=[]
    for rid in sd:
        rawset=sorted(q[rid],key=lambda r:int(r['i']))
        sel=[r for r in rawset if r['group_id']=='single_SD'and r['status']=='candidate']
        assert len(sel)>=24
        for i,r in enumerate(sel[:24]):
            test('base.grid',int(r['i'])==i and int(r['GC_proxy_us'])>=855000000 and int(r['nominal_us'])==900000000)
        def add(name,arr):
            # Accumulate joules, with independent ledger entries.
            seconds=[D(r['GC_proxy_us'])/10**6 for r in arr]
            a,b=(sum(D(v[k])*t for v,t in zip(arr,seconds))/sum(seconds)for k in ('G_W_per_node','C_proxy_W_per_node'))
            win[name].append((rid,arr[0]['i'],a,b,sum(seconds)))
        add('full',rawset)
        for pos,z in enumerate(sel):
            add('all_q',[z])
            if pos<24:add('q15',[z])
            if pos<=20:
                add('rolling',sel[pos:pos+4])
                if pos%4==0:add('hour',sel[pos:pos+4])
    peaks={};over={};total={};ledger=[];seen=key(T('scale_windows'),'scale','run_id','start_q')
    for scale,d in win.items():
        k=[a+b for j,i,a,b,t in d];peaks[scale]=max(k);over[scale]=sum(w>2760 for w in k)
        total[scale]=sum((a+b+240)*t for j,i,a,b,t in d)/3600000 if scale not in ('frozen','rolling')else None
        for rid,i,a,b,t in d:
            fields('base.scale_W',seen[scale,rid,i],dict(G_W=a,Cp_W=b,K_W=a+b,valid_s=t))
            ledger.append(dict(scale=scale,job=rid,q=i,s=t,G=a,Cp=b,K=a+b,condition_W=a+b+240,strict_over=bit(a+b+240>3000),
                kWh=(a+b+240)*t/3600000 if scale not in ('rolling','frozen')else None))
    test('base.grid',len(ledger)==len(seen) and [len(win[n])for n in ('q15','hour','rolling')]==[120,30,105])
    actual=dict(old_qualified=len(qual),sd_jobs=len(sd),lora_cancel=len(cancel),frozen_k=g+c,valid_s=sum(r[4] for r in win['q15']),
        over_q=over['q15'],over_h=over['hour'],over_roll=over['rolling'],peak_roll=peaks['rolling']+240,energy_q=total['q15'],
        allow_frozen=floor(3000-g-c),allow_q=floor(3000-peaks['q15']),allow_h=floor(3000-peaks['hour']),allow_roll=floor(3000-peaks['rolling']))
    # Control answers enter only after all actuals have been independently computed.
    ctrl=key(A('controls'),'metric');assert ctrl.keys()==actual.keys()
    answer=[]
    for name,v in actual.items():
        k=ctrl[name];delta=D(v)-D(k['expected']);near('base.control',v,k['expected'],name,k['abs_tol'])
        file='audit/prior_runs.csv'if name in ('old_qualified','sd_jobs','lora_cancel')else 'tests/controls_detail.csv'
        note='原作业、302记录、归档回执及逐机共同秒交叉核对'if file.startswith('audit/')else '精确十进制明细，分瓦下取，滑动窗不累计电量'
        answer.append(dict(metric=name,unit=k['unit'],actual=v,evidence=file,note=note,expected=k['expected'],difference=delta,abs_tol=k['abs_tol'],
             disposition='PASS'if abs(delta)<=D(k['abs_tol'])else 'REVIEW'))
    out['results/recheck.csv']=answer;out['tests/controls_detail.csv']=ledger
    return win
