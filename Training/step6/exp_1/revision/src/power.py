"""R02. From primary transcriptions to a set of planning conditions. No lookups of reported estimates."""
from base import *
sys.path.insert(0,str(B/'prototype'))
from supply import exact_supply,inverse,dec,MODEL,branch
def source_checks():
    refs={x['id']:x for x in rows(B/'audit/links.csv')if x['id']!='BASE'}
    prov=[dict(r,url=refs[r['id']]['url'],retrieval='原始 PDF 已打开并逐页核对，未以网页摘要替代',installed=None)for r in rows(B/'config/provenance.csv')]
    write('audit/sources.csv',prov)
    delta={(r['source_id'],r['load_pct']):r for r in rows(E/'audit/psu_points.csv')}
    lab={(r['source_id'],r['load_pct']):r for r in get('psu_lab.csv')}
    audit=[]
    for r in rows(B/'config/source_points.csv'):
        s=r['source'];pc=r['pct'];out=None
        assert D(r['rated_W'])*D(pc)/100==D(r['declared_dc_W'])
        if s.startswith('D'):
            for src in (delta,lab):
                t=src[(s,pc)]
                for k1,k2 in {'observed_dc_W':'out_W','observed_ac_W':'in_W','rail_V':'rail_V','rated_W':'rated_W','eff_pct':'eff_pct','external_fan_W':'external_fan_W'}.items():
                    assert D(r[k1])==D(t[k2])
            out=D(r['observed_dc_W'])
            delta_round=out*100/D(r['eff_pct'])-D(r['observed_ac_W'])
            assert close(delta_round,t['delta_round_W'],'1e-22')
        a24='12 V 类，P47421-301 证书列 12.25 V' if r['rail_V']=='12'else '54 V，XD685 仅作同料号电压佐证'
        audit.append(dict(r,source_check='与原版两表逐字段相符'if out else a24,
            input_reconstructed_minus_print_W=delta_round if out else None,rated_over=out>3000 if out else False,
            permitted_high_W=3000 if not out or s=='D54'else '2997.59',actual_installation=None,
            usage='只作额定内插值右锚' if out and out>3000 else '条件参照'))
    write('results/points.csv',audit)
    extra=[dict(source='H54',part='P21421-301',pc=p,dc_V=54,eff_pct=e,used_as_efficiency=False,axis='nominal',reason='跨平台，末点与 H665 不同')for p,e in zip([10,20,50,100],['94.57','95.96','96.18','94.46'])]
    extra+=[dict(source='H12',part='P47421-301',pc=p,dc_V='12.25',eff_pct=e,used_as_efficiency=False,axis='observed',observed_W=d,reason='单独试验，不替换 XD665 横轴')for p,e,d in zip([10,20,50,100],['94.12','95.91','96.10','93.88'],['302.45','604.20','1505.36','2990.88'])]
    write('results/rail_evidence.csv',extra)
def capacityrow(net,kind,n,a,**kw):
    # Net AC exclusive of allowance. Exact rational comparison, not a rounded printed value.
    m=None if net is None else int(Fr(30000)//(net+a))
    cost=None if net is None else (net+a)*n
    return dict(kw,model=kind,hosts=n,allowance_ac_W=a,limit_W=30000,input_W=dec(net)if net else None,
        deployment_kW=dec(net*n/1000)if net else None,with_allowance_kW=dec(cost/1000)if net else None,
        room_W=dec(30000-cost)if net else None,over_W=dec(max(0,cost-30000))if net else None,
        within=cost<=30000 if net else None,max_single_jobs=m,overstated_hosts=max(0,n-m)if net else None,
        additional_hosts=max(0,m-n)if net else None,source='假设同载同时，含一次转换，非实装')
def main():
    source_checks()
    ref=countmap(get('psu.csv'),'case')
    g,c=[D(ref['min_10'][k])for k in ('G_dc_W','C_proxy_dc_W')]
    tests=[];costs=[];supplies=[]
    def unitdetail(key,v):
        for d in v['branches']:
            for j in range(d['units']):
                supplies.append(dict(case=key,model=v['model'],unit_no=j+1,installed=None,active_units_assumed=d['units'],
                   equal_share_assumed=True,standby=None,rating_W=3000,ac_V=230,**d))
    for row in rows(B/'config/trial_inputs.csv'):
        name=row['case'];r=ref[name];u=D(row['other_dc_W']);a,b=int(row['count_12']),int(row['count_54'])
        v,net=exact_supply('Delta',g,c,u,a,b);unitdetail(name,v)
        for key,target in [('AC_W','input_W'),('R_proxy_W','R_proxy_trial_W'),('loss_W','conversion_loss_W'),('DC_W','dc_W')]:
            assert (v[key]is None and not r[target])or close(v[key],r[target],'1e-21')
        tests.append(dict(case=name,G_W=g,C_proxy_W=c,other_dc_W=u,count_12=a,count_54=b,
            DC_W=v['DC_W'],AC_W=v['AC_W'],loss_W=v['loss_W'],R_proxy_W=v['R_proxy_W'],covered_input_W=v['covered_AC_W'],
            missing='|'.join(v['missing']),published_W=r['input_W'],error_W=v['AC_W']-D(r['input_W'])if net else None))
        for n in (9,10,11):costs.append(capacityrow(net,'Delta',n,0,case=name,count12=a,count54=b,U_W=u,missing='|'.join(v['missing'])))
    write('results/original_trials.csv',tests);write('results/original_budget.csv',costs)
    caps=[];cut=[];cross=[]
    for model in MODEL:
        for a,b in [(1,2),(2,4)]:
            for n,h in itertools.product([9,10,11],[0,40]):
                budget=Fr(30000,n)-h
                low,high,root,why=inverse(model,g,c,a,b,budget)
                lo=exact_supply(model,g,c,low,a,b)[1];hi=exact_supply(model,g,c,high,a,b)[1]
                cut.append(dict(model=model,count12=a,count54=b,n=n,reserve_W=h,ac_target_W=dec(budget),G_W=g,C_proxy_W=c,
                    supported_from_W=dec(low),supported_to_W=dec(high),min_supported_AC_W=dec(lo),max_supported_AC_W=dec(hi),
                    U_limit_W=dec(root)if root is not None else None,reason=why,
                    outside_domain='未知，下限以下也可能满足，不能断言现实部署失败',
                    ideal_max_12_unit_W=dec((budget-Fr(g))/a)))
                if root is not None:
                    for offset in [Fr(-1,100),0,Fr(1,100)]:
                        u=root+offset;v,p=exact_supply(model,g,c,u,a,b)
                        cross.append(dict(model=model,count12=a,count54=b,n=n,reserve_W=h,offset_W=dec(offset),U_W=dec(u),total_W=dec((p+h)*n)if p else None,within=p<=budget if p else None))
            for u in (D(100),D(150),D(175),D('362.218098650908')):
                v,net=exact_supply(model,g,c,u,a,b)
                name=f'{model}_{a}_{b}_U{u}';unitdetail(name,v)
                for n,h in itertools.product([9,10,11],[0,40]):
                    caps.append(capacityrow(net,model,n,h,case=name,count12=a,count54=b,U_W=u,
                        G_W=g,C_proxy_W=c,DC_W=v['DC_W'],loss_W=v['loss_W'],R_proxy_W=v['R_proxy_W'],
                        missing='|'.join(v['missing']),partial_ac_W=v['covered_AC_W']))
    for eta in [Fr(94,100),Fr(96,100)]:
        for u,n,h in itertools.product([D(100),D(150),D(175),D('362.218098650908')],[9,10,11],[0,40]):
            dc=Fr(g+c+u);net=dc/eta
            caps.append(capacityrow(net,'fixed_'+str(eta*100),n,h,case='single_equivalent',count12=None,count54=None,U_W=u,
               G_W=g,C_proxy_W=c,DC_W=dec(dc),loss_W=dec(net-dc),R_proxy_W=dec(net-Fr(g+c)),missing='',partial_ac_W=dec(net)))
    write('results/units.csv',supplies);write('results/capacity_grid.csv',caps);write('results/cuts.csv',cut);write('results/crossing.csv',cross)
    # Fixed DC and unequal sharing. Each branch has to be independently within range.
    shift=[]
    for m,pct in itertools.product(MODEL,[50,55,60,80,90]):
        x,AC=branch(m,12,Fr(c+150),1);tot=[AC];aux=[]
        for share in [pct,100-pct]:
            v,t=branch(m,54,Fr(g)*share/100,1);tot.append(t);aux.append(v)
        net=sum(tot)if all(t is not None for t in tot)else None
        shift.append(capacityrow(net,m,10,0,U_W=150,G_one_pct=pct,dc1_W=aux[0]['unit_dc_W'],dc2_W=aux[1]['unit_dc_W'],
            ac1_W=aux[0]['unit_ac_W'],ac2_W=aux[1]['unit_ac_W'],ac12_W=x['unit_ac_W'],missing='|'.join(d['missing']for d in aux if d['missing'])))
    write('results/unequal.csv',shift)
    disruption=[]
    for m in MODEL:
        p0=exact_supply(m,g,c,150)[1]
        for dg,dc,du in [(30,10,0),(0,0,40),(0,0,-40),(0,0,50)]:
            v,p=exact_supply(m,g+dg,c+dc,150+du)
            disruption.append(dict(model=m,delta_G_W=dg,delta_C_W=dc,delta_U_W=du,net_before_W=dec(p0),net_after_W=dec(p),
               delta_input_W=dec(p-p0),delta_loss_W=dec(p-p0-dg-dc-du),over10_W=dec(max(0,p*10-30000))))
    write('results/dc_perturbation.csv',disruption)
    print('R02',len(caps),'conditions,',len(cut),'cuts')
    for x in caps:
        if x['hosts']==10 and x['U_W']==150 and not x['allowance_ac_W']:print(x['model'],x['count12'],str(x['input_W'])[:14],x['max_single_jobs'],str(x['room_W'])[:14],x['missing'])
if __name__=='__main__':main()
