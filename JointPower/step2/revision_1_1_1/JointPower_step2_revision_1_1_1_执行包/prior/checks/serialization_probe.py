"""Confirm whether rewriting core/check.json changes bytes and affects judge. Original read only.
Usage: python -I -S -B -X utf8 serialization_probe.py STAGE
Run on a trusted candidate only. This creates a temporary copy (~1 GiB).
Exit status 0 means the diagnostic ran, not that the candidate passed.
"""
import sys,tempfile,shutil,subprocess,hashlib,json,platform
from pathlib import Path
def call(root,*args):
    result=subprocess.run([sys.executable,'-I','-S','-B','-X','utf8',*args],cwd=root,capture_output=True,encoding='utf-8')
    return dict(command=list(args),exit=result.returncode,
             stdout=result.stdout.strip().splitlines()[-1:],stderr=result.stderr.strip().splitlines()[-1:])
def verify(stage):
    with tempfile.TemporaryDirectory() as d:
        work=Path(d)/'copy'
        shutil.copytree(stage,work,ignore=shutil.ignore_patterns('local','.git','__pycache__','*.zip.0*'))
        f=work/'audit/core/check.json'
        old=f.read_bytes()
        initial=call(work,'tests/judge.py')
        if initial['exit']!=0:raise ValueError(initial)
        results=[call(work,'tests/corecheck.py','--record'),call(work,'tests/judge.py','--record')]
        new=f.read_bytes()
        changed={'before':len(old),'after':len(new),'equal':old==new,'json_equal':json.loads(old)==json.loads(new),
                 'original_crlf_lines':old.count(b'\r\n'),'identical_if_LF':old.replace(b'\r\n',b'\n')==new,
                 'before_sha':hashlib.sha256(old).hexdigest(),'after_sha':hashlib.sha256(new).hexdigest()}
        # Recovery control. Restore the original verified receipt and files invalidated
        # by the failed regenerated judge, without changing any archived digest.
        for rel in ['audit/gate11.json','acceptance_matrix.csv','acceptance.json','audit/tests.json']:
            shutil.copyfile(stage/rel,work/rel)
        f.write_bytes(old)
        control=call(work,'tests/judge.py','--record')
        return dict(os=platform.system(),python=platform.python_version(),pristine=initial,rerun=results,bytes=changed,restored=control)
if __name__=='__main__':print(json.dumps(verify(Path(sys.argv[1]).resolve()),ensure_ascii=False,indent=2))
