"""Eight deterministic CPU engines with auditable fold-local preprocessing."""
import os
import hashlib
from pathlib import Path
import sys
sys.dont_write_bytecode = True
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, RegressorMixin, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import ElasticNet, Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler
from threadpoolctl import threadpool_limits
from .sources import canonical_hash
from .splits import IDENTITY
from .contract import validate_predictors

SEED = 20261015
ALGORITHMS = ('DummyMean', 'Ridge', 'ElasticNet', 'RandomForest', 'ExtraTrees',
              'HistGradientBoosting', 'XGBoost', 'CatBoost')


def _backend_packages():
    location = Path(__file__).resolve().parents[2] / 'step5/.packages'
    if location.is_dir() and str(location) not in sys.path:
        # Append, never shadow the already-selected NumPy/pandas/sklearn runtime.
        sys.path.append(str(location))
    os.environ.setdefault('MPLCONFIGDIR', str(Path(__file__).resolve().parents[1] / '.runtime/matplotlib'))


def _normalize_missing(frame):
    return frame.astype(object).where(frame.notna(), np.nan)


def _strings(array):
    # All-empty categorical columns retain a fold-local imputer placeholder;
    # casting after imputation prevents numeric/string mixed OHE vocabularies.
    return np.asarray(array).astype(str)


class FeatureSelector(TransformerMixin, BaseEstimator):
    def __init__(self, columns):
        self.columns = columns

    def fit(self, X, y=None):
        self.transform(X)
        self.feature_names_in_ = np.asarray(self.columns, dtype=object)
        self.training_run_keys_ = sorted(X.run_key.astype(str).tolist()) if 'run_key' in X else None
        self.training_X_sha256_ = hashlib.sha256(
            pd.util.hash_pandas_object(X[([key for key in IDENTITY if key in X]) + self.columns],
                                      index=False).to_numpy().tobytes()).hexdigest()
        return self

    def transform(self, X):
        if not isinstance(X, pd.DataFrame):
            raise ValueError('model input must be a named DataFrame')
        unknown = set(X.columns) - set(self.columns) - set(IDENTITY)
        if unknown or set(self.columns) - set(X.columns) or X.columns.duplicated().any():
            raise ValueError(f'unknown/duplicate/missing predictor columns: {unknown}')
        return X.loc[:, self.columns]

    def get_feature_names_out(self, input_features=None):
        return np.asarray(self.columns, dtype=object)


class CatBoostCPU(RegressorMixin, BaseEstimator):
    """sklearn1.7-compatible tags via a native CatBoost CPU regressor wrapper."""
    def __init__(self, parameters=None, random_state=SEED):
        self.parameters = parameters
        self.random_state = random_state

    def fit(self, X, y):
        _backend_packages()
        from catboost import CatBoostRegressor
        self.model_ = CatBoostRegressor(loss_function='MAE', thread_count=1,
                                       random_seed=self.random_state, verbose=False,
                                       allow_writing_files=False, **(self.parameters or {}))
        self.model_.fit(X, y)
        self.n_features_in_ = np.asarray(X).shape[1]
        return self

    def predict(self, X):
        return self.model_.predict(X, thread_count=1)

    def save_model(self, path):
        self.model_.save_model(str(path))


def build_pipeline(algorithm, parameters, level_spec, controls=None):
    controls = controls or {}
    seed = controls.get('random_seed', SEED)
    if algorithm not in ALGORITHMS:
        raise ValueError('unregistered algorithm')
    validate_predictors(level_spec['columns'], {'levels': {'requested': level_spec}}, 'requested')
    if set(level_spec['numeric']) & set(level_spec['categorical']) or set(level_spec['columns']) != set(level_spec['numeric'] + level_spec['categorical']):
        raise ValueError('invalid level feature partitions')
    numeric_steps = [('normalize', FunctionTransformer(_normalize_missing, feature_names_out='one-to-one')),
                     ('impute', SimpleImputer(strategy='median', add_indicator=True, keep_empty_features=True))]
    if algorithm in ('Ridge', 'ElasticNet'):
        numeric_steps.append(('scale', StandardScaler()))
    categorical = Pipeline([
        ('normalize', FunctionTransformer(_normalize_missing, feature_names_out='one-to-one')),
        ('impute', SimpleImputer(strategy='most_frequent', keep_empty_features=True)),
        ('strings', FunctionTransformer(_strings, feature_names_out='one-to-one')),
        ('onehot', OneHotEncoder(handle_unknown='ignore', sparse_output=False, dtype=np.float64)),
    ])
    preprocessing = ColumnTransformer([
        ('numeric', Pipeline(numeric_steps), level_spec['numeric']),
        ('categorical', categorical, level_spec['categorical'])], sparse_threshold=0, remainder='drop')
    if algorithm == 'DummyMean':
        estimator = DummyRegressor(strategy='mean', **parameters)
    elif algorithm == 'Ridge':
        estimator = Ridge(solver='svd', **parameters)
    elif algorithm == 'ElasticNet':
        estimator = ElasticNet(max_iter=200000, tol=1e-4, selection='cyclic', random_state=seed, **parameters)
    elif algorithm == 'RandomForest':
        estimator = RandomForestRegressor(criterion='absolute_error', n_jobs=1, random_state=seed, **parameters)
    elif algorithm == 'ExtraTrees':
        estimator = ExtraTreesRegressor(criterion='absolute_error', n_jobs=1, random_state=seed, **parameters)
    elif algorithm == 'HistGradientBoosting':
        estimator = HistGradientBoostingRegressor(loss='absolute_error', early_stopping=False, random_state=seed, **parameters)
    elif algorithm == 'XGBoost':
        _backend_packages()
        from xgboost import XGBRegressor
        estimator = XGBRegressor(objective='reg:absoluteerror', n_jobs=1, tree_method='hist',
                                 random_state=seed, **parameters)
    else:
        estimator = CatBoostCPU(parameters=parameters, random_state=seed)
    return Pipeline([('select', FeatureSelector(level_spec['columns'])),
                     ('preprocess', preprocessing), ('regressor', estimator)])


def fit_pipeline(pipeline, X, y):
    with threadpool_limits(limits=1):
        return pipeline.fit(X, np.asarray(y, dtype=float))


def fit_preprocessing_evidence(pipeline, train_ids):
    selector = pipeline.named_steps['select']
    if selector.training_run_keys_ is None or sorted(train_ids) != selector.training_run_keys_:
        raise ValueError('preprocessing evidence does not match actual fit row identities')
    preprocessing = pipeline.named_steps['preprocess']
    numeric = preprocessing.named_transformers_['numeric']
    categorical = preprocessing.named_transformers_['categorical']
    result = {
        'training_run_keys': sorted(train_ids),
        'training_row_keys_sha256': canonical_hash(sorted(train_ids)),
        'actual_fit_X_sha256': selector.training_X_sha256_,
        'numeric_statistics': numeric.named_steps['impute'].statistics_.tolist(),
        'numeric_missing_indicator_columns': numeric.named_steps['impute'].indicator_.features_.tolist(),
        'numeric_scaler_fitted': 'scale' in numeric.named_steps,
        'category_vocabulary': [values.tolist() for values in categorical.named_steps['onehot'].categories_],
        'categorical_imputation_statistics': [str(v) for v in categorical.named_steps['impute'].statistics_],
        'feature_columns': list(pipeline.named_steps['select'].columns),
    }
    if 'scale' in numeric.named_steps:
        result['numeric_scaler_mean'] = numeric.named_steps['scale'].mean_.tolist()
        result['numeric_scaler_scale'] = numeric.named_steps['scale'].scale_.tolist()
    result['fit_sha256'] = canonical_hash(result)
    return result
