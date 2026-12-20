from base import *
from parameters import build_params
import scope,annotations
def psv(file):
    with (ROOT/'evidence'/file).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f,delimiter='|'))
def add_external(put,pair):
    unknown=psv('unknown.psv')
    if (ROOT/'evidence/unknown2.psv').exists():unknown+=psv('unknown2.psv')
    observations=psv('observations.psv')
    if (ROOT/'evidence/round2.psv').exists():observations+=psv('round2.psv')
    for a in observations:
        x=[float(y) for y in a['value'].split(',')];nc=int(a['cards']) if a['cards'] else ''
        put(a['ref'],a['id'],a['state'],a['grade'],st.mean(x),a['family'],a['source'],a['loc'],a['deployment'],a['method'],a['condition'],int(a['n']),a['kind'],cards=nc,lo=min(x) if len(x)>1 else None,hi=max(x) if len(x)>1 else None,span='所列卡/窗口之间的极差范围' if len(x)>1 else '',round=int(a['round']),software=a['software'],model=a['model'],policy=a['policy'],port=a['port'],device=a['deployment'].split('，')[0],obs='多卡分别报告' if len(x)>1 else '报告项，原始采样数未知',pref=7 if a['ref'] not in ('E03','E07') else 8)
    pair('A10-stop','P18','A10Q.md','E08','E09',15,56,1,'同一会话 A10','服务停止与驻留','同卡报告近似',True,'B')
    pair('V100-warm','P23','V100ai.md','E14','E15',49,73,2,'同机两张 V100','冷暖配置','同卡报告近似，P100 另计',True,'B')
    return unknown
def register(devices,hits,params,unknown,server=None):
    rows=[]
    names={'A1':'Vadari','A2':'Sreenivasa','A3':'StepSplit','A4':'MLSysim','EST':'EPA','LLM':'PowerTrace','Kos':'Koszczal','Perl':'Perlmutter'}
    for t in read('evidence/retrieval.csv'):
        name=t['key']
        family=next((b for a,b in names.items() if (name.startswith((a+'_',a+'.')) if a in ('A1','A2','A3','A4') else name.startswith(a))),name.split('.')[0])
        link=t['url']
        use=[r for r in params if r['source_id']==name]
        obs=[r for r in unknown if r['source_id']==name]
        if use:family=use[0]['source_family']
        supported=sorted(set(r['device_id'] for r in use+obs)|{k for k,targ in devices.items() if targ['identity_id']==name})
        special=name in ('Perlmutter.pdf','KosDOI.pdf')
        family=annotations.normal_source(name,family)
        nodes=[v for v in (server or {}).values() if v['source_id']==name]
        supported=sorted(set(supported)|{c['case_id']for c in nodes})
        if name.startswith('A4r') and not t['sha256'] and (RAW/name.replace('A4r','A4arc')).exists():
            annotations.ACCESS[name]='发布版未存，已由归档 '+name.replace('A4r','A4arc')+' 取回'
        if name=='A4_gpu-energy-seeds_summary.csv':annotations.ACCESS[name]='原地址无文件，已从两个 seed 子目录取回'
        if special:link=link.split('#')[0]+('#page=12' if name=='KosDOI.pdf' else '#page=9')
        rows.append(dict(source_id=name,source_family=family,device_ids=' '.join(supported),access=annotations.ACCESS.get(name,'本地原件' if t['sha256'] else '下载受限或缺件'),date=DAY,acquired_utc=t['checked_utc'],url=link,file='evidence/server_extract.csv' if special else 'evidence/raw/'+name if t['sha256'] else '',locator=' / '.join(dict.fromkeys(r['locator'] for r in use+obs+nodes)) or ('PDF p9 表II 末两行' if special else name),role='参数及整机检查' if use and nodes else '整机核验' if nodes else '参数' if use else '观察/异板' if obs else '核验或计量依据' if t['sha256'] or special else '缺件',version=t['git_blob'] or t['sha256'] or 'web',sha256=t['sha256'],status=t['status']))
    for k,v in devices.items():
        if k.startswith('P'):
            ref=v['identity_id']; h=hits[ref]
            rows.append(dict(source_id='ID_'+k,source_family='identity_'+h['locator'].split('/')[2],device_ids=k,access='检索命中或厂商页',date=DAY,acquired_utc=h['checked'],url=h['locator'],file='audit/search_results.csv',locator=ref+' '+h['title'],role='仅核型，不据额定赋空闲值',status=v['identity']))
    for n,title,path,ref in [('EPA','EPA','inputs/server_config.csv','https://data.energystar.gov/d/qifb-fcj2'),('Node1','历史研究','../step1/reports/final_research_report.md',''),('CPU3','历史研究','../../CPU/step3/reports/final_research_report.md',''),('Step8','历史研究','../../step8/09_final_evaluation/final_research_report.md','')]:
        rows.append(dict(source_id=n,source_family=title,access='本地只读',date=DAY,url=ref,file=path,locator='§3.9.1，另见 inputs/apa_accessory.csv' if n=='EPA' else '最终报告',role='边界核查',sha256=sha(ROOT/path)))
    rows.append(dict(source_id='analog',source_family='内部假设',access='派生',date=DAY,url='',file='src/analog.py',locator='同状态供体与反推',role='类比，非新增实测'))
    dump('source_register.csv',rows)
    return csvindex(rows,'source_id')
def matrix(devices,params,unknown,reg,stage,server=None):
    results=[]
    for k,x in devices.items():
        for s in (x['required_states']+' '+x['aux_states']).split():
            choices=[r for r in params if r['device_id']==k and r['state']==s and r['round']<=stage]
            if stage>=2:choices=[q for q in choices if not q['parameter_id'].startswith('A4engine_')]
            if stage<2:choices=[dict(q,grade=q.get('grade_at_entry',q['grade'])) for q in choices]
            options=sorted(choices,key=lambda a:(a['grade'],a['priority_within_grade'],a['parameter_id']))
            winner=options[0] if options else {}
            issues=[u for u in unknown if u['device_id']==k]
            gap='同状态且同计量边界无可用数值，不按上限赋值'
            if issues:gap='另有其他状态、未明读数或异板型，见观察表'
            if not choices and k in ('P36','P37','P40','P41','P42','P43','P31','P32','P21'):gap='仅找到核型、额定资料或无状态遥测，未核准同态板级值'
            if k in annotations.GAPS:gap=annotations.GAPS[k]+'。'+s+' 未证实，不以其他状态替代。'
            if x['category']=='rack':gap='液冷整柜额定值或机框读数不能替代已知状态的整柜输入'
            if x['category']=='server' and server is not None:
                b=server[k]; gap=b['constraint']+(' '+b['prohibited'] if s=='N0' else '')
                if s=='Nb' and b['grade'] in ('A','B','C'):
                    winner=dict(parameter_id=k+'-Nb',mid_W=b['mid_W'],grade=b['grade'],source_id=b['source_id'],source_family=b['source_family'],statistic=b['statistic'],deployment=b['configuration'],applicability=b['constraint'],locator=b['locator'])
            grade=winner.get('grade','D')
            source_id=winner.get('source_id',(issues[0]['source_id'] if issues else ('ID_'+k) if k.startswith('P') else x['identity_id']))
            ref=reg[source_id]; isboard=x['category'] in ('GPU','accelerator')
            denominator='core' if s in CORE else 'diagnostic' if s in AUX else 'server_case' if x['category']=='server' else 'rack'
            results.append(dict(target_id=k+'_'+s,device_id=k,raw_name=x['raw_name'],normalized=x['normalized'],category=x['category'],platform=x['platform'],priority=x['priority'],board=x['board'],state=s,requirement=STATES[s],port=x['port'],applicable=x['applicable'],denominator=denominator,weight=1,project_card_hours='',search=x['search'],query_ids=x['query_ids'],date=DAY,search_result='数值' if winner else '状态或对象不足' if issues else '仅身份规格或未检出空闲',observations=' '.join(sorted({u['source_id']for u in issues})),source_id=source_id,source_family=winner.get('source_family',ref['source_family']),url_or_file=ref.get('url') or ref.get('file'),locator=winner.get('locator',ref.get('locator')),grade=grade,parameter_id=winner.get('parameter_id',''),mid_W=winner.get('mid_W',''),unit='W/卡或完整模块' if isboard else 'W/整机' if x['category']=='server' else 'W/柜',method=winner.get('statistic','不赋值'),deployment=winner.get('deployment',x['board'] if s in ('Nb','N0') else '待实测，按目标状态'),conditions=winner.get('applicability','需目标同态计量'),gap_reason='' if winner else gap,donor=winner.get('donors',''),donor_source=winner.get('donor_source',''),donor_url=winner.get('donor_url',''),all_variants=' '.join(p['parameter_id'] for p in options)))
    return results
def run(stage=1,server=None):
    devices,hits=scope.build();scope.apa()
    params,pairs,put,pair=build_params(devices)
    unknown=add_external(put,pair)
    if stage>=2:
        from analog import estimate
        import supplement,engines
        supplement.run(put);engines.run(put);annotations.archival()
        estimate(params,put,pair)
    annotations.label(params,stage)
    reg=register(devices,hits,params,unknown,server)
    check(len({p['parameter_id'] for p in params})==len(params))
    for p in params:
        p['url']=reg[p['source_id']]['url'] or reg[p['source_id']]['file'];p['source_sha256']=reg[p['source_id']].get('sha256','')
    it=csvindex(params,'parameter_id')
    for p in params:
        d=it.get(p['donors'],{})
        p.update(donor_source=d.get('source_id',''),donor_url=d.get('url',''),donor_locator=d.get('locator',''))
    dump('analysis_observations.csv',[dict(**o,eligible=False,grade='观察/排除',access_date=DAY,url=reg[o['source_id']]['url'],source_family=reg[o['source_id']]['source_family'],access=reg[o['source_id']]['access']) for o in unknown])
    result=matrix(devices,params,unknown,reg,stage,server)
    oldparams=params
    if stage>=2:
        dump('audit/superseded_engine_pooled.csv',[p for p in params if p['parameter_id'].startswith('A4engine_')])
        params=[p for p in params if not p['parameter_id'].startswith('A4engine_')]
    dump('analysis_parameters.csv',params)
    dump('analysis_pairs.csv',pairs)
    dump('coverage_matrix.csv',result)
    dump('audit/expanded.csv',[r for r in params if r['device_id'].startswith('X')])
    for i in range(stage+1):
        q=matrix(devices,oldparams,unknown,reg,i,server)
        snapshot=[{a:l[a] for a in ['target_id','device_id','state','denominator','grade','parameter_id','mid_W']} for l in q if l['denominator'] in ['core','diagnostic']]
        dump('audit/round_'+str(i)+'.csv',snapshot)
        print(i,Counter(l['grade'] for l in snapshot if l['denominator']=='core'))
    return params,result,pairs
if __name__=='__main__':
    import server
    run(2,server.build())
