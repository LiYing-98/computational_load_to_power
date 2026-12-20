"""Offline portable view. No remote resources or executable input content."""
from base import *
def fmt(val):
    return f'{float(val):.3f}'.rstrip('0').rstrip('.')
def generate():
    p=csvindex(get('analysis_parameters.csv'),'parameter_id')
    cases=csvindex(get('analysis_server_bases.csv'),'case_id')
    pairs=get('analysis_pairs.csv');scope=csvindex(get('coverage_scope.csv'),'device_id')
    mats=csvindex(get('coverage_matrix.csv'),'target_id')
    info=csvindex(get('coverage_pair_details.csv'),'device_id')
    observations=get('analysis_observations.csv')
    source_index=csvindex(get('source_register.csv'),'source_id')
    lab={s:s+'　'+name for s,name in STATES.items()}
    lab.update(pair='同设备、同策略配对',any='各扩展产品的已知状态')
    data=[]
    def unit(x):
        value=fmt(x['mid_W'])
        interval=fmt(x['low_W'])+' – '+fmt(x['high_W'])+' W' if x['low_W'] else '未报告范围'
        eq=x['equivalent_cards']
        group=fmt(x['group_W'])+' W / '+eq+' 卡或模组' if eq and int(eq)>1 else ''
        return dict(state=x['state'],number=value,unit=x['unit'],grade=x['grade'],short=value+' W',name=x['deployment']+'　'+x['policy'],url=x['donor_url'] or x['url'],
                    fields=[('部署',x['deployment']),('模型',x['model']),('软件',x['software']+' · '+x['version']),('策略',x['policy']),('功率限额',x['power_limit_W']+' W' if x['power_limit_W'] else ''),('计量',x['measurement']),('组总量',group),('范围',interval+'。'+x['range_definition']),('样本',str(x['n'])+' · '+x['sample_meaning']),('统计',x['statistic']),('条件',x['applicability']),('附加假设',x['hypothesis']),('重点核对',x['eligibility_note']),('禁用',x['prohibited']),('供体',x['donors']),('档案',x['source_id']+' · '+x['locator']),('参数 ID',x['parameter_id'])])
    def pair(x):
        y=p[x['s1_id']]
        number=fmt(x['delta_per_card_W'])
        return dict(state='S1−S0',number=number,short=number+' W',unit='W/卡，待机增量',grade=x['grade'],name=x['cards']+' 卡　'+y['deployment']+'　'+x['policy'],url=y['donor_url'] or y['url'],
                    fields=[('设备',x['devices']),('部署',y['deployment']),('软件与模型',y['software']+' · '+y['model']),('策略',x['policy']),('组卡数',x['cards']),('裸空闲组总',fmt(x['S0_W'])+' W'),('待机组总',fmt(x['S1_W'])+' W'),('组增量',fmt(x['delta_W'])+' W'),('方法',x['method']),('条件',y['applicability']),('禁用',y['prohibited']),('来源',x['source_id']+' · '+y['locator']),('配对 ID',x['pair_id'])])
    def machine(x):
        numeric=fmt(x['mid_W'])
        return dict(state='Nb',number=numeric,short=numeric+' W',unit='W/节点',grade=x['grade'],name=x['configuration'],url=source_index[x['source_id']]['url'],
                    fields=[('配置',x['configuration']),('端口',x['port']),('参考状态',x['reference']),('方法',x['statistic']),('原文',x['raw_value']+' '+x['raw_unit']),('卡侧合计 W',x['GPU_all_W']),('节点减卡 W',x['non_GPU_W']),('限制',x['constraint']),('禁用',x['prohibited']),('来源',x['source_id']+' · '+x['locator']),('案例 ID',x['case_id'])])
    def emit(k,s,name,section,choices,reason,lower='',grade=None):
        r=scope.get(k,{})
        data.append(dict(key=k,name=name,raw=r.get('raw_name',''),vendor=r.get('vendor',''),scope=section,state=s,entries=choices,
            grade=grade or (choices[0]['grade'] if choices else 'D'),reason=reason,lower=lower,observations=[{f:u[f]for f in ['source_id','reason']}for u in observations if u['device_id']==k]))
    for t in mats.values():
        k=t['device_id'];s=t['state'];section=t['denominator'].replace('server_case','server')
        if section=='server':
            c=cases[k];entries=[machine(c)]if s=='Nb' and c['mid_W'] else []
        else:entries=[unit(p[z])for z in t['all_variants'].split()]
        check((entries[0]['grade'] if entries else 'D')==t['grade'],t['target_id'])
        emit(k,s,t['normalized'],section,entries,t['gap_reason'],cases[k]['strict_lower_W'] if s=='Nb' else '')
    for k,t in info.items():
        choices=[pair(i) for i in pairs if i['device_id']==k and i['comparable']=='True']
        choices.sort(key=lambda v:(v['grade'],v['name']))
        emit(k,'pair',t['name'],'pair',choices,t['reason'])
    for x in get('coverage_extensions.csv'):
        k=x['extension']
        records=[unit(v) for v in p.values()if v['device_id']==k]
        if k in cases:records.append(machine(cases[k]))
        for s in ['any']+CORE+AUX+['Nb']:
            vs=[r for r in records if s=='any'or s==r['state']]
            if vs or s=='any':emit(k,s,x['product'],'extra',vs,'扩展线索，未纳入原分母，缺相符状态与边界。')
    obj=json.dumps(dict(records=data,labels=lab),ensure_ascii=False,separators=(',',':'),allow_nan=False)
    tpl=(ROOT/'src/lookup_template.html').read_text('utf8')
    check(tpl.count('__JSON__')==1)
    save('planning_lookup.html',tpl.replace('__JSON__',obj.replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')))
if __name__=='__main__':generate()
