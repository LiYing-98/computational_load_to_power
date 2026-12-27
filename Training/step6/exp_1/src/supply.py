"""Use test points as conditional disturbances, never an imputation for an actual machine."""
from plots import *
sys.path.insert(0,str(B/'prototype'))
from conversion import rails
from accounting import capacity, D
def run():
    pts=rows(B/'audit/psu_points.csv')
    curves={s:[[D(r['out_W']),D(r['eff_pct'])/100]for r in pts if r['source_id']==s]for s in ('D12','D54')}
    part=read(Q/'plans/frozen.json')['SD']['response']['ledger'][0]['parts_W']
    g,c=map(lambda k:D(str(part[k])),['G','C_proxy'])
    def calc(m,y,x=g):
        return rails([dict(id=s,DC_W=power,count=ps,equal_share=True,curve=curves[s],rating_W=3000,source=s)for s,ps,power in [('D12',m,y),('D54',m*2,x)]])
    points=[];run=[];coup=[];edges=[];dec=[];fixed=[]
    for r in pts:
        x=D(r['out_W']);e=D(r['eff_pct'])/100
        points.append(dict(**r,retro_input_W=x/e,delta_round_W=x/e-D(r['in_W']),nameplate_exceeded=x>3000))
    table('results/psu_lab.csv',points)
    v=curves['D12'][0][0]
    for label,m,w in [('min_10',1,v),('min_20',1,curves['D12'][1][0]),('min_same',1,2*v),('redundant_same',2,2*v),('redundant_outside',2,v)]:
        z=calc(m,w);a=z['AC_W'];j=z['branches'];ok=a is not None
        r=a-g-c if ok else None
        base=dict(case=label,grade='scenario',count_12=m,count_54=2*m,G_dc_W=g,C_proxy_dc_W=c,other_dc_W=w-c,total12_dc_W=w,
                   total54_dc_W=g,dc_W=w+g,part_load_12_W=j[0]['unit_out_W'],part_load_54_W=j[1]['unit_out_W'],eta12=j[0]['efficiency'],eta54=j[1]['efficiency'],
                   conversion_loss_W=z['loss_W'],input_W=a,R_proxy_trial_W=r,out_of_range='|'.join(z['missing_curves']),source_ids='D12|D54|XPOWER|FROZEN')
        run.append(base)
        if ok:
            for dg,dc in [(0,0),(30,10),(70,30),(-30,-10)]:
                y=calc(m,w+dc,g+dg)
                actual=y['AC_W']
                coup.append(dict(case=label,delta_G_W=dg,delta_C_W=dc,constant_other_dc_W=w-c,original_input_W=a,
                       new_input_W=actual,delta_input_W=actual-a if actual is not None else None,
                       conversion_effect_W=actual-a-dg-dc if actual is not None else None,
                       out_of_range='|'.join(y['missing_curves']),grade='scenario'))
    table('results/psu.csv',run);table('results/coupling.csv',coup)
    for n in (9,10,11):
        for delta in (0,40,100):
            k=g+c+delta;pol=capacity(30000,n,k,[r['R_proxy_trial_W']for r in run if r['input_W'] is not None])
            vals=pol['possible']
            dec.append(dict(reference='conditional PSU scenarios',grade='scenario',hosts=n,extra_bound_W=delta,level='R_proxy',budget_W=30000,
                critical_W=pol['limit_R_W'],cases=len(vals),pass_count=sum(vals),min_room_W=min(pol['room_W']),max_room_W=max(pol['room_W']),
                conclusion='all' if all(vals) else 'some' if any(vals) else 'none',limitation='additional bound is on AC-equivalent errors; see coupling for DC perturbation'))
        for e in map(D,['0.94','0.96','1']):
            fixed.append(dict(hosts=n,assumed_efficiency=e,allowed_DC_W=D(30000)/n*e,other_DC_limit_W=D(30000)/n*e-g-c,conversion_W_at_cap=D(30000)/n*(1-e),grade='scenario',basis='XPSU conditional scalar only; 1 is ideal'))
        for m in (1,2):
            # Monotone range restricted to actually tested outputs of both rails.
            lo,hi=curves['D12'][0][0]*m,curves['D12'][-1][0]*m
            def err(u):return calc(m,u)['AC_W']-D(30000)/n
            a,b=lo,hi
            if err(lo)>0:point=None;state='no supported load fits'
            elif err(hi)<0:point=None;state='all supported loads fit'
            else:
                for _ in range(72):
                    t=(a+b)/2
                    if err(t)>0:b=t
                    else:a=t
                point=a-c;state='switch within support'
            edges.append(dict(hosts=n,PSU_count=3*m,min_other_DC_in_curve_W=lo-c,max_other_DC_in_curve_W=hi-c,other_DC_cut_W=point,status=state,grade='scenario',source_ids='D12|D54|FROZEN|XPOWER'))
    table('results/conversion_budget.csv',fixed);table('results/rail_cutoffs.csv',edges)
    # 8-GPU independent illustration. Use the paired table rows, not a sum of unpaired extremes.
    paper=rows(P/'audit/paper_columns.csv')
    realized=[]
    for host in ['CML','CMA']:
        sub=[r for r in paper if r['host']==host and r['group']=='LLM_QLoRA']
        for n in [9,10,11]:
            for u in sub:
                y=D(u['source_N_W']);g0=D(u['gpu_values_or_total']);b=y-g0;lim=D(50000)/n-g0
                realized.append(dict(reference='S02 same row N,G',case=u['condition'],host=host,n=n,H_W=50000,G_W=g0,B_W=b,N_W=y,allowable_B_W=lim,
                    feasible=b<=lim,headroom_W=50000-y*n,max_hosts=int(D(50000)//y),grade='paper mean replay only',source_id='S02'))
            z=realized[-len(sub):];s=sum(x['feasible']for x in z)
            dec.append(dict(reference=host+' LLM paper means',grade='historical table',hosts=n,extra_bound_W=0,level='B',budget_W=50000,critical_W=None,
                cases=len(z),pass_count=s,min_room_W=min(x['headroom_W']for x in z),max_room_W=max(x['headroom_W']for x in z),conclusion='all'if s==len(z)else 'some'if s else 'none',limitation='joint B/G only; row thresholds in eight_card.csv; hypothetical identical deployments'))
    table('results/eight_card.csv',realized);table('results/feasibility.csv',dec)
    display(run,realized)
def display(rr,real):
    f,(a,b)=plt.subplots(1,2,figsize=(12.5,6.3),gridspec_kw={'width_ratios':[1,1.16]})
    f.subplots_adjust(left=.078,right=.962,top=.752,bottom=.22,wspace=.39)
    for i,(color,k,name) in enumerate([(teal,'D12','12 V'),(blue,'D54','54 V')]):
        s=df('results/psu_lab.csv');s=s[s.source_id==k]
        a.plot(s.out_W,s.eff_pct,'o-',label=name,color=color,ms=5)
    a.set(xlabel='单只电源直流输出（W）',ylabel='报告效率（%）',ylim=(92,96));a.legend(frameon=False,ncol=2,loc='lower right')
    a.set_title('A    样机实测点与线性内插',loc='left',fontsize=11,weight='bold')
    for i,x in enumerate(rr[:4]):
        l=float(x['other_dc_W']);z=float(x['conversion_loss_W'])
        b.barh(3-i,l,color=teal,height=.52,label='其余直流负载'if not i else '')
        b.barh(3-i,z,left=l,color=blue,height=.52,label='转换损耗'if not i else '')
        b.text(l+z+5,3-i,f'{l+z:.1f}',va='center',fontsize=9)
    b.set(yticks=[3,2,1,0],yticklabels=['三只 · 10%','三只 · 20%','三只 · 等载','六只 · 等载'],xlabel='试算 R_proxy（W/台）',xlim=(0,650),ylim=(-.62,4.1))
    b.axvline(288.808455,color=red,ls='--',lw=1.5);b.text(301,3.66,'十台临界 288.81 W',color=red,fontsize=9.2)
    b.set_title('B    仅作假设的直流负载与损耗',loc='left',fontsize=11,weight='bold')
    b.legend(frameon=False,ncol=2,loc='upper center',bbox_to_anchor=(.55,-.17),fontsize=9)
    draw(f,'F10','同一冻结分项下，电源负载假设可以改变部署结论','等载两行的 12 V 总输出均为 603.78 W。效率不外推，六只电源低于测试范围的案例见 psu.csv。','Delta 两款样机    /    230 V、60 Hz    /    10% 与 20% 指 12 V 试验点。未确认装机及直流等效，不是现场范围。')
    d=df('results/eight_card.csv');t=d[(d.n==10)&(d.host=='CML')];names=['Mistral 7B','Llama 8B','Nemo','Gemma','Qwen']
    f,ax=plt.subplots(1,2,figsize=(12.4,5.95),sharey=True);f.subplots_adjust(left=.144,right=.96,top=.76,bottom=.20,wspace=.14)
    for col,a in enumerate(ax):
        s=d[(d.n==10)&(d.host==['CML','CMA'][col])]
        b=np.arange(4,-1,-1)
        a.barh(b,s.G_W,height=.5,color=blue,label='八卡合计 G')
        a.barh(b,s.B_W,left=s.G_W,height=.5,color=teal,label='非卡差额 B')
        a.axvline(5000,color=red,ls='--',lw=1.8)
        a.set(yticks=b,yticklabels=names,xlabel='工况平均输入（W/台）',xlim=(0,7500),ylim=(-.7,5))
        for y,z in zip(b,s.N_W):a.text(z+85,y,f'{z:,.0f}',color=ink if z<=5000 else red,va='center',fontsize=9.6)
        a.set_title(['CML    液冷机','CMA    风冷机'][col],loc='left',weight='bold',fontsize=11)
        if not col:a.legend(ncol=2,frameon=False,fontsize=9.5,loc='upper left')
        else:a.text(4800,4.58,'十台上限 5,000 W',ha='right',va='center',color=red,fontsize=9.5)
    draw(f,'F11','八卡论文工况回算    ·    同一机型换任务也可能跨过容量线','来源    Latif 等表 I。两机的 CPU 与冷却配置同时不同。试算为相同任务独立复制，不作功率预测或保护定值。','50 kW 节点侧平均预算    /    各行保持原 G、B 配对，B 含 CPU。十台同工况时，左图仅 Llama 8B 未超限。')
if __name__=='__main__':run()
