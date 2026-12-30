"""S8R2.1. One deployment per row. GPU W only. Never clips or selects another model."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.utils.validation import check_is_fitted
from threadpoolctl import threadpool_limits

from .core import HERE, ROOT, LEVELS, F, N, check
from .validation import validate
from step8.scripts.engine import _backend_packages

PINS_SHA='129e8967a1e7b1b98c5393fb7b39f4205937c7a7b0645d76b71cb79a4c7f509b'
CONTRACT_SHA='a8dfe71a3990ff07744f13a43042224ee13b20ff1525a60f34c9ffadc14f6624'
REGISTRY_SHA='08bef07832525fd28b072eaeeba16e547db1a757eed10659f428d7d47311c303'


def verified(path, expected):
    data=path.read_bytes()
    check(sha256(data).hexdigest()==expected,'SHA-256 mismatch: '+path.name)
    return data


def pins():
    return json.loads(verified(HERE/'pins.json',PINS_SHA))


PINS=pins()


def load_input(path):
    """Read one JSON vector without interpreting duplicate names or nonfinite literals."""
    def unique_fields(pairs):
        fields=dict(pairs)
        check(len(fields)==len(pairs),'duplicate JSON field')
        return fields
    def reject(value):
        raise ValueError('invalid JSON number '+value+', use null for permitted missing values')
    row=json.loads(Path(path).read_text(encoding='utf-8-sig'),object_pairs_hook=unique_fields,
                   parse_constant=reject)
    check(isinstance(row,dict),'expected one feature object')
    return pd.DataFrame([row])


class ReferencePower:
    """Bind one verified pipeline. Accept only the standard feature columns of this level."""

    def __init__(self, level):
        check(isinstance(level,str) and level in LEVELS,'specify L0, L0A, L1, L2, L3 or L4')
        pin=pins()[level]
        self.level=level
        self.fit_id=pin['fit_id']
        self.target=pin['target']
        self.role='Candidate_'+level
        self.version=pin['version']
        self.sha256=pin['sha256']
        check(self.target=='G-perGPU' and pin['contract_sha256']==CONTRACT_SHA,'wrong target or contract')
        contract=json.loads(verified(ROOT/'02_feature_engineering/feature_contract.json',CONTRACT_SHA))
        self.spec=contract['levels'][level]
        if level=='L3':
            check(self.fit_id==F and pin['algorithm']=='RandomForest' and
                  pin['relative_dir']=='revision_2/model/'+F, 'expected the full L3-G RF')
        else:
            registry=json.loads(verified(ROOT/'07_final_fit/final_fit_registry.json',REGISTRY_SHA))
            binding,=[x for x in registry['bindings'] if x['role']==self.role]
            original,=[x for x in registry['fits'] if x['fit_id']==binding['fit_id']]
            check(self.fit_id==binding['fit_id'] and original['level']==level and
                  original['target_strategy']==self.target and original['relative_dir']==pin['relative_dir']
                  and original['algorithm']==pin['algorithm'] and registry['feature_specs'][level]==self.spec,
                  'original binding differs')
        folder=ROOT/pin['relative_dir']/'full_fit'
        receipt=json.loads(verified(folder/'completion_receipt.json',pin['receipt_sha256']))
        self.model_path=folder/'model_pipeline.joblib'
        check(receipt['files'][self.model_path.name]==self.sha256,'model receipt mismatch')
        payload=verified(self.model_path,self.sha256)
        _backend_packages()
        self.pipeline=joblib.load(io.BytesIO(payload))
        steps=self.pipeline.named_steps
        check(list(steps)==['select','preprocess','regressor'] and steps['select'].columns==self.spec['columns'],
              'wrong pipeline schema')
        classes={'RandomForest':'RandomForestRegressor','XGBoost':'XGBRegressor','CatBoost':'CatBoostCPU'}
        check(type(steps['regressor']).__name__==classes[pin['algorithm']],'wrong estimator')
        check_is_fitted(steps['preprocess'])
        check_is_fitted(steps['regressor'])

    def predict(self, frame):
        """Return native W/GPU and uncapped W for one GPU group, preserving index and order."""
        validate(frame,self.spec)
        # A warm instance must not conceal a replaced or missing weight file.
        verified(self.model_path,self.sha256)
        with threadpool_limits(limits=1):
            native=np.asarray(self.pipeline.predict(frame),dtype=float)
        counts=frame[N].to_numpy(dtype=float)
        check(native.shape==(len(frame),),'unexpected prediction shape')
        total=native*counts
        check(np.isfinite(native).all() and np.isfinite(total).all(),'nonfinite model output')
        return pd.DataFrame(dict(level=self.level,fit_id=self.fit_id,target=self.target,native=native,
                                 total_w=total,physically_positive=total>0),index=frame.index)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--level',required=True,choices=LEVELS)
    parser.add_argument('--input',required=True,type=Path)
    args=parser.parse_args()
    out=ReferencePower(args.level).predict(load_input(args.input))
    print(json.dumps(out.to_dict('records')[0],allow_nan=False))


if __name__=='__main__':
    main()
