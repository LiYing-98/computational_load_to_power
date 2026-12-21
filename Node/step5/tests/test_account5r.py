"""Node Step5 B2/B3 revision. Isolated arithmetic and offline synthetic experiments."""
import csv
import datetime
import io
import json
import math
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'src'),str(ROOT/'tests')]
from test_ledger import fixture_ratio,fixture_log
from common5 import out,save,sha
from ledger5 import account,scale
from lookup import ask
from measurement_plan.analyze import evaluate

DEST='revision/tests/account/'


def clean(x):
    if isinstance(x,dict):
        return {k:clean(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)):
        return [clean(v) for v in x]
    if isinstance(x,float) and not math.isfinite(x):
        return {'invalid_float':str(x)}
    return x


def dump(v):
    return json.dumps(clean(v),ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(',',':'))


def request(d):
    return dict(use_mode='P',target='N',to_state='S2',gpu_or_platform='synthetic',
                installed_gpus=4,active_gpus=d.get('active',2),boundary='AC_input',
                allow_scenario=True,components=d)


def api_result(scope='active'):
    d=fixture_ratio(scope=scope)
    for part in (d,d['numerator'],d['denominator']):
        part['ratio_contract']='step8_exp_1_2'
    d['api']=dict(prediction_key='synthetic/frozen_format',candidate_id='B3_extra_trees',
                  gpu_count=len(d['numerator']['gpu_ids']),regime='variable_load',relative_request_load=.6,
                  predicted_power_ratio=.8,predicted_power_W=400,support_status='observed_neighbourhood')
    return d


def when(t):
    return datetime.datetime.fromtimestamp(1700000000+t,datetime.timezone.utc).isoformat()


def action_data(kind):
    data=fixture_log()
    w={z['window_id']:z for z in data['windows']}
    logs={z['window_id']:z for z in data['measurement_log']}
    p=data['pairs'][0]
    p.update(contrast=kind,pair_id='action')
    if kind=='stop':
        return data
    if kind=='shift':
        p.update(from_rate='1',to_rate='2')
        w['drain'].update(phase='shift')
        w['post'].update(expected_state='S2',plan_req_s='2')
        logs['post'].update(request_count='4',completion_count='4',new_accepts='4',overlaps_call='True')
        markers=[('change_level',6),('level_stable',7)]
    else:
        p.update(to_window='post0',transition_ids='eject recovery',shared_baseline_id='post0')
        markers=[('begin_unload',9),('engine_unloaded',10),('background_restored',11)]
        if kind=='close':
            p.update(from_window='post')
            w['drain']['action_id']='prior'
        else:
            p.update(transition_ids='drain post eject recovery')
            w['post']['action_id']='z'
            markers=[('stop_send',6),('last_completion',6.9),('empty_ready',7),*markers]
        for i,key,phase in ((9,'eject','unload'),(10,'recovery','restore')):
            data['windows'].append(dict(w['drain'],window_id=key,phase=phase,action_id='z',
                                        start_utc=when(i),end_utc=when(i+1)))
        w['post0'].update(action_id='z',deployment_id='',service_mode='bare',start_utc=when(11),end_utc=when(13))
        logs['post0'].update(deployment_id='',utc_time=when(11),end_utc=when(13))
        for row in list(data['readings']):
            if row['utc_time']==when(11):
                data['readings'].extend(dict(row,utc_time=when(t)) for t in (12,13))
    original=data['milestones'][0]
    data['milestones']=[dict(original,milestone=k,utc_time=when(t),from_window=p['from_window'],
                             to_window=p['to_window']) for k,t in markers]
    return data


class Revision(unittest.TestCase):
    def setUp(self):
        self.baseline=sha('parameters/registry.json')

    def tearDown(self):
        self.assertEqual(self.baseline,sha('parameters/registry.json'))

    def record(self,rows,name,case,expected,actual):
        same=all(k in actual and (math.isclose(v,actual[k],rel_tol=0,abs_tol=1e-9)
                    if type(v) in (int,float) and type(actual[k]) in (int,float)
                    else v==actual[k] and type(v)==type(actual[k])) for k,v in expected.items())
        rows.append(dict(test=name,synthetic=True,inputs=dump(case),expected=dump(expected),actual=dump(actual),
                         reason=actual.get('reason',''),passed=same))
        with self.subTest(test=name):
            self.assertTrue(same,(name,expected,actual))

    def test_gpu_and_paths(self):
        rows=[]
        def check(name,d,n=None,top=None):
            q=request(d)
            q.update(top or {})
            direct=account(d,request=q)
            answer,=ask(q)
            coded,=ask(dict(q,components=json.dumps(d,ensure_ascii=False)))
            expected=dict(accepted=n is not None,Nt=n,value_W=n,formal=False,can_plan=False,
                          encoded_same=True)
            if n is not None:
                expected.update(status='条件情景')
            actual=dict(accepted=direct['accepted'],Nt=direct['Nt'],value_W=answer['value_W'],
                        status=answer['status'],formal=answer['formal'],can_plan=answer['can_plan'],
                        encoded_same=coded==answer,reason=answer['reason'],direct=direct)
            if n is None:
                self.assertTrue(answer['reason'])
            self.record(rows,name,q,expected,actual)

        save(DEST+'ratio.json',request(fixture_ratio('active')))
        for k,whole,live in [(2,1360,1430),(.8,760,830)]:
            check('全卡 × '+str(k),fixture_ratio('all',k),whole)
            check('参与组 × '+str(k),fixture_ratio('active',k),live)
        check('全部四卡参与的全卡比值',fixture_ratio('all',2,all_active=True),1360)
        check('全部四卡参与的参与组比值',fixture_ratio('active',2,all_active=True),1360)
        s=fixture_ratio()
        for name,extra in [('全卡重复闲卡',[30,40]),('全卡另传空数组',[]),('负数闲卡',[-1,20]),
                           ('非数字闲卡',['bad',20]),('漏卡',[10])]:
            check(name,dict(s,inactive_W=extra))
        check('布尔匹配无元数据',dict(installed=4,active=2,Bt=360,ratio=2,ratio_matched=True,
                                      reference_W=500,same_boundary=True))
        for field in ('ratio_scope','ratio_contract','ratio_definition','numerator','denominator',
                      'reference_W','window_id','reference_reading_key','active_gpu_ids','physical_gpu_ids'):
            check('遗漏 '+field,{k:v for k,v in s.items() if k!=field})
        a=fixture_ratio('active')
        for title,delta in [
            ('漏报一闲卡',dict(inactive_W=[30])), ('重复物理卡',dict(physical_gpu_ids=['g0','g0','g2','g3'])),
            ('负闲卡',dict(inactive_W=[-1,40])),('非数字',dict(inactive_W=[20,'x'])),
            ('布尔输入',dict(inactive_W=[30,True])),('无穷输入',dict(inactive_W=[30,float('inf')])),
            ('重复闲卡',dict(inactive_gpu_ids=['g2','g2'])),('占用卡充闲卡',dict(inactive_gpu_ids=['g1','g2'])),
            ('重复参与卡别名',dict(active_gpu_ids=[1,'01'])),('未参与卡跨主机',dict(inactive_host_id='else')),
            ('未参与卡跨时段',dict(inactive_window_id='else')),('方向反了',dict(ratio_definition='ref/point')),
            ('混加绝对功率',dict(Gt=200)),('比值为负',dict(ratio=-.1)),('无效锚点',dict(reference_W=0)),
            ('重复全卡',dict(G_all_W=500)),('相反边界',dict(boundary='DC_input')),
            ('目标和基准边界冲突',dict(reference_boundary='DC_input')),
            ('分项边界冲突',dict(B_boundary='DC_input')),('重复基载',dict(shared_B_W=100)),
            ('柜级代替台',dict(unit='W/柜')),('重复倍率',dict(instances=2))]:
            check(title,dict(a,**delta))
        for key in ('numerator','denominator'):
            for field,wrong in [('ratio_contract','other'),('ratio_scope','all'),('host_id','other'),
                                ('window_id','other'),('deployment_id','other'),('duration_s',0),
                                ('statistic','instant'),('gpu_ids',['g3','g1']),('unit','kW')]:
                check(key+' 冲突 '+field,dict(a,**{key:dict(a[key],**{field:wrong})}))
        for delta in [dict(measured=False),dict(W=501),dict(reading_key='other')]:
            check('锚点冲突 '+str(delta),dict(a,denominator=dict(a['denominator'],**delta)))
        for delta in [dict(host_id='other'),dict(time_scale_s=15),dict(boundary='DC_input')]:
            check('顶层冲突 '+str(delta),a,top=delta)
        x=api_result()
        check('冻结接口格式的合成输出',x,830)
        for delta in [dict(relative_request_load=0),dict(relative_request_load=1),
                      dict(support_status='outside_study_load_definition'),dict(gpu_count=4),
                      dict(regime='backlogged_reference'),dict(predicted_power_W=401)]:
            check('不符合冻结契约 '+str(delta),dict(x,api=dict(x['api'],**delta)))
        w=api_result()
        w.update(ratio=1)
        w['api'].update(regime='backlogged_reference',relative_request_load=1,
                        predicted_power_ratio=1,predicted_power_W=500,support_status='defined_reference_anchor')
        check('冻结参考点定义',w,930)
        check('不能把实测参考借给预测目标',dict(w,ratio=2))
        base=dict(Gt=800,installed=4,active=2,same_boundary=True)
        for i,p in enumerate([dict(Bt=750),dict(Ct=210,Rt=540),dict(Nb=900,Gb=200,dB=50),
                              dict(Nb=900,Gb=200,Cb=180,dC=30,dR=20)]):
            check('四条完整路径 '+str(i+1),dict(base,**p),1550)
        for p in [dict(Bt=750,Ct=210,Rt=540),dict(Nb=900,Gb=200,Bb=700,dB=50),
                  dict(Nb=900,Gb=200,dB=50,dC=30,dR=20),dict(Gt=float('nan'),Bt=750)]:
            check('路径冲突或无效功率 '+str(p),dict(base,**p))
        out(DEST+'gpu.csv',rows)

    def test_quantities(self):
        rows=[]
        for data,n,e in [
            (dict(nodes=1000,fleet=100,power_each=500),None,None),
            (dict(count=100,active_nodes=101,power_each=500),None,None),
            (dict(nodes=90,active_nodes=40,power_each=500),None,None),
            (dict(nodes=20,power_each=500,count_unit='rack'),None,None),
            (dict(racks=2,nodes=8,power_W_per_rack=1000),None,None),
            (dict(count=2,racks=3,power_W_per_rack=1000),None,None),
            (dict(nodes=100,instances=2,shared_B_W=500,power_each=500),None,None),
            (dict(nodes=100,instances=2,shared_B_W=500,hours=2),50,.1),
            (dict(fleet=100,active_nodes=40,services_each=2,shared_B_W=500,hours=2),20,.04),
            (dict(racks=2,nodes_per_rack=8,power_W_per_rack=30000,hours=2),60,.12),
            (dict(nodes=100,power_each=1e308),None,None),
            (dict(nodes=100,power_each=1e5,hours=1e308),None,None)]:
            self.record(rows,'规模核算',data,dict(subtotal_kW=n,energy_MWh=e,accepted=n is not None),scale(data))
        for delta in [dict(target=[]),dict(target=12),dict(hours=float('nan')),dict(count=True),
                      dict(nodes=1000,fleet=100),dict(active_nodes=101,count=100),dict(racks=2),
                      dict(components=[]),dict(components=dict(fixture_ratio(),ratio=float('inf')))]:
            q=dict(request(fixture_ratio()),**delta)
            answer,=ask(q)
            self.record(rows,'查询非法输入',q,dict(status='非法输入',value_W=None,total_kW=None),answer)
        q=dict(request(fixture_ratio()),fleet=100,active_nodes=40,hours=2)
        answer,=ask(q)
        self.record(rows,'部分开机情景',q,dict(status='条件情景',value_W=760,total_kW=30.4,energy_MWh=.0608),answer)
        out(DEST+'scaling.csv',rows)

    def test_action_chain(self):
        rows=[]
        def check(name,data,cuts=(20,9),energy=None,delay=None,R_event=True):
            result={entry['component']:entry for entry in evaluate(data)['pairs']}
            self.assertEqual(set(result),{'B','R'})
            predicted={}
            observed={}
            for component,cut in zip('BR',cuts,strict=True):
                good=energy is not None and cut is not None and (component=='B' or R_event)
                expected=dict(endpoint_comparable=cut is not None,observed_event=good,approved=False,
                              guaranteed_cut_W=None,delay_s=delay if good else None,
                              transition_Wh=energy/3600 if good else None)
                if not good:
                    expected.update(recovery_s=None,last_completion_s=None,B_transition_Wh=None,R_transition_Wh=None)
                    self.assertTrue(result[component]['reason'],name)
                else:
                    self.assertTrue(result[component]['B_transition_Wh'] is not None)
                    if component=='R':
                        self.assertTrue(result[component]['R_transition_Wh'] is not None)
                expected['cut'+component+'_W']=cut
                # Nulls in the absence of an endpoint can also be omitted by the importer.
                observed.update({component+'_'+k:v for k,v in result[component].items()})
                observed.setdefault(component+'_cut'+component+'_W',None)
                predicted.update({component+'_'+k:v for k,v in expected.items()})
            observed['reason']=' / '.join(result[k]['reason'] for k in 'BR')
            self.record(rows,name,data,predicted,observed)

        check('原生在线停发',fixture_log(),energy=1000,delay=1)
        check('同部署连续调档',action_data('shift'),energy=1000,delay=1)
        check('从就绪卸载至无驻留裸空闲',action_data('close'),(30,11),1820,2)
        check('运行停发、排空、就绪、卸载及恢复',action_data('unload'),(50,20),4740,5)
        for patch in (dict(phase='Load',deployment_id='else'),dict(phase='Load'),dict(phase='load'),
                      dict(deployment_id='else'),dict(service_mode='offline_batch'),dict(action_id='wrong'),
                      dict(session_id='other'),dict(host_id='other'),dict(block_id='other'),
                      dict(run_id='other'),dict(topology_id='other'),dict(policy='other'),
                      dict(mask_NG='wrong',mask_NGC='wrong'),dict(start_utc=when(6.1))):
            data=fixture_log()
            data['windows'][3].update(patch)
            check('过渡段冲突 '+str(patch),data)
        for patch in (dict(deployment_id='d2'),dict(run_id='else'),dict(block_id='else'),
                      dict(host_id='else'),dict(session_id='else'),dict(policy='else'),
                      dict(topology_id='else'),dict(service_mode='online_finite')):
            data=fixture_log()
            data['windows'][4].update(patch)
            # Even if the service log has the same updated key, the endpoints are not comparable.
            data['measurement_log'][3].update(patch)
            check('后端冲突 '+str(patch),data,(None,None))
        data=fixture_log()
        data['windows'][2].update(service_mode='offline_batch',batch='2',plan_req_s='')
        check('离线批量不可排空至在线就绪',data,(None,None))
        data=fixture_log()
        data['measurement_log'].append(dict(data['measurement_log'][2],window_id='drain'))
        check('排空段混入稳态记录',data)
        data=fixture_log()
        data['measurement_log'][3].update(event_source='other')
        check('后端服务证据来源冲突',data,(None,None))
        data=fixture_log()
        data['measurement_log'][3].update(in_flight='1')
        check('在途未清空',data,(None,None))
        data=fixture_log()
        data['pairs'][0].update(from_window='post',to_window='run')
        check('时间顺序颠倒',data,(None,None))
        for patch in (dict(event_block='else'),dict(event_source='fake'),dict(transition_ids=''),
                      dict(transition_ids='drain drain'),dict(transition_ids='post'),dict(from_rate='9')):
            data=fixture_log()
            data['pairs'][0].update(patch)
            check('动作登记冲突 '+str(patch),data)
        for patch in (dict(event_source='unknown'),dict(event_source='other'),
                      dict(run_id='else'),dict(deployment_id='else'),dict(host_id='else'),
                      dict(quality_flag='error'),dict(utc_time=when(5.9)),dict(utc_time=when(7.2)),
                      dict(from_window='pre'),dict(to_window='pre0')):
            data=fixture_log()
            data['milestones'][1].update(patch)
            check('里程碑冲突 '+str(patch),data)
        data=fixture_log()
        for m in data['milestones']:
            m['event_source']='other'
        data['pairs'][0]['event_source']='other'
        check('全套动作来源与主机登记不符',data)
        data=fixture_log()
        data['milestones'].pop(1)
        check('缺最后完成标记',data)
        data=fixture_log()
        data['milestones'].append(dict(data['milestones'][0]))
        check('重复里程碑',data)
        data=fixture_log()
        data['channels'][-1].update(verified='False')
        check('全程缺一封装仅保留 B',data,(20,None),1000,1)
        for t,channel,case in [(5,'G-a','起点无效'),(8,'N-a','终点无效'),(7,'N-b','过渡无效'),
                               (5,'C-b','起点缺封装'),(7,'C-b','过渡缺封装')]:
            data=fixture_log()
            sample,=[r for r in data['readings'] if r['channel_id']==channel and r['utc_time']==when(t)]
            sample['quality_flag']='missing'
            if channel.startswith('C'):
                check(case,data,(20,9 if t==7 else None),1000,1,R_event=False)
            else:
                check(case,data,(20,9) if t==7 else (None,None))
        data=action_data('shift')
        data['milestones'].pop()
        check('调档缺稳定标记',data)
        data=action_data('shift')
        data['pairs'][0]['from_rate']='2'
        check('调档动作档位冲突',data)
        data=action_data('shift')
        data['windows'][4]['plan_req_s']='1'
        check('同档波动不作为调档',data,(None,None))
        for kind,cuts in [('close',(30,11)),('unload',(50,20))]:
            data=action_data(kind)
            data['windows'][5].update(action_id='other')
            check('裸空闲未回连 '+kind,data,cuts)
            data=action_data(kind)
            data['windows'][-1].update(phase='Load')
            check('恢复阶段错误 '+kind,data,cuts)
            data=action_data(kind)
            data['milestones'][-2].update(utc_time=when(8.5))
            check('卸载里程碑倒置 '+kind,data,cuts)
        data=action_data('unload')
        data['pairs'][0].update(transition_ids='drain eject recovery')
        check('停发至卸载漏记中间稳态',data,(50,20))
        out(DEST+'actions.csv',rows)

    def test_fixture_csv(self):
        # Round-trip via actual blank import templates, including optional empty fields.
        data=action_data('unload')
        for name,rows in data.items():
            with (ROOT/'measurement_plan'/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:
                fields=next(csv.reader(f))
            for row in rows:
                self.assertFalse(set(row)-set(fields))
            stream=io.StringIO(newline='')
            writer=csv.DictWriter(stream,fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
            stream.seek(0)
            data[name]=list(csv.DictReader(stream))
        for p in evaluate(data)['pairs']:
            self.assertTrue(p['observed_event'],p)
            self.assertAlmostEqual(p['transition_Wh'],4740/3600)
            self.assertFalse(p['approved'])


if __name__=='__main__':
    unittest.main()
