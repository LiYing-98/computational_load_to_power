"""Repeat the brief's independent post-pipeline checks. Requires the extracted external kit."""
from common4 import *
import argparse,subprocess
commands=('tests/test_ledger.py','tests/test_lookup.py','kestrel/check.py','measurement_plan/design.py',
          'tests/test_a_revision.py','tests/test_b1.py','tests/test_b2.py','src/revision4.py','src/checkkit4.py --kit <kit>')
def run(directory):
 if not __debug__:raise RuntimeError('Required assertions disabled')
 directory=Path(directory).resolve(strict=True)
 assert not directory.is_relative_to(REPO) and (directory/'verify_step4.py').is_file()
 rows=[]
 for cmd in commands:
  args=[str(directory) if arg=='<kit>'else arg for arg in cmd.split()]
  result=subprocess.run([sys.executable,'-B','-X','utf8',*args],capture_output=True,cwd=R,
                        env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8'))
  print(cmd,result.returncode,result.stdout.decode('utf8','replace')[-146:],flush=True)
  if result.returncode:
   print(result.stderr.decode('utf8','replace')[-800:],file=sys.stderr)
   raise SystemExit(result.returncode)
  rows.append(dict(command='python -B -X utf8 '+cmd,exit_code=result.returncode,script_sha256=sha(args[0]),
                   stdout_sha256=hashlib.sha256(result.stdout).hexdigest(),stderr_bytes=len(result.stderr)))
 out('revision/standalone.csv',rows)
 for x in read('reproducibility/replay_files.csv'):
  assert sha(x['path'])==x['first_sha256']==x['second_sha256'],x['path']
 print('Independent checks passed. No change in the replayed tables.')
if __name__=='__main__':
 parser=argparse.ArgumentParser()
 parser.add_argument('--kit',required=True)
 run(parser.parse_args().kit)
