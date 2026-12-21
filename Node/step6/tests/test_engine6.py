"""Independent metamorphic and falsification checks; never read expected answers."""
import copy
from itertools import product
import json
import random
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from engine6 import solve, parse_and_solve


def sample():
    return dict(case_id='自定名',synthetic=True,op='node',state='S2',host_id='A',deployment_id='B',
                boundary='AC_input',installed_ids=['10','11','12'],active_gpu_ids=['11','12'],
                gpu=dict(host_id='A',deployment_id='B',gpu_ids=['12','11'],scope='active',
                         source='predicted',reference_W=625,regime='variable_load',rho=.4,k=.9,
                         support_status='observed_neighbourhood'),B_W=415,idle_W={'10':21.5})


def planned():
    return dict(op='node',state='S2',host_id='plan',deployment_id='deployment',
                boundary='AC_input',installed_ids=list('0123'),active_gpu_ids=list('0123'),
                scope='all',anchor=dict(method='artifact',level='L1',ref_id='P0010',rho=.5),
                B_W=500,count=100,hours=8760)


class Engine(unittest.TestCase):
    def evaluate(self,q,status):
        src=copy.deepcopy(q)
        y=solve(q)
        self.assertEqual(src,q)
        self.assertEqual(y['status'],status,(q,y))
        self.assertFalse(y['formal'])
        self.assertFalse(y['observed_event'])
        self.assertIsNone(y['guaranteed_cut_W'])
        self.assertIsNone(y['delay_s'])
        if status in ('partial','rejected'):
            self.assertIsNone(y['N_W'])
            self.assertTrue(y['reason'])
        if status=='rejected':
            self.assertTrue(all(value is None for k,value in y.items() if k.endswith(('_W','_kW','_MWh'))))
        return y

    def test_renaming_units_permutation(self):
        q=sample()
        first=self.evaluate(q,'scenario')
        self.assertEqual((first['G_W'],first['N_W']),(584,999))
        alt=sample()
        alt['gpu'].pop('reference_W')
        alt['gpu'].update(reference_kW=.625,gpu_ids=['11','12'])
        alt.pop('B_W')
        alt.pop('idle_W')
        alt.update(B_kW=.415,idle_kW={'10':.0215},case_id='arbitrary-tag',installed_ids=['12','11','10'])
        self.assertEqual(self.evaluate(alt,'scenario'),dict(first,case_id='arbitrary-tag'))
        bad=dict(q,host_id='wrong')
        req=[bad,q,alt,dict(q,request_formal=True)]
        self.assertEqual(list(map(solve,req)),list(reversed(list(map(solve,reversed(req))))))

    def test_decompositions(self):
        rng=random.Random(62026)
        for _ in range(320):
            baseline=rng.randrange(0,55)
            dc,dr=(rng.randint(-60,60)for i in range(2))
            g=rng.randint(0,4000)
            feasible=[c for c in range(baseline+1) if c+dc>=0 and baseline-c+dr>=0]
            q=dict(op='decompose',B0_W=baseline,G_W=g,dC_W=dc,dR_W=dr)
            y=self.evaluate(q,'scenario' if feasible else 'rejected')
            if feasible:
                self.assertEqual(y['N_W'],baseline+dc+dr+g)
                self.assertIsNone(y['C_W'])
                self.assertIsNone(y['R_W'])
            c0=rng.randrange(0,baseline+1)
            z=self.evaluate(dict(q,C0_W=c0),'scenario' if c0 in feasible else 'rejected')
            if c0 in feasible:
                self.assertEqual((z['C_W'],z['R_W']),(c0+dc,baseline-c0+dr))
        q=dict(op='decompose',B0_W=.3,dC_W=-.1,dR_W=-.2,G_W=18)
        self.assertEqual(self.evaluate(q,'scenario')['B_W'],0)
        self.evaluate(dict(q,dC_W=-.1000000001),'rejected')

    def test_multiservice_scale(self):
        rng=random.Random(62027)
        for _ in range(96):
            n=rng.randint(2,12)
            ids=[f'g{i}' for i in range(n)]
            split=rng.randrange(1,n)
            w1,w2,b=(rng.randint(10,3000) for j in range(3))
            groups=[dict(ids=ids[:split],W=w1),dict(ids=ids[split:],W=w2)]
            q=dict(op='scale',installed_ids=ids,groups=groups,B_W=b,n_on=3,n_all=4)
            z=self.evaluate(q,'scenario')
            self.assertEqual(z['N_W'],w1+w2+b)
            self.assertIsNone(z['fleet_kW'])
            self.assertEqual(self.evaluate(dict(q,groups=groups[::-1],other_W=35),'scenario')['fleet_kW'],
                             ((w1+w2+b)*3+35)/1000)
            self.evaluate(dict(q,groups=groups+[groups[0]]),'rejected')
        self.evaluate(dict(q,n_all=True),'rejected')
        self.evaluate(dict(q,groups=[dict(groups[0],host_id='x'),dict(groups[1],host_id='y')]),'rejected')
        mapped=dict(groups[0],scope='active',active_gpu_ids=groups[0]['ids'],installed_ids=ids[::-1])
        self.evaluate(dict(q,groups=[mapped,groups[1]]),'scenario')
        for key,value in [('scope','all'),('active_gpu_ids',groups[1]['ids']),('installed_ids',['other']),
                          ('eligible',False),('boundary','rack'),('G_group_W',w1+1),('can_plan',True)]:
            self.evaluate(dict(q,groups=[dict(mapped,**{key:value}),groups[1]]),'rejected')
        self.evaluate(dict(q,groups=[dict(ids=ids,W=w1+w2,scope='all',active_gpu_ids=ids[:1])]),'scenario')

    def test_ranges(self):
        rng=random.Random(62028)
        for _ in range(120):
            g=rng.randint(150,2000)
            b=rng.randint(300,600)
            k=rng.choice((.5,1,1.25))
            lo,hi=sorted(rng.sample(range(-250,250),2))
            q=dict(op='interval',N_ref_W=g+b,G_ref_W=g,k_all=k,dB_lo_W=lo,dB_hi_W=hi)
            u=self.evaluate(q,'scenario')
            self.assertEqual((u['N_lo_W'],u['N_hi_W']),(g*k+b+lo,g*k+b+hi))
            self.assertEqual((u['cut_lo_W'],u['cut_hi_W']),(g*(1-k)-hi,g*(1-k)-lo))
            self.evaluate(dict(q,dB_lo_W=hi,dB_hi_W=lo),'rejected')
        q=dict(op='interval',dG_W=-40,dG_source='declared comparison',dB_lo_W=0,dB_hi_W=40)
        self.assertEqual(self.evaluate(q,'partial')['direction'],'uncertain')
        q=sample()
        q.pop('B_W')
        z=self.evaluate(dict(q,B_lo_W=200,B_hi_W=400,G_lo_W=510,G_hi_W=650),'scenario')
        self.assertEqual((z['N_lo_W'],z['N_hi_W']),(784,984))
        self.assertNotIn('joint_lo_W',z)
        self.evaluate(dict(q,B_lo_W=201,B_hi_W=200),'rejected')

    def test_conflicts(self):
        q=sample()
        for k,v in [('host_id','unknown'),('deployment_id','mismatch'),('gpu_ids',['11','11']),
                    ('state','S1'),('scope','all'),('boundary','BMC_IPMI'),('gpu_count',3),
                    ('reference_W',False),('k',-1),('rho',1),('rho',0),('reference_W',float('inf'))]:
            self.evaluate(dict(q,gpu=dict(q['gpu'],**{k:v})),'rejected')
        for k,v in [('active_gpu_ids',['10','12']),('installed_ids',['11','12']),('idle_W',{'11':8}),
                    ('summary',dict(eligible=False)),('summary',dict(C_W=230,R_W=999)),
                    ('summary',dict(N_W=998)),('C_W',600),('boundary','rack'),('k',.91),
                    ('request_formal',True),('approval','revoked'),('formal',True),('approved',True),
                    ('info_mode','K'),('G_W',1000),('version','unknown'),('count',True),('count',-1)]:
            self.evaluate(dict(q,**{k:v}),'rejected')
        record={'evidence_id':'e1','status':'scenario'}
        self.evaluate(dict(q,evidence=[record]),'scenario')
        self.evaluate(dict(q,evidence=[record,record]),'rejected')
        self.evaluate(dict(q,evidence=[record],gpu=dict(q['gpu'],evidence=[record])),'rejected')
        self.evaluate(dict(q,summary={'evidence':[dict(record,host_id='other')]}),'rejected')
        self.evaluate(dict(q,evidence=[dict(record,status='revoked')]),'rejected')
        for flag in ('can_compute_B','can_delta_R','can_connect_gpu','authorized'):
            self.evaluate(dict(q,summary={flag:True}),'rejected')
        self.evaluate(dict(q,authorization='approved'),'rejected')
        self.evaluate(dict(q,reference_window_id='a',gpu=dict(q['gpu'],target_window_id='a')),'rejected')
        self.evaluate(dict(q,reference_window_id='a',gpu=dict(q['gpu'],target_window_id='b')),'scenario')
        self.evaluate(dict(q,summary={'R_W':300},gpu=dict(q['gpu'],C_W=200)),'rejected')
        self.evaluate(dict(q,summary={'R_W':215},gpu=dict(q['gpu'],C_W=200)),'scenario')
        self.evaluate(dict(q,summary={'R_NGC_W':300},gpu=dict(q['gpu'],C_W=200)),'rejected')
        self.evaluate(dict(q,summary={'k_hat':.91}),'rejected')
        self.evaluate(dict(q,summary={'k_hat':.9}),'scenario')
        self.evaluate(dict(q,plan_req_s=0),'rejected')
        self.evaluate(dict(q,plan_req_s=4,capacity_req_s=10,capacity_source='independent'),'scenario')
        self.evaluate(dict(q,plan_req_s=4,capacity_req_s=8,capacity_source='independent'),'rejected')
        self.evaluate(dict(q,version='v2',summary={'version':'v1'}),'rejected')
        self.evaluate(dict(q,window_id='w1',gpu=dict(q['gpu'],window_id='w2')),'rejected')
        self.evaluate(dict(q,gpu=dict(q['gpu'],measured_reference_power_W=625)),'rejected')

    def test_clock_and_support(self):
        q=sample()
        t=dict(start_s=1800000000,end_s=1800000000.1,duration_s=.1,coverage_NG=.95,valid_NG_s=.095)
        y=parse_and_solve(json.dumps(dict(q,**t)))
        self.assertEqual(y['status'],'scenario')
        self.assertEqual(self.evaluate(dict(q,**dict(t,valid_NG_s=.09501,coverage_NG=.9501)),'scenario')['G_W'],584)
        self.evaluate(dict(q,**dict(t,valid_NG_s=.09499999,coverage_NG=.9499999)),'rejected')
        self.evaluate(dict(q,**dict(t,valid_NG_s=.098)),'rejected')
        self.evaluate(dict(q,mask_N='A',mask_G='B'),'rejected')
        self.evaluate(dict(q,C_W=215,R_W=200,mask_NG='a',mask_NGC='b'),'rejected')
        self.evaluate(dict(q,eligible_B=True,eligible_R=False,valid_NGC_s=0,**t),'scenario')
        self.evaluate(dict(q,summary=dict(negative_s_NG=.001)),'rejected')

    def test_counters(self):
        q=sample()
        s=dict(opening=2,requests=1,accepted=1,rejected=0,completed=2,failed=1,closing=0,peak=3)
        self.evaluate(dict(q,service=s),'scenario')
        self.evaluate(dict(q,service=s,summary={'peak_in_flight':3,'request_count':1}),'scenario')
        for k,v in [('peak_in_flight',2),('request_count',0),('new_accepts',0),
                    ('queued',-1),('peak_queue',4),('in_flight',-1),('in_flight_peak',2)]:
            self.evaluate(dict(q,service=s,summary={k:v}),'rejected')
        self.evaluate(dict(q,service=dict(s,peak=2,decoding_peak=3)),'rejected')
        self.evaluate(dict(q,service=dict(s,N_W=100)),'rejected')
        self.evaluate(dict(q,service=dict(s,N_W=999,G_W=584,C_W=200),summary={'R_W':215}),'scenario')
        self.evaluate(dict(q,service=dict(s,C_W=200),summary={'R_W':300}),'rejected')
        self.evaluate(dict(op='node',state='S1',queue_empty=False),'rejected')
        self.evaluate(dict(op='node',state='S1',in_flight=2),'rejected')
        self.evaluate(dict(op='node',state='S1',queue_empty=True,ready=True),'partial')
        self.evaluate(dict(op='bias',count=1,hours=2,from_error_W=10,to_error_W=5,
                           persistent_error_W=30,service=dict(s,revoked=True)),'rejected')
        for k,v in [('opening',0),('requests',2),('accepted',2),('rejected',1),('completed',3),
                    ('closing',-1),('peak',4),('peak',1),('failed',True),('opening',2.5),('closing',1)]:
            self.evaluate(dict(q,service=dict(s,**{k:v})),'rejected')

    def test_missing_and_reversal(self):
        q=sample()
        no_host=sample()
        no_host.pop('host_id')
        partial=self.evaluate(no_host,'partial')
        self.assertEqual(partial['unmapped_group_W'],562.5)
        self.assertIsNone(partial['G_W'])
        self.assertEqual(self.evaluate(dict(q,B_W=None),'partial')['G_W'],584)
        self.assertEqual(self.evaluate(dict(q,idle_W={}),'partial')['G_group_W'],562.5)
        self.assertEqual(self.evaluate(dict(q,gpu=dict(q['gpu'],reference_W=None)),'partial')['k'],.9)
        self.evaluate(dict(q,gpu=dict(q['gpu'],support_status='missing')),'partial')
        self.evaluate(dict(q,gpu=dict(q['gpu'],source='measured')),'conditional')
        for a,b,value in [('S02_v2_G08','S02_v2_G04',76),('S02_v2_Q16','S02_v2_Q08',-21)]:
            z=self.evaluate(dict(op='endpoint',from_window=a,to_window=b),'diagnostic')
            rev=self.evaluate(dict(op='endpoint',from_window=b,to_window=a),'diagnostic')
            self.assertEqual(z['cut_W'],value)
            self.assertEqual(z['cut_W'],-rev['cut_W'])
            self.assertEqual(z['cutB_W']+z['cutG_W'],z['cut_W'])
            self.evaluate(dict(op='endpoint',from_window=a,to_window=b,version='v1'),'rejected')

    def test_conditional_K(self):
        meta=dict(host_id='A',deployment_id='B',policy='scheduler',boundary='AC_input',
                  version='v1',time_scale_s=60,N_ref_W=950,G_ref_W=500)
        c=dict(meta,start_s=0,end_s=60,parent_ids=['parent1'],reading_ids=['r'])
        q=dict(meta,op='interval',calibration=c,target_start_s=61,target_parent='parent2',
               target_reading='t',dB_lo_W=-10,dB_hi_W=60,k_all=.9,info_mode='K')
        z=self.evaluate(q,'scenario')
        self.assertEqual((z['N_lo_W'],z['N_hi_W']),(890,960))
        self.evaluate(dict(q,calibration=dict(c,host_id='B')),'rejected')
        self.evaluate(dict(q,target_parent='parent1'),'rejected')
        self.evaluate(dict(q,target_reading='r'),'rejected')
        self.evaluate(dict(q,target_reading_ids=['t','r']),'rejected')
        self.evaluate(dict(q,target_reading_ids=['t','new']),'scenario')
        self.evaluate(dict(q,target_start_s=59),'rejected')
        for key,v in [('eligible',False),('eligible_B',False),('valid_NG_s',0),('coverage_NG',0),
                      ('mask_N','x'),('C_W',500),('R_ref_W',999),('N_W',700),('revoked',True),
                      ('pass_NG',False),('service',dict(request_formal=True))]:
            self.evaluate(dict(q,calibration=dict(c,**{key:v})),'rejected')
        valid=dict(c,eligible=True,valid_NG_s=57,coverage_NG=.95,mask_N='t1',mask_G='t1')
        self.evaluate(dict(q,calibration=valid),'scenario')
        self.evaluate(dict(q,calibration=dict(valid,C_W=200,R_W=250,mask_C='t1')),'scenario')
        self.evaluate(dict(q,calibration=dict(valid,C_W=200,R_W=251,mask_C='t1')),'rejected')
        self.evaluate(dict(q,calibration=dict(valid,C_W=200,R_W=250,mask_C='t2')),'rejected')
        self.evaluate(dict(q,calibration=dict(valid,C_W=200,R_W=250,mask_C='t1',valid_NGC_s=0)),'rejected')

    def test_anchor(self):
        import anchor6
        path=anchor6.design('L1')[2]
        if not path.is_file():self.skipTest('缺实际 L1 工件 '+anchor6.rel(path))
        self.anchor_assertions(planned())

    def test_anchor_frozen_only(self):
        q=planned()
        q['anchor']['method']='frozen'
        self.anchor_assertions(q)

    def anchor_assertions(self,q):
        z=self.evaluate(q,'scenario')
        self.assertEqual(z['info_mode'],'P')
        self.assertAlmostEqual(z['G_W'],3054.9275573548844,places=5)
        self.assertAlmostEqual(z['N_W'],z['G_W']+500)
        self.assertAlmostEqual(z['energy_MWh'],z['N_W']*100*8760/1e6)
        self.assertFalse(z['uses_measured_reference'])
        self.assertTrue(z['warnings'])
        self.evaluate(dict(q,installed_ids=['0'],active_gpu_ids=['0']),'rejected')
        self.evaluate(dict(q,active_gpu_ids=['0','1']),'rejected')
        more=dict(q,installed_ids=list('01234'),scope='active')
        self.assertAlmostEqual(self.evaluate(more,'partial')['G_group_W'],z['G_W'])
        self.assertAlmostEqual(self.evaluate(dict(more,idle_W={'4':34}),'scenario')['G_W'],z['G_W']+34)
        full=sample()
        full.pop('idle_W')
        full['gpu'].update(scope='all',gpu_ids=full['installed_ids'])
        self.assertEqual(self.evaluate(full,'scenario')['G_W'],562.5)
        for k in ('measured_reference_power_W','P_ref_total_W','P_point_total_W'):
            self.evaluate(dict(q,anchor=dict(q['anchor'],**{k:9999})),'rejected')
            self.evaluate(dict(q,**{k:9999}),'rejected')
        for a in [dict(ref_id='P0010',plan_req_s=8,method=q['anchor']['method']),dict(q['anchor'],rho=.9),dict(q['anchor'],rho=1.1),
                  dict(q['anchor'],rho=0)]:
            partial=self.evaluate(dict(q,anchor=a),'partial')
            self.assertIsNone(partial['G_W'])
            self.assertIsNotNone(partial['reference_W'])
            self.assertTrue(partial['warnings'])
        r=self.evaluate(dict(q,anchor=dict(method='replay',pair_id='P0010_P0014')),'scenario')
        self.assertEqual(r['info_mode'],'X')
        self.assertAlmostEqual(r['G_W'],3058.620061854,places=5)

    def test_multiple_routes(self):
        q=sample()
        z=self.evaluate(dict(q,route='split',C_W=180,R_W=235),'scenario')
        self.assertEqual((z['route'],z['N_W']),('split',999))
        self.evaluate(dict(q,route='split',R_W=235),'rejected')
        z=self.evaluate(dict(q,C_W=180,R_W=235,B_lo_W=150,B_hi_W=550),'scenario')
        self.assertEqual((z['N_lo_W'],z['N_hi_W']),(999,999))
        self.evaluate(dict(q,B_W=None,C_W=180,B_lo_W=100,B_hi_W=150),'rejected')
        z=self.evaluate(dict(q,B_W=None,C_W=180,B_lo_W=100,B_hi_W=230),'scenario')
        self.assertEqual((z['N_lo_W'],z['N_hi_W']),(764,814))
        self.evaluate(dict(q,gpu=dict(q['gpu'],state='S1')),'rejected')
        self.evaluate(dict(q,summary=dict(version='a'),gpu=dict(q['gpu'],version='b')),'rejected')
        self.evaluate(dict(q,synthetic=True,request_formal=True),'rejected')

    def test_invalid_json(self):
        for malformed in ('{"op":"node","op":"bias"}','{}','[]','abc','{"op":"bias","count":1e500}'):
            self.assertEqual(parse_and_solve(malformed)['status'],'rejected')
