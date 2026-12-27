"""Live black-box invalid, changed-value, provenance, deployment, duration and path tests."""
from base import *
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
import tempfile,shutil
def req(n):return read(E/('plans/requests/'+n+'.json'))
def meter(hosts=1,domain='package'):
    proof=dict(source='研究用虚构电表，非现场数据',assets=['srv'+str(i)for i in range(hosts)],all_inlets=True,all_cards=True,
        exclusive=True,time_aligned=True,same_state=True,meter_reset_absent=True,physical_meter=True,counter_domain=domain,
        node_boundary='ac_inlet',quantity='active_energy')
    e=dict(op='energy',hosts=hosts,N=[3125*hosts,'Wh',0,3600],G=[2470*hosts*3600,'J',0,3600])
    if domain:e.update(C=[hosts*(240 if domain=='package'else 230),'Wh',0,3600],C_domain=domain)
    return dict(op='meter_check',proof=proof,energy=e)
def group(m,biz='LoRA',jobs=1):
    x=req('two_LoRA_jobs'if biz=='LoRA'else'sd10');x['hosts']=jobs*m;x['deployment']['job_nodes']=m;x['duration_s']=1805
    return x
def listing(m,prefix='A',name='Job',biz='LoRA'):
    a=req(biz)['rows'][0]
    return [dict(a,host=prefix+str(i),job=name,job_nodes=m)for i in range(m)]
def setup():
    tests=[]
    def put(name,q,status,why,ex=False):
        tests.append((name,deepcopy(q),status,why,ex))
    for n,q in [('ac_full',meter()),('ac_proxy',meter(domain='RAPL_top0+2_proxy')),('ac_group',meter(3)),('ac_B',meter(domain=None))]:
        put(n,q,'partial'if n=='ac_B'else'ok','声明全路，完整域、代理域和缺 CPU 分开',True)
    q=meter();q['energy']['N'][0]=2100
    put('negative',q,'ok','有符号差保留且不得审批',True)
    q=meter();q['energy']['N']=[D('3.2521'),'kWh',100,3700];q['energy']['G'][2:]=[100,3700];q['energy']['C'][2:]=[100,3700]
    put('ac_alt',q,'ok','同窗改电量及单位')
    for k,v in [('quantity','power'),('quantity','apparent'),('node_boundary','bmc'),('node_boundary','upstream'),
            ('node_boundary','dc_output'),('node_boundary','shared_unsplit'),('all_cards',False),('time_aligned',1),('exclusive',False),
            ('same_state',False),('meter_reset_absent',False),('physical_meter',False),('efficiency',.91),('counter_domain','RAPL_top0+2_proxy'),('assets',['a','a'])]:
        q=meter();q['proof'][k]=v;put('bad_'+k+'_'+str(len(tests)),q,'reject','边界或域不合，禁止差额')
    for key in ['node_boundary','quantity']:
        q=meter();q['proof'].pop(key);put('missing_'+key,q,'reject','无标签不得默认交流',key=='quantity')
    for key,value in [('C',[200,'W',0,3600]),('G',None),('N',None),('efficiency',.95),('G',[2400,'Wh',2,3602])]:
        q=meter();q['energy'][key]=value;put('bad_power_'+str(len(tests)),q,'reject','禁止同名异量或异窗')
    put('dc',dict(op='dc',cards_W=[600,620,630,620],C_W=240,other_dc_W=290,efficiency=.96),'ok','3000 W 直流等效与 125 W 损耗',True)
    put('sum_double',dict(op='sum',cards_W=[600],B_W=420,C_W=110),'reject','B 含 CPU')
    q=req('case10')
    for n in (9,10,11):
        q['request']['hosts']=n
        for margin in (0,40):
            q['reserve_W']=margin
            q['trials']=['min_10','min_20','min_same','redundant_same','redundant_outside']+[
             dict(family=f,other_dc_W=u,count12=a,count54=a*2,equal_share=True) for f in ['Delta','Delta_nominal','HPE']for a,u in [(1,150),(2,150),(1,175),(2,D('362.218098650908'))]]
            put(f'rails_{n}_{margin}',q,'partial','五个原 ID 与十二个动态条件，域外保留空值',n==10)
    for k,v in [('other_dc_W',-1),('family','UNKNOWN'),('input_V',120),('equal_share',False),('count54',3)]:
        q=req('min_10');a=dict(family='HPE',other_dc_W=120,count12=1,count54=2,equal_share=True);a[k]=v
        q['trials']=[a];put('rail_reject_'+k,q,'reject','不可迁移工况')
    for k in ('decreasing','unjustified','single_point','overlap','bad_eta','no_sharing'):
        q=req('board_complete');b=q['rails'][0]
        if k=='decreasing':b['curve'].reverse()
        if k=='unjustified':b['curve'][1][0]=700
        if k=='single_point':b['curve']=b['curve'][:1]
        if k=='overlap':q['rails'][1]['load_keys'].append('G')
        if k=='bad_eta':b['curve'][0][1]=0
        if k=='no_sharing':b['equal_share']=False
        put('component_'+k,q,'reject','额定或分路定义无效',k=='unjustified')
    for a in [True,False]:
        q=req('board_complete');q['rails'][0]['curve'][0][0]=330 if a else 350
        put('components_'+str(a),q,'ok'if a else'partial','插值或部分可算',not a)
    for typ in ('ok','dc_mismatch','ac_mismatch','partial_proof','different_feed'):
        q=req('board_complete')
        for row,dc in zip(q['rails'],(54,12)):row.update(input_V=230,curve_input_V=230,rail_V=dc,curve_rail_V=dc)
        if typ=='dc_mismatch':q['rails'][0]['curve_rail_V']=12
        if typ=='ac_mismatch':q['rails'][0]['curve_input_V']=120
        if typ=='partial_proof':q['rails'][1].pop('curve_input_V')
        if typ=='different_feed':q['rails'][1].update(input_V=120,curve_input_V=120)
        put('voltage_'+typ,q,'ok' if typ=='ok'else'reject','逐支路额定电压与曲线条件一致，缺一拒绝',typ=='ok')
    for biz in ('LoRA','SD'):
        for n in ([2,4,8,16]if biz=='LoRA'else [1,2,4,8,16]):
            for cnt in [1,2]:
                put('batch_'+biz+'_'+str(n)+'x'+str(cnt),group(n,biz,cnt),'partial','整批分档+'+str(cnt)+'个独立作业',biz=='LoRA'and n in (2,4,8))
    for n in [2,4,8,16]:
        for cnt in (1,2):
            v=list(itertools.chain(*(listing(n,'rack'+str(j)+'_','work'+str(j)) for j in range(cnt))))
            put(f'rows_{n}x{cnt}',dict(mode='S01',rows=v,duration_s=D('711.25'),origin_s=D('172501.75')),'partial','逐机计划与多个独立作业',n==8 and cnt==2)
    for key in ['LoRA_one_named','LoRA_staggered','mixed_real','transition','midnight_real','SD','four_spread','LoRA']:
        put('inherited_'+key,req(key),'partial','原始账本和未知区间不能补齐',key in ('LoRA_staggered','transition','SD'))
    q=dict(mode='S01',duration_s=1450,origin_s=86399,rows=listing(2,'a','alpha')+listing(8,'b','beta')+listing(4,'c','gamma')+listing(1,'d','LoRA_fake','SD'))
    put('mixed',q,'partial','混合计划只提示双机及八机，跨日按在运秒积分',True)
    migrated=[dict(x,start_s=86200,end_s=86600)for x in listing(2,'old','swap')]+[dict(x,start_s=86600,end_s=87200)for x in listing(2,'new','swap')]
    put('migration',dict(mode='S01',duration_s=1000,origin_s=86200,rows=migrated),'partial','同一双机跨日换机，四个物理编号不按四机识别',True)
    q=group(2);q['hosts']=3;put('invalid_group',q,'reject','不完整部署块')
    q=group(8);q.pop('duration_s');put('snapshot',q,'partial','时长缺失的真实档')
    q=group(2);q.pop('duration_s');q['workload']=req('work_rate')['workload']
    put('rate_block',q,'partial','外填速率也不能升级正常时长或电量',True)
    q=req('midnight_900')
    for x in q['rows']:x['job']='LoRA'
    put('synthetic_name',q,'ok','合成任务的名称不是历史分项凭证')
    q=req('SD');q['rows'][0]['job']='LoRA';put('SD_named_LoRA',q,'partial','名称不能触发')
    put('manual_portfolio',req('mixed_budget'),'ok','只有描述字符串的手工假设不匹配')
    for idx,s in enumerate(['{','null','[]','{"op":"sum","cards_W":[1],"B_W":1,"B_W":1}','{"op":"sum","cards_W":[Infinity],"B_W":1}']):
        put('malformed_'+str(idx),s,'reject','非法请求，单一拒绝对象')
    return tests
def validate(item):
    name,q,status,why,sample=item
    v,r=cli(q);error=''
    try:
        assert v['status']==status,(v['status'],v.get('reasons'),v.get('missing'))
        assert not v.get('approved')and not v.get('independently_verified')
        if status=='reject':
            assert not v.get('values') and not v.get('scenario_kW') and v.get('psu_loss_included') is not True
        elif q.get('op')=='meter_check':
            w=v['values'];assert v['psu_loss_included']is True
            n=q['energy']['hosts']
            if name=='negative':assert v['negative'] and w['mean_B_W']==-370 and w['mean_R_W']==-610 and v['notes']
            elif name=='ac_alt':assert close(w['mean_R_W'],542.1)
            else:
                assert w['mean_B_W']==n*655
                if name=='ac_B':assert set(w)=={'mean_B_W'}
                elif name=='ac_proxy':assert w['mean_R_proxy_W']==425 and 'mean_R_W'not in w
                else:assert w['mean_R_W']==415*n and 'mean_R_proxy_W'not in w
            if n>1:assert w['host_R_W']is None
        elif name=='dc':assert v['scope']=='synthetic_only'and v['values']==dict(N_W=3125,loss_W=125,R_W=415)
        elif name.startswith('rails_'):
            assert v['full_kW']is v['validated_kW']is None
            n=q['request']['hosts'];margin=q['reserve_W'];assert len(v['trial_cases'])==len(q['trials'])
            for elem,t in zip(q['trials'],v['trial_cases'],strict=True):
                if type(elem)is str:
                    x=countmap(get('psu.csv'),'case')[elem];p=float(x['input_W'])if x['input_W']else None
                else:
                    x,=[x for x in rows(at('results/capacity_grid.csv'))if x['model']==elem['family']and int(x['count12'])==elem['count12']
                       and D(x['U_W'])==elem['other_dc_W']and int(x['hosts'])==n and int(x['allowance_ac_W'])==margin]
                    p=float(x['input_W'])if x['input_W']else None
                if p is not None:
                    assert close(t['scenario_kW'],p*n/1000)and close(t['scenario_kWh'],p*n/4000)
                    assert t['within_budget']==((p+margin)*n<=30000)and t['max_independent_jobs']==math.floor(30000/(p+margin))
                else:
                    assert t['missing']and t['scenario_kW']is t['within_budget']is None and t['conversion']['covered_AC_W']>0
                a=D('30000')/n-D('2711.1915450016315')-margin
                assert t['executable_R_W']==(format(a.quantize(D('.01'),rounding=ROUND_FLOOR),'f')if a>=0 else None)
        elif name=='voltage_ok':
            assert v['scenario_kW'] is not None and '一致'in v['measurement']['voltage_check']
        elif name.startswith('components_'):
            assert v['full_kW']is None and (v['scenario_kW']is not None)==(name=='components_True')
            if name.endswith('False'):assert v['conversion']['covered_AC_W']>0 and v['scenario_kWh']is None
        else:
            warnings=v.get('history_warnings',[]);expected=[]
            if name.startswith(('batch_LoRA','rows_')):
                tail=name.split('_')[-1];n,k=map(int,tail.split('x'))
                if n in (2,8):expected=[n]*(1 if name.startswith('batch')else k)
                if name.startswith('batch')and expected:assert warnings[0]['job_count']==k
            elif name=='mixed':expected=[2,8]
            elif name=='snapshot':expected=[8]
            elif name in ('inherited_LoRA_one_named','inherited_LoRA_staggered','inherited_mixed_real','inherited_transition','inherited_LoRA','migration','rate_block'):expected=[2]
            assert sorted(w['job_nodes']for w in warnings)==expected
            for w in warnings:
                assert w['code']=='NO_COMPLETED_RUN'and w['runs']=={2:5,8:6}[w['job_nodes']]and w['completed']==0 and w['affected']and '取消'in w['message']
            if name.startswith('inherited_'):
                o=read(E/('plans/responses/'+name.removeprefix('inherited_')+'.json'))
                assert v['original']==o['original']
            if name=='rate_block':assert v.get('workload_trial')is None and v.get('known_kWh')is None
            if name=='snapshot':assert v['known_kWh']is None
            if name=='migration':
                assert {x['host']for x in v['original']['ledger']}=={'old0','old1','new0','new1'}
                assert close(v['known_kWh'],2*2627.1353738450402*1000/3600000) and len(warnings)==1
            if name=='mixed':assert sorted(x['job_id']for x in warnings)==['alpha','beta']
            if q.get('mode')=='S01':
                assert v['full_kW']is v['full_kWh']is v['validated_kW']is v['validated_kWh']is None
                seg=set();ref=0
                for s in v['original']['ledger']:
                    tup=(s['host'],s['start_s'],s['end_s']);assert tup not in seg;seg.add(tup)
                    if s['known_kW']is not None and s['start_s']is not None:
                        ref+=s['known_kW']*(s['end_s']-s['start_s'])/3600
                        assert s['parts_W']['R_proxy'] is None
                        assert close(s['known_kW']*1000,s['parts_W']['G']+s['parts_W']['C_proxy'])
                if v['known_kWh']is not None:assert close(ref,v['known_kWh'])
            if name.startswith('batch'):
                d=q['deployment'];key=f"{d['business']}-{d['job_nodes']:02}"
                base=float(countmap(get('known_groups.csv'),'configuration')[key]['frozen_W'])
                assert close(q['hosts']*base*1805/3600000,v['known_kWh'])and v['full_kWh']is None
                assert v['psu_loss_included']is False
    except Exception as e:
        import traceback
        error=type(e).__name__+' line '+str(traceback.extract_tb(e.__traceback__)[-1].lineno)+' '+str(e)[:220]
    return dict(test=name,expect=status,got=v['status'],reason=why,warning_nodes='|'.join(str(x['job_nodes'])for x in v.get('history_warnings',[])),
        applied=True if sample else False,result='FAIL'if error else 'PASS',error=error),r,sample
def environ():
    out=[]
    q=req('SD');deps=[x for x in rows(B/'audit/inputs.csv')if x['stage']=='fixed'and (x['path'].endswith('.py')or x['path'].endswith('registry/parameters.csv')or x['path'].endswith('registry/applicability.csv'))]
    assert len(deps)==6
    with tempfile.TemporaryDirectory(prefix='check6_')as t:
        root=Path(t);w=root/'different cwd';w.mkdir();file=w/'示例 请求.json';file.write_text(encode(q),'utf8')
        def check(test,expected,code,path,reqfile=None):
            v,r=cli(q,fixed=path,where=w,path=reqfile,code=code)
            assert v['status']==expected,(test,v)
            if expected=='reject':assert 'SHA256'in v['reasons'][0]
            out.append(dict(test=test,**r))
        check('wrong_cwd_path','partial',0,F,file)
        check('foreign_stdin','partial',0,F)
        check('missing_request','input_or_runtime_error',2,F,w/'absent.json')
        check('empty_override','input_or_runtime_error',2,w)
        check('no_directory','input_or_runtime_error',2,root/'absent')
        for i,r in enumerate(deps):
            p=root/'mirror'/r['path'];p.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(F/r['path'],p)
        check('valid_isolated','partial',0,root/'mirror')
        for r in deps:
            x=root/'mirror'/r['path'];data=x.read_bytes()
            x.write_bytes(data+b'\n')
            check('mismatch_'+x.name,'reject',0,root/'mirror')
            x.write_bytes(data)
        for r in deps:
            x=root/'mirror'/r['path'];other=x.with_suffix(x.suffix+'.held')
            x.rename(other);check('missing_'+x.name,'input_or_runtime_error',2,root/'mirror');other.rename(x)
    return out
def main(name):
    folder='tests/'+name+'/'if name else 'tests/'
    with ThreadPoolExecutor(max_workers=4)as pool:res=list(pool.map(validate,setup()))
    write(folder+'challenges.csv',[v[0]for v in res]);save(folder+'challenges.json',[dict(test=x['test'],**t)for x,t,_ in res],True)
    failed=[v for v,_,_ in res if v['error']]
    print('challenge',len(res),len(failed),failed[:3],flush=True)
    env=environ();save(folder+'environment.json',env,True)
    assert not failed
    for row,log,sample in res:
        if sample:
            n=row['test']+'.json'
            text('examples/requests/'+n,log['stdin']);text('examples/responses/'+n,log['stdout'])
    save(folder+'extended.json',dict(result='PASS',live_cases=len(res),environment_cases=len(env),example_pairs=sum(s for _,_,s in res),
        program={p.name:sha(p)for p in sorted((B/'prototype').glob('*.py'))}),True)
    print('environment',len(env))
if __name__=='__main__':main(sys.argv[1]if len(sys.argv)>1 else '')

