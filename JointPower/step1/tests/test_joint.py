from pathlib import Path
import json, os, shutil, tempfile, unittest, csv
import metrics as m
from study import STEP, KIT, run, preflight, read

ROOT=Path(os.environ.get('JOINTPOWER_ROOT',STEP.parents[1])).resolve()
INPUT=Path(os.environ.get('JOINTPOWER_DATA',KIT/'data')).resolve()

class Joint(unittest.TestCase):
    def setUp(self):
        (STEP/'audit').mkdir(exist_ok=True)
        temp=tempfile.TemporaryDirectory(dir=STEP/'audit')
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        self.data=shutil.copytree(INPUT,self.folder/'inputs')

    def change(self,name,rows):
        with (self.data/name).open('w',encoding='utf8',newline='') as stream:
            w=csv.DictWriter(stream,list(rows[0]))
            w.writeheader()
            w.writerows(rows)

    def test_T01_recompute(self):
        _,base=run(ROOT,self.data,self.folder/'a',['E1'])
        d=read(self.data/'demand.csv')
        d[0]['A']='0.50'
        self.change('demand.csv',d)
        _,r=run(ROOT,self.data,self.folder/'b',['E1'])
        a,b=base['E1'][0],r['E1'][0]
        self.assertAlmostEqual(b['server_kW']-a['server_kW'],6.878505068340,delta=1e-9)
        self.assertEqual(a['shared_kW'],b['shared_kW'])
        self.assertGreater(b['cooling_kW'],a['cooling_kW'])
        self.assertGreater(b['center_kW']-a['center_kW'],b['server_kW']-a['server_kW'])
        self.assertEqual(base['E1'][1:],r['E1'][1:])
        print('T01 首窗改参后服务器、制冷、入口增量 kW',*[b[k]-a[k] for k in ('server_kW','cooling_kW','center_kW')])

    def test_T06_broken_state(self):
        d=read(self.data/'demand.csv')
        d[40]['A']='0.10'
        self.change('demand.csv',d)
        t,r=run(ROOT,self.data,self.folder/'gap',['E1'])
        a=r['E1']
        self.assertEqual(len(a),96)
        self.assertIn('outside_observed_rho_range',a[40]['reason'])
        self.assertIsNone(a[40]['it_kW'])
        self.assertIsNotNone(a[41]['it_kW'])
        self.assertTrue(all(w['cooling_kW'] is None and w['center_kW'] is None for w in a[40:]))
        summary=t['daily'][0]
        self.assertEqual(summary['valid_s'],36000)
        for k in ('peak_kW','peak_start','center_kWh','pue','mean_kW','load_factor','min_kW'):
            self.assertIsNone(summary[k])
        self.assertFalse(t['peaks'])
        k={row['quantity']:row for row in t['coverage']}
        self.assertEqual(k['it']['missing_s'],900)
        self.assertAlmostEqual(k['cooling']['known_kWh'],1063.183974,delta=1e-6)
        print('T06 前40窗已知制冷 kWh',k['cooling']['known_kWh'],'入口覆盖',summary['valid_s'],'s。恢复 IT 后不续接热状态')

    def test_T09_events_and_time(self):
        self.assertEqual(m.integrate([(0,300,12,'kW'),(300,900,0,'kW')]),(4,1))
        self.assertEqual(m.integrate([(0,600,0,'W'),(600,900,12000,'W')]),(4,1))
        for pair in [[(300,900,0,'kW'),(0,300,12,'kW')],[(0,300,12,'kW'),(301,900,0,'kW')],
                     [(0,300,12,'kW'),(299,900,0,'kW')],[(0,300,12,'kW'),(300,900,0,'W')]]:
            with self.assertRaises(ValueError):m.integrate(pair)
        for v in (-1,float('nan'),float('inf'),True):
            with self.assertRaises(ValueError):m.watts(v,'kW')
        s=[dict(start='2026-01-01T00:00:00+08:00',duration_s=300,center_kW=12),
           dict(start='2026-01-01T00:05:00+08:00',duration_s=600,center_kW=0)]
        self.assertEqual(m.summary(s,required=900)['mean_kW'],4)
        s[1]['center_kW']=12+9e-9
        a=m.summary(s,required=900)
        self.assertEqual(a['peak_count'],2)
        self.assertEqual(a['peak_start'],s[0]['start'])
        s[1]['center_kW']=12+11e-9
        self.assertEqual(m.summary(s,required=900)['peak_start'],s[1]['start'])
        for x in ('2026-01-01T00:05:00','2026-01-01T00:05:01+08:00','2026-01-01T00:04:59+08:00'):
            with self.assertRaises(ValueError):m.summary([s[0],dict(s[1],start=x)],required=900)
        self.assertIsNone(m.ratio(1,0))
        print('T09 两种事件顺序 300 s × 12 kW = 1 kWh，刻钟均值 4 kW。9e-9 并列，11e-9 非并列')

    def test_annual_only(self):
        d=self.folder/'annual'
        d.mkdir()
        (d/'total.json').write_text('{"tokens": 12345}',encoding='utf8')
        with self.assertRaisesRegex(ValueError,'逐窗相对需求'):preflight(ROOT,d)

    def test_missing_state_reaches_meter(self):
        states=read(self.data/'train_states.csv')
        self.change('train_states.csv',states[1:])
        t,r=run(ROOT,self.data,self.folder/'missing',['E3'])
        self.assertIsNone(r['E3'][0]['train_kW'])
        self.assertIsNotNone(r['E3'][0]['infer_kW'])
        self.assertIsNone(t['daily'][0]['pue'])
        self.assertEqual(t['daily'][0]['valid_s'],0)
        self.assertTrue(all(w['matched_kW'] is None for w in t['pue']))

    def test_case_identity(self):
        cases=read(self.data/'cases.csv')
        self.change('cases.csv',cases+[cases[0]])
        with self.assertRaises(ValueError):preflight(ROOT,self.data)
        self.change('cases.csv',[dict(cases[0],case_id='../hop')])
        with self.assertRaises(ValueError):preflight(ROOT,self.data)
