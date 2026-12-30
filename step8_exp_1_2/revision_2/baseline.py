"""Read-only inventory and regression of both historical entry points."""
import hashlib
import json
import sys
from pathlib import Path
import platform
import subprocess
from importlib.metadata import version
from checks import BASE, HERE, EXPECT, require

E = HERE/'evidence'
CONTRACT = BASE.parent/'step8/02_feature_engineering/feature_contract.json'


def dump(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+'\n',encoding='utf8')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest():
    files = sorted(p for p in BASE.rglob('*') if HERE not in p.parents and p.is_file())
    return {p.relative_to(BASE.parent).as_posix():sha(p) for p in files+[CONTRACT]}


def check_baseline():
    env = json.loads((BASE/'reproducibility/environment.json').read_bytes())
    actual = {k:version(k) for k in env['packages']}
    git = lambda *args: subprocess.check_output(['git','--no-optional-locks',*args],cwd=BASE).decode().strip()
    state = dict(branch=git('branch','--show-current'), head=git('rev-parse','HEAD'),
                 original_status=git('status','--short','--','.',':!revision_2/'),
                 platform=platform.platform(), python=sys.version, packages=actual, frozen=env,
                 mismatches=[k for k in actual if actual[k]!=env['packages'][k]])
    dump(E/'environment.json',state)
    require(not set(state['mismatches']).intersection(['scikit-learn','numpy','joblib','pandas','scipy','pyarrow']),
            state['mismatches'])
    require(sha(BASE/'04_evaluation/evaluation_receipt.json')=='5260ae7777323bc0c16391695ca8ce439f5cda9cd8c804016f49b0ece709e51f','receipt')
    receipt=json.loads((BASE/'04_evaluation/evaluation_receipt.json').read_bytes())
    for name,key in [('00_protocol/model_protocol.json','protocol'),('03_modeling/candidate_lock.json','lock'),
                     ('04_evaluation/predictions.parquet','predictions')]:
        require(sha(BASE/name)==receipt[key+'_sha256'],name)
    protocol=json.loads((BASE/'00_protocol/model_protocol.json').read_bytes())
    lock=json.loads((BASE/'03_modeling/candidate_lock.json').read_bytes())
    require(receipt['lock_sha256']=='3a26bf5730f7dd2f7899b94d38bbe919f4b7c0b94189ce01bb120aa4dc24b609'
            and lock['protocol_sha256']==receipt['protocol_sha256'],'lock')
    require(len(lock['artifact_hashes'])==16 and sum(map(len,lock['level_winners'].values()))==9, 'pool')
    for folder, hashes in [('01_data',protocol['input_hash']),('scripts',protocol['algorithm_code_sha256']),
                           ('03_modeling/artifacts',lock['artifact_hashes']),
                           ('scripts',{'predict_power_ratio.py':'1729ebd80000a31eeedc3d3e4ec33e6ba6ed2a6243ca81df94dc1d2d5635b537'}),
                           ('revision',{'planning.py':'ab72dbf41c1ebf779d19fa170212dfb7369b409e2654f54a80e0c930401d913d'})]:
        for name,digest in hashes.items():
            require(sha(BASE/folder/name)==digest,name)
    require(sha(CONTRACT)=='a8dfe71a3990ff07744f13a43042224ee13b20ff1525a60f34c9ffadc14f6624','contract')
    state=manifest()
    path=E/'original_before.json'
    if not path.exists():
        dump(path,state)
    require(state==json.loads(path.read_bytes()), 'upstream changed since first inventory')
    return protocol


def old(protocol):
    import pandas as pd
    sys.path[:0]=[str(BASE/'scripts'),str(BASE/'revision')]
    import predict_power_ratio as strict
    import planning
    f=pd.read_parquet(BASE/'01_data/reference_features.parquet').set_index('paper_row_id')
    cols=protocol['levels']['B3']['columns'][1:]
    x=f.loc['P0010',cols].to_dict()
    bounds=planning.get_bounds(x)
    lo,hi=bounds['rho_min'],bounds['rho_max']
    xs=[0.,lo/2,lo,(hi+1)/2,1.]
    before=[strict.predict_power_ratio(v,x) for v in xs]
    first=planning.predict_many(xs,x)
    unseen=f.loc['P0128',cols].to_dict()
    other=[fn.predict_power_ratio(.5,unseen) for fn in (strict,planning)]
    data=dict(inputs=x,rhos=xs,bounds=bounds,strict=before,first=first,unseen=other)
    require([before[i]['support_status'] for i in (0,4)]==EXPECT['strict_P0010'],data)
    require(all(before[i]['predicted_power_ratio'] is None for i in [1,3]) and
            before[2]['predicted_power_ratio']==first[2]['predicted_power_ratio'] and
            before[2]['predicted_power_ratio'] is not None, data)
    require([r['unavailable_reason'] or r['prediction_method'] for r in first]==EXPECT['first_revision_P0010'],data)
    require(first[4]['predicted_power_ratio']==1 and
            abs(first[3]['predicted_power_ratio']-(1+first[3]['k_end'])/2)<1e-12,data)
    require(all(r['predicted_power_ratio'] is None for r in other),data)
    return data


if __name__=='__main__':
    protocol=check_baseline()
    result=old(protocol)
    dump(E/('old_after.json' if 'after' in sys.argv else 'old_before.json'),result)
    if 'after' in sys.argv:
        require(result==json.loads((E/'old_before.json').read_bytes()), 'legacy behavior changed')
    print('PASS environment, receipt, inputs, 16 artifacts, original inventory, legacy behavior',result['bounds'])
