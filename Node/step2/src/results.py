"""Count device-state-boundary keys, not source lines or repeated measurements."""
from base import *
def pct(a,n):return round(a*100/n,4) if n else None
def one(v,typ,label,state):
    n=len(v);a,b,c,d=[sum(r['grade']==z for r in v) for z in 'ABCD']
    covered=a+b+c
    search=sum(q['search'] in ('zh+en','targeted') for q in v)
    return dict(group_by=typ,group=label,state=state,targets=n,searched=search,search_pct=pct(search,n),A=a,B=b,C=c,D=d,A_pct=pct(a,n),AB=a+b,AB_pct=pct(a+b,n),C_pct=pct(c,n),ABC=covered,ABC_pct=pct(covered,n),weight='1/目标',project_weighted_pct=None)
def run():
    mat=get('coverage_matrix.csv');p=get('analysis_parameters.csv');pairs=get('analysis_pairs.csv')
    ix=csvindex(mat,'target_id');params=csvindex(p,'parameter_id')
    core=[r for r in mat if r['denominator']=='core'];aux=[r for r in mat if r['denominator']=='diagnostic']
    check(len(core)==len(aux)==172)
    summary0=[];by={'all':{'板级主目标':core}}
    for field in ['category','priority','platform']:
        by[field]={k:v for (k,),v in groups(core,field).items()}
    for field,series in by.items():
        for label,q in series.items():
            summary0.append(one(q,field,label,'all'))
            for s in CORE:summary0.append(one([i for i in q if i['state']==s],field,label,s))
    for tag,arr in [('诊断',aux),('整柜',[i for i in mat if i['category']=='rack']),('整机案例',[i for i in mat if i['category']=='server'])]:
        for (s,),v in groups(arr,'state').items():summary0.append(one(v,'separate',tag,s))
    dump('coverage_summary.csv',summary0)
    records=[]
    for (k,),q in groups(core,'device_id').items():
        a=ix[k+'_S0'];b=ix[k+'_S1']
        have=a['grade']!='D' and b['grade']!='D'
        choices=[z for z in pairs if z['device_id']==k and z['comparable']=='True']
        rank=min([z['grade']for z in choices] or ['D'])
        reason='同卡逐时序受控' if rank=='A' else '同组报告点，窗口和后台未全披露' if rank=='B' else '同一供体假设，非目标配对' if rank=='C' else '两端来源或部署不同，禁作同组差' if have else '至少缺一端'
        records.append(dict(device_id=k,name=a['normalized'],category=a['category'],platform=a['platform'],priority=a['priority'],S0=a['grade'],S1=b['grade'],covered_any=any(u['grade']!='D' for u in q),covered_all=all(u['grade']!='D' for u in q),both_ends=have,both_AB=a['grade'] in 'AB' and b['grade'] in 'AB',comparable_actual=rank in 'AB',matched_direct=rank=='A',matched_report=rank=='B',same_donor_scenario=rank=='C',best_pair=rank,reason=reason,variants=len(choices),pair_ids=' '.join(z['pair_id'] for z in choices)))
    dump('coverage_pair_details.csv',records)
    ratios=[]
    for group in ['all','category','priority','platform']:
        groups0={('全部板卡',):records} if group=='all' else groups(records,group)
        for (name,),v in groups0.items():
            row=dict(group_by=group,group=name,devices=len(v))
            for f in ['covered_any','covered_all','both_ends','both_AB','comparable_actual','matched_direct','matched_report','same_donor_scenario']:
                n=sum(x[f] for x in v);row[f]=n;row[f+'_pct']=pct(n,len(v))
            n=row['comparable_actual']+row['same_donor_scenario']
            row.update(incl_assumed_pair=n,incl_assumed_pair_pct=pct(n,len(v)))
            ratios.append(row)
    dump('coverage_pairs.csv',ratios)
    snapshots=[csvindex(get('audit/round_'+str(j)+'.csv'),'target_id') for j in range(3)]
    movement=[]
    for k,v in snapshots[0].items():
        row=dict(target_id=k,denominator=v['denominator'],device_id=v['device_id'],name=ix[k]['normalized'],state=v['state'])
        for i,step in enumerate(snapshots):
            for f in ('grade','mid_W','parameter_id'):row[f+'_'+str(i)]=step[k][f]
        grades=[a[k]['grade'] for a in snapshots]
        entry=next((j for j,g in enumerate(grades) if g!='D'),None)
        row.update(first_value_round=entry,action='缺口' if entry is None else '新增'+grades[-1] if entry>0 else '核型升级' if grades[0]!=grades[-1] else '保留或细分')
        row['origin']=ix[k]['source_family'];row['gap']=ix[k]['gap_reason']
        movement.append(row)
    dump('coverage_changes.csv',movement)
    stats=[]
    for j,snap in enumerate(snapshots):
        for part in ('core','diagnostic'):
            v=[q for q in snap.values() if q['denominator']==part]
            new=[r for r in movement if r['denominator']==part and r['first_value_round']==j]
            rec=dict(round=j,denominator=part,targets=len(v),initial_or_new=len(new))
            for g in 'ABCD':
                rec[g]=sum(r['grade']==g for r in v)
                if g!='D':rec['new_'+g]=sum(x['grade_'+str(j)]==g for x in new)
            rec['covered']=len(v)-rec['D'];rec['coverage_pct']=pct(rec['covered'],len(v))
            rec['upgraded_B_to_A']=sum(j>0 and snapshots[j-1][r['target_id']]['grade']=='B' and r['grade']=='A' for r in v)
            stats.append(rec)
    dump('coverage_rounds.csv',stats)
    # A headline hit means at least one deployment, not every possible policy.
    gaps=[]
    for m in core:
        uncertain=m['grade'] in 'BCD' or m['device_id'] in ('P01','P06') and m['state']=='S0'
        if not uncertain:continue
        tier=1 if m['device_id'] in ['P06','P14','P12','P13','P33','P34','P04','P01'] and m['state'] in ('S0','S1') else 2 if m['state'] in ('S0','S1') or m['priority']=='重点GPU' else 3
        gaps.append(dict(target_id=m['target_id'],normalized=m['normalized'],priority_without_site=tier,current=m['grade'],reason=m['gap_reason'] or ('设备间或协议差异，复核部署与供体' if m['grade']!='A' else '控制试验可用，迁移或异源冲突待核'),one_hundred_at_20W_kW=2,one_thousand_at_20W_kW=20,verify='同时记录设备清单、板域和总表，' + {'S0':'进程清空，时钟及持久化','S1':'健康就绪、入口及在途为零，同卡对照S0','M-post':'任务结束、权重保留、逐时段差分','M-engine':'引擎初始化、预热结束和无生成区间'}[m['state']],note='假设受影响卡数相同，非项目排序。以实际卡时、决策裕度和净灵敏度重排。'))
    dump('audit/priority_gaps.csv',sorted(gaps,key=lambda x:(x['priority_without_site'],x['target_id'])))
    filtered=[]
    for label,dropc,dropopt in [('全规划条件',False,False),('不用类比',True,False),('再撤去板型、状态或限额较弱的条件引用',True,True)]:
        subset=[]
        for row in core:
            alts=[params[pid] for pid in row['all_variants'].split()]
            ok=[q for q in alts if not(dropc and q['grade']=='C') and not(dropopt and q.get('eligibility_note'))]
            subset.append(row|dict(grade=min([q['grade'] for q in ok] or ['D'])))
        filtered.append(one(subset,'sensitivity',label,'all'))
    dump('audit/coverage_sensitivity.csv',filtered)
    tags=sorted({q['device_id']for q in p if q['device_id'].startswith('X')}|{q['device_id'] for q in get('analysis_observations.csv') if q['device_id'].startswith('X')})
    expansions=[]
    for tag in tags:
        result=[q for q in p if q['device_id']==tag];problems=[x for x in get('analysis_observations.csv') if x['device_id']==tag]
        name={'X01':'NVIDIA L20 48GB','X02':'Intel Arc Pro B65','X03':'Tesla P100 16GB PCIe','X04':'A100 未分板型','X05':'RTX PRO 6000 Blackwell Max-Q','X06':'AMD Radeon AI PRO R9700','X07':'海光 Z100SM','X08':'Tesla V100S','X09':'Tenstorrent QB2 p300c','X11':'海光 ZIFANG Z200SM_71','X12':'NVIDIA RTX 5060 Ti 16GB','X13':'AMD Instinct 未定型号','X14':'NVIDIA RTX A6000','X15':'NVIDIA RTX 6000 Ada'}[tag]
        expansions.append(dict(extension=tag,product=name,eligible_states=' '.join(sorted(set(q['state'] for q in result))),parameters=' '.join(q['parameter_id'] for q in result),observations=len(problems),sources=' '.join(sorted({x['source_id']for x in result+problems})),denominator='扩展，未入事前分母'))
    expansions.append(dict(extension='X10',product='Charg 八卡 A100 节点',eligible_states='Nb',parameters='analysis_server_bases.csv / X10',observations=0,sources='Charg.html',denominator='扩展，未入事前分母'))
    dump('coverage_extensions.csv',sorted(expansions,key=lambda x:x['extension']))
    # A project-free input composition from prior trials, explicitly not fleet shares.
    import pyarrow.parquet as pq
    mfile=ROOT/'../../step8/01_data/02_master/paper_master_all_features.parquet'
    data=pq.read_table(mfile,columns=['x_hardware_gpu_model','x_hardware_num_gpus']).to_pylist()
    check(len(data)==565)
    matrix=[]
    for (gpu,cards),v in sorted(groups(data,'x_hardware_gpu_model','x_hardware_num_gpus').items()):
        key='P06' if 'B200'in gpu else 'P01'
        check('B200' in gpu or 'H100' in gpu)
        matrix.append(dict(hardware=gpu,group_cards=cards,records=len(v),equivalent_card_runs=len(v)*cards,matched_product_assumed=key,default_S1_direct_same_group='有相同规模，模型和部署仍需核对' if key=='P01' and cards in (1,2,4) else '无',unit='运行行数和卡次，不是装机、卡时或能耗份额'))
    dump('audit/history_footprint.csv',matrix)
    return stats
if __name__=='__main__':run()
