import importlib
import importlib.util
import unittest
import pandas as pd
from unittest.mock import patch


class ResultViewTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.result_views'),'result viewing writer missing')
        return importlib.import_module('step8.scripts.result_views')

    def test_development_summary_uses_every_registered_experiment_and_pair(self):
        api=self.api()
        registry=dict(experiments=[dict(experiment_id='e1'),dict(experiment_id='e2')],
                      feature_pairs=[dict(pair_id='p1')],target_pairs=[dict(pair_id='t1')])
        main=pd.DataFrame({'experiment_id':['e1','e2'],'mae_total_w':[3.,4.]})
        features=pd.DataFrame({'pair_id':['p1'],'delta_mae_row_w':[-1.]})
        targets=pd.DataFrame({'pair_id':['t1'],'delta_mae_row_w':[2.]})
        api.validate_summary_coverage(registry,main,features,targets)
        for bad in [main.iloc[:1],pd.concat([main,main.iloc[:1]])]:
            with self.assertRaises(ValueError):
                api.validate_summary_coverage(registry,bad,features,targets)
        with self.assertRaises(ValueError):
            api.validate_summary_coverage(registry,main,features.assign(pair_id='extra'),targets)

    def test_preview_adapter_keeps_actual_list_return_contract(self):
        api=self.api()
        self.assertTrue(hasattr(api,'append_previews'),'scoped preview adapter missing')
        target=[]
        with patch.object(api,'preview_existing',return_value=[{'path':'fixture.png'}]):
            api.append_previews(target,None,'fixture.xlsx',[])
        self.assertEqual(target,[{'path':'fixture.png'}])


if __name__=='__main__':
    unittest.main()
