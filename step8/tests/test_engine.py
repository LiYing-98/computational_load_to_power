import importlib
import importlib.util
import io
import unittest
import numpy as np
import pandas as pd
import joblib
from pathlib import Path
import tempfile
from unittest.mock import patch

SPEC = {'columns': ['x_num', 'x_missing', 'x_category'], 'numeric': ['x_num', 'x_missing'],
        'categorical': ['x_category']}


def sample():
    return pd.DataFrame({'paper_row_id': ['P1', 'P2', 'P3'], 'run_key': ['r1', 'r2', 'r3'],
                         'diag_model_id': ['m1', 'm2', 'm3'], 'x_num': [1., np.nan, 3.],
                         'x_missing': [np.nan, np.nan, np.nan], 'x_category': ['a', None, 'a']})


class EngineTests(unittest.TestCase):
    def api(self):
        self.assertIsNotNone(importlib.util.find_spec('step8.scripts.engine'), 'eight engines missing')
        return importlib.import_module('step8.scripts.engine')

    def test_fold_local_median_scaling_allmissing_indicator_and_unknown_category(self):
        engine = self.api()
        pipe = engine.build_pipeline('Ridge', {'alpha': 1.}, SPEC)
        engine.fit_pipeline(pipe, sample(), [10., 20., 30.])
        before = engine.fit_preprocessing_evidence(pipe, ['r1', 'r2', 'r3'])
        self.assertEqual(before['numeric_statistics'], [2., 0.])
        self.assertEqual(before['numeric_missing_indicator_columns'], [0, 1])
        self.assertEqual(before['category_vocabulary'], [['a']])
        self.assertTrue(before['numeric_scaler_fitted'])
        test = sample().iloc[:1].assign(x_num=1e20, x_category='unseen')
        self.assertTrue(np.isfinite(pipe.predict(test)).all())
        after = engine.fit_preprocessing_evidence(pipe, ['r1', 'r2', 'r3'])
        self.assertEqual(before, after)
        with self.assertRaises(ValueError):
            pipe.predict(test.assign(P_total=1.))

    def test_all_eight_backends_fit_synthetic_and_roundtrip(self):
        engine = self.api()
        for algorithm in ('DummyMean', 'Ridge', 'ElasticNet', 'RandomForest', 'ExtraTrees',
                          'HistGradientBoosting', 'XGBoost', 'CatBoost'):
            with self.subTest(algorithm=algorithm):
                parameters = ({'n_estimators': 3} if algorithm in ('RandomForest', 'ExtraTrees', 'XGBoost')
                              else {'iterations': 3, 'depth': 2} if algorithm == 'CatBoost'
                              else {'max_iter': 3, 'min_samples_leaf': 1} if algorithm == 'HistGradientBoosting'
                              else {})
                pipe = engine.build_pipeline(algorithm, parameters, SPEC)
                engine.fit_pipeline(pipe, sample(), [10., 20., 30.])
                predicted = pipe.predict(sample())
                self.assertTrue(np.isfinite(predicted).all())
                buffer = io.BytesIO()
                joblib.dump(pipe, buffer)
                buffer.seek(0)
                np.testing.assert_allclose(joblib.load(buffer).predict(sample()), predicted)

    def test_metadata_cannot_be_a_predictor(self):
        engine = self.api()
        with self.assertRaises(ValueError):
            engine.build_pipeline('Ridge', {}, {'columns': ['diag_model_id'],
                                               'numeric': [], 'categorical': ['diag_model_id']})

    def test_evidence_cannot_lie_about_fit_rows(self):
        engine = self.api()
        pipe = engine.build_pipeline('Ridge', {}, SPEC)
        engine.fit_pipeline(pipe, sample(), [10., 20., 30.])
        with self.assertRaises(ValueError):
            engine.fit_preprocessing_evidence(pipe, ['wrong1', 'wrong2', 'wrong3'])

    def test_allmissing_category_and_native_backend_roundtrip(self):
        engine = self.api()
        data = sample().assign(x_category=None)
        scratch = Path(__file__).resolve().parents[1] / '.runtime'
        with tempfile.TemporaryDirectory(dir=scratch) as temporary:
            for algorithm in ('XGBoost', 'CatBoost'):
                parameters = {'n_estimators': 3} if algorithm == 'XGBoost' else {'iterations': 3}
                pipe = engine.build_pipeline(algorithm, parameters, SPEC)
                engine.fit_pipeline(pipe, data, [10., 20., 30.])
                self.assertTrue(np.isfinite(pipe.predict(data.assign(x_category='new'))).all())
                backend = pipe.named_steps['regressor']
                path = Path(temporary) / ('model.json' if algorithm == 'XGBoost' else 'model.cbm')
                backend.save_model(path)
                if algorithm == 'XGBoost':
                    from xgboost import XGBRegressor
                    restored = XGBRegressor()
                else:
                    from catboost import CatBoostRegressor
                    restored = CatBoostRegressor()
                restored.load_model(str(path))
                transformed = pipe[:-1].transform(data)
                np.testing.assert_allclose(restored.predict(transformed), backend.predict(transformed))

    def test_catboost_prediction_emits_single_thread_native_resource_contract(self):
        engine = self.api()
        pipe = engine.build_pipeline('CatBoost', {'iterations': 3}, SPEC)
        engine.fit_pipeline(pipe, sample(), [10., 20., 30.])
        native = pipe.named_steps['regressor'].model_
        # Spy wraps the real native prediction, not a replacement/mock output.
        with patch.object(native, 'predict', wraps=native.predict) as observed:
            result = pipe.predict(sample())
        self.assertTrue(np.isfinite(result).all())
        self.assertEqual(observed.call_args.kwargs.get('thread_count'), 1)


if __name__ == '__main__':
    unittest.main()
