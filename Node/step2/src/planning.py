"""Human-facing lookups. Never use one column to supply another state."""
from base import *

def crosswalk():
    rows=[x for x in get('coverage_matrix.csv') if x['denominator']=='core']
    ix=csvindex(rows,'target_id');par=csvindex(get('analysis_parameters.csv'),'parameter_id')
    prs=csvindex(get('analysis_pairs.csv'),'pair_id')
    roll=[];best=[];by_group=[]
    for h in get('coverage_pair_details.csv'):
        key=h['device_id']
        t=dict(device_id=key,name=h['name'],category=h['category'],key_group=h['priority'],platform=h['platform'],unit='W/物理卡或完整模块')
        refs={}
        for s in CORE:
            a=ix[key+'_'+s];p=par.get(a['parameter_id'],{})
            t[s+'_grade']=a['grade']
            t[s+'_W']=p.get('planning_W_rounded','')
            refs[s+'_id']=a['parameter_id']
            candidates=[par[k] for k in a['all_variants'].split()]
            if candidates:check(candidates[0]==p and str(p['mid_W'])==a['mid_W'])
            entry={k:a[k] for k in ['target_id','device_id','normalized','state','requirement','grade','unit']}
            for k in ['planning_W_rounded','low_W','mid_W','high_W','range_definition','equivalent_cards','group_W','measurement','deployment','software','model','policy','usage','eligibility_note','applicability','donors','donor_url','parameter_id']:
                entry[k]=p.get(k,'')
            for k in ['source_id','url_or_file','locator','gap_reason','all_variants']:entry[k]=a[k]
            best.append(entry)
            for label in ['1','2','4','8','other','unknown']:
                def bucket(x):
                    n=x['equivalent_cards']
                    return 'unknown' if not n else n if n in ('1','2','4','8') else 'other'
                v=[q for q in candidates if bucket(q)==label]
                if not v:continue
                by_group.append(dict(target_id=a['target_id'],device_id=key,state=s,group_size_or_fold=label,grade=v[0]['grade'],variants=len(v),parameter_ids=' '.join(q['parameter_id'] for q in v),note='折算组数不等于并行度。试验卡数、实际TP/DP和合计口径见原列。不构成额外分母。'))
        pv=[prs[k] for k in h['pair_ids'].split()]
        valid=[p for p in pv if p['grade'] in 'AB']
        chosen=next((r for r in valid if r['s1_id']==tgt),None) if (tgt:=refs['S1_id']) else None
        if not chosen and valid:chosen=valid[0]
        e=chosen or {}
        # Keep the source precision in analysis_pairs.csv. Avoid binary tails in the quick lookup.
        def pair_display(field):
            return format(float(e[field]),'.8f').rstrip('0').rstrip('.') if e else ''
        t.update(observed_pair=e.get('grade',''),pair_example=e.get('pair_id',''),
                 matched_cards=e.get('cards',''),matched_S0_group_W=pair_display('S0_W'),matched_S1_group_W=pair_display('S1_W'),matched_delta_per_card_W=pair_display('delta_per_card_W'),
                 pair_note=h['reason'],usage='按参数ID复核部署，四列禁止自行相减。只用同组配对表计算增量，C 不进入观测差。')
        t.update(refs);t['alternatives']=h['pair_ids'];roll.append(t)
    dump('planning_lookup.csv',roll)
    dump('planning_values.csv',best)
    dump('audit/deployment_support.csv',by_group)
    scale=[]
    for v in prs.values():
        c=int(v['cards'])
        for cards in [100,1000]:
            check(cards%c==0)
            value=float(v['delta_W'])*(cards//c)/1000
            scale.append(dict(pair_id=v['pair_id'],device_id=v['device_id'],policy=v['policy'],grade=v['grade'],observed_pair=v['grade'] in 'AB',physical_cards=cards,independent_groups_assumed=cards//c,delta_W_card=v['delta_per_card_W'],delta_kW=value,kWh_if_1h=value,MWh_if_8760h=value*8.76,scope='假设同类同配置、整组重复，卡侧相对裸空闲。未计 CPU、风扇、电源和唤醒等变化。' if v['grade']!='C' else '未验证供体反事实，不是实测增量'))
    dump('analysis_pair_impact.csv',scale)

def family():
    inp=[i for i in get('audit/control_windows.csv') if i['state']=='S0']
    out=[];means=[]
    for (k,),rows in groups(inp,'device_id').items():
        a=[]
        for (g,),samples in groups(rows,'device_key').items():
            vals=vec(samples,'mean_W');a.append(st.mean(vals))
            out.append(dict(device_id=k,key=g,windows=len(vals),points=sum(int(x['n']) for x in samples),mean_W=st.mean(vals),median_of_window_medians_W=st.median(vec(samples,'median_W')),window_means_W=' '.join(str(x) for x in vals),source_windows=' '.join(x['file']+'#'+x['condition'] for x in samples)))
        means.append(dict(device_id=k,family='Vadari',state='S0',n=len(a),count_unit='实体卡',mid_W=st.mean(a),low_W=min(a) if len(a)>1 else '',high_W=max(a) if len(a)>1 else '',condition='同一物理卡内各个裸窗等权，再对实体卡等权。含弱条件与高值，仅供体对照。成对扣除只取参与卡。',source='audit/s0_devices.csv'))
    p=csvindex(get('analysis_parameters.csv'),'parameter_id')
    for keys,unit,why in [(['F05','F06'],'节点','Perlmutter 同配置两节点，各节点四张分卡等权，再按节点等权。未证无上下文。'),
                          (['E06','E07'],'pod 会话','间隔约七周，两个 pod 等权，未判定实体卡数。限假设二者均为 SXM。')]:
        x=[p[k] for k in keys];v=vec(x,'mid_W')
        means.append(dict(device_id=x[0]['device_id'],family=x[0]['source_family'],state='S0',n=len(v),count_unit=unit,mid_W=st.mean(v),low_W=min(v),high_W=max(v),condition=why,source=' '.join(keys)))
    dump('audit/s0_devices.csv',out)
    dump('analysis_bare_families.csv',means)
    # Calibration checks do not average interference, clock controls or different deployments.
    rows=[]
    for k in ['E18','E20','E22','E06','F07','F08','E02','E03','E04','E05','A2_1','A2_2','A2_3','F09','F10']:
        x=p[k]
        rows.append({f:x[f] for f in ['device_id','state','parameter_id','grade','mid_W','source_id','deployment','measurement','applicability']})
    dump('audit/nonpooled_comparisons.csv',rows)

def run():
    crosswalk();family()
if __name__=='__main__':run()
