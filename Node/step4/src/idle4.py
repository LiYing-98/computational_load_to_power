"""Node step4 A线。命令 python -B src/idle4.py。原件重提取另见 idle4_extract.py。"""
from common4 import *
from idle4_fetch import files, repo
import numpy as np

def data(name):
    return json.loads((R/name).read_text(encoding='utf-8'))
d=data('idle/evidence.json')
q=data('src/idle4_queries.json')
hosts,windows,pairs,readings,sources,search=[],[],[],[],[],[]
date='2026-12-20'
a='已核实全机封装'
b='其他已知边界'
c='代理或部分覆盖'
def source(key,loc,why,ref,kind='原文汇总',version='',doi='',family='',lic='未另核许可，仅发布派生统计或事实索引'):
    url=files.get(ref,ref)
    h=d['hashes'].get(ref,'')
    sources.append(dict(source_id=key,family_id=family or key,study_id=family or key,version=version,url=url,doi=doi,locator=loc,
        accessed_date=date,evidence_type=kind,license=lic,hash=h,location_status='本地核验 SHA-256' if h else '公开网页或论文在线核读',notes=why))
source('IJAVA','PDF p4 §3，p5 §4 Tab.1 & (9)，p6 Tab.2 setup 1','Brunnert，基准仅保留测量；网页核读，镜像对表，PDF 直取失败。',files['Java.pdf']+'#page=5',version='FSE Companion 2025',doi='10.1145/3696630.3728709',lic='CC BY 4.0')
source('IJAVA_copy','§3–4 Tables 1–2','同文镜像，不重复计数','https://www.researchgate.net/publication/394078219_Evaluating_the_Accuracy_of_Software_Energy_Consumption_Models_for_Java_Applications_at_Process_and_Transaction_Levels',family='IJAVA')
source('ITRACE','cpu_1_hour.csv 行2–367292，elapsed_seconds 及两 package 字段','nsfcac/Power_Profiler，复算时序。未以同仓不同日期数据补 CPU 身份。','PROF.csv','RAPL 导出 W 序列',repo.split('/')[-2])
for f,k,l in [('PROFscript.txt','code','idle_cpu.py 171–201 采样分母'),('PROFpdf.pdf','pdf','comprehensive_power_analysis 页1 均值'),('README.txt','readme','README 概览')]:
    source('ITRACE_'+k,l,'同一公开仓库，版本同 ITRACE',f,'采集说明',repo.split('/')[-2],family='ITRACE')
source('IPOLICY','NSF 存档 p5 §II-B Fig.1 与脚注1','Yao 等 TS-BatPro。单颗 10 核 E5-2680，版本号未证。300s，44 柱数字化。','NSF.pdf','矢量图估读','TGCN 稿')
source('IPOLICY_copy','Fig.1','会议先行图，不作独立样本',files['Policy.pdf']+'#page=2',family='IPOLICY',version='GLOBECOM 2017')
source('IPOLICY_ucf','TS-BatPro','作者机构稿，重复研究不增样本','UCF.pdf',family='IPOLICY')
source('IVAR','PDF p3 §3.2–3.3，p4 Idle，p5 repeated，p6 Tab.6，p7 Tab.8','v. Kistowski 等，多次换 CPU。保留原文单颗、范围与离散性，避免把系统功率表作 CPU 用。','Variations.pdf',version='ICPE 2016',doi='10.1145/2851553.2851567')
source('I7313','Minimum Power；P-state 表','Mete Balci，单路近空载 PkgWatt。未把极低负荷点视为平均值。','7313.html',version='2022-04-29')
source('I9686','搜索 At idle, HSMP','Level1Techs，双路合计约值，600 W 是受测插槽限制。','9686.html')
source('IHPEC','PDF p5，idle','34 W 的单路或合计含义未清，不入表。','HPEC.pdf','排除')
source('IMAGMA','PDF p13 per socket','约20 W/颗，文内 E5-2670 与 E5-2690 身份不清，排除。','MAGMA.pdf','排除')
for ind,sku in [(40,'E5-2630 v4'),(42,'7313P'),(46,'4210'),(49,'7763')]:
    source('ISPEC'+str(ind),sku,'规格，不作标签',q[ind][2],'厂商规格')
source('ISPEC9554','EPYC 9554','规格，不作标签','https://www.amd.com/en/products/processors/server/epyc/4th-generation-9004-and-8004-series/amd-epyc-9554.html','厂商规格')
source('IKP','鲲鹏处理器节能机制','策略说明，未取得匹配 SKU 的全路裸空闲实测','https://www.hikunpeng.com/developer/techArticles/20250429-2','机制')
source('IHG','H3C BIOS/ACPI 条目摘要','仅检索摘要，未得到海光封装实测','https://kms.h3c.com/Theme/details/228239','线索')
sources[-1]['location_status']='检索摘要'
source('IDRESDEN','Optimizing Idle Power of HPC Systems','系统边界，不以整机代封装。原件直取失败。',files['TU.pdf'],'线索')
sources[-1]['location_status']='检索结果，仅作排除线索'
registry={s['source_id']:s for s in sources}
hit={1:'IHPEC',3:'IDRESDEN',14:'ITRACE',16:'I7313',18:'ITRACE',19:'ITRACE',20:'ITRACE',21:'IMAGMA',24:'IJAVA',25:'I9686',26:'IJAVA',27:'IJAVA_copy',31:'IVAR',32:'IMAGMA',33:'IVAR',34:'IVAR',35:'IVAR',40:'ISPEC40',42:'ISPEC42',43:'IMAGMA',46:'ISPEC46',49:'ISPEC49',50:'IPOLICY',52:'IKP',53:'IHG',56:'IPOLICY_copy',57:'IPOLICY_ucf'}
for i,query,link in q:
    k=hit.get(i,'')
    row=registry.get(k,{})
    why=row.get('notes','首条结果作检索线索，未取到可新立主机并确认状态、实装与测点的标签' if link else '未取得有效返回')
    if i==61:why='MI300A APU 共享域，未核得 CPU 独立功率'
    if i==60:why='POWER9 未取得匹配 OCC 传感器及独立空闲状态'
    if i==41:why='受测功率限制与规格分列，9686F 未使用额定 TDP'
    search.append(dict(search_id=f'IQ{i:03}',round=1 if i<18 or i>=58 else 2,target_id='A_C0_extension',search_date=date,
      language='zh' if re.search('[一-龥]',query)else 'en',channel='web',query=query,url=row.get('url',link),source_id=k,
      resolution=why,new_hosts={16:1,24:1,25:1,31:2}.get(i,0),new_pairs=0,
      exclusion_reason='仅一台普通服务器，策略不明'if k=='IJAVA'else why,next_action='补齐同机状态时间线、策略和实装证据后再评',
      first_result_url=link))

out('idle/sources.csv',sources,header('sources'))

def host(h,s,platform,model='',n='',cores='',tdp='',ghz='',quality='原文单机',**kw):
    hosts.append(dict(host_id=h,host_id_quality=quality,source_id=s,platform=platform,node_unit='server',cpu_model=model,
        cpu_model_raw=model,sockets_installed=n,physical_cores_per_socket=cores,tdp_per_socket_W=tdp,
        base_GHz_per_socket=ghz,base_GHz_node=ghz,base_GHz_node_note='同频，频率不按路数累加'if ghz else '',
        physical_cores_total=n*cores if n and cores else '',tdp_total_W=n*tdp if n and tdp else '',host_evidence_id=s,**kw))
def window(h,w,state,stat,v,meter,port,scope,proof,dur='',unit='W',**kw):
    strict=state=='S0'
    s=next(z['source_id']for z in hosts if z['host_id']==h)
    windows.append(dict(window_id=w,source_id=s,host_id=h,block_id=h,state=state,state_quality='已确认'if strict else '原报有限',state_proof=proof,
        duration_s=dur,stat=stat,meter_class=meter,CPU_port=port,CPU_scope=scope,cpu_raw_value=v,raw_unit=unit,
        CPU_mean_W=v if strict else '',status='formal_summary'if strict else 'exploratory',reason='限原机实测，策略未知' if strict else proof,**kw))
    return windows[-1]
def socket(w,s,v,domain='package',kind='汇总',notes=''):
    readings.append(dict(row_id=f'IR{len(readings):04}',window_id=w['window_id'],counter_name=f'{domain}-{s}',socket_id=s,domain=domain,meter_port=w['CPU_port'],
                         unit='W',value=v,read_status=kind,notes=notes))
def pair(f,t,why,kind='non_LLM',**kw):
    v=t['cpu_raw_value']-f['cpu_raw_value']
    assert f['host_id']==t['host_id'] and f['raw_unit']==t['raw_unit']
    pairs.append(dict(pair_id=f'IP{len(pairs):03}',source_id=f['source_id'],host_id=f['host_id'],run_block_id=f['block_id'],baseline_id=f['window_id'],
        from_window_id=f['window_id'],to_window_id=t['window_id'],pair_grade='E',pair_kind=kind,meter_class=f['meter_class'],state_quality='原报有限',
        valid_controls=False,can_dC01=False,can_dC12=False,can_dC02=False,can_dC22=False,other_delta_W=round(v,5),other_delta_scope=f['CPU_scope'],
        reason=why,dependency_group=f['host_id'],**kw))

host('IJAVA','IJAVA','Proxmox Debian bare metal','Xeon E5-2630 v4',2,10,85,2.2,threads_per_core=1,memory_GB=256,dimm_count=6,sockets_capacity=2,
     dimm_layout='4x32+2x64 GB',spec_source='ISPEC40')
java=[
    ('','','','',55.10,48.44,10.31,2.91,10.54,1.26),
    (0,0,.35,.30,55.21,48.51,9.33,2.24,10.14,1.08),
    (150,150,26.55,23.54,83.74,78.40,30.03,8.63,31.68,8.21),
    (300,300,54.34,50.68,92.88,87.83,37.95,9.08,38.55,8.66),
    (450,450,81.22,78.51,99.88,95.21,44.52,9.21,44.49,8.95),
    (600,537.4,98.13,97.98,106.32,101.30,49.28,9.26,49.42,8.95)]
jrows=[];jwin=[]
for i,(p,f,u,v,x,y,s1,r1,s2,r2)in enumerate(java):
    w='IJAVA_app'+str(p) if i else 'IJAVA_0'
    pkg=round(s1+s2,2)
    r=dict(window_id=w,source_id='IJAVA',table=2 if i else 1,planned_tx_s=p,achieved_tx_s=f,util1_pct=u,util2_pct=v,
           EM1_W=x,EM2_W=y,PS1_W=s1,DRAM1_W=r1,PS2_W=s2,DRAM2_W=r2,CPU_total_W=pkg,AC_total_W=round(x+y,2),DRAM_total_W=round(r1+r2,2))
    jrows.append(r)
    why='Java HTTP 无插桩 setup 1，非推理，未证就绪与队列' if i else '§3 停止全部虚机，§4 十分钟仅采集，表1'
    z=window('IJAVA',w,('other_app_active'if p else 'other_app_idle')if i else 'S0','原报逐插槽均值求和',pkg,a,'RAPL powercap','双封装合计',why,
        600 if i!=1 else '',DRAM_scope='独立列，未加',deployment_id='IJAVA_setup1' if i else '',mode='Java HTTP'if i else 'idle',
        background='仅采集，VM均停止'if not i else 'VM均停止',other_planned_tx_s=p,other_actual_tx_s=f)
    jwin.append(z)
    for sid,pw,rw in [(1,s1,r1),(2,s2,r2)]:
        socket(z,sid,pw);socket(z,sid,rw,'DRAM')
for i,j in [(0,j)for j in range(1,6)]+[(1,j) for j in range(2,6)]+[(j-1,j)for j in range(3,6)]:
    pair(jwin[i],jwin[j],'同机非 LLM，缺独立重复及成对间隔，仅作量级对照',AC_delta_W=round(jrows[j]['AC_total_W']-jrows[i]['AC_total_W'],3))
out('idle/java.csv',jrows)

host('ITRACE','ITRACE','Power_Profiler CPU 文件',quality='单文件同采样，身份未知')
tr=d['audit'];means=d['means']
z=window('ITRACE','ITRACE_0','reported_idle','逐相邻时间差加权，首行无前值',means['pkg0+1']['weighted_W'],c,'RAPL sysfs 导出 W',
         'package-0 与 1，未核实实装数','仓库 idle 线索，未提供后台或状态事件；采样分母另核',tr['elapsed_s'],
         DRAM_scope='独立列不计，psys不计',from_ts=tr['first'],to_ts=tr['last'],covered_s=tr['elapsed_s'],cpu_proxy_W=means['pkg0+1']['weighted_W'])
for sid in (0,1):
    for dep in ('pkg','dram'):
        socket(z,sid,means[dep+str(sid)]['weighted_W'],'package'if dep=='pkg'else 'DRAM','加权复算','cpu_1_hour.csv L2–367292；首行仅定时')
out('idle/trace_scale.csv',d['scales'])
out('idle/trace_domains.csv',[dict(domain=k,**v)for k,v in means.items()])
host('IPOLICY','IPOLICY','Xeon microbenchmark','Xeon E5-2680 (版本未披露)',cores=10,quality='原文同处理器，主机身份未披露',
     bios_policy='Turbo off',governor='performance',affinity='taskset 0–10 active cores',c_state='C0 / C1 / C3 / C6')
pol=[]
for it in d['policy']:
    cs,j,v=it['c_state'],it['active_cores'],it['estimated_W']
    w='IPOLICY_'+cs+'_'+str(j)
    pol.append(dict(profile_id=w,window_id=w if not j else "",source_id='IPOLICY',**it,unit='W/颗',method='Figure 1, PDF p5, 0..80 W = 520.16..399.56 pt'))
    if j:continue
    t=window('IPOLICY',w,'controlled_idle','Fig.1 估读',v,c,'RAPL','单处理器','受控闲核策略，0 活跃核，未证明全机空闲或实装数',300,'W/颗',idle_core_state=cs)
    if cs=='C0':ref=t
    else:pair(ref,t,'原文同处理器微基准读图，不等同主机空闲，非 LLM','policy_figure')
out('idle/policy.csv',pol)
host('I7313','I7313','EPYC 7313P 独立实机','EPYC 7313P',1,16,155,3.0,threads_per_core=2,sockets_capacity=1,cooling='风冷',
     governor='userspace，空载 1.5 GHz P2',c_state='DF enabled; Global Auto',spec_source='ISPEC42')
w=window('I7313','I7313_0','reported_idle','近空载低功率点',35,b,'turbostat PkgWatt','单颗','未给该点时长、后台与稳定判据，禁止当平均值')
socket(w,0,35,notes='逻辑次序 0，实装一颗')
rows=[]
for it in d['epyc']:
    base=next(r['PkgWatt']for r in d['epyc']if r['config']==it['config'] and r['policy']=='P2')
    rows.append(dict(source_id='I7313',**it,vs_P2_W=round(it['PkgWatt']-base,2)))
out('idle/epyc_stress.csv',rows)
host('I9686','I9686','EPYC 双路评测','EPYC 9686F',2,96,power_limit_W=600,limit_scope='socket 0')
w=window('I9686','I9686_0','reported_idle','两路原报约值相加',210,b,'HSMP socket power','两颗，非 RAPL','未给稳定窗或后台；不混合不同接口')
socket(w,0,107,kind='约值');socket(w,1,103,kind='约值')
host('IVAR1','IVAR','Fujitsu RX2540 M1','Xeon E5-2680 v3',1,12,120,2.5,bios_policy='Turbo on/off',memory_GB=64,dimm_count=4,
     quality='同机替换30个CPU样品，分析保留中位样品')
z=window('IVAR1','IVAR1_0','reported_idle','中位样品时序均值',12.11,b,'RAPL / Intel PCM','实装单路','SERT Idle，Turbo on，无裸机其他业务事件证据',120,
      SD_W=4.02,DRAM_scope='未另加')
socket(z,0,12.11,notes='实装单颗，逻辑编号；中位样品')
host('IVAR2','IVAR','Sun Server X3-2','Xeon E5-2609',1,4,80,2.4,bios_policy='balanced',memory_GB=16,dimm_count=4,
     quality='单机，保留同样品重复均值范围')
window('IVAR2','IVAR2_0','reported_idle','重复均值范围','',b,'RAPL / Intel PCM','实装单路','SERT Idle，平衡策略，保留范围，禁用中点代测量',120,
    min_W=14.83,max_W=14.93)
out('idle/chip_spread.csv',[dict(source_id='IVAR',host_id='IVAR1',SKU='E5-2680 v3',hosts=1,samples=30,turbo=on,spread_W=s,spread_pct=pc,
     cv_pct=cv,locator='PDF pp6–7 Tables 6,8 Idle')for on,s,pc,cv in [('on',2.83,29.15,6.95),('off',2.32,23.87,5.93)]])
for stem,rows in [('hosts',hosts),('windows',windows),('pairs',pairs),('socket_readings',readings)]:
    out('idle/'+stem+'.csv',rows,header(stem))
assert all(it['source_id']in registry for it in hosts+windows+pairs)
assert len({it['window_id']for it in windows})==len(windows)
assert len([it for it in windows if it['CPU_mean_W']!=''])==1 and windows[0]['CPU_mean_W']==20.85
assert abs(sum(r['value']for r in readings if r['domain']=='package'and r['window_id']=='IJAVA_0')-20.85)<1e-8
assert pairs[0]['other_delta_W']==-1.38 and pairs[0]['AC_delta_W']==.18

def anchors():
    configs={r['reference_id']:r for r in read('../step3/parameters/whole.csv')}
    ix={r['reference_id']:r for r in read('../step3/results/step4_interface.csv')}
    pts=[]
    for h,arch in [('IJAVA','Intel Broadwell'),('IVAR1','Intel Haswell'),('I7313','AMD Milan')]:
        r=next(j for j in hosts if j['host_id']==h)
        z=next(j for j in windows if j['window_id']==h+'_0')
        pts.append(dict(host_id=h,case_id=z['window_id'],reference_id='',source=r['source_id'],cpu_model=r['cpu_model'],generation=arch,
            n=r['sockets_installed'],cores=r['physical_cores_per_socket'],TDP_W=r['tdp_per_socket_W'],state=z['state'],stat=z['stat'],
            total_W=z['cpu_raw_value'],port=z['CPU_port'],scope=z['CPU_scope'],proof=z['state_proof'],strict=h=='IJAVA',stress=True,spec_source=r.get('spec_source','IVAR'),url=registry[r['source_id']]['url'],locator=registry[r['source_id']]['locator']))
    for k in ('N03','N01','N02'):
        p,r=configs[k],ix[k]
        is_xeon=k=='N03'
        pts.append(dict(host_id='I'+k,case_id='I'+k+'_anchor',reference_id=k,source=r['family'],cpu_model=p['cpu'],
            generation='Intel Cascade Lake'if is_xeon else 'AMD Milan',n=int(p['cpu_count']),cores=10 if is_xeon else 64,TDP_W=85 if is_xeon else 280,
            state=r['state'],stat=r['statistic'],total_W=float(r['C_b_W']),port=r['CPU_port'],scope=r['CPU_scope'],proof=r['limitations'],
            strict=False,stress=is_xeon,url=r['url'],locator=r['locator'],spec_source='ISPEC46'if is_xeon else 'ISPEC49'))
    for x in pts:
        x.update(per_socket_arithmetic_W=x['total_W']/x['n'],percent_tdp=round(100*x['total_W']/(x['TDP_W']*x['n']),5))
    pts.append(dict(host_id='',case_id='INLR_group',source='NLR',cpu_model='EPYC 9554',generation='AMD Genoa',n=2,cores=64,
          TDP_W=360,state='reported_idle',stat='跨节点平均，SD=4.8 W/颗',per_socket_reported_W=64.1,conditional_scaled_W=128.2,
          strict=False,stress=False,url='https://arxiv.org/pdf/2604.07345#page=34',locator='附录 A，p34；p35插槽差异，p36单机拟合另计',spec_source='ISPEC9554'))
    out('idle/anchors.csv',pts)
    return pts

def cross(pts):
    preds=[]
    methods=['A0','A1','A2','ATDP','A3','A3_full','A4']
    for test in pts:
        tr=[x for x in pts if x['host_id']!=test['host_id']and x['source']!=test['source']and x['cpu_model']!=test['cpu_model']]
        assert len(tr)==len(pts)-1
        donor=' '.join(r['case_id']for r in tr)
        f=test['TDP_W']
        for method in methods:
            extra={}
            n=test['n'];pred=None
            if not tr:why='仅一台合格 S0，留出后无供体'
            elif method=='A0':
                pred=n*st.median([x['per_socket_arithmetic_W']for x in tr])
            elif method=='A1':
                assert not any(r['generation']==test['generation']for r in tr)
                why='训练折无同厂同代'
            elif method=='A2':
                assert not any(r['cpu_model']==test['cpu_model']for r in tr)
                why='无独立同 SKU 同路数同策略记录，未知不可匹配'
            elif method=='ATDP':
                pred=n*f*st.median([x['per_socket_arithmetic_W']/x['TDP_W']for x in tr])
            elif method in ('A3','A3_full','A4'):
                features=['TDP_W']if method=='A3'else ['TDP_W','cores','n']
                X=np.array([[1]+[x[k]for k in features]for x in tr],float)
                rank=int(np.linalg.matrix_rank(X))
                extra=dict(rank=rank,p=X.shape[1],n_train=len(tr))
                if method=='A4':why='基础设计不支持独立参数，且统一策略与 DIMM 信息缺失'
                elif rank<X.shape[1]or len(X)<=rank:why='设计秩或剩余自由度不足'
                else:
                    y=np.array([x['per_socket_arithmetic_W']for x in tr])
                    z=np.array([1,f])
                    beta=np.linalg.lstsq(X,y,rcond=None)[0]
                    inv=np.linalg.inv(X.T@X)
                    extra.update(intercept_W=round(float(beta[0]),8),coef_tdp=round(float(beta[1]),8),
                              max_train_h=round(float(np.diag(X@inv@X.T).max()),8),test_h=round(float(z@inv@z),8),
                              outside_TDP_W=max(0,f-max(X[:,1]),min(X[:,1])-f))
                    pred=n*float(z@beta)
            key='IA_STRICT'if len(pts)==1 else 'IA_STRESS'
            ready=pred is not None
            if ready:why='混合口径的迁移压力测试，不能视为 S0 精度'
            err=pred-test['total_W']if ready else None
            preds.append(dict(evaluation_id=key,fold_id=key+'_'+test['host_id'],prediction_id=key+'_'+test['host_id']+'_'+method,
                model_id=method,mode='P',target='C0'if key=='IA_STRICT'else 'reported_idle_stress',host_id=test['host_id'],dependency_group=test['source'],
                case_id=test['case_id'],truth_W=test['total_W'],prediction_W=round(pred,8)if ready else '',error_W=round(err,8)if ready else '',
                donor_ids=donor if ready else '',test_window_ids=test['case_id'] if not test['reference_id']else '',reference_id=test['reference_id'],
                training_manifest=donor,available=ready,reason=why,**extra))
    return preds

def models():
    pts=anchors()
    preds=cross([p for p in pts if p['strict']])+cross([p for p in pts if p['stress']])
    out('idle/predictions.csv',preds,header('predictions'))
    summaries=[]
    for (key,m),rows in groups(preds,'evaluation_id','model_id').items():
        ok=[r for r in rows if r['available']]
        e=[r['error_W'] for r in ok]
        ae=list(map(abs,e))
        statrow=dict(evaluation_id=key,model_id=m,cases=len(rows),test_hosts=len(rows),available_hosts=len(ok),
           coverage=len(ok)/len(rows),deployment='不适用',common_set='同四主机'if ok else '',case_ids=' '.join(r['case_id']for r in ok))
        if ok:
            assert len(ok)==4 and all(r['case_id']not in r['donor_ids'] for r in ok)
            statrow.update(MAE_W=st.mean(ae),bias_W=st.mean(e),P90_abs_W=pct(ae,.9),max_abs_W=max(ae),
                        MAPE_pct=st.mean([100*abs(r['error_W'])/r['truth_W'] for r in ok]),case_weight_MAE_W=st.mean(ae),
                        worst_case=max(ok,key=lambda x:abs(x['error_W']))['case_id'])
            for t in (5,10,20,50):statrow[f'within_{t}W_fraction']=sum(x<=t for x in ae)/len(ae)
        summaries.append(statrow)
    out('idle/metrics.csv',summaries)
    assert len(preds)==35 and sum(r['available']for r in preds)==12
    # Zero transaction, time-weighting and shape tests.
    assert len(jrows)==6 and jrows[-1]['achieved_tx_s']==537.4
    assert np.isclose(means['pkg0']['weighted_W']+means['pkg1']['weighted_W'],means['pkg0+1']['weighted_W'])
    assert len(pol)==44 and len(d['epyc'])==60
    assert len(search)==80 and sum(it['new_hosts']for it in search)==5
    print('A 线',len(hosts),'个新档案，S0 1 个，辅助对照',len(pairs),'，留出敏感性预测',sum(r['available']for r in preds))
models()

# scope rows are immutable. Links are candidate search routes, never implied exact matches.
def scope_route(t):
    name=t['cpu_model'];platform=t['platform']
    if 'Kunpeng' in name:return [29,52,58,79]
    if 'MI300A' in name:return [61]
    if 'POWER9' in name:return [60]
    if 'EPYC' in name:return [25,38,44,63,64,66]
    if 'Xeon' in name or 'Cascade' in name:return [1,10,24,62,65,67]
    for group,ids in (('DGX|GB300',[68,69,70,71,76,77]),('UniServer|R5300|R6930',[73]),('NF5',[74]),('FusionServer',[75]),('PowerEdge',[72]),('Cray|ThinkSystem|ProLiant',[78])):
        if re.search(group,platform):return ids
    return [7,8,14,18]
targets=read('scope/targets_v1.csv')
mapping=[]
for t in targets:
    if t['target']!='C0':continue
    name=t['cpu_model']
    note='同 SKU、实装与策略的已证 S0 无匹配'
    k=''
    if '9554'in name:k='INLR_group'
    if '7763'in name:k='IN01_anchor IN02_anchor'
    if '4210'in name:k='IN03_anchor'
    if k:note='有同 SKU 原报线索，见 anchors，未满足策略与裸空闲证据'
    if not name:note='先核实实装 CPU、颗数与功耗策略'
    if t['applicability']!='server':note='系统适用性另审，不能直接并入普通节点'
    refs=scope_route(t)
    mapping.append(dict(target_id=t['target_id'],platform=t['platform'],cpu_model=name,sockets=t['sockets'],policy=t['policy'],
        search_ids=' '.join(f'IQ{i:03}'for i in refs),advisory_cases=k,can_use_A2=False,reason=note))
out('idle/target_map.csv',mapping)
assert {m['target_id']for m in mapping}=={t['target_id']for t in targets if t['target']=='C0'}
for x in search:
    targets=[m['target_id']for m in mapping if x['search_id']in m['search_ids'].split()]
    x['target_id']=' '.join(targets)or 'A_C0_extension'
    x['auxiliary_contrasts']={24:12,50:3}.get(int(x['search_id'][2:]),0)
    x['new_records']=x['new_hosts']+int(x['search_id']in ('IQ014','IQ050'))
assert sum(x['new_records']for x in search)==len(hosts)
out('idle/search.csv',search,header('search'))
