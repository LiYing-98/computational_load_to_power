"""Step 5 -> Step 6. Check each link, power boundary and authorization without importing Step 5 code."""
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime,timezone
import csv,hashlib,json,math,os

HERE=Path(__file__).resolve().parents[1]
S=HERE.parent/'step5'
FLAGS='can_compute_B can_compute_R can_delta_B can_delta_R can_plan can_use_calibration can_connect_gpu can_validate_node'.split()
UNITS={'node':['W/台'],'rack':['W/柜'],'node_equivalent':['W/等效台'],'meter_group':['W/计量口径','W/柜内测点组']}
VALUES='measured_W derived_W predicted_W scenario_W signed_delta_W diagnostic_W conditional_W'.split()
BANNED='predicted_W conditional_W direct_W split_W residual_W direct_key split_key residual_key direct_evidence split_evidence residual_evidence record_id'.split()
CROSS='缺同源主机及物理卡号、部署、策略、会话、同步时窗和训练来源隔离证据'
TIME='不具备固定部署外部到达率实验'
NA='不适用'


def require(ok,detail):
    if not ok:
        raise ValueError(str(detail))


def equal(a,b,detail):
    require(a==b,(detail,a,b))


def near(a,b,detail):
    if not (math.isfinite(float(a)) and math.isfinite(float(b)) and
            math.isclose(float(a),float(b),abs_tol=1e-6,rel_tol=1e-10)):
        raise ValueError((detail,a,b))


def numeric(a):
    t=float(a)
    require(math.isfinite(t),a)
    return t


def unique(records,key):
    d={r[key]:r for r in records}
    require(len(d)==len(records) and '' not in d,'缺键或重键 '+key)
    return d


def read(p):
    with p.open(encoding='utf-8-sig',newline='') as stream:
        return list(csv.DictReader(stream))


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def write(path,rows):
    path.parent.mkdir(exist_ok=True,parents=True)
    rows=list(rows)
    names=list(dict.fromkeys(k for r in rows for k in r))
    tmp=path.with_suffix(path.suffix+'.tmp')
    with tmp.open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.DictWriter(stream,names,lineterminator='\n')
        w.writeheader();w.writerows(rows)
    os.replace(tmp,path)


class Inputs:
    def __init__(self):
        name='reproducibility/public_manifest.csv'
        self.manifest=unique(read(S/name),'path')
        self.sources=[dict(path='Node/step5/'+name,key='path',use='上游摘要对照',enters_prediction=False,sha256=digest(S/name))]
        equal(len(self.manifest),504,name)

    def get(self,name,key,use):
        path=S/name
        h=digest(path)
        equal(h,self.manifest[name]['sha256'],name)
        self.sources.append(dict(path='Node/step5/'+name,key=key,use=use,enters_prediction=False,sha256=h))
        if name.endswith('.json'):
            return json.loads(path.read_bytes())
        a=read(path)
        return unique(a,key) if key and '+' not in key else a


def as_sec(t):
    """Avoid epoch subtraction; masks are indexed within the half-open UTC day."""
    delta=datetime.fromisoformat(t)-datetime(2026,3,2,tzinfo=timezone.utc)
    return delta.days*86400+delta.seconds+delta.microseconds*1e-6


def meter_check(a,windows,channels):
    """Reconstruct NG/NGC masks only where timestamp evidence exists.
    A negative 1 s mean is not the exact duration of a strictly negative signal.
    """
    intervals=a.get('orfeo/intervals.csv','mask_id+start_s','按半开区间重算两种交集的有效秒')
    negative=a.get('orfeo/negatives.csv','host+mask+utc','负差秒级均值证据，不能反推逐瞬时负时长')
    masks=defaultdict(list)
    for p in intervals:
        equal(p['utc_day'],'2026-03-02','UTC')
        l,r=numeric(p['start_s']),numeric(p['end_s'])
        require(0<=l<r<=86400,p['mask_id'])
        near(r-l,p['duration_s'],'掩码区间秒数')
        masks[p['mask_id']].append((l,r))
    for points in masks.values():
        points.sort()
        require(all(b<=c+1e-9 for (a1,b),(c,d1)in zip(points,points[1:])),'掩码交叠')
    bad=defaultdict(list)
    for n in negative:
        mk=n['host']+n['mask']
        require(mk in masks and (numeric(n['R_W']) if n['mask']=='NGC' else numeric(n['B_W']))<0,mk)
        bad[mk].append((as_sec(n['utc']),numeric(n['valid_s'])))
    for row in windows.values():
        if row['source_id']!='O5N':
            continue
        wid=row['window_id'];host=row['host_id'];width=numeric(row['duration_s'])
        lo=as_sec(row['start_utc']);hi=as_sec(row['end_utc'])
        require(0<=lo<hi<=86400,wid)
        near(hi-lo,width,wid)
        ids=row['channel_ids'].split('|')
        sensors=[channels[key] for key in ids]
        expected={'N':'O5N','G':'O5G'}
        if row['mask_NGC']:
            expected.update(C0='O5C',C1='O5C')
        equal(len(ids),len(expected),wid)
        require(all(v['host_id']==host and v['clock_source']=='UTC' for v in sensors),wid)
        equal({v['quantity']:v['source_id']for v in sensors},expected,wid)
        res=dict(window_id=wid,host_id=host,duration_s=width,channel_ids=row['channel_ids'],
                 clock='UTC 声明，仪表偏移及内部刷新未核',verified_channels=sum(v['verified']=='True'for v in sensors),
                 meter_status='IPMI 供电范围、全卡及封装映射不完备，禁止正式准入')
        for m in ('NG','NGC'):
            key=host+m
            sec=math.fsum(max(0.,min(hi,b)-max(lo,l))for l,b in masks[key] if b>lo and l<hi)
            equal(row['mask_'+m],key if sec else '',wid)
            near(sec,row['valid_'+m+'_s'],wid)
            near(sec/width,row['coverage_'+m],wid)
            passed=sec+1.e-9>=.95*width
            equal(str(passed),row['pass95_'+m],wid)
            cnt=sum(1 for t,s in bad[key] if lo<=t<hi)
            res.update({'valid_'+m+'_s':sec,'pass95_'+m:passed,'negative_means_'+m:cnt})
            if sec>0:
                b=numeric(row['N_'+m+'_W'])-numeric(row['G_'+m+'_W'])
                near(b,row['B_'+m+'_W'],wid)
                if m=='NGC':
                    near(b-numeric(row['C_NGC_W']),row['R_NGC_W'],wid)
                    res['B_mask_gap_W']=b-numeric(row['B_NG_W'])
            else:
                require(all(not row[k+'_'+m+'_W'] for k in ('NGB' if m=='NG' else 'NGCBR')),wid)
        require(res['valid_NGC_s']<=res['valid_NG_s']+1e-6,wid)
        equal([row['eligible_B'],row['eligible_R']],['False','False'],wid)
        res['formal']=False
        yield res


def val(w,c):
    return numeric(w[c+'_W'] or w[c+'_proxy_W'])


def power(w,c):
    if w['source_id']=='O5N':
        return numeric(w['B_NG_W' if c=='B' else 'R_NGC_W'])
    direct=val(w,'N')-val(w,'G')
    near(direct,val(w,'B'),w['window_id'])
    if c=='R':
        direct-=val(w,'C')
        near(direct,val(w,'R'),w['window_id'])
    return direct


def compare(h,p,keys):
    for k in keys.split():
        equal(h[k],p[k],(h['row_id'],k))


def check_scope(h):
    key=h['row_id']
    equal(h['interface_version'],'5.1',key)
    require(h['unit'] in UNITS[h['count_unit']],key)
    require(h['boundary'] and h['reason'] and h['next_measurement'],key)
    for k in FLAGS+['observed_event']:
        equal(h[k],'False',(key,k))
    for k in ('formal_direct','formal_split','formal_residual'):
        require(h[k] in ('','False'),(key,k))
    require(not any(h[k]for k in BANNED),key)
    require(h['use_mode'] in ('P','K','X') and (h['row_type']=='demand' or h['use_mode']=='X'),key)
    values=[k for k in VALUES if h[k]]
    require(len(values)<=1,key)
    if values:
        numeric(h[values[0]])
    return values[0] if values else ''


def audit_handoff(a):
    h=a.get('results/step6_interface.csv','row_id','交接逐行核对')
    fields=a.get('results/field_dictionary.csv','field','核对列、用途和缺项规则')
    targets=a.get('validation/all_targets.csv','target_id','判断可答、线索、正式资格及绑定')
    scope=a.get('scope/targets_v1.csv','target_id','固定分母、计数边界与服务模式')
    reg=a.get('parameters/registry.json','records+events','登记与审批事件是否为空')
    binding=a.get('parameters/target_bindings.csv','target_id','核查补录状态')
    signed=a.get('revision/patch52/acceptance.json','version','程序版本与独立审批边界')
    equal(signed['version'],'5.2','审批程序')
    require(not reg['records'] and not reg['events'] and not binding,'存在新登记，须先独立核查')
    sources=a.get('evidence/sources.csv','source_id','来源版本与来源族')
    hosts=a.get('evidence/hosts.csv','host_id','物理主机映射')
    deploy=a.get('evidence/deployments.csv','deployment_id','部署绑定')
    channels=a.get('evidence/channels.csv','channel_id','诊断通道的时钟、主机与证据')
    windows=a.get('evidence/windows.csv','window_id','均值、代理及两套交集的原值')
    pairs=a.get('evidence/pairs.csv','pair_id','有向对照与双端身份')
    refs=a.get('parameters/base.csv','reference_id','参考值性质及计数口径')
    proxy=a.get('history/tpb_conditional_X.csv','run_id','候选代理算术')
    require(len(h)==18329 and set(next(iter(h.values())))==set(fields) and len(fields)==96,'交接表结构')
    equal(set(FLAGS),{k for k in fields if k.startswith('can_')},'八列权限')
    require(all(t['definition'] and t['rule'] and t['blank'] for t in fields.values()),'字典不完整')
    require(set(scope)==set(targets) and len(scope)==5502,'分母')
    for w in windows.values():
        equal(hosts[w['host_id']]['family_id'],w['family_id'],w['window_id'])
        equal(deploy[w['deployment_id']]['host_id'],w['host_id'],w['window_id'])
        equal((w['eligible_B'],w['eligible_R']),('False','False'),w['window_id'])
        ids=w['channel_ids'].replace('|',' ').split()
        require(ids and len(ids)==len(set(ids)),w['window_id'])
        for i in ids:
            ch=channels[i]
            equal(ch['host_id'],w['host_id'],i)
            equal(sources[ch['source_id']]['family_id'],w['family_id'],i)
            equal(ch['verified'],'False',i)
    checked=list(meter_check(a,windows,channels))
    meters=unique(checked,'window_id')
    require(len(checked)==10752,'O5N 窗数')
    results=[]
    where={'contrast':'evidence/pairs.csv','window':'evidence/windows.csv','incomplete':'evidence/windows.csv',
           'demand':'validation/all_targets.csv','reference':'parameters/base.csv','proxy':'history/tpb_conditional_X.csv'}
    for row_id,row in h.items():
        kind=row['row_type'];component=row['component'];ref=row['record_keys']
        target=row['target_id'];sid=row['source_id']
        field=check_scope(row)
        parts=row['dependencies'].split('#')
        equal(parts[0],where[kind],row_id)
        if kind in ('contrast','window','incomplete','demand') or len(parts)>1:
            equal(parts[1:], [target if kind=='demand' else ref],row_id)
        version=''
        if sid:
            src=sources[sid]
            equal(src['family_id'],row['family_id'],row_id)
            version=src['version']
            if row['version']:
                equal(row['version'],version,row_id)
        common=('row_id row_type target_id source_id family_id host_id deployment_id session_id run_id block_id '
                'from_window to_window record_keys use_mode value_type component unit count_unit '
                'dependencies alternative_group reason validity_mask installed_gpus active_gpus state from_state to_state interface_version valid_s B_on_NGC_W').split()
        r={k:row[k] for k in common}
        r.update(source_version=version,boundary=row['boundary'],value_field=field,has_numeric=bool(field),
                 applicable=None,demand_calculable=None,service_mode='',same_host=None,same_deployment=None,
                 pass95_X=row['eligible_X_95'],formal=False,observed_event=False,
                 independent_node_validation=False,join_gap='NO_JOINT_EVIDENCE',
                 group_id='',value=numeric(row[field]) if field else None)
        for flag in FLAGS:
            r[flag]=row[flag]=='True'
        if kind=='demand':
            t=targets[target];s=scope[target]
            for col,alias in [('component','quantity'),('use_mode','mode'),('record_keys','keys'),
                              ('decision_status','status')]:
                equal(row[col],t[alias],row_id)
            compare(row,t,'reason source_id family_id host_id version model diagnostic_W')
            compare(row,s,'boundary from_state to_state installed_gpus active_gpus')
            equal((s['quantity'],s['usage_mode'],s['applicable'],s['step3_refs'],s['unit'],s['planned_level']),
                  (t['quantity'],t['mode'],t['applicable'],row['upstream_refs'],row['count_unit'],row['plan_req_s']),row_id)
            require(set(s['step3_refs'].split())<=set(refs),row_id)
            require(t['formal']=='False' and t['transfer']=='False' and t['calculable'] in ('True','False'),row_id)
            ok=t['applicable']=='True'
            calc=t['calculable']=='True'
            require(calc==bool(field)==bool(ref),row_id)
            equal(t['refused'],str(ok and not calc),row_id)
            r.update(applicable=ok,demand_calculable=calc,service_mode=s['service_mode'],group_id=s['group_id'])
            if calc:
                require(ok and field=='diagnostic_W' and t['mode']=='X' and sid=='S02' and version=='v2',row_id)
                ids=ref.split('|')
                equal(len(ids),len(component)-1,row_id)
                equal(row['to_window'],ids[-1],row_id)
                equal(row['from_window'],ids[0] if len(ids)>1 else '',row_id)
                equal(t['deployment_id'],row['deployment_id'],row_id)
                equal(s['deployment_id'],row['model'],row_id)
                for k in ids:
                    compare(row,windows[k],'source_id family_id host_id deployment_id model installed_gpus active_gpus boundary')
                rates=[windows[k]['plan_req_s']for k in ids]
                equal(s['planned_level'].split('→')[-len(ids):],rates,row_id)
                truth=power(windows[ids[-1]],component[0])
                if len(ids)==2:
                    truth-=power(windows[ids[0]],component[0])
                near(truth,row[field],row_id)
                equal(row['value_type'],'reference_link',row_id)
                r['purpose']='X 原报均值或端点差，仅回查'
            else:
                equal(s['deployment_id'],row['deployment_id'],row_id)
                equal(row['value_type'],'missing' if ok else 'not_applicable',row_id)
                r['purpose']='需求拒答' if ok else '不适用'
        elif kind in ('window','incomplete'):
            w=windows[ref]
            compare(row,w,'source_id family_id host_id deployment_id session_id run_id block_id installed_gpus active_gpus state start_utc end_utc')
            equal(row['boundary'],w['boundary'] or w['evidence_grade'],row_id)
            equal(row['reason'],w['exclusion'],row_id)
            if not w['boundary']:
                r['boundary']=''
            if kind=='window':
                equal(field,'derived_W',row_id)
                near(row[field],power(w,component),row_id)
                equal(row['unit'],'W/台',row_id)
                if sid=='O5N':
                    mask='NG' if component=='B' else 'NGC'
                    if mask=='NGC':
                        near(row['B_on_NGC_W'],w['B_NGC_W'],row_id)
                    equal(row['validity_mask'],w['mask_'+mask],row_id)
                    near(row['valid_s'],meters[ref]['valid_'+mask+'_s'],row_id)
                    equal(row['eligible_X_95'],str(meters[ref]['pass95_'+mask]),row_id)
                elif w['observed_s']:
                    near(row['valid_s'],w['observed_s'],row_id)
                    if w['passed95'] and w['duration_s']:
                        equal(row['eligible_X_95'],str(numeric(w['observed_s'])>=.95*numeric(w['duration_s'])),row_id)
                r['purpose']='X 差额或代理，非正式准入'
            else:
                require(not field,row_id)
                r['purpose']='交集或供电边界不全，拒用'
        elif kind=='contrast':
            p=pairs[ref]
            compare(row,p,'from_window to_window from_state to_state source_id family_id host_id deployment_id reason model boundary')
            left,right=[windows[p[k+'_window']]for k in ('from','to')]
            equal(left['source_id'],right['source_id'],row_id)
            equal(left['source_id'],sid,row_id)
            for k in ('host_id','deployment_id'):
                equal(row[k],'|'.join(dict.fromkeys((left[k],right[k]))),row_id)
            comp=component[-1]
            delta=power(right,comp)-power(left,comp)
            near(delta,p['delta'+comp+'_W'] or p['delta'+comp+'_proxy_W'],row_id)
            equal(field,'signed_delta_W',row_id);near(delta,row[field],row_id)
            if sid=='S02':
                near(-delta,row['forward_cut_W'],row_id);near(delta,row['reverse_cut_W'],row_id)
            r.update(same_host=left['host_id']==right['host_id'],
                     same_deployment=left['deployment_id']==right['deployment_id'],
                     purpose='X 有向端点，非动作')
        elif kind=='reference':
            b=refs[ref]
            compare(row,b,'source_id model state reason')
            equal(row['count_unit'],b['unit'],row_id)
            if component=='B':
                equal(row['boundary'],'component_model',row_id)
                equal(field,'scenario_W',row_id)
                near(row[field],b['scenario_B_W'],row_id)
            else:
                equal(row['boundary'],b['N_port'],row_id)
                equal(bool(field),bool(b['N_b_W']),row_id)
                if field:
                    near(row[field],b['N_b_W'],row_id)
                    equal(field,'scenario_W' if b['estimate']=='True' else 'measured_W',row_id)
            r['purpose']='参考行按原单位、口径和性质回查'
        elif kind=='proxy':
            q=proxy[ref]
            equal(field,'derived_W',row_id)
            ans=numeric(q['ipmi_candidate_W'])-numeric(q['visible0_W'])-numeric(q['visible1_W'])
            if component=='R':
                ans-=numeric(q['package0_W'])+numeric(q['package1_W'])
            near(row[field],ans,row_id)
            r['purpose']='X 可见卡及候选功率代理'
        r.update(link_verified=True,permissions_open=sum(r[k] for k in FLAGS))
        r['direct_status']=r['split_status']=r['K_status']='X_only' if row['use_mode']=='X' else 'other_scope'
        if kind=='demand':
            if not ok:
                r['direct_status']=r['split_status']=r['K_status']='not_applicable'
            elif row['use_mode']=='P':
                r['direct_status' if component[0]=='B' else 'split_status']='refused'
            elif row['use_mode']=='K' and component[0]=='B':
                r['K_status']='refused'
        results.append(r)
    equal(set(unique([r for r in results if r['row_type']=='demand'],'target_id')),set(targets),'需求逐行覆盖')
    return results,checked,len(pairs),additional_masks(a,windows,channels)


def additional_masks(a,windows,channels):
    detail=a.get('extra/intervals.csv','window_id+offset_start_s','J3/S08 共同区间均值与负差占时')
    segments=a.get('trace/intervals.csv','mask_key+relative_start_s','T5KIM 合并序列掩码')
    groups=defaultdict(list)
    for d in detail:
        groups[d['window_id']].append(d)
    for d in segments:
        groups[d['mask_key']].append(d)
    rows=[]
    for wid,w in windows.items():
        sid=w['source_id']
        if sid not in ('J3','S08','T5KIM'):
            continue
        points=groups[wid]
        trace=sid=='T5KIM'
        need_R=sid!='S08'
        names=['N_W','G_W','B_W']+(['C_proxy_W','R_proxy_W'] if sid=='J3' else [])
        acc=Counter(); last=None; valid=0.
        begin,end=('relative_start_s','relative_end_s') if trace else ('offset_start_s','offset_stop_s')
        for p in sorted(points,key=lambda t:float(t[begin])):
            l,r=numeric(p[begin]),numeric(p[end])
            require(r>l,wid)
            if last is not None:
                near(last,l,wid)
            last=r
            if trace:
                require(p['original_sync_verified']=='False'and p['NG']==p['NGC']=='True',wid)
                near(r-l,p['duration_s'],wid)
            elif p['valid_joint']!='True':
                equal(p['valid_joint'],'False',wid)
                continue
            valid+=r-l
            if not trace:
                b=numeric(p['N_W'])-numeric(p['G_W'])
                near(b,p['B_W'],wid)
                if b< -1e-9:
                    acc['negative_B_bin_s']+=r-l
                if need_R:
                    net=b-numeric(p['C_proxy_W'])
                    near(net,p['R_proxy_W'],wid)
                    if net< -1e-9:
                        acc['negative_R_bin_s']+=r-l
                for k in names:
                    acc[k]+=numeric(p[k])*(r-l)
        width=numeric(w['duration_s'])
        near(last-min(numeric(p[begin]) for p in points),width,wid)
        if trace:
            for k in ('join_NG','join_NGC'):
                near(valid/width,w[k],wid)
        else:
            near(valid,w['observed_s'],wid)
            near(valid/width,w['coverage'],wid)
            equal(str(valid>=width*.95),w['passed95'],wid)
            for k in names:
                near(acc[k]/valid,w[k],wid)
        ids=w['channel_ids'].replace('|',' ').split()
        rows.append(dict(window_id=wid,source_id=sid,host_id=w['host_id'],duration_s=width,
                         channel_ids=w['channel_ids'],clock=' | '.join(dict.fromkeys(channels[k]['clock_source'] for k in ids)),
                         meter_status=w['exclusion'],valid_s=valid,pass95_X=valid>=.95*width,
                         negative_B_bin_s=None if trace else acc['negative_B_bin_s'],
                         negative_R_bin_s=acc['negative_R_bin_s'] if sid=='J3' else None,formal=False))
    equal(len(rows),216,'J3/S08/T5KIM')
    return rows


def coverage(rows,meters,num_pairs,gpu):
    """Counts have disjoint denominators only *within* a partition of one object."""
    out=[]

    def record(stage,obj,mode,unit,total,app,hits,supp,reason,miss,service='',level='',route='',formal=0):
        require(0<=formal<=supp<=hits<=app<=total,(stage,obj,mode))
        out.append(dict(stage=stage,object=obj,mode=mode,service_mode=service,level=level,route=route,
                        denominator_unit=unit,total=total,applicable=app,hits=hits,supported=supp,
                        formal_allowed=formal,independently_validated=0,
                        reason=reason,missing_inputs=miss))

    by_kind=defaultdict(list)
    for r in rows:
        by_kind[r['row_type']].append(r)
    targets=by_kind['demand']
    record('Step5','handoff_links','all','交接行',len(rows),len(rows),sum(r['link_verified'] for r in rows),
           sum(r['link_verified'] for r in rows),'仅验证依赖与键，审批登记为空','适用权限及物理边界')
    for kind,rr in by_kind.items():
        if kind=='demand':
            continue
        count=sum(r['has_numeric']for r in rr)
        record('Step5',kind,'X','交接行',len(rr),len(rr),count,count,
               '原值或同源算术，不足以独立预测','新机适用性、受控部署与权限')
    record('Step5','real_actions','X','去重对照键',num_pairs,num_pairs,
           len({r['record_keys'] for r in by_kind['contrast'] if r['observed_event']}),0,
           '只见两端，无法识别动作时延、过渡能耗或保证削减','发令、执行、排空、恢复、服务质量及同步功率')
    for mask,route in [('NG','B'),('NGC','R')]:
        record('Step5','O5N','X','含重叠尺度的原窗',len(meters),len(meters),
               sum(r['valid_'+mask+'_s']>0 for r in meters),sum(r['pass95_'+mask]for r in meters),
               'IPMI 范围、物理 ID 与时钟待查，95% 仅检覆盖','电路、分卡、校时'+('、封装' if mask=='NGC'else ''),route=route)

    def target_count(rr,obj,mode='all',route='',service=''):
        app=sum(r['applicable']for r in rr)
        hits=sum(r['demand_calculable']for r in rr)
        permits=sum(r['formal'] for r in rr)
        why={'P':'无独立事前参数','K':'无适用的较早独立同机标定',
             'X':'仅 S02 的部分已报端点可回查，缺同步证明' if hits else '无完全匹配的诊断键'}.get(mode,'审批登记为空，部分 X 仅供回查')
        record('Step5',obj,mode,'目标题',len(rr),app,hits,hits,why,'授权、同部署同边界证据',
               service=service,route=route,formal=permits)
        return len(rr),app,hits

    equal(target_count(targets,'targets'),(5502,4944,12),'总目标')
    for mode in ('P','K','X'):
        for comp in ('B','R'):
            rr=[r for r in targets if r['use_mode']==mode and r['component'][0]==comp]
            equal(target_count(rr,'component',mode,comp),(917,824,6 if mode=='X' else 0),'分项')
            keys={(r['group_id'],r['component'][1:])for r in rr if r['applicable']}
            equal(len(keys),824,'去重目标')
            for sub in sorted({r['component']for r in rr}):
                target_count([r for r in rr if r['component']==sub],'state_or_endpoint',mode,sub)
            for svc in sorted({r['service_mode']for r in rr}):
                target_count([r for r in rr if r['service_mode']==svc],'service_scope',mode,comp,svc or 'unknown')

    for mode,req,route,missing in [
            ('P','B','direct','独立 B、同窗 N 和实装全卡 G'),
            ('P','R','split','独立 C、R 与 NGC 三路同窗'),
            ('K','B','K','独立较早同机 Nᵣ、全卡 Gᵣ 与 ΔB 或有依据的 ΔG 和 ΔB')]:
        rr=[r for r in targets if r['use_mode']==mode and r['component'][0]==req]
        for part,n in [('all',None),('state',2),('endpoint',3)]:
            sub=[r for r in rr if n is None or len(r['component'])==n]
            status=Counter(r[route+'_status']for r in sub)
            equal(status['refused'],sum(r['applicable']for r in sub),route)
            record('Step6','node_'+part,mode,'目标题',len(sub),status['refused'],0,0,
                   CROSS+'，权限关闭',missing,route=route)
    groups=defaultdict(list)
    for g in gpu:
        require(g['info_mode']=='X' and g['formal']=='False' and g['fixed_arrival_transfer']=='not_yet_validated',g['pair_id'])
        require(not g['ref_plan_req_s'] and not g['point_plan_req_s'] and int(g['C_ref'])>int(g['C_point']),g['pair_id'])
        equal(g['matched_both']=='True',bool(g['g_comb_offline_W']),g['pair_id'])
        equal(g['api_returnable']=='True',bool(g['g_comb_supported_W']),g['pair_id'])
        groups[g['level']].append(g)
    parent=unique(groups['L1'],'pair_id')
    equal(set(groups),{'L0','L0A','L1','L2','L3','L4'},'GPU 层级')
    equal(len(parent),415,'历史 GPU 分母')
    for level,rr in groups.items():
        equal(set(unique(rr,'pair_id')),set(parent),level)
        for row in rr:
            for key in ('ref_paper_row_id','point_paper_row_id','model_id','ref_run_key','point_run_key'):
                equal(row[key],parent[row['pair_id']][key],level)
        record('Step6','GPU_A2','X','历史非自配对',len(rr),len(rr),sum(bool(r['g_comb_offline_W']) for r in rr),
               sum(bool(r['g_comb_supported_W']) for r in rr),'历史评分，确认集已暴露，部分配置或 ρ 邻域无支持',
               '两端绝对预测及 B3 支持缺口见 gpu_pairs.csv','online_finite',level,'A2')
    record('Step6','GPU_A2_common','X','历史非自配对',len(parent),len(parent),
           sum(r['common_matched_both']=='True' for r in parent.values()),
           sum(r['common_api_returnable']=='True' for r in parent.values()),
           '六层共同键，不计作新盲测','部分层缺绝对工件覆盖或 B3 支持','online_finite','all','A2')
    for mode in ('online_finite','online_timed','offline_batch','fixed_external_arrivals'):
        scan=mode=='online_finite'
        record('Step6','GPU_service','X','415 个历史候选对中可识别的该类键',len(parent),
               len(parent) if scan else 0,len(parent) if scan else 0,
               sum(r['api_returnable']=='True' for r in parent.values()) if scan else 0,
               '有限请求、并发上限变化' if scan else TIME+'，没有该类可用迁移实验',
               '实到、接纳、积压、完成、时延与边界映射',mode,'L1','A2')
    for route in ('direct','split','K'):
        record('Step6','GPU_node_join','X','历史非自配对',len(parent),len(parent),0,0,CROSS,
               '合格同边界目标与独立训练隔离证明','online_finite','L1',route)
    return out


def dictionary(tables):
    cols={}
    def save(names,unit,meaning,use='回连与审计'):
        for k in names.split():
            cols[k]=dict(field=k,unit=unit,calculation=meaning,missing='未记录、不适用或不可识别，禁止补零',use=use)
    save('row_id','键','Step5 交接行唯一标识')
    save('row_type','类别','需求、窗、对照、代理、参考或信息残缺')
    save('target_id group_id','键','原锁定需求题及部署题组')
    save('source_id family_id source_version','标识','上游原来源、来源族与登记版本')
    save('interface_version','版本','上游交接结构，和修订程序版本独立')
    save('host_id deployment_id session_id run_id block_id','键','来源内主机、部署、会话、运行及区块，空值不具备匹配能力')
    save('from_window to_window window_id','键','原窗或有向对照起、终窗')
    save('record_keys dependencies','索引','依赖表与原键，按交接类型核对')
    save('alternative_group','键','同组备选不得叠加')
    save('use_mode mode','类别','P 事前、K 同机标定、X 回查，all 汇总')
    save('value_type value_field','分类','Step5 数值性质与来源列名')
    save('value','见 unit','上游该数值列原值，保留正负')
    save('unit count_unit','口径','瓦数分母及计量对象，不能混加')
    save('component','类别','B、R、N、端点差值或状态题代码')
    save('state from_state to_state','类别','原状态和有向起、终状态')
    save('service_mode','分类','服务模式，泛 online 不外推为定时或有限请求')
    save('reason purpose','说明','限制原因或允许的最窄用途')
    save('validity_mask','键','正式或诊断的有效时间交集索引')
    save('installed_gpus active_gpus','张','实装卡数、参与卡数，无法核对时保留原声明')
    save('boundary','口径','源计量边界，失配时保留缺口')
    save('channel_ids','键','按窗核对的通道集合')
    save('clock','说明','来源时基或时钟证据，统一格式不推断已校时')
    save('meter_status','说明','物理计量范围与限制')
    save('verified_channels','个','通道登记中 verified 为真的数量')
    save('valid_s valid_NG_s valid_NGC_s','s','适用掩码共同有效时间，NG 与 NGC 单算')
    save('duration_s','s','名义窗长')
    save('pass95_NG pass95_NGC pass95_X','布尔','原交集有效秒占名义窗长至少 95%，不含物理资格')
    save('negative_means_NG negative_means_NGC','个','ORFEO 原表中一秒 B 或 R 均值小于零的记录数')
    save('negative_B_bin_s negative_R_bin_s','s','B 或 R 负均值区间的秒数和，不能推断区间内严格负差时长')
    save('B_on_NGC_W','W','在三路交集重算 N 减 G')
    save('B_mask_gap_W','W','同名窗 B(NGC) 减 B(NG)')
    save('same_host same_deployment','布尔','对照两侧的主机或部署键相同，不能单独证明物理身份')
    save('formal observed_event independent_node_validation','布尔','正式许可、有实测动作、可独立验证整机，分别记录')
    save('join_gap','类别','NO_JOINT_EVIDENCE 表示'+CROSS)
    save('has_numeric demand_calculable','布尔','原值非空或需求按上游用途可算，X 不授予 P/K 权限')
    save('link_verified','布尔','已逐行核对来源或需求依赖，非正式获权')
    save('permissions_open','项','八列正式权限真值总数')
    save(' '.join(FLAGS),'布尔','逐列复核原权限，审批为空时不可越权')
    save('direct_status split_status K_status','类别','P 直接、P 分项、K 对照各自范围。refused 拒答，X_only 仅回查，other_scope 另一路，not_applicable 不适用')
    save('stage object route level','分类','覆盖表的阶段、对象、路线和绝对预测层','按分母查覆盖')
    save('denominator_unit','口径','当前行统计单位，各类问题不得合并','按分母查覆盖')
    save('applicable','布尔或项','逐题可用范围，覆盖表中为范围内数量','按分母查覆盖')
    save('total','项','含不适用项的候选总数','按分母查覆盖')
    save('hits','项','依对象统计回连、诊断可算、非空交集、离线可算或合格联合样本','按分母查覆盖')
    save('supported','项','GPU 可返回、O5N 过 95%、其余同命中口径，不赋权','按分母查覆盖')
    save('formal_allowed independently_validated','项','正式准入、具有独立外部验证的数量，已暴露历史回放不计','按分母查覆盖')
    save('missing_inputs','说明','解锁该项所缺条件','按分母查覆盖')
    save('pair_id point_paper_row_id ref_paper_row_id','键','GPU 有向配对及双父原键')
    save('gpu_family','来源','GPU 双父所在数据族')
    save('isolation_status','说明','联合整机双父和主机隔离证据状态')
    save('direct_hits split_hits K_hits','项','与该 GPU 配对可联验的直接、分项和 K 样本数')
    present={k for data in tables.values() for r in data for k in r}
    equal(present,set(cols),'字典覆盖')
    return [cols[k]for k in sorted(cols)]


def findings(rows,meters,other,num_pairs):
    ng=sum(x['pass95_NG'] for x in meters)
    ngc=sum(x['pass95_NGC'] for x in meters)
    cnt=Counter(r['row_type']for r in rows)
    comparable=[x for x in meters if x.get('B_mask_gap_W')is not None]
    gap=max(comparable,key=lambda x:abs(x['B_mask_gap_W']))
    neg=[sum(x['negative_means_'+k]for x in meters if x['duration_s']==60)for k in ('NG','NGC')]
    j3=[x for x in other if x['source_id']=='J3']
    s08=[x for x in other if x['source_id']=='S08']
    return f"""# 逐行交接、可答范围与计量交集

程序修订为 5.2，交接格式为 5.1。按 row_id 回连全部 {len(rows):,} 行，每行核对字段边界、计数单位、来源族、版本、权限、用途和理由。原表 96 列，八项正式权限全关，登记、绑定和事件均空。没有数值的需求按 target_id 双向回查范围与判定表。未给主机、电源路、策略或物理卡号时保留未知。170 条 CT 记录的 evidence_grade 仅表示信息残缺，计量边界保持空白。

## 覆盖分母

- 需求 {cnt['demand']:,} 题，其中适用 4,944 题。每个模式下 B、R 分别 917 题，适用 824 题，含 354 个状态及 470 个有向端点。P、K 在 B、R 各 0/824，X 各 6/824。12 行 X 都是 S02 v2 同机的 3 个运行值和 3 个端点各查 B、R 两次，不能按 12 台计。泛 online 也不当成定时或不受限供应。
- 窗口 {cnt['window']:,} 行，对照 {cnt['contrast']} 行，信息不足 {cnt['incomplete']} 行，参考 {cnt['reference']} 行，代理 {cnt['proxy']} 行。每个有向差以原始两窗结果相减，{num_pairs} 个去重对照没有动作记录，反向不新增样本。
- 整机按 P 的 B 题、P 的 R 题和 K 的 B 题分别回查直接、分项和同机路径。三路径各自的 824 个适用问题都不能完成正式整机验证。GPU 侧另以 ML.ENERGY V3 的 415 个历史非自配对审查，六层共用父键，冻结历史确认已被查看。GPU 扫描改变并发上限，固定部署改变外部到达率的实验、定时在线和离线批量的验证分母均空。
- NO_JOINT_EVIDENCE 表示{CROSS}。未取得可一一对应的全路 N、实装全卡 G、封装 C、任务策略与相同计量范围。更无法证明训练与验证时来源族、主机、会话、共享基准、原始窗口以及两侧父键同时隔离。不同来源不得用模型名拼接。整机预测误差、动作时延和保证值保持缺失。
- coverage.csv 区分总量、适用、命中、支持、正式、独立验证。分项命中仅指该用途可算；GPU 命中指离线两端有结果，支持还要求 B3 邻域；O5N 分别表示交集非空和过覆盖阈值。其余明细是对应总计的切片，不能跨行求和。

## 秒级证据

逐窗核对 11,184 个上游窗的主机、部署、通道、来源族和资格。O5N 在 7 台主机的 UTC 日内，将原半开有效区间分别与 60 s 和 900 s 窗相交。两种尺度覆盖同一日，不能相加。从 {len(meters):,} 窗中，NG 有 {ng:,} 个达到 95%，NGC 有 {ngc} 个。NGC 有效的 {len(comparable)} 窗中按同掩码重算 B=C+R，与单独 NG 的 B 差绝对值最大 {abs(gap['B_mask_gap_W']):.6f} W，见 {gap['window_id']}。差额不能从不同交集拼接。IPMI 输入边界、物理卡映射、时钟偏移和仪表内刷新均未通过独立证实。Sum 不与封装分项重复加入，O5P 的均值与 O5N 的时序不能按主机名合成同窗。

O5N 的原负差表按 60 s 不重叠窗仅计一次，NG 与 NGC 各为 {neg[0]} 和 {neg[1]} 个 1 s 负均值。不能把整秒均值负数直接等同逐瞬时严格负时长。S02 论文没有可重建的物理掩码，保留原报均值。J3、S08 按共同有效区间的均值乘段长复核。J3 的 B 与 R 代理负均值段分别占 {sum(x['negative_B_bin_s'] for x in j3):.4f} 和 {sum(x['negative_R_bin_s'] for x in j3):.4f} s，S08 的 B 为 {sum(x['negative_B_bin_s'] for x in s08):.1f} s。T5KIM 合并序列有 21 窗，分段有效并不保证原始墙表时钟已核对。其余来源不按名义窗长补造有效时长。
"""


def build(out):
    out=Path(out)
    a=Inputs()
    rows,meters,n,other=audit_handoff(a)
    gpu=read(out/'results/gpu_pairs.csv')
    cov=coverage(rows,meters,n,gpu)
    joint=[dict(pair_id=g['pair_id'],ref_paper_row_id=g['ref_paper_row_id'],point_paper_row_id=g['point_paper_row_id'],
                gpu_family='ML.ENERGY V3',isolation_status='unknown',join_gap='NO_JOINT_EVIDENCE',
                direct_hits=0,split_hits=0,K_hits=0,formal=False)for g in gpu if g['level']=='L1']
    tables={'results/handoff_rows.csv':rows,'results/coverage.csv':cov,'audit/handoff_meter.csv':meters,
            'audit/handoff_extra.csv':other,'audit/handoff_gpu.csv':joint}
    cols=dictionary(tables)
    for path,table in tables.items():
        write(out/path,table)
    write(out/'audit/handoff_dictionary.csv',cols)
    write(out/'audit/handoff_sources.csv',a.sources)
    (out/'audit/handoff_findings.md').write_text(findings(rows,meters,other,n),encoding='utf-8',newline='\n')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',required=True,type=Path)
    build(parser.parse_args().output)
