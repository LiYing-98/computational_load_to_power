"""Read-only local ORFEO replay. Requires the original off-manifest caches.

From Node/step5: python -B -X utf8 revision/patch52/mask/replay.py
All inputs are copied into an ephemeral workspace. JSON receipt goes to stdout.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


R = Path(__file__).resolve().parents[3]


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def replay(tmp):
    stage = tmp/'Node/step5'
    for folder in ('src','templates','.runtime/raw/turbo'):
        shutil.copytree(R/folder, stage/folder)
    sources = ['revision/orfeo/routes/legacy_windows.csv','../step4/parameters/orfeo_serving.csv',
               '.runtime/raw/ipmi']
    for meter in ('sensor','ipmi','nv'):
        sources += ['.runtime/raw/'+meter+suffix for suffix in
                    ('.parquet','.parquet.meta','_quick.parquet','_quick.parquet.sha')]
    archive = '../step4/.runtime/h100/'
    sources += [archive+f for f in ('infra.pdf','sensor.json','nv.json','turbo.json',
                                    'turbo.meta','turbo.meta.meta.json')]
    sources += [archive+f.name for f in (R/archive).glob('turbo*.data*')]
    for path in sources:
        target = (stage/path).resolve()
        assert target.is_relative_to(tmp)
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(R/path,target)
    env = dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')
    if (R.parents[2]/'.deps').is_dir():
        env['PYTHONPATH'] = os.pathsep.join([str(R.parents[2]/'.deps'),env.get('PYTHONPATH','')])
    args = ['-B','-X','utf8','src/orfeo5.py']
    run = subprocess.run([sys.executable,*args],cwd=stage,env=env,check=True,
                         encoding='utf-8',stdout=subprocess.PIPE)
    outputs = ['orfeo/'+name+'.csv' for name in
               'windows pairs sources hosts deployments channels intervals sensitivity summary lag psu negatives perturb substitute'.split()]
    outputs += ['revision/orfeo/mask/'+name for name in
                'noon_split.csv noon_support.csv sampling.csv independent.csv aggregation.csv intervals.csv stress_windows.csv.gz comparison.csv summary.csv audit.json'.split()]
    # Only the legacy input was copied, so every output must have been regenerated.
    checks = {name:dict(reference=digest(R/name),replay=digest(stage/name)) for name in outputs}
    diff = [name for name,z in checks.items() if z['replay']!=z['reference']]
    details = json.loads((stage/'revision/orfeo/mask/audit.json').read_text('utf-8'))
    print(json.dumps(dict(command='python '+' '.join(args), exit_code=run.returncode,
                          output=run.stdout.strip().splitlines(),audit=details,
                          sha256=checks,changed=diff),ensure_ascii=False,indent=2))
    return int(bool(diff))


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('enable assertions')
    with tempfile.TemporaryDirectory(prefix='c2a_',dir=R/'.runtime') as tmp:
        raise SystemExit(replay(Path(tmp).resolve()))
