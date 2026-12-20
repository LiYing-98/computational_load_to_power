from base import *
SERVERS=[
('N01','Perlmutter 节点 1','4×A100 节点端','Perlmutter.pdf','T30'),
('N02','Perlmutter 节点 2','4×A100 节点端','Perlmutter.pdf','T30'),
('N03','Koszczał 表 3','4×Quadro RTX 5000 Yokogawa','KosDOI.pdf','T31'),
('N04','KIT 表 4.1','8×A100 IPMI','KIT.pdf','T32'),
('N05','Brookhaven 表 1','8×H100 节点','BNL.pdf','T32'),
('N06','ASRock Rack 8U8X-GNR2 SYN B200','8×B200 + 10 NIC 整机','ASRock.html','T29'),
('N07','Lenovo SR680a V3','8×B200 风冷 AC','Node1','T29'),
('N08','Lenovo SR780a V3','8×B200 水冷 AC','Node1','T29'),
('N09','双 RTX PRO 6000 Blackwell','双 Xeon 8558 BMC','AgentPower.pdf','T29'),
('N10','ASUS ESC4000A-E12','典型配置 + H100 选项','ESTexample.json','T33')]
def search():
    trials={}
    for p in sorted((ROOT/'evidence/search').glob('*.json')):
        for r in json.loads(p.read_bytes()):
            check(r['key'] not in trials,'duplicate query')
            trials[r['key']]=r
    return trials
def documents():
    trials=search()
    hits={}; meta=[]
    for k,t in sorted(trials.items()):
        meta.append(dict(query_id=k,round=t['round'],target_ids=t['ids'],language=t['lang'],query=t['q'],executed_utc=t['when'],n_indexed=t['n'],status='results' if t['docs'] else 'no_parseable_hits'))
        for i,title,u in t['docs']:
            code=k+':'+str(i)
            hits[code]=dict(source_id=code,source_family='检索线索，不作独立实验',query_id=k,title=title,locator=u,access='indexed',checked=t['when'][:10])
    dump('audit/search_log.csv',meta)
    dump('audit/search_results.csv',hits.values())
    return trials,hits
def build():
    tr,hits=documents()
    rows=[]
    cand=csvindex(source('scope_candidates'),'candidate_id')
    with (ROOT/'evidence/devices.psv').open(encoding='utf-8') as f: ids=list(csv.DictReader(f,delimiter='|'))
    check(set(cand)=={t['id'] for t in ids} and len(ids)==45)
    for row in ids:
        k=row['id'];r=cand[k];n=number(k)
        category='rack' if n>=44 else 'accelerator' if 33<=n<=39 else 'GPU'
        platform=r['vendor_keyword'] if n<=32 else ('NVIDIA整柜' if n>43 else ('国产其他加速器' if n<=39 else '国产GPU'))
        priority=('重点GPU' if n<=15 or n==17 else '长尾GPU') if category=='GPU' else category
        queries=[t for t,x in tr.items() if k in x['ids'].split()]
        langs={tr[t]['lang'] for t in queries if tr[t]['n']>0 and t.startswith('R1_')}
        check(langs=={'en','zh'},k)
        rows.append(dict(device_id=k,raw_name=r['search_target'],normalized=row['normalized'],vendor=r['vendor_keyword'],type=r['type_hint'],category=category,platform=platform,priority=priority,board=row['board'],identity=row['identity'],identity_id=row['link'],identity_url=hits[row['link']]['locator'],disposition=row['disposition'],scope='prior45',required_states='N0' if category=='rack' else ' '.join(CORE),aux_states='' if category=='rack' else ' '.join(AUX),port='整柜输入' if category=='rack' else '物理板或完整模块',applicable='yes',weight=1,project_card_hours='',query_ids=' '.join(queries),search='zh+en',date=DAY))
    for k,name,board,src,q in SERVERS:
        loc=next((s['url'] for s in read('evidence/retrieval.csv') if s['key']==src),'../step1/reports/final_research_report.md')
        rows.append(dict(device_id=k,raw_name=name,normalized=name,vendor='',type='system',category='server',platform='代表案例',priority='server',board=board,identity='指定案例',identity_id=src,identity_url=loc,disposition='核查原状态和严格整机基准，不推广至同系列其他配置',scope='server_cases',required_states='Nb N0',aux_states='',port=board,applicable='yes',weight=1,project_card_hours='',query_ids=q+' T34 '+{'N01':'U01 U02 U03 U04','N02':'U01 U02 U03 U04','N03':'U06','N04':'U05','N05':'T32','N06':'U07','N07':'U07','N08':'U07','N09':'U07 Y16','N10':'U17 U18'}[k],search='targeted',date=DAY))
    dump('coverage_scope.csv',rows)
    return csvindex(rows,'device_id'),hits
def apa():
    a=source('apa_accessory'); h=source('server_config')
    opts={r['pd_id']+'#'+r['option']:r for r in a}
    check(len(opts)==len(a)==248)
    check(len({(r['pd_id'],r['configuration']) for r in h})==len(h)==1270)
    lmap={'A10':'P18','A2':'P21','A30':'P19','A40':'P20','A800':'P12','H100 NVL':'P03','H200 NVL':'P05','L4':'P17','L40':'P16','L40S':'P15','MI210':'P25','Max 1100':'P31','T4':'P22'}
    seen=set(); clean=[]
    for group in source('apa_search_index'):
        g=group['search_label']
        for key in group['pd_id_option_keys'].split():
            check(key not in seen);seen.add(key)
            r=opts[key]; name=r['apa_model'];num=r['apa_number']
            t=g; match=lmap.get(g,'');status='same_label' if match else 'extension'
            reason='同名产品，未证明选件数量或功率可加'
            if g in ('H100','A100'):
                if '80GB PCIe' in name:
                    t=g+' PCIe 80GB';match='P02' if g=='H100' else 'P10'; status='explicit_board';reason='名称明确 PCIe 与容量'
                else:
                    t=g+(' 80GB' if '80GB' in name else '')+' 形态待定';status='ambiguous';reason='不按通用名或编号猜测接口和容量'
            elif g=='A800':
                t='A800 形态待定';match='';status='ambiguous';reason='系列 P12，无法确认80GB PCIe、SXM 或40GB Active，不映射到具体产品'
            elif g=='mixed / verify':
                status='conflict';t='RTX 6000 Ada / RTX 4500 Ada 混填';reason='名称与编号覆盖范围不一致，不拆项'
            elif g in ('GTX6000','Ponte Vecchio','RTX4000','RTX PRO 6000','RTX PRO 4500','RTX PRO 6000D'):
                status='ambiguous';reason='名称或版本不足，不映射至 Server Edition、Max 1100 或 1550'
            elif g=='ATS-M / verify':
                status='ambiguous';t='Intel Arctic Sound-M75' if 'M75' in name else 'Intel ATS-M 家族';reason='家族和明确型号分开'
            elif g=='A16':
                reason='多 GPU 单板，不把差额当一颗芯片功率'
            elif g=='Alveo V70':
                reason='独立 AI 推理加速卡，不与 Instinct 共用参数'
            clean.append(dict(key=key,**r,search_label=g,clean_name=t,matched_device=match,decision=status,why=reason,port='装卡和未装卡的系统差，可能含交换卡或转接设备',raw_unit='W/APA option',accessories_installed='unknown',equivalent_cards='',board_S0_W='',eligible_S0=False,eligible_N0=False,source_id='EPA',host_count_same_id=sum(x['pd_id']==r['pd_id'] for x in h),numeric_check='复核装卡数或测试口径' if float(r['reported_idle_W'])>200 or float(r['reported_idle_W'])<5 else '仅原报'))
    check(seen==opts.keys())
    dump('audit/apa_248.csv',clean)
    dump('audit/apa_clean_names.csv',[dict(clean_name=name,search_label=v[0]['search_label'],matched_device=v[0]['matched_device'],status=v[0]['decision'],options=len(v),cert_ids=len({x['pd_id'] for x in v}),min_install_diff_W=min(vec(v,'reported_idle_W')),max_install_diff_W=max(vec(v,'reported_idle_W')),port='主机差额，不是卡表',members=' '.join(x['key'] for x in v)) for (name,),v in sorted(groups(clean,'clean_name').items())])
    dump('audit/sert_1270.csv',[dict(**x,source_id='EPA',port='SERT主机，扩展APA按规范移除',spec_version='not inferred',key=x['pd_id']+'#'+x['configuration'],status='quarantine_zero' if float(x['sert_idle_W'])==0 else 'host_only',N0_W='',APA_lookup_only=x['pd_id'] in {r['pd_id'] for r in a}) for x in h])
    stats=[]
    for col in ('product_form_factor','configuration','n_cpu','n_dimm','memory_GB','n_ssd','n_hdd','n_psu','psu_rating_W','processor','model_name'):
        for (level,),v in sorted(groups(h,col).items()):
            w=[x for x in vec(v,'sert_idle_W') if x>0]
            stats.append(dict(field=col,value=level or '未填',rows=len(v),certifications=len({r['pd_id'] for r in v}),valid_positive=len(w),zeros=len(v)-len(w),median_SERT_W=st.median(w) if w else '',scope='仅SERT口径分层，非装卡基准'))
    dump('audit/sert_summary.csv',stats)
    return clean
if __name__=='__main__':
    devices,hits=build();a=apa()
    print(len(devices),len(hits),Counter(x['decision'] for x in a))
