"""Predeclared window construction, AC/DC cutoffs and decision sensitivity. Fraction arithmetic."""
from lib import *
from core import capacity,energy,interval,split_supply,points,down,up,power
S=next(x for x in rows('results/frozen.csv')if x['configuration']=='SD-01')
g0=Q(S['G_W']);c0=Q(S['Cp_W']);k0=g0+c0
def window(scale,rid,i,seq):
    wt=[int(x['GC_proxy_us'])for x in seq]
    def mean(k):return wavg([Q(x[k]) for x in seq],wt)
    return dict(scale=scale,run_id=rid,start_q=i,count=len(seq),G_W=mean('G_W_per_node'),Cp_W=mean('C_proxy_W_per_node'),
                valid_s=Q(sum(wt),10**6),coverage=Q(sum(wt),sum(int(x['nominal_us']) for x in seq)),kind='历史分项回放')
def windows():
    t=[dict(scale='frozen',run_id='SD-01',start_q=None,count=None,G_W=g0,Cp_W=c0,valid_s=None,coverage=None,kind='冻结全程水平试算')]
    jobs=groups([r for r in rows('audit/quarter.csv')if r['group_id']=='single_SD'],'run_id')
    for j,a in jobs.items():
        a.sort(key=lambda r:int(r['i']))
        assert all(i==int(x['i'])for i,x in enumerate(a))
        t.append(window('full',j,0,a))
        b=[x for x in a if x['status']=='candidate']
        assert b[:24]==a[:24] and len(b)>=24 and all(int(x['nominal_us'])==900000000 and int(x['GC_proxy_us'])>=855000000 for x in b)
        for name,width,step,seq in [('hour',4,4,a[:24]),('rolling',4,1,a[:24]),('q15',1,1,a[:24]),('all_q',1,1,b)]:
            for i in range(0,len(seq)-width+1,step):
                assert int(seq[i+width-1]['i'])-int(seq[i]['i'])==width-1
                t.append(window(name,j,int(seq[i]['i']),seq[i:i+width]))
    for x in t:
        x['K_W']=x['G_W']+x['Cp_W'];x['B_limit_10_W']=3000-x['G_W'];x['Rp_limit_10_W']=3000-x['K_W']
    save('results/scale_windows.csv',t)
    return groups(t,'scale')
def key(x):return x['run_id']+'/'+str(x['start_q'])
def area(a,p):
    if a[0]['scale']in ('rolling','frozen'):return None
    return sum(energy(v,x['valid_s'])for v,x in zip(p,a))
def bounds(data):
    limits=[];intervals=[];margin=[];grid=[];dimm=groups(rows('results/dimm_options.csv'),'branch')
    options=rows('results/bundles.csv')
    for (scale,w),n,h in product(data.items(),[9,10,11],[0,40]):
        lim=Q(30000,n)-h
        maxg=max(w,key=lambda z:z['G_W']);maxk=max(w,key=lambda z:z['K_W'])
        rb=lim-maxg['G_W'];rr=lim-maxk['K_W']
        base=dict(scale=scale,windows=len(w),hosts=n,reserve_W=h,node_limit_W=lim)
        def adjacent(val,pk):
            return None if val<0 else n*(pk+down(val)+h)<=30000<n*(pk+down(val)+Q('.01')+h)
        limits.append(dict(**base,G_peak_W=maxg['G_W'],K_peak_W=maxk['K_W'],G_peak_key=key(maxg),K_peak_key=key(maxk),
             B_cap_W=rb,B_fill_W=down(rb),Rp_cap_W=rr,Rp_fill_W=down(rr),
             B_neighbor=adjacent(rb,maxg['G_W']),Rp_neighbor=adjacent(rr,maxk['K_W']),
             eta94_U_cap_W=Q('.94')*lim-maxk['K_W'],eta96_U_cap_W=Q('.96')*lim-maxk['K_W'],
             scope='各窗每台等额，未含分项不确定性，负值不回填'))
        for family,ct in product(['Delta','HPE'],[1,2]):
            cuts=[interval(family,z['G_W'],z['Cp_W'],lim,ct)for z in w]
            lo=max(v[0]for v in cuts if v[0]is not None)
            upper=[v[1]for v in cuts if v[1] is not None];missing=len(w)-len(upper)
            hi=min(upper)if not missing else None
            ceil=up(max(lo,Q(0)));floor=down(hi)if hi is not None else None
            ok= floor is not None and ceil<=floor
            why='OK'if ok else 'WINDOW_NO_POINT'if missing else 'EMPTY_INTERSECTION'
            def fits(u):
                for z in w:
                    p=split_supply(family,z['G_W'],z['Cp_W'],u,count=ct)['node_W']
                    if p is None or p>lim:return False
                return True
            low_edge=high_edge=None
            if ok:
                low_edge=fits(ceil) and not fits(ceil-Q('.01'))
                high_edge=fits(floor) and not fits(floor+Q('.01'))
                assert low_edge and high_edge
            rec=dict(**base,family=family,count12=ct,count54=ct*2,support_start_W=lo,
                       all_limits_hi_W=hi,U_min_W=ceil if ok else None,U_max_W=floor if ok else None,
                       no_point_windows=missing,continuous_intersection=hi is not None and hi>=lo,
                       lower_neighbor_pass=low_edge,upper_neighbor_pass=high_edge,verdict=why,
                       binding_low=key(w[next(i for i,t in enumerate(cuts)if t[0]==lo)]),
                       binding_high=key(w[next(i for i,t in enumerate(cuts)if t[1]==hi)]),
                       grade='C',scope='U=U0+X+Δ，同幅复制且各窗同U，额定与内插交集')
            intervals.append(rec)
            for a in options:
                u0=Q(a['U0_W'])
                limited=ok and floor>=u0
                subtotal=dict(branch_id=a['branch_id'],U0_W=u0,family=family,count12=ct,scale=scale,hosts=n,reserve_W=h,
                     signed_rest_min_W=ceil-u0 if ok else None,signed_rest_max_W=floor-u0 if ok else None,
                     X_min_if_zero_bridge_W=max(0,ceil-u0)if limited else None,
                     X_max_if_zero_bridge_W=floor-u0 if limited else None,grade='C',
                     reason=why if not ok or limited else 'U0_EXCEEDS_CAP',scope='X为未列物理直流负荷，Δ有符号，均未定')
                margin.append(subtotal)
                if ct==1 and n==10 and a['nic_mode']=='typical' and a['drive_state']=='idle':
                    for d in dimm[a['hardware']]:
                        count=int(d['count'])
                        grid.append(dict(**subtotal,DIMM_count=count,GB_each=d['GB_each'],
                           supremum_per_DIMM_W=down((floor-u0)/count)if limited else None,
                           other_if_4W_W=floor-u0-4*count if ok else None,
                           other_if_8W_W=floor-u0-8*count if ok else None,
                           note='单条阈值假设其余非负且Δ=0，4和8仅灵敏度探针，不是功耗依据'))
    save('results/allowance.csv',limits);save('results/intervals.csv',intervals)
    save('results/remaining.csv',margin);save('results/dimm_limits.csv',grid)
    return intervals
def within_summary(w,p,h=0,n=10):
    values=[v for v in p if v is not None]
    count=len(values);full=count==len(p)
    peak=max(values)if count else None;total=area(w,p)if full else None
    return dict(windows=len(w),supported=count,skipped=len(w)-count,
        over=sum(n*(v+h)>30000 for v in values)if count else None,peak_W=peak,
        peak_batch_kW=peak*n/1000 if peak else None,peak_margin_W=30000-n*(peak+h) if peak and full else None,
        max_jobs=30000//(peak+h)if peak and full else None,support_kWh=total,
        fit_all=all(n*(v+h)<=30000 for v in p) if full else None)
def scenarios(data):
    summary=[];bywin=[];effects=[];compare=[];coupling=[]
    # B anchored algebraically at frozen Cp to test replacing a fluctuating Cp by a constant.
    for name,w in data.items():
        for model,r in [('M0',Q(240)),('M3',Q(240)+c0)]:
            p=[z['K_W']+r if model=='M0'else z['G_W']+r for z in w]
            for h,n in product([0,40],[9,10,11]):
                summary.append(dict(scale=name,model=model,parameter_W=r,hosts=n,reserve_W=h,**within_summary(w,p,h,n),grade='C'))
        for z in w:
            p=z['K_W']+240
            bywin.append(dict(scale=name,run_id=z['run_id'],i=z['start_q'],valid_s=z['valid_s'],M0_240_W=p,
                M3_anchor_W=z['G_W']+240+c0,over_0=p>3000,over_40=p>2960,
                energy_kWh=energy(p,z['valid_s']) if name!='rolling' else None,grade='C'))
        for family in ['Delta','HPE']:
            for u in map(Q,['81','88.5','100','141','148.5','150','170','181','210']):
                ac0=split_supply(family,g0,c0,u)['node_W'];fixed=(k0+u)/ac0
                ra=[split_supply(family,z['G_W'],z['Cp_W'],u)for z in w]
                p=[x['node_W']for x in ra]
                assert all(i is not None for i in p)
                for h in [0,40]:
                    effects.append(dict(scale=name,family=family,U_W=u,extra_basis={Q(81):'41+40',Q('88.5'):'48.5+40',
                      Q(141):'41+100',Q('148.5'):'48.5+100',Q(150):'原对照',Q(170):'固定U压力对照'}.get(u,'固定U敏感性'),
                      reserve_W=h,**within_summary(w,p,h),frozen_N_W=ac0,B_equiv_W=ac0-g0,Rp_equiv_W=ac0-k0,
                      losses_W=ac0-k0-u,eta_star=fixed,grade='C',note='1+2均分，Δ=0，U=170是独立总量探针'))
                    for mode,ef in [('own_frozen',fixed),('94%',Q('.94')),('96%',Q('.96'))]:
                        alt=[(x['K_W']+u)/ef for x in w]
                        d=[x-y for x,y in zip(alt,p)]
                        compare.append(dict(scale=name,source=family,U_W=u,reserve_W=h,approximation=mode,eta=ef,
                         n=len(w),mean_abs_W=avg(map(abs,d)),max_abs_W=max(map(abs,d)),bias_W=avg(d),
                         delta_energy_kWh=area(w,d),over_exact=sum(x+h>3000 for x in p),over_fix=sum(x+h>3000 for x in alt),
                         missed=sum(x+h<=3000<y+h for x,y in zip(alt,p)),false_alarm=sum(y+h<=3000<x+h for x,y in zip(alt,p)),
                         delta_max_jobs=30000//(max(alt)+h)-30000//(max(p)+h),grade='C'))
                if u in (81,141,150):
                    for z,r in zip(w,ra):
                        coupling.append(dict(scale=name,run_id=z['run_id'],i=z['start_q'],family=family,U_W=u,
                           **r,eta_eff=(z['K_W']+u)/r['node_W'],grade='C'))
    save('results/anchor.csv',summary);save('results/anchor_windows.csv',bywin)
    save('results/pathways.csv',effects);save('results/approximation.csv',compare)
    save('results/per_rail.csv',coupling)
    return effects

def sensitivity(data,intervals):
    # Predefined numerical perturbations. They are not plausible probability intervals.
    priority=[];sweep=[]
    def ac0(f,u,dg=0,dc=0):return split_supply(f,g0+dg,c0+dc,u)['node_W']
    factors=[('PSU','Delta','HPE',141,141,'铭牌、输入电压、调度、实时分担','同输出改曲线'),
      ('NIC','HPE','HPE',141,175,'SA210S料号、链路和工作电流','2×18→2×35，规格压力，不是概率范围'),
      ('SSD','HPE','HPE',81,Q('88.5'),'3.84TB同一盘PS0活动和介质状态','5→12.5，固定其余40；互斥工况'),
      ('drive_count','HPE','HPE',141,156,'14TB分支盘数和厚度','1×15.36与4×3.84均空闲，非实装认定'),
      ('CPU_GPU','HPE','HPE',141,141,'同域GPU与CPU误差方向','G+30、Cp+10的压力试算，仅一次')]
    for u,fa,fb,a,b,field,ass in factors:
        dg,dc=(30,10) if u=='CPU_GPU' else (0,0)
        for scale,h in product(data,[0,40]):
            w=data[scale]
            p=[split_supply(fa,z['G_W'],z['Cp_W'],Q(a))['node_W']for z in w]
            q=[split_supply(fb,z['G_W']+dg,z['Cp_W']+dc,Q(b))['node_W']for z in w]
            j=30000//(max(p)+h);k=30000//(max(q)+h)
            sweep.append(dict(factor=u,scale=scale,reserve_W=h,base_W=max(p),stress_W=max(q),diff_W=max(q)-max(p),old_jobs=j,new_jobs=k,
                    changed_windows=sum((x+h>3000)!=(y+h>3000)for x,y in zip(p,q)),condition=ass))
    save('results/perturb.csv',sweep)
    def pri(rank,item,s,change,j,flip,measure,src,scope):
        priority.append(dict(configuration='SD-01',unknown=item,assumed_range=s,ac_effect_W=change,changes_jobs=j,
          changes_decision=flip,next_evidence=measure,priority=rank,source_id=src,scope=scope))
    pri(1,'N、G同步及独占','无已证范围；0预留时前六小时Rp上界按刻钟203.67 W',None,'待测','直接决定',
        '全部常用备用与辅助进线同机同步有功、全卡、资产期、独占、时标与误差','NR312|NR302','优先SD-01，另留机留批')
    for i,(u,fa,fb,a,b,field,ass) in enumerate(factors,2):
        scale='q15'if u=='SSD'else 'frozen'
        q=next(x for x in sweep if x['factor']==u and x['scale']==scale and x['reserve_W']==0)
        pri(i,u,ass,q['diff_W'],str(q['old_jobs'])+'→'+str(q['new_jobs']),q['old_jobs']!=q['new_jobs'],field,
            {'PSU':'D12|D54|H665','NIC':'NIC','SSD':'SSD','drive_count':'SSD|XD','CPU_GPU':'ASSUME'}[u],scale+'，10台，0预留，输出峰窗差')
    room=next(r['U_max_W']for r in intervals if r['family']=='HPE'and r['count12']==1 and r['scale']=='q15'and r['hosts']==10 and r['reserve_W']==0)
    for i,(item,measure,src)in enumerate([('bridge','校准Cp与12V直流重叠、G与54V桥接和各路损耗','BR'),
        ('DIMM','先数条数与核料号，量实际供电和负载','XD|M128'),('board/fabric','板级管理、交换、背板与局部转换分表','XD'),
        ('thermal','确认风扇数、曲线及泵供电，机外排除','FAN|DLC')],7):
        pri(i,item,'无已证范围，合并剩余额外项从40 W增加至'+str(scalar(room-41+Q('.01')))+' W即翻转',
            None,'10→9','条件翻转',measure,src,'只做共同门槛，不给各项分摊。HPE 1+2，U0=41，前六小时刻钟，0预留')
    save('results/priority.csv',priority)
if __name__=='__main__':
    d=windows();iv=bounds(d);scenarios(d);sensitivity(d,iv)
    print({k:len(v)for k,v in d.items()},'intervals',len(iv))
