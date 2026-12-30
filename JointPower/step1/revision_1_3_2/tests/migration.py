"""R08. Seal an ID-level migration ledger after generating the actual 132 runs.
record=True reads the baseline only in an isolated review process.
record=False reconstructs the entire ledger using the release and compact archive.
"""
import csv,io,json,hashlib,math
from pathlib import Path
from collections import Counter

N=Path(__file__).resolve().parents[1]
COUNT={'meter_extra':131,'history_extra':56,'features_extra':76,'cache_extra':31,'boundary':70,'negative':136}
PIN='31a38b45340ed6ee676aba7930306af3f769ca2237ba647e8d1913bd5f6deed9'
PATH={s:'evidence/'+('boundary/check' if s=='boundary' else s)+'.json' for s in COUNT}

def need(c,msg):
    if not c:raise ValueError('migration '+msg)
def text(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,allow_nan=False,separators=(',',':'))
def sha(x):return hashlib.sha256(text(x).encode('utf8')).hexdigest()
def read(p):
    def unique(q):
        need(len(q)==len(dict(q)),str(p)+' duplicate JSON key')
        return dict(q)
    return json.loads(p.read_bytes(),object_pairs_hook=unique)
def write(p,x):
    with p.open('x',encoding='utf8',newline='\n') as f:
        json.dump(x,f,allow_nan=False,ensure_ascii=False,indent=1)
        f.write('\n')
def index(doc,s):
    key={'boundary':'tests','negative':'cases'}.get(s,'rows')
    i='test' if s=='boundary' else 'id'
    records=doc[key]
    by={r[i]:r for r in records}
    need(len(records)==len(by)==COUNT[s],s+' count/duplicate')
    if key=='rows':need(doc['tested']==doc['passed']==len(records),s+' incomplete')
    return by
def select(d,*keys):return {k:d[k] for k in keys if k in d}

MORE={
 'C08':'有授权且说明依据，选主机200 W覆盖单作业500 W',
 'C09':'仅给覆盖开关，缺少依据','C10':'普通档案覆盖不能替代CPU覆盖授权',
 'C11':'仅写覆盖依据，缺少授权','C12':'授权依据只有空格','C13':'字符串true不能作为布尔授权',
 'C14':'残余功率直接给值与借用冲突','C15':'同模板多任务也不能无依据合并CPU',
 'C16':'额外给定B=350 W与两项和一致','C17':'直接B=350.2 W与完整拆分不等',
 'D04':'裁短连续原分配尾部','D05':'丢掉原分配起点','D06':'用错误的旧配置或版本续算',
 'D07_full':'推理共享实例整算','D07_head':'共享实例前窗签发状态','D07_tail':'跨450秒切点继续共享实例',
 'D08':'恢复时调整L层','D09':'恢复时更换硬件型谱声明','D10':'恢复时删除GQA特征',
 'D11':'重新签摘要后修改热态','D12':'更换运行作业CPU策略','D13':'重排执行槽位，身份不变',
 'D14':'修改业务版本','D15':'在换卡瞬间改后续行CPU策略','D16':'更改设备目标TDP',
 'J17':'同一训练作业重复执行','J18':'登记中重复物理槽位','J19':'训练卡号误填布尔值',
 'J20':'未知登记实体前缀','J21':'训练负槽位','J22':'推理侧缺少登记','J23':'裸卡与推理重占',
 'J24':'跨机i2倒序，旧登记比例决定H1与H2的30%和70%分配',
 'J25':'推理有效登记中断1秒','J26':'闲置整机仍有推理','J27':'推理卡号误填布尔值',
 'J28':'重复负荷记录','J29':'站点卡数与清册不一致','J30':'执行行在317秒分开且物理占用不变',
 'J31':'训练执行行重复使用0号槽'}
HISTORY={
 'D01':'无换卡的跨窗训练','D02':'第317秒换卡','D07':'推理跨窗','D13':'槽位重排','filled':'缺测补齐后重算',
 'midnight':'跨午夜恢复','new_control':'切点后修改控制','new_load':'切点后改变独立推理量',
 'new_weather':'切点后改变气温','permutation':'多种表与行等价重排','prior_zero':'零执行比例仍常驻',
 'release':'实例释放后仍有资料复用','replay_CPU':'历史CPU改值后从头算','replay_weather':'变更天气后重新计算',
 'same_hardware_move':'同型号跨机迁移','slot_order':'逆序提交同一组物理卡','twice':'两次磁盘恢复','unused':'从未启用的部署缺选型',
 'model_drift':'历史和本窗GPU异型','past_nonfinite':'历史零负荷改成NaN','D15':'换卡处改CPU策略',
 'D16':'更改目标卡TDP','prior_version':'旧版状态误续','bad_checksum':'断点校验和损坏','missing_thermal':'热态丢失',
 'shifted_clock':'热态时间偏移','partial':'未完窗丢失','wrong_signature':'版本签名损坏',
 'proof_removed':'历史证明删除','past_CPU':'历史作业CPU改值','past_basis':'历史给值依据变化',
 'past_template':'历史作业模板变化','past_job_absent':'历史少作业行','past_job_duplicate':'历史重复作业',
 'past_bare':'历史裸卡状态变化','past_state':'整机历史状态变化','host_source':'主机档案来源更换',
 'past_ratio':'历史执行比例变化','past_mix':'比例总量相同但在线与批量分量更改','past_unit':'历史比例单位变化',
 'past_card':'历史实例换槽','weight_map':'仅交换登记槽顺序破坏原比例配对',
 'weights_only':'仅旧分摊值变动','malformed_weights':'分摊表结构非法',
 'past_control':'历史控制变化','past_temperature':'历史气温变化','weather_missing':'历史天气遗漏',
 'weather_source':'仅更改气象来源','one_second':'仅一秒温度变化','gap':'历史气象间断一秒',
 'duplicate':'一秒内重复气象','new_edge':'数值相同但插入积分边界','finished_job_missing':'漏传已完工作的历史',
 'twice_history':'多次恢复后追改首段','removed_edge':'历史积分边界消失','clock_gap':'恢复时钟错位'}
REPLACE_HISTORY={'weight_map':'交换i2与i3的实际登记槽位，核查物理换绑',
                 'weights_only':'H2同值1000 W由TDP改为实设上限，核查来源变化',
                 'malformed_weights':'H2有效槽上限改为布尔值，核查主机配置变更'}
FEAT={
 'm_type_null':'模型类型显式未知','m_type_confirmed':'模型类型与共享专家证据相符',
 'm_type_conflict':'模型类型和专家证据冲突','m_profile_repair':'恢复经核实模型型谱',
 'm_profile_conflict':'型谱与外部模型类型冲突','m_missing_p90':'P90缺键','m_explicit_null_p90':'P90显式未知',
 'm_base_L0':'最低层模型资料','m_unsupported_peak':'H100和mxfp4峰值合法未知','m_no_KV':'缺KV资料',
 'm_no_expert_basis':'缺共享专家证据','m_strip_six':'移除六个派生特征后的可用组合',
 'm_direct_hardware':'直接给硬件而缺高级特征','m_peak_missing':'FP32无峰值','m_peak_known':'FP32给定同口径峰值',
 'm_peak_null':'FP32峰值明确未知','m_peak_zero':'零峰值','m_peak_bool':'布尔峰值','m_peak_mismatch':'外部峰值与型谱冲突',
 'm_peak_combined':'多项缺失时的峰值补录','t_high':'均值过高','t_low':'均值过低','t_old':'历史不相容长度摘要',
 't_boundary':'长度统计边界相等','t_inside':'长度统计容差内','t_outside':'长度统计容差外','t_unknown':'标准差合法未知',
 't_list_precedence':'原始长度清单优先','e_dense':'稠密模型无混合专家约束','e_legacy':'历史外部向量',
 'e_unconfirmed':'专家依据未确认','e_no_proof':'缺结构证明','e_pending':'专家证据待补','e_kv':'KV可独立推导',
 'e_unsupported':'未支持的架构依据','e_kv_bad':'KV外部值矛盾','e_both_recomputed':'宽度及激活数齐备后复算',
 'e_tol_inside':'专家派生容差内','e_tol_outside':'专家派生容差外'}

def feat_intent(k):
    if k in FEAT:return FEAT[k]
    if k.startswith('m_pending_'):return '模型类型待补时单独选择'+k[10:]
    if k.startswith('t_raw_'):
        _,_,group,repeat=k.split('_')
        return '原始长度序列'+dict(one='单项',const='常数',two='双项',even='偶数',odd='奇数',duplicates='重复值')[group]+'，重复'+repeat+'次'
    if k.startswith('t_'):
        return ('低层选型' if 'low_tier' in k else '高层暂缓')+('使用近似摘要' if 'approximate' in k else '使用异总体摘要')
    return dict(moe='纯专家',mixed='混合层',gated='门控层')[k.split('_')[1]]+dict(width='仅宽度',active='仅激活数',both='宽度及激活数')[k.split('_')[-1]]+('冲突' if '_bad_' in k else '可行性')
def cache_intent(k):
    if '/' not in k:return k+' 返回对象深层修改后再次调用'
    a,b=k.split('/',1)
    if a=='cli':return b+' 的命令行与Python一致性'
    if a in ('L3','B3'):return a+('热缓存失件' if b=='absent' else '热缓存错件')
    return ('单请求' if a=='request' else '模拟段')+dict(cold='首次调用',repeat='同条件复用',source='仅来源变化',L='改参考层',B='改变负荷层',
        rho='相邻可表示执行比例',limit='物理上限变化',projection='专业输入投影变化',rule='规则版本变化',again='回到原输入')[b]
WEIGHT={'negative':'负份额','boolean':'布尔份额','blank':'来源空白','not_text':'非文本来源','absent':'来源缺失',
        'length':'份额长度错误','null':'份额列表为空','sum':'权重和为2','epsilon':'权重和超容差',
        'missing_card':'某份额为null','missing_weights':'跨机异上限未给份额','unknown_limit':'跨机缺上限且未给份额',
        'nonfinite':'无穷份额','nan':'NaN份额','mixed':'同一实例混用不同型号'}
METER={'lower':'已知非GPU分项与合计下界','sum':'完整分项之和与合计容差','relative':'大数下相对容差',
       'zero':'零功率档案','typed':'功率字段类型与有限性','authorize':'显式授权后重核B下界',
       'multi':'多作业缺合并依据','proxy':'单作业模型代理的采用边界','full':'两分项均知时核合计',
       'borrow':'残余借用及供体边界','catalog':'时间档案、覆盖授权及切点','direct':'直接合计中的已知项',
       'split':'已拆分路径中的已知项','life':'启用、释放、常驻及全闲时恢复','missing':'运行相关工件缺失',
       'physical':'核验跨机功率比例与物理槽映射','idle':'闲置部署的旧分摊错误','both':'分摊资料和工件共同缺失'}
def meter_intent(k,r):
    t=k.split('-')[0]
    topic=WEIGHT[t] if t in WEIGHT else METER[t]
    return r['entry']+' '+topic+' ('+k+')'
def intent(s,k,r,prior):
    if s=='negative':return r['test']
    if s=='boundary':return prior[k] if k in prior else MORE[k]
    if s=='cache_extra':return cache_intent(k)
    if s=='history_extra':return HISTORY[k]
    if s=='features_extra':return feat_intent(k)
    return meter_intent(k,r)

def b_record(folder,k):
    d=folder/'evidence/boundary'
    obs=read(d/'observed'/(k+'.json'))
    inp=d/'inputs'/(k+'.json')
    if not inp.exists():inp=folder/'boundary/inputs'/(k+'.json')
    x=read(inp)
    need(hashlib.sha256(inp.read_bytes()).hexdigest()==obs['input_sha256'],k+' input')
    return x,obs

def old_j24(seg):
    return {h['host_id']:a['W'] for h in seg['hosts'] for a in h['allocation'] if a.get('instance_id')=='i2'}
def projection(y):
    return dict(selected=y['available'],pair_count=len(y['available_pairs']),supplement=[k['key'] for k in y['missing_inputs']])
def base():
    root=N.with_name('revision_1_3_1')
    prior={r['id']:r['check'] for r in read(root/'boundary/expectations.json')}
    result=dict(revision='1.3.1',files={},suites={})
    for s in COUNT:
        d=read(root/PATH[s])
        result['files'][PATH[s]]=sha(d)
        compact=result['suites'][s]={}
        for k,r in sorted(index(d,s).items()):
            status=r['actual'] if s in ('boundary','negative') else r['status']
            q=compact[k]=dict(intent=intent(s,k,r,prior),status=status,record_sha256=sha(r))
            if s=='boundary':
                x,j=b_record(root,k)
                q.update(expected=r['expected'],input_sha256=sha(x))
                if k=='J24':q['i2_host_W']=old_j24(j['result']['segments'][0])
            elif s=='negative':
                q.update(select(r,'expected','expected_message','entry'))
                if k in ('A06-20','A06-21'):
                    q['i2_host_W']={a:t['W'] for a,t in r['details']['allocation'].items()}
            else:
                raw=r['input']
                if s=='cache_extra' and k.split('/')[0] in ('request','segment'):raw=raw['case']
                q.update(input_sha256=sha(raw),**select(r,'entry','reason_required'))
                y=r['actual']
                if s=='features_extra' and status=='returned':q['expected']=projection(y)
                if s=='history_extra' and status=='returned':q['full_kWh']=y['full_kWh']
                if s=='meter_extra' and k.startswith('physical-'):q['i2_host_W']=old_j24(y['segments'][0])
                if s=='cache_extra' and 'live' in y:q['cache_hit']=y['live']['cache_hit']
    return result

def check_physical(k,sample,seg,old,deltas):
    if sample is not None:
        x=sample['config']
        real=sample['schedule']['loads'][0]['instances']['i2']
        registered=x['bindings']['instance/i2'][0]['slots']
        g,=[i for i in seg['inference'] if i['instance_id']=='i2']
        need('weights' not in g and g['slots']==real and sorted(real)==sorted(registered),k+' actual slot mapping')
        pre=g['ref_W']*(1 if g['rho']==1 else g['k_raw'])
        need(math.isclose(pre,g['precap_W'],abs_tol=1e-6,rel_tol=1e-9),k+' pre-cap')
        body=g['card_meter']
        allocations={h['host_id']:a for h in seg['hosts'] for a in h['allocation'] if a.get('instance_id')=='i2'}
        adopted=g['used_W']
    else:
        body,allocations,adopted=seg['cards'],seg['allocation'],seg['used_W']
        real=seg['slots']
        pre=math.fsum(old['i2_host_W'].values())
    def check(a,b):
        need(type(a) in (float,int) and math.isclose(a,b,abs_tol=1e-6,rel_tol=1e-9),k+' W mismatch')
        deltas.append(abs(a-b))
    need(len(real)==4 and sorted(real)==[['H1',4],['H1',5],['H2',2],['H2',3]],k+' physical set')
    need(set(allocations)=={'H1','H2'},k+' host IDs')
    check(pre,math.fsum(old['i2_host_W'].values()))
    avg=pre/4
    for pair,v in zip(real,body,strict=True):
        h,i=pair
        need(type(v['slot']) is int and [v['host_id'],v['slot']]==pair,k+' card identity')
        if sample is not None:
            hw=x['hosts'][h]
            cap=hw.get('limit_W')
            if isinstance(cap,list):cap=cap[i]
            src='actual_limit'
            if cap is None:cap=hw['gpu_tdp_W'];src='TDP'
        else:cap,src=1000,'TDP'
        check(v['limit_W'],cap)
        need(v['limit_source']==src and v['capped'] is False and cap>=avg,k+' ceiling')
        check(v['precap_W'],avg)
        check(v['used_W'],min(cap,avg))
    check(math.fsum(v['used_W'] for v in body),adopted)
    for h,a in allocations.items():
        ids=[i for b,i in real if b==h]
        need(sorted(a['slots'])==sorted(ids) and 'fraction' not in a,k+' host slots')
        check(a['W'],math.fsum(v['used_W'] for v in body if v['host_id']==h))
    return dict(i2_used_W=adopted,mean_W=avg,per_slot=[(p['host_id'],p['slot'],p['limit_W'],p['limit_source'],p['used_W']) for p in body],
                i2_host_W={key:a['W'] for key,a in allocations.items()})
def meter(k,r,old):
    y=r['actual']
    entry=r['entry']
    kind=r['expected']['kind']
    expected=entry+' '+kind
    if kind=='reject':
        terms=r['expected']['rejection_terms']
        need(terms and all(a in y['error'] for a in terms) and y['stage']==entry,k+' refusal')
        return expected+' '+','.join(terms),y
    if entry=='resolve':return expected,select(y,'weights_ready','physical_limits_known','instance_metering_ready','allocation_valid')|dict(migration=y['layout']['migration_warnings'])
    if entry=='validate':return expected,select(y,'allocation_valid','physical_layout_valid','migration_warnings')
    z=y['segments'] if entry!='resume' else y['full']
    need((z[0]['power']['server'] is None)==(kind=='partial'),k+' server completeness')
    return expected,dict(server_kW=[q['power']['server'] for q in z],**select(y,'previous','migration_warnings'))
def cache(k,r,old):
    y=r['actual']
    if 'live' in y:
        v=y['live']
        need(v['cache_hit'] is old['cache_hit'] and dict(v,cache_hit=False)==y['control'],k+' controls')
        return ('命中' if old['cache_hit'] else '未命中')+'并与禁用缓存一致',select(v,'L','B','rho','limit_W','cache_hit','used_W')
    if 'fault' in y:
        need(y['center'] is None and y['fault']['used_W'] is None and y['restored']==y['first'],k+' bad artifact')
        return '故障时未核定，复原后与冷启动相同',dict(error=y['fault']['error'],center_kW=y['center'],restored_W=y['restored']['used_W'])
    if 'cli' in y:
        need(y['cli']==y['python'],k+' CLI mismatch')
        return '两入口相同且区分资料缺失与上限缺失',dict(CLI_equals_Python=True,receipt_sha256=sha(y['cli']))
    need(y['before']==y['after'],k+' mutation')
    return '回执隔离，变更后再次查询的摘要相同',select(y,'before','after','pins')
def review_row(out,s,k,r,old,deltas):
    status=r['actual'] if s in ('negative','boundary') else r['status']
    p=PATH[s]
    proof=p+'#'+k
    replace=False
    old_status=old['status']
    physical='i2_host_W' in old
    if s=='boundary':
        x,src=b_record(out,k)
        need(sha(x)==old['input_sha256'] and src['status']==old_status==status and src['model']=='JP-1.3.2',k+' boundary replay')
        need(r['status']=='PASS' and r['expected']==old['expected'],k+' criterion')
        expected=r['expected']
        reason={'J':'按有效区间逐槽双向校验登记与实际执行','C':'保持整机CPU采用依据、合并规则和计量边界','D':'保留历史输入与热态校验，换卡承诺随断点更新'}[k[0]]
        proof='evidence/boundary/observed/'+k+'.json'
        if status=='rejected':
            need(src['error']==r['diagnostic'],k+' diagnostic')
            value=dict(entry=src['phase'],error=src['error'])
        else:
            y=src['result']
            value=select(y['summary'],'server_kWh','center_kWh','coverage','duration_s')|select(y,'previous_segments')
            need((expected=='partial')==(value['center_kWh'] is None),k+' partial flag')
            if physical:value.update(check_physical(k,x,y['segments'][0],old,deltas))
    elif s=='negative':
        need(r['passed'] is True and status==r['expected'],k+' negative judge')
        reason={'A02':'型号、功率参数与物理事实继续校验','A06':'保留真实物理约束与双向登记检查','A08':'合计与分项互斥，缺项按依赖传播',
                'A12':'保留已算历史、身份、时钟和热态约束','A13':'严格执行输入类型、时钟和区间合法性检查'}[r['gate']]
        expected=r['entry']+' '+r['expected']+' '+r['expected_message']
        if k in {'A06-'+str(i) for i in range(15,22)}:
            replace=True
            reason='同型号跨机允许异上限。旧比例与来源仅作迁移提示'
            need(status=='complete',k+' current status')
            if not physical:
                required=k!='A06-15'
                need(('slot_weights' in str(r['details']['warnings']))==required,k+' warnings')
                expected+=(' 旧键警告' if required else ' 无旧键警告')
        else:
            need(r['test']==old['intent'] and status==old_status and r['expected_message']==old['expected_message'],k+' business change')
        if status=='reject':
            need(any(t in r['message'] for t in r['expected_message'].split('|')),k+' reason')
            value={'error':r['message']}
        elif physical:value=check_physical(k,None,r['details'],old,deltas)
        else:value=r['details']
    else:
        y=r['actual']
        raw=r['input']
        if s=='cache_extra' and 'live' in y:raw=raw['case']
        if k!='both-missing':need(sha(raw)==old['input_sha256'],k+' input drift')
        if s!='meter_extra':need(status==old_status,k+' changed result')
        if s=='meter_extra':
            tag=k.split('-')[0]
            expected,value=meter(k,r,old)
            need(status==('rejected' if r['expected']['kind']=='reject' else 'returned'),k+' wrong disposition')
            reason='保持同一主机非GPU合计下界、分项和与显式采用规则'
            if r['scope']=='S04':reason='物理占用、模型工件与计量资格分开检查'
            if tag in WEIGHT and tag!='mixed' or k in ('idle-bad-static','both-missing'):
                replace=True
                if tag in ('nan','nonfinite'):
                    reason='先拒绝非有限输入，再处理废弃键'
                    need(status=='rejected',k+' illegal JSON')
                elif tag=='both':
                    reason='原缺比例加缺工件改测缺真实上限加缺工件。两项原因均须保留'
                    need(not y['physical_limits_known'] and not y['weights_ready'],k+' dual fault')
                elif tag=='unknown_limit':
                    reason='物理登记可通过，未知上限阻断完整计量'
                    if r['entry']=='validate':expected='validate 物理结构通过，保留缺上限事实'
                elif tag=='missing_weights':reason='H2上限900 W时可直接按四个真实槽位计量'
                else:
                    reason='合法JSON中旧份额和来源不再参与资格与功率'
                    expected+='，忽略旧键'+('并提示' if r['entry']!='snapshot' else '')
            elif k!='physical-equal' and not physical:need(status==old_status,k+' unexpected meter change')
            if physical:value.update(check_physical(k,r['input'],y['segments'][0],old,deltas))
        elif s=='history_extra':
            reason='保持切点前已算事实、切点身份、热状态和累计窗核验'
            if k in REPLACE_HISTORY:
                replace=True
                reason=REPLACE_HISTORY[k]+'。旧比例退出配置锁'
            if status=='rejected':
                term=r['reason_required']
                if not replace:need(term==old['reason_required'],k+' changed reason')
                need(term in y['error'] and y['before_compute'] is True,k+' new segment invoked')
                expected='新段前拒绝，定位 '+term
                value=select(y,'error','before_compute')
            else:
                expected='拼接与同切点整算相同，中心电量约 '+str(old['full_kWh'])+' kWh'
                value=select(y,'full_kWh','resume_kWh','duration_s','quarters','hours')
                need(y['full_kWh']==y['resume_kWh'] and math.isclose(y['full_kWh'],old['full_kWh'],abs_tol=1e-6,rel_tol=1e-9),k+' drift')
            proof=raw
        elif s=='features_extra':
            reason={'m':'分层资格和最少补录保持原业务要求，峰值与权重精度同口径',
                    't':'长度摘要沿用同总体、线性分位数及总体方差口径',
                    'e':'限定适用结构和证据，复核专家整数可行性、KV与派生量'}[k[0]]
            if status=='returned':
                value=projection(y)
                need(value==old['expected'],k+' feature qualification')
                expected='保留资格与最少补录 '+text(old['expected'])
                if 'step3' in r:value['lengths']=r['step3']
                if k.startswith('m_peak_'):
                    name='x_hardware_precision_matched_peak_compute_tflops'
                    value['F14']=y['values'].get(name,'absent')
            else:
                expected='拒绝 '+old['intent']+'，核对冲突字段和专业依据'
                need(y.get('error'),k+' rejection missing')
                value=select(y,'error')
        else:
            expected,value=cache(k,r,old)
            reason='缓存命中须保持专业身份与输出隔离，物理请求额外绑定逐槽限值与来源'
    if physical:
        replace=True
        reason='取消份额配对。按实际卡位校验上限、来源和采用值，主机按两张实卡求和'
        expected='i2四卡各取限功前总量的1/4并独立限功。本例均未触限，H1和H2各取两卡之和'
    return dict(suite=s,old_id=k,intent=old['intent'],old_result=old_status,old_host_W=old.get('i2_host_W'),
        treatment='等价替代' if replace else '保留',new_id=k,expected=expected.strip(),observed=status,
        actual=value,reason=reason,old_evidence=p+'#'+k,new_evidence=proof,new_row_sha256=sha(r),status='PASS')

def to_csv(rows):
    dest=io.StringIO(newline='')
    table=csv.writer(dest,lineterminator='\n')
    keys=list(rows[0])
    table.writerow(keys)
    for row in rows:
        table.writerow([row[k] if type(row[k]) is str else text(row[k]) for k in keys])
    return dest.getvalue().encode('utf-8-sig')

def run(out,record=False):
    root=Path(out)
    e=root/'evidence'
    path=e/'migration_baseline.json'
    ref=base() if record else read(path)
    need(sha(ref)==PIN,'wrong 1.3.1 reference')
    rows=[]
    metrics={}
    deltas=[]
    for s,num in COUNT.items():
        new=index(read(root/PATH[s]),s)
        old=ref['suites'][s]
        need(set(new)==set(old),s+' missing or unexpected IDs')
        group=[review_row(root,s,k,new[k],old[k],deltas) for k in sorted(old)]
        rows.extend(group)
        metrics[s]=dict(tested=num,passed=len(group),
                        expected_rejections=sum(r['observed'] in ('reject','rejected') for r in group),
                        replaced=sum(r['treatment']=='等价替代' for r in group))
    need(len(rows)==500 and len({(r['suite'],r['new_id']) for r in rows})==500,'mapping cardinality')
    n=sum(m['replaced'] for m in metrics.values())
    summary=dict(tested=len(rows),passed=len(rows),expected_rejections=sum(m['expected_rejections'] for m in metrics.values()),
        inherited_extra=sum(m['tested'] for s,m in metrics.items() if s.endswith('_extra')),
        boundary=metrics['boundary']['tested'],negative=metrics['negative']['tested'],
        retained=len(rows)-n,replaced=n,physical_max_abs_delta_W=max(deltas))
    detail=dict(summary=summary,by_suite=metrics,reference_sha256=PIN,
        note='编号以试验组和原ID联合定位。原路径相对1.3.1，新路径相对1.3.2，#后为记录ID。500项为已测项目的迁移核对，不作为新增样本。',rows=rows)
    raw=to_csv(rows)
    if record:
        write(path,ref)
        write(e/'migration.json',detail)
        with (e/'migration.csv').open('xb') as f:f.write(raw)
    else:
        need(sha(detail)==sha(read(e/'migration.json')),'different JSON ledger')
        need(raw==(e/'migration.csv').read_bytes(),'different CSV ledger')
    return summary

