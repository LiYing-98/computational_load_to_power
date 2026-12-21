from pathlib import Path
import unittest,subprocess,tempfile,sys
from src.io1 import HOME,E,load,encode,lines
from src.clock1 import interval
from src.build import bind
from src.engine import Grid,solve
from src.io1 import csvrows

class TimeTests(unittest.TestCase):
    def setUp(self):
        self.a=dict(series='s',start='2026-01-01T00:00:00+08:00',duration_s=90,server_kW=2)
        self.b=dict(self.a,start='2025-12-31T16:01:30Z',duration_s=30,server_kW=8)
    def test_weighted_utc_half_open(self):
        y=interval([self.b,self.a])
        self.assertEqual(y['mean_kW'],3.5)
        self.assertEqual(y['energy_kWh'],420/3600)
        z=interval([self.a,self.b],begin='2025-12-31T16:01:00Z',end='2026-01-01T00:01:45+08:00')
        self.assertEqual(z['valid_s'],45)
        self.assertEqual(z['mean_kW'],4)
    def test_overlap(self):
        with self.assertRaises(ValueError):interval([self.a,dict(self.b,start='2025-12-31T16:00:00+00:00')])
        with self.assertRaises(ValueError):interval([self.a,dict(self.a,duration_s=20)])
    def test_missing_and_unknown(self):
        for r in ([self.a],[self.a,dict(self.b,server_kW=None)]):
            s=interval(r,end='2025-12-31T16:02:00Z')
            self.assertEqual(s['valid_s'],90)
            self.assertEqual(s['coverage'],.75)
            self.assertIsNone(s['energy_kWh'])
            self.assertEqual(s['known_kWh'],.05)
        self.assertIsNone(interval([dict(self.a,server_kW=None)])['known_kWh'])
    def test_split_merge(self):
        self.assertAlmostEqual(interval([dict(self.b,server_kW=2),self.a])['energy_kWh'],
                               interval([dict(self.a,duration_s=120)])['energy_kWh'])
    def test_bad_times(self):
        for c in ('wrong','2026-01-01T00:00:00+08:60','2026-01-01Z00:00:00+08:00','2026-01-01T00:00:00.1234567Z','2026-01-01T02:00:00',None,'2026-02-30T00:00:00Z'):
            with self.assertRaises(ValueError):interval([dict(self.a,start=c)])
        for s in (0,-2,True,float('nan'),float('inf')):
            with self.assertRaises(ValueError):interval([dict(self.a,duration_s=s)])
    def test_switch_rebuild(self):
        qs=bind(load(E/'states.json'),csvrows(E/'switch.csv'),True,'transition')
        self.assertEqual([q['groups'] for q in qs],[q['groups'] for q in lines(E/'transitions.jsonl')])

class Counterexamples(unittest.TestCase):
    def setUp(self):
        self.q=load(E/'day_first.json')
        self.p=Grid(E/'upstream/profile_grid.csv')
    def test_changed_order_and_names(self):
        x=solve(self.q,self.p)
        self.q['case_id']='盲标甲'
        self.q['groups'].reverse()
        for i,g in enumerate(self.q['groups']):
            g['id']=str(10+i);g['gpu'].reverse()
            for u in g['gpu']:
                if 'service' in u:u['service']='模型_'+u['service']
                u['ids'].reverse()
        v=solve(self.q,self.p)
        for k in ['server_kW','run_W','C_W','R_W','B_W','idle_W','cards','packages']:
            self.assertAlmostEqual(v[k],x[k],places=6)
    def test_known_host_subset(self):
        extra=dict(self.q['groups'][0],id='other',n=2,whole=dict(state='unknown',W=None))
        del extra['ng'],extra['gpu']
        x=solve(self.q,self.p)
        y=solve(dict(self.q,groups=self.q['groups']+[extra]),self.p)
        self.assertEqual(y['status'],'partial')
        self.assertIsNone(y['server_kW'])
        self.assertEqual(y['known_server_kW'],x['server_kW'])
    def test_shared_scope(self):
        x=solve(self.q,self.p)
        self.assertIsNone(x['it_kW'])
        for w in [0,12345]:
            y=solve(dict(self.q,shared_W=w),self.p)
            self.assertEqual(y['it_kW'],x['server_kW']+w/1000)
            self.assertEqual(y['server_kWh'],x['server_kWh'])
    def test_mapping_conflict_dominates(self):
        self.q['groups'][0]['ng']['C_W']=None
        self.q['groups'][-1]['gpu'][0]['ids'].append(0)
        self.assertEqual(solve(self.q,self.p)['status'],'rejected')
    def test_missing_inactive(self):
        self.q['groups'][1]['gpu'][-1]['per_card_W']=None
        x=solve(self.q,self.p)
        self.assertIsNone(x['server_kW'])
        self.assertIsNone(x['G_W'])
        self.assertGreater(x['run_W'],0)
        self.assertGreater(x['known_G_W'],x['run_W'])
    def test_incompatible_features(self):
        q=load(E/'live_new.json')
        from copy import deepcopy
        other=deepcopy(q['groups'][0])
        other['id']='additional'
        other['gpu'][0]['features']['x_deployment_max_num_seqs']+=1
        q['groups'].append(other)
        self.assertEqual(solve(q,None)['status'],'rejected')
    def test_unknown_activity(self):
        q=load(E/'V01.json')
        q['groups'][0]['gpu']=[dict(kind='unknown',ids=list(range(4)))]
        x=solve(q,self.p)
        self.assertEqual(x['status'],'partial')
        for k in ('run_W','known_run_W','idle_W','G_W'):self.assertIsNone(x[k])
    def test_invalid_grid_pin(self):
        with self.assertRaises(ValueError):Grid(E/'demand.csv')

class FileTests(unittest.TestCase):
    def setUp(self):
        (HOME/'.runtime').mkdir(exist_ok=True)
        t=tempfile.TemporaryDirectory(dir=HOME/'.runtime')
        self.addCleanup(t.cleanup)
        self.dir=Path(t.name)
        self.src=self.dir/'req.jsonl';self.out=self.dir/'batch.jsonl'
        self.q=load(E/'V01.json')
    def runbatch(self,s):
        self.src.write_text(s,encoding='utf8')
        return subprocess.run([sys.executable,'-B','-X','utf8',str(HOME/'run.py'),'batch','--input',str(self.src),
                    '--output',str(self.out),'--format','jsonl'],cwd=self.dir,capture_output=True)
    def test_roundtrip_numbers_and_csv_key(self):
        for s in ('-1e-400','0.50000000000000001','1.00000000000000001'):
            self.assertNotEqual(self.runbatch(encode(self.q).replace('"rho":0.5','"rho":'+s)).returncode,0)
            self.assertFalse(self.out.exists())
        self.src.write_text(encode(self.q),encoding='utf8')
        code=subprocess.run([sys.executable,'-B','-X','utf8',str(HOME/'run.py'),'batch','--input',str(self.src),
                '--output',str(self.dir/'bad.csv'),'--format','csv'],capture_output=True).returncode
        self.assertNotEqual(code,0)
    def test_parse_errors_atomic(self):
        for t in ('{"case_id":"a","case_id":"b"}','{"q":{"rho":2,"rho":3}}','{','null','{}',
                  '{"cost":NaN}','{"k":Infinity}','{"s":-Infinity}','{"big":1e999}',encode(self.q)):
            self.assertNotEqual(self.runbatch(encode(self.q)+'\n'+t).returncode,0)
            self.assertFalse(self.out.exists())
    def test_duplicate_and_overlap(self):
        q=load(E/'day_first.json')
        for slot in (0,1):
            self.assertNotEqual(self.runbatch(encode(q)+'\n'+encode(dict(q,case_id='z',slot=slot))).returncode,0)
            self.assertFalse(self.out.exists())
    def test_rejected_is_local(self):
        z=self.runbatch(encode(dict(self.q,case_id='b',duration_s=True))+'\n'+encode(self.q))
        self.assertEqual(z.returncode,0,z.stderr)
        self.assertEqual([q['status'] for q in lines(self.out)],['rejected','scenario'])
        before=self.out.read_bytes()
        self.assertNotEqual(self.runbatch(encode(self.q)).returncode,0)
        self.assertEqual(before,self.out.read_bytes())
