"""Independent black-box cases. Test both no-output and exported paths without importing the engine."""
from rvlib import *
import tempfile,copy
a=paths();o=a.out;examples=o/'examples';results=o/'results';testing=o/'tests';kit=a.kit/'cases'
factory=lambda k:load(kit/(k+'.json'))
def exact(raw):return json.loads(raw,parse_float=D)
def near(u,v):return u is not None and abs(D(u)-D(v))<D('1e-9')
def enc(d):return json.dumps(d,ensure_ascii=False,separators=(',',':'))
def sha256(b):return hashlib.sha256(b).hexdigest()
def ask(inp,extra=(),target=None):
    with tempfile.TemporaryDirectory()as cwd:
        p=subprocess.run([sys.executable,'-B',target or a.entry,'-',*extra],input=inp,capture_output=True,cwd=cwd,check=True,timeout=60)
        assert not p.stderr and not list(Path(cwd).iterdir())
    return p.stdout
log=[];statuses=[];gpu=[];sp=[];xshift=[]
def run(name,data,label,expected,verify,export=False,target=None):
    raw=data if isinstance(data,bytes)else enc(data).encode('utf8')
    answer=ask(raw,target=target); y=exact(answer);s=y['summary']
    match=True
    if export:
        with tempfile.TemporaryDirectory()as cwd:
            folder=Path(cwd)/'export'
            match=ask(raw,['--out',folder,'--case-id',name])==answer
            if expected!='reject':
                rr=rows(folder/'gpu_limits.csv')
                table={(r['job'],D(r['start_s'])):r for r in rr}
                for j in y['jobs']:
                    for seg in j['gpu_limit']['segments']:
                        line=table.pop((seg['job'],seg['start_s']))
                        for k in ('raw_card_W','used_card_W','raw_G_W','used_G_W','raw_job_G_W','used_job_G_W','raw_N_W','used_N_W','Cp_W'):
                            assert (line[k]=='' if seg[k]is None else near(seg[k],line[k])),(name,k)
                        assert line['case_id']==name
                        gpu.append(line)
                assert not table
                if name.startswith('shift_'):
                    rp=name.split('_')[-1]
                    for scale,file,metric,source in [('event','shift_events','N_W','event'),('q15','shift_windows','avg_W','fixed')]:
                        keys={(D(r['start_s']),D(r['end_s'])):D(r[metric])for r in rows(results/(file+'.csv')) if r['Rp_W']==rp and r.get('scale','event')==source}
                        for r in rows(folder/(scale+'.csv')):
                            l,h=D(r['start_s']),D(r['end_s']);pw=keys.pop((l,h))
                            assert near(pw,r['scenario_avg_W']) and (pw<=11500)==(r['within_budget']=='true')
                            xshift.append(dict(Rp_W=rp,scale=scale,start_s=l,end_s=h,reference_W=pw,engine_W=r['scenario_avg_W'],ok=True))
                        assert not keys
    try:
        ok=bool(y['status']==expected and match and not y['approved'] and not y['verified'] and verify(y,s))
    except (KeyError,ValueError,TypeError,IndexError,AssertionError)as error:ok=False;print(name,error)
    if not ok:print('unexpected',name,y.get('reason'),y['status'],str(s)[:230])
    statuses.append(dict(case_id=name,criterion=label,expected=expected,status=y['status'],passed=ok,with_export=export,byte_equal_if_export=match if export else None,warning_codes='|'.join(y.get('warning_codes',[])),rejection=y.get('reason',''),request_sha=sha256(raw),reply_sha=sha256(answer)))
    log.append(dict(case_id=name,request=raw.decode(),response=answer.decode()))
    if y['status']!='reject':
        g=y['jobs'][0]['gpu_limit']
        sp.append(dict(case_id=name,first_mode=g['mode'],first_source=g['source'],covered_s=g['covered_s'],above_s=g['exceeded_s'],capped_s=g['applied_s'],raw_first_kWh=g['raw_job_G_kWh'],used_first_kWh=g['used_job_G_kWh'],
           **{k:s[k]for k in ('known_node_s','scenario_node_s','unknown_scenario_node_s','G_kWh','known_covered_kWh','scenario_covered_kWh','scenario_plan_kWh','scenario_inventory_kWh','scenario_peak_W','scenario_q15_peak_W','within_per_host','within_event','within_q15','within_budget','margin_W')}))
    return y
def seg(y):return y['jobs'][0]['gpu_limit']['segments']
def lim(y):return y['jobs'][0]['gpu_limit']
def flags(y):return set(y['warning_codes'])
def rejected(y,s):return bool(y.get('reason'))and s=={}
def supply(x,model):x['jobs'][0]['scenario']=model;return x
for nm in ('G01','G03','G06','G13','joint_off','joint_check','joint_cap'):
    shutil.copyfile(kit/(nm+'.json'),examples/(nm+'.json'))
c=factory('G06');c['jobs'][0]['gpu_limit']['mode']='check'
dump(examples/'check600.json',c)
for nm in ['G01','G03','check600','G06']:
    x=load(examples/(nm+'.json'));is_cap=nm=='G06';ex=nm in ['check600','G06']
    expected='off'if nm=='G01'else 'cap' if is_cap else 'check'
    def valid(y,s):
        raw=D('604.0189936296537');c=D(600)if is_cap else raw;assert y['jobs'][0]['input']['job']=='A'
        return (lim(y)['mode']==expected and near(seg(y)[0]['used_card_W'],c) and near(s['scenario_peak_W'],8*c+2*(D('241.561901349092')+200))
            and near(s['G_kWh'],c/500) and s['within_budget']==is_cap and ('GPU_LIMIT_EXCEEDED'in flags(y))==ex and ('GPU_LIMIT_APPLIED'in flags(y))==is_cap
            and near(lim(y)['raw_job_G_kWh'],raw/500) and lim(y)['applied_s']==900*is_cap)
    run(nm,x,'双机逐卡乘八与预算','scenario',valid,True)
for mode in ('off','check','cap'):
    nm='joint_'+mode;verdict=None if mode=='cap' else False;pw=D('241.561901349092')+100+(2400 if mode=='cap'else D('2469.6296436525396'))
    def valid(y,s):
        b=s['budget_audit']['q15'];assert len(y['jobs'])==2
        return (all(s[k] is verdict for k in ['within_budget','within_per_host','within_per_host_total','within_event','within_q15','within_per_host_q15'])
             and all(s[k]is None for k in ['margin_W','scenario_plan_kWh','scenario_inventory_kWh','scenario_peak_W','scenario_avg_W','within_hour','within_rolling'])
             and s['unknown_scenario_node_s']==900 and near(s['scenario_covered_kWh'],pw/4000) and near(s['batch_lower_W'],pw)
             and y['jobs'][1]['gpu_limit']['segments'][0]['used_N_W']is None and bool(b['first_unknown']) and (bool(b['host_first_excess'])==(mode!='cap')))
    run(nm,factory(nm),'交叉约束与缺N部分覆盖','partial',valid,True)
blocks=rows(results/'cap_blocks.csv')
run('G13',factory('G13'),'第三块不被整窗低均值掩盖','scenario',lambda y,s:lim(y)['applied_s']==300 and len(seg(y))==3 and all(near(v[c],b[c])for v,b in zip(seg(y),blocks) for c in ('raw_card_W','used_card_W','raw_N_W','used_N_W'))and s['within_per_host']is False and s['within_per_host_q15']is True,True)
for rp in [200,220]:
    nm='shift_'+str(rp);q={v['scale']:v for v in rows(results/'shift_peaks.csv')if v['Rp_W']==str(rp)}
    run(nm,load(examples/(nm+'.json')),'独立事件与自然刻钟逐段对账','scenario',
      lambda y,s:near(s['scenario_peak_W'],q['event']['max_W'])and near(s['scenario_q15_peak_W'],q['fixed']['max_W'])and near(s['scenario_plan_kWh'],q['event']['plan_kWh'])and s['event_excess_s']==int(q['fixed']['event_over_s'])and s['within_q15']is True and s['scenario_inventory_kWh']is None,True)
for i,L in enumerate(('604.0189936296536','604.0189936296537','604.0189936296538')):
    raw=enc(factory('G06')).replace('"configured_W":600','"configured_W":'+L).encode()
    run('card_edge_'+str(i),raw,'限值与原单卡量相差正负1e-13或相等','scenario',lambda y,s:('GPU_LIMIT_APPLIED'in flags(y))==(i==0)and seg(y)[0]['exceeded']==(i==0))
for i,L in enumerate(('5683.1238026981839','5683.123802698184','5683.1238026981841')):
    raw=enc(factory('G06')).replace('"budget_W":5700','"budget_W":'+L).encode()
    run('budget_edge_'+str(i),raw,'批限等号与两侧不加容差','scenario',lambda y,s:s['within_event']==(i>0)and s['within_budget']==(i>0))
for idx,(first,last)in enumerate([(835.125,2100.5),(850,1000)]):
    x=factory('G13');x['start_s']=first;x['end_s']=last
    for v in x['jobs']+x['deployments']:v.update(start_s=first,end_s=last)
    x['jobs'][0]['age_s']=24550
    run('fallback_'+str(idx),x,'模板耗尽跨格与非对齐尾段','scenario',lambda y,s:near(y['jobs'][0]['template_fallback_s'],D(str(last-first-50)))and seg(y)[-1]['gpu_branch']=='fallback'and near(seg(y)[-1]['raw_G_W'],'2479.063364913213')and seg(y)[-1]['used_G_W']==2400 and s['n_q15']==(1-idx)and near(s['q15_tail_s'],last-first-900*(1-idx)),True)
x=factory('G06');x['deployments'][1]['start_s']=600
run('gap',x,'两台中一台缺映射600秒','partial',lambda y,s:s['missing_node_s']==s['partial_job_support_node_s']==600 and seg(y)[0]['raw_card_W']is None and lim(y)['covered_s']==300 and lim(y)['missing_s']==600 and near(lim(y)['used_job_G_kWh'],'.4')and s['within_budget']is None,True)
x=factory('G06');x['deployments']=[]
run('unassigned',x,'完全无部署不能返回零电量','partial',lambda y,s:lim(y)['used_job_G_kWh']is None and s['G_kWh']is None and s['within_event']is None,True)
x=factory('G06');x['jobs'][0].pop('scenario')
run('unknown_ac',x,'有效GPU限功不补N','partial',lambda y,s:s['scenario_plan_kWh']is None and s['G_kWh']==D('1.2')and s['within_per_host']is None,True)
x=factory('G06');x['jobs'][0]['gpu_limit'].update(enforced_W=630,tdp_W=570)
x['jobs'][0]['gpu_limit']['basis'].update(enforced_W='合成同域生效',tdp_W='仅作倒挂试算')
run('priority',x,'生效优先保留全部来源','scenario',lambda y,s:lim(y)['source']=='enforced_W'and 'GPU_LIMIT_DIFFER'in flags(y)and lim(y)['applied_s']==0 and y['jobs'][0]['input']==x['jobs'][0])
for i,v in enumerate([30,600]):
    x=factory('G06');x['jobs'][0]['gpu_limit']['configured_W']=v
    x['jobs'][0]['scenario']=dict(model='M2',basis='合成分路',cpu_domain='RAPL_top0+2_proxy',family='Delta',U_W=200,bridge_W=0,count12=1,count54=2,voltage_V=230,equal_split=True,other_ac_W=0)
    run('rails_'+str(v),x,'分路重新插值及截断后支路越界判空','scenario'if i else 'partial',lambda y,s:seg(y)[0]['raw_N_W']is not None and (seg(y)[0]['used_N_W']<seg(y)[0]['raw_N_W'] if i else seg(y)[0]['used_N_W']is None and 'OUT_OF_CURVE'in flags(y)and s['within_event']is None),True)
for idx,token in enumerate(['true','0','-1','"600"','NaN','600,"configured_W":605','600,"unit":"kW"','600,"host_caps":[500,600]','600,"board":"mixed"']):
    request=enc(factory('G06')).replace('"configured_W":600','"configured_W":'+token)
    run('invalid_'+str(idx),request.encode(),'错型、重复键、单位或异构输入','reject',rejected)
# Deliberately invalid *synthetic copies*, never edit runtime or frozen tables.
for tag,power in [('negative','-1'),('nonfinite','NaN')]:
    with tempfile.TemporaryDirectory()as scratch:
        temp=Path(scratch)
        for folder in ['parameters','prototype']:shutil.copytree(a.entry.parents[1]/folder,temp/folder)
        p=temp/'parameters/templates.csv';data=p.read_bytes();original=b'1915.1115999424392';assert data.count(original)==1
        p.write_bytes(data.replace(original,power.encode()))
        manifest=p.parent/'version.json';v=load(manifest);v['tables'][p.name]=sha(p);manifest.write_bytes(enc(v).encode())
        run('fixture_'+tag,factory('G13'),'临时独立故障夹具，非法原始块','reject',
            lambda y,s:rejected(y,s) and 'GPU_DATA_INVALID' in flags(y)
            and 'templates.csv' in y['reason'] and 'level_W4='+power in y['reason'],
            target=temp/'prototype/run.py')
save(results/'cap_scenarios.csv',sp);save(results/'cap_events.csv',gpu);save(results/'shift_engine_check.csv',xshift)
save(testing/'boundary.csv',statuses);dump(testing/'boundary_raw.json',log)
print('boundary',len(statuses),'ok',sum(t['passed']for t in statuses))
assert all(z['passed']for z in statuses)
