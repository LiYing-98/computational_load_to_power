"""Offline negative control for the Step2 acceptance matrix generator only.
Run with "python3 -B /path/to/matrix_guard.py JointPower/step2".
Each invocation creates fresh temporary copies of the submitted evidence.
Does not run models, change originals, or assess the transport manifest.
"""
from pathlib import Path
import sys, tempfile, shutil, subprocess, json
base=Path(sys.argv[1]).resolve()
def probe(probe_name):
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as td:
        target=Path(td)
        for subdir in ("audit", "logs", "configs", "JointPower_step2_执行包", "tests"):
            shutil.copytree(base/subdir,target/subdir)
        def mutate(path,change):
            p=target/path
            original=json.loads(p.read_bytes())
            change(original)
            p.write_text(json.dumps(original),encoding='utf8')
        if probe_name in ("negatives","conflicts"):
            mutate('audit/choices/check.json', lambda obj:obj.update(negatives={"binding":0,"precision":0,"fractions":0}))
        if probe_name in ("state","conflicts"):
            mutate('audit/state/proof.json', lambda obj:obj.update(status="FAIL",matched=[]))
        if probe_name in ("traces","conflicts"):
            (target/'audit/traces.json.gz').write_bytes(b'x')
        if probe_name in ("old","conflicts"):
            (target/'logs/old_offline.log').write_bytes(b'FAIL '*150)
        if probe_name=="control_failure":
            mutate('audit/choices/check.json', lambda obj:obj.update(status="FAIL"))
        ret=subprocess.run([sys.executable,'-B',str(target/'tests/matrix.py')],capture_output=True,text=True,cwd=target)
        if ret.returncode:
            return dict(returncode=ret.returncode, why=ret.stderr.splitlines()[-1])
        out=json.loads((target/'acceptance.json').read_bytes())
        return dict(returncode=ret.returncode,status=out['status'],results={x['id']:[x['status'],x['tested'],x['expected_rejections']] for x in out['cases'] if x['id'] in ("J01","J03","J04","J08","J10")})
print(json.dumps({key:probe(key) for key in ("original","state","traces","negatives","old","conflicts","control_failure")}, indent=2))
