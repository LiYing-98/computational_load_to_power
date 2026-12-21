"""Non-transferable planning cases. Use full precision for capacity inequalities."""
from base6 import *
from engine6 import solve
from itertools import product
from fractions import Fraction as F
ASSUMPTIONS=[('low',250,120,130),('mid',500,220,280),('high',1000,350,650)]
def caprow(s,budget):
    watts=s['N_W'];tar=int(budget*1000//watts)
    return dict(**s,budget_kW=budget,slots=tar,unused_W=budget*1000-tar*watts)
def build(out):
    P=out/'results'
    records=[]
    for r in rows(P/'gpu_pairs.csv'):
        if r['level']!='L1' or not r['g_comb_supported_W']:continue
        assert r['api_support_status']=='observed_neighbourhood'
        g=float(r['g_comb_supported_W'])
        for name,b,_,_ in ASSUMPTIONS:
            records.append(dict(pair_id=r['pair_id'],B_W=b,N_scenario_W=g+b,kind='scenario',formal=False,info_mode='X',GPU_group_W=g,
             gpu_share=g/(g+b),gpu_count=r['gpu_count'],model=r['model_id'],task=r['task'],rho=r['rho_request'],rho_origin='historical throughput proxy',
             measured_power_input=False,card_map='假定模型组覆盖实装全卡，真实卡号未证明',boundary='假设开机单台输入，B 为人为加项',validation='无实测 N，不评价整机误差'))
    assert len(records)==990
    write(P/'scenario_grid.csv',records)
    prof=rows(P/'profile_grid.csv');scenarios=[];capacity=[];flips=[];limits=[];changes=[]
    for d in prof:
        i=d['ref_id'];gpus=int(d['gpu_count']);gr=float(d['reference_W']);rho=float(d['rho'])
        k=float(d['k'])if d['k']else None
        g=float(d['G_group_W'])if d['G_group_W']else None
        for (name,b,c,r),(layout,extra,idle) in product(ASSUMPTIONS,[('all',0,0),('extra1',1,180),('unknown1',1,None)]):
            # The additional board is a sensitivity assumption for an otherwise identical active group.
            gv=g+idle if g is not None and idle is not None else None
            n=gv+b if gv is not None else None
            s=dict(ref_id=i,model=d['model'],rho=rho,k=k,regime=d['regime'],support=d['support_status'],reference_W=gr,
                layout=layout,installed=gpus+extra,active=gpus,group_W=g,inactive_W=idle,G_W=gv,band=name,B_W=b,C_assumed_W=c,R_assumed_W=r,
                N_W=n,split_N_W=None if gv is None else gv+c+r,formula='N=G_group+G_idle+B；或 G_group+G_idle+C+R',
                assumption='人工压力条件，C/R 与 GPU 解耦，S2 闲卡另列，非设备参数',kind='scenario' if n is not None else 'partial',
                reason='；'.join(z for z in [d['reason'],'未参与卡功率缺失' if idle is None else '']if z),
                info_mode='P',formal=False,observed_event=False,scope='假想单机输入，外部到达迁移未验证',count=100,hours=8760,
                power_kW=n/10 if n is not None else None,energy_MWh=n*100*8760/1e6 if n is not None else None)
            assert b==c+r and (n is None or abs(n-s['split_N_W'])<1e-7)
            scenarios.append(s)
            if n is not None:
                for budget in (10,30):
                    capacity.append(caprow(s,budget))
                    m=int(budget*1000//n)
                    for target in sorted({max(1,m),m+1,int(budget*1000//g)+1}):
                        per=budget*1000/target
                        flips.append(dict(ref_id=i,rho=rho,layout=layout,band=name,budget_kW=budget,m=target,
                            threshold_W=per,G_W=gv,B_W=b,k=k,N_W=n,slots=m,B_max_W=per-gv,idle_max_W=per-g-b,
                            k_max=(per-b-idle)/gr,feasible=n<=per,G_alone_exceeds=per<gv,formal=False))
            if layout=='all' and name=='mid' and n is not None:
                for a in (0,.03,.05,.10):
                    limits.append(dict(ref_id=i,rho=rho,G_W=gv,B_min_W=250,B_max_W=1000,alpha=a,
                        fixedG_lo_W=gv+250,fixedG_hi_W=gv+1000,G_lo_W=(1-a)*gv,G_hi_W=(1+a)*gv,
                        box_lo_W=(1-a)*gv+250,box_hi_W=(1+a)*gv+1000,
                        basis='固定 G 与矩形压力范围并列，假定各端组合均可行，无统计概率含义',formal=False))
                if rho!=1:
                    for width in (0,50,150):
                        dg=gv-gr;lo,hi=dg-width,dg+width
                        changes.append(dict(ref_id=i,from_rho=1,to_rho=rho,deltaG_W=dg,dB_lo_W=-width,dB_hi_W=width,delta_lo_W=lo,delta_hi_W=hi,
                         cut_lo_W=-hi,cut_hi_W=-lo,direction='increase'if lo>0 else'decrease'if hi<0 else'uncertain',info_mode='P',kind='scenario',
                         formal=False,observed_event=False,guaranteed_cut_W=None,transition_Wh=None,delay_s=None,baseline='全卡，假设参考 B=500 W；只比稳态端点'))
    assert len(scenarios)==108 and len(capacity)==120 and len(limits)==40
    for name,v in [('planning_scenarios',scenarios),('capacity',capacity),('capacity_thresholds',flips),('planning_bounds',limits),('planning_changes',changes)]:write(P/(name+'.csv'),v)
    # Separate fleet bias cases. Not empirical error bars.
    tests=[]
    for m in [1,10,100,1000]:
        for relation in ['persistent','independent_zero_mean','shared_anchor']:
            if relation=='independent_zero_mean':
                power=50*math.sqrt(m)/1000;basis='假设单机独立零均值、标准差50 W，给出功率标准差，未假设时间自相关'
            else:
                power=50*m/1000;basis='每台同向持续误差50 W' if relation=='persistent' else '共享锚点偏高50 W，k=1，各机同向'
            tests.append(dict(relation=relation,count=m,hours=8760,power_error_kW=power,
              energy_error_MWh=None if relation=='independent_zero_mean' else power*8760/1000,basis=basis,formal=False))
    write(P/'fleet_sensitivity.csv',tests)
    demonstrations(out)
def demonstrations(out):
    Q=out/'examples';records=[]
    def emit(name,q,want):
        q=dict(q,case_id=name)
        a=solve(q)
        assert a['status']==want and a['formal'] is False,(name,a)
        records.append((q,a))
    for ref in ('P0010','P0123'):
        q=js(Q/('profile_'+ref+'.json'))
        emit('profile_'+ref,q,'scenario')
    q=dict(op='node',scope='all',installed_ids=list('0123'),active_gpu_ids=list('0123'),state='S2',host_id='planned-01',
           deployment_id='layout-A',boundary='AC_input',anchor=dict(ref_id='P0010',level='L1',method='artifact',rho=.5))
    emit('unknown_B',q,'partial')
    emit('direct_B',dict(q,B_W=500,count=100,hours=8760),'scenario')
    emit('parts',dict(q,C_W=220,R_W=280),'scenario')
    emit('B_limits',dict(q,B_lo_W=250,B_hi_W=1000,G_lo_W=2900,G_hi_W=3210,rectangular=True),'scenario')
    emit('out_of_range',dict(q,anchor=dict(q['anchor'],rho=.9),B_W=500),'partial')
    emit('absolute_rate_no_capacity',dict(q,anchor=dict(ref_id='P0010',plan_req_s=8),B_W=500),'partial')
    emit('overload',dict(q,anchor=dict(q['anchor'],rho=1.2),B_W=500),'partial')
    emit('idle_needs_evidence',dict(q,anchor=dict(q['anchor'],rho=0)),'partial')
    emit('frozen',dict(q,anchor=dict(q['anchor'],method='frozen'),B_W=500),'scenario')
    emit('historical_ratio',dict(q,anchor=dict(method='replay',level='L1',pair_id='P0010_P0014'),B_W=500),'scenario')
    z=dict(q,scope='active',installed_ids=list('01234'),B_W=500)
    emit('extra_idle_unknown',z,'partial');emit('extra_idle_assumed',dict(z,idle_W={'4':180}),'scenario')
    common=dict(host_id='illustration',deployment_id='demo',policy='fixed',boundary='AC_input',version='demo-v1',time_scale_s=60)
    hist=dict(common,N_ref_W=1000,G_ref_W=600,parent_ids=['base'],reading_ids=['earlier'],start_s=0,end_s=60)
    cal=dict(common,op='interval',calibration=hist,synthetic=True,N_ref_W=1000,G_ref_W=600,target_start_s=120,target_parent='future',target_reading='later',k_all=.8,dB_lo_W=-10,dB_hi_W=30)
    emit('synthetic_K',cal,'scenario');emit('shared_parent',dict(cal,target_parent='base'),'rejected')
    for a,b in [('G08','G04'),('Q16','Q08')]:
        emit('diagnostic_'+a,dict(op='endpoint',from_window='S02_v2_'+a,to_window='S02_v2_'+b),'diagnostic')
    fleet=dict(op='scale',installed_ids=list('0123'),groups=[dict(ids=['0','1'],W=1200),dict(ids=['2','3'],W=1000)],B_W=500,n_on=80,n_all=100,hours=8760)
    emit('two_services_rest_unknown',fleet,'scenario')
    emit('two_services',dict(fleet,other_W=300),'scenario')
    emit('double_count',dict(fleet,groups=[*fleet['groups'],dict(ids=['3'],W=350)]),'rejected')
    for i,name in enumerate(('queries','responses')):
        save(Q/(name+'.jsonl'),''.join(json.dumps(x[i],ensure_ascii=False,allow_nan=False,default=clean)+'\n'for x in records))
    write(out/'results/examples.csv',[dict(case_id=q['case_id'],op=q['op'],**{k:a.get(k)for k in ('info_mode','status','formal','reason','rho','k','G_group_W','G_W','B_W','N_W','N_lo_W','N_hi_W','power_kW','energy_MWh','cut_W','on_kW','fleet_kW','guaranteed_cut_W','observed_event')})for q,a in records])
