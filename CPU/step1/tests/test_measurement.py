import json
import sys
import unittest
from pathlib import Path
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from audit import window, DATA, read, sha, REPO


class MeasurementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=pd.read_parquet(DATA/'paired_run_master.parquet')
        cls.gate=read(DATA/'measurement_gate.json')

    def test_original_members(self):
        d=self.rows
        self.assertEqual(len(d),694)
        for key in ('run_id','results_path','metadata_path','run_key'):
            self.assertTrue(d[key].is_unique)
        self.assertEqual(set(d.loc[d.eligible_proxy,'run_id']),set(self.gate['eligible_run_ids']))
        self.assertEqual(set(d.loc[~d.eligible_proxy,'run_id']),set(self.gate['excluded_run_ids']))
        self.assertEqual(self.gate['data_sha256'],sha(DATA/'paired_run_master.parquet'))
        self.assertEqual(self.gate['evidence_sha256'],sha(DATA/'zone_evidence_matrix.csv'))
        self.assertFalse(d.eligible_verified.any())
        self.assertEqual(self.gate['proxy_status'],'proxy_only')

    def test_raw_measurements(self):
        for row in self.rows.itertuples():
            metadata=read(REPO/row.metadata_path)
            self.assertEqual(sha(REPO/row.metadata_path),row.metadata_sha256)
            for short, field in [('steady','steady_state_measurement'),('entire','entire_benchmark_measurement')]:
                m=metadata[field]
                self.assertEqual(getattr(row,short+'_duration_s'),m['time'])
                self.assertEqual(len(m['gpu_energy']),row.num_gpus)
                pfx='' if short=='steady' else 'entire_'
                self.assertAlmostEqual(sum(m['gpu_energy'].values())/m['time'],getattr(row,pfx+'P_GPU_W'))
                if m['cpu_energy'] is None:
                    self.assertTrue(np.isnan(getattr(row,pfx+'P_proxy_W')))
                    continue
                for z,e in m['cpu_energy'].items():
                    self.assertEqual(getattr(row,short+'_zone'+z+'_J'),e)
                for z,e in m['dram_energy'].items():
                    self.assertAlmostEqual(getattr(row,short+'_dram'+z+'_W'),e/m['time'])
                proxy=m['cpu_energy']['0']+m['cpu_energy']['2']
                self.assertAlmostEqual(getattr(row,pfx+'P_proxy_W'),proxy/m['time'])
                if short=='steady':
                    self.assertAlmostEqual(row.proxy_to_gpu,proxy/sum(m['gpu_energy'].values()))
                    self.assertAlmostEqual(row.proxy_share,proxy/(proxy+sum(m['gpu_energy'].values())))

    def test_malformed_and_zero(self):
        sample=dict(time=5,gpu_energy={'0':7},cpu_energy={'0':2,'2':3,'1':999},dram_energy={'0':0,'2':1})
        self.assertEqual(window(sample,'steady',1)['steady_P_proxy_W'],1)
        for change in [dict(time=0),dict(time=np.nan),dict(time=-2),dict(gpu_energy={'0':0}),
                       dict(cpu_energy={'0':-1,'1':1,'2':1}),dict(cpu_energy=None),dict(dram_energy=None),
                       dict(gpu_energy={'0':np.inf}),dict(gpu_energy={'1':7})]:
            self.assertFalse(window(dict(sample,**change),'x',1)['x_paired'])
        self.assertFalse(window(sample,'x',2)['x_paired'])

    def test_scan_isolation(self):
        a=self.rows.query('eligible_proxy')
        self.assertEqual(a.groupby('scan_group_id').model_id.nunique().max(),1)
        self.assertEqual(a.groupby('model_id').split.nunique().max(),1)
        self.assertEqual(a.query("split=='development'").groupby('model_id').fold.nunique().max(),1)
        self.assertTrue(a.query("split=='confirmatory'").fold.isna().all())
        self.assertFalse(a.duplicated(['scan_group_id','max_num_seqs','num_request_repeats']).any())
        self.assertEqual(a.groupby(['scan_group_id','max_num_seqs']).size().max(),a.same_C_stable_records.max())
        self.assertTrue(a.frozen_P_step8_W.eq(a.P_GPU_W).all())
        self.assertFalse(self.rows.query("gpu_model=='B200'").P_proxy_W.notna().any())


if __name__=='__main__':
    unittest.main()
