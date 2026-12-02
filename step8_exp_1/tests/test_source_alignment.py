import json
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from prepare import GROUP, KEY, OUT, RAW, REPO, SPLIT, indexed, key


class FrozenSourceTests(unittest.TestCase):
    def test_typed_run_key_rejects_bad_identity(self):
        sample = dict.fromkeys(KEY, 1)
        sample.update(task="test",gpu_model="test",model_id="test")
        other = dict(reversed(list(sample.items())))
        other["num_gpus"] = 1.0
        self.assertEqual(key(sample),key(other))
        with self.assertRaises((ValueError, KeyError)):
            key({**sample,"seed":None})
        with self.assertRaises(ValueError):
            key({**sample,"num_gpus":1.5})
        with self.assertRaises(ValueError):
            indexed(pd.DataFrame({"run_key":[json.dumps(sample),json.dumps(other)]}))

    def test_identity_energy_and_split(self):
        d=pd.read_parquet(OUT/"run_master.parquet")
        raw=pd.read_parquet(REPO/RAW).iloc[d.raw_row_index_0based]
        self.assertEqual([len(d), int(d.in_step8.sum()), d.scan_group_id.nunique()], [694,565,72])
        self.assertTrue(d.run_key.is_unique)
        self.assertEqual(set(d.in_step8),{True, False})
        self.assertEqual(set(d[d.in_step8].paper_row_id),set(pd.read_csv(REPO/SPLIT).paper_row_id))
        for col in KEY:
            np.testing.assert_array_equal(raw[col],d[col])
        np.testing.assert_array_equal(raw.avg_power_watts,d.P)
        np.testing.assert_allclose(d.p*d.num_gpus,d.P)
        np.testing.assert_allclose(d.Q_tok/d.avg_output_len,d.Q)
        np.testing.assert_allclose(d.steady_state_energy_joules/d.steady_state_duration_seconds,d.P)
        self.assertTrue(d.groupby("scan_group_id")[GROUP].nunique().eq(1).all().all())
        self.assertTrue(d[d.in_step8].groupby("model_id").split.nunique().eq(1).all())

    def test_reconstruct_official_quality_order_and_cascade(self):
        d=pd.read_parquet(OUT/"run_master.parquet")
        reason=np.select([d.steady_state_duration_seconds.lt(20), d.energy_per_token_joules.le(0),d.r_B.lt(.85)],
                         ["short_steady_state","invalid_energy_per_token","low_batch_utilization"],default="official_stable")
        first=d.C.where(reason!="official_stable").groupby([d.model_id,d.task,d.gpu_model,d.num_gpus]).transform("min")
        reason=np.where((reason=="official_stable") & d.C.ge(first),"cascade_from_unstable_batch",reason)
        np.testing.assert_array_equal(reason,d.quality_reason)
        np.testing.assert_array_equal(reason=="official_stable",d.in_step8)

