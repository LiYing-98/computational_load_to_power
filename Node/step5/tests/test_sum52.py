"""Synthetic C2a clock, output and replay tests. No paper, sensors or grants."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
import common5
import orfeo5 as pipeline
import orfeo_maskaudit5 as audit
from orfeo_mask5 import align, roll
from orfeo_maskcheck5 import verify


def channel(t, watts):
    return t, np.full(len(t), watts, dtype=float)


def sample(tick, midnight=False):
    n = np.arange(86400 + int(midnight), dtype=float)
    t = np.arange(901, dtype=float)
    d = dict(N=channel(n, 800), G=channel(n, 300), C0=channel(t, 90), C1=channel(t, 110))
    if tick == 'nan':
        d['Sum'] = channel(t, np.nan)
    elif tick == 'empty':
        d['Sum'] = channel(t[:0], 200)
    elif tick == 'single':
        d['Sum'] = channel(t[:1], 200)
    elif tick == 'partial':
        d['Sum'] = channel(t, 200)
        d['Sum'][1][20] = np.nan
    elif tick:
        d['Sum'] = channel(t[::tick], 200)
    return d


def measure(obj, host, d):
    ng = {k:d[k] for k in ('N', 'G')}
    a, b = align(ng), align(d, scheduled=True)
    obj.measure(host, ng, d, a, b, [])
    return roll(b).iloc[0]


def telemetry(d):
    """Two GPUs and six fans. Keep two dense intervals and one frame per idle minute."""
    def utc(t):
        return pipeline.ref + pd.to_timedelta(t, unit='s')
    def packages(k):
        t, x = d[k]
        return pd.DataFrame(dict(timestamp=utc(t), package='-' if k=='Sum' else k[-1],
                                 package_power_watt=x))
    cpu = pd.concat([packages(k) for k in ('C0','C1','Sum') if k in d], ignore_index=True)
    n = np.r_[0:901, 960:85500:60, 85500:len(d['N'][0])]
    sensors = pd.concat([pd.DataFrame(dict(timestamp=utc(n), name=k, count=c, value=v, v=v*c))
                         for k,c,v in [('System_Board_Pwr_Consumption',1,800),
                                       ('System_Board_Inlet_Temp',1,22),
                                       ('System_Board_Exhaust_Temp',1,32),
                                       ('fan',6,1200)]], ignore_index=True)
    gpu = pd.DataFrame(dict(timestamp=utc(n.repeat(2)), index=np.tile([0,1],len(n)),
                            name='synthetic', power_draw=150., utilization_gpu=30.,
                            memory_used=500., temperature_gpu=45.))
    return cpu, sensors, gpu, pd.DataFrame()


class SumTest(unittest.TestCase):
    def setUp(self):
        dest = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(common5, 'R', dest))
        self.enterContext(patch.object(audit, 'DEST', dest/'mask'))
        self.enterContext(patch.object(pipeline, 'R', dest))
        for name in 'W A SS CC HH DD masks diag agg cross rr neg pert substitute'.split():
            self.enterContext(patch.object(pipeline, name, []))

    def audit(self):
        a = audit.Audit()
        self.addCleanup(a.txt.close)
        return a

    def test_optional_sum(self):
        obj = self.audit()
        for tick,seconds in [(5,0), (None,0), ('single',0), ('empty',0), ('nan',0),
                             (3,0), (2,60), ('partial',58), (1,60)]:
            with self.subTest(sum_interval=tick):
                host = 'synthetic_'+str(tick)
                v = measure(obj, host, sample(tick))
                self.assertEqual((v.sec,v.B,v.R,v.check_sum_s), (60.,500.,300.,seconds))
                self.assertEqual(len([r for r in obj.isolated if r['host_id']==host]), 1536)
                if seconds:
                    self.assertEqual((v.C_check_W,v.Sum_check_W,v.closure_W), (200.,200.,0.))
                else:
                    self.assertTrue(np.isnan([v.C_check_W,v.Sum_check_W,v.closure_W]).all())
                if tick in (5,'single','empty','nan'):
                    raw = next(r for r in obj.raw if r['host_id']==host and r['channel']=='Sum')
                    self.assertEqual(raw['period_s'], '')

    def test_day_end(self):
        for extra in (False, True):
            with self.subTest(midnight=extra):
                d = sample(5, extra)
                ng = {k:d[k] for k in ('N','G')}
                aligned = align(ng)
                tables = {w:roll(aligned,w) for w in (60,900)}
                for w,f in tables.items():
                    self.assertEqual((len(f),f.sec.iloc[-1],f.B.iloc[-1]),(86400//w,w-1,500.))
                log = []
                verify('clock',ng,'NG','whole_day',tables,log)
                self.assertEqual([r['max_seconds_error'] for r in log],[0,0])
                self.assertEqual([r['windows'] for r in log],[1440,96])

    def test_main_output(self):
        obj = self.audit()
        for tick,extra,seconds in [(5,True,0), ('single',False,0), (1,False,60),
                                   ('partial',False,58), (None,False,0)]:
            with self.subTest(sum_interval=tick):
                h = 'output_'+str(tick)
                pipeline.block(h,*telemetry(sample(tick,extra)),obj)
                pipeline.output('windows',pipeline.W)
                rows = [r for r in common5.read('orfeo/windows.csv') if r['host_id']==h]
                self.assertEqual(len(rows),1536)
                self.assertEqual([float(rows[i]['valid_NG_s']) for i in (1439,1535)], [59,899])
                r = rows[0]
                self.assertEqual([float(r[k]) for k in ('valid_NGC_s','B_NG_W','R_NGC_W','check_sum_s')],
                                 [60,500,300,seconds])
                self.assertNotIn('Sum',r['channel_ids'])
                self.assertEqual(r['check_status'],'overlap' if seconds else 'missing')
                if seconds:
                    self.assertEqual(float(r['closure_W']),0.)
                else:
                    for field in ('closure_W','mask_sum','sum_channel_id','C_check_W','Sum_check_W'):
                        self.assertEqual(r[field],'')
                if tick in (5,'single'):
                    row = next(x for x in pipeline.CC if x['channel_id']==h+'-Sum')
                    self.assertEqual(row['sample_ms'],'')

    def test_cpu_missing(self):
        d = sample(1)
        del d['C1']
        obj = self.audit()
        pipeline.block('no_c1',*telemetry(d),obj)
        r = pipeline.W[0]
        self.assertEqual((r['valid_NG_s'],r['B_NG_W'],r['valid_NGC_s'],r['check_sum_s']),
                         (60.,500.,0.,0.))
        self.assertEqual((r['R_NGC_W'],r['C_NGC_W'],r['closure_W']), ('','',''))
        self.assertFalse(r['pass95_NGC'])
        self.assertFalse(any(r['n'] for r in pipeline.agg if r['mask']=='NGC'))

    def test_keyed_replay(self):
        obj = self.audit()
        measure(obj,'missing',sample(None))
        measure(obj,'complete',sample(1))
        obj.reference = {r['window_id']:r.copy() for r in obj.legacy}
        self.assertEqual(len(obj.reference),1536)
        windows = list(obj.isolated)
        obj.isolated.reverse()
        obj.finish(windows,[])
        comparison = common5.read(audit.DEST/'comparison.csv')
        self.assertEqual({r['window_id'] for r in comparison},set(obj.reference))
        result = json.loads((audit.DEST/'audit.json').read_text('utf-8'))
        self.assertEqual((result['legacy_replay_n'],result['new_n']),(1536,3072))
        self.assertEqual(set(result['unverified_windows']),
                         {r['window_id'] for r in windows if r['host_id']=='missing'})

    def test_no_legacy_replay(self):
        obj = self.audit()
        measure(obj,'sparse',sample(5))
        obj.finish(obj.isolated,[])
        receipt = json.loads((audit.DEST/'audit.json').read_text('utf-8'))
        self.assertEqual((receipt['legacy_replay_n'],receipt['new_n']),(0,1536))
        self.assertTrue(receipt['missing_inputs'])
        self.assertEqual(len(receipt['unverified_windows']),1536)
        self.assertFalse(common5.read(audit.DEST/'comparison.csv'))
        self.assertEqual(len(common5.read(audit.DEST/'noon_split.csv')),1536)

    def test_invalid_keys_rejected(self):
        obj = self.audit()
        measure(obj,'synthetic',sample(1))
        obj.reference = {r['window_id']:r.copy() for r in obj.legacy}
        with self.assertRaises((ValueError,AssertionError)):
            obj.finish(obj.isolated+[obj.isolated[0]],[])
        with self.assertRaises((ValueError,AssertionError)):
            obj.finish(obj.isolated[:-1],[])
        obj.reference[obj.legacy[0]['window_id']]['R_NGC_W'] = 1.
        with self.assertRaises((ValueError,AssertionError)):
            obj.finish(obj.isolated,[])


if __name__ == '__main__':
    unittest.main()
