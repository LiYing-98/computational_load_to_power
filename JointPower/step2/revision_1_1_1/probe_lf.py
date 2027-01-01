from startup import *
import tempfile,shutil
def main():
 with tempfile.TemporaryDirectory(dir=N/'local') as tmp:
  d=Path(tmp)/'base';shutil.copytree(B,d,ignore=shutil.ignore_patterns('local','.git','__pycache__','*.zip','*.zip.0*'))
  p=d/'audit/core/check.json';old=p.read_bytes()
  wrap="""from pathlib import Path
import sys,runpy
orig=Path.write_text
def lf(self,data,*a,**kw):kw.setdefault('newline','\\n');return orig(self,data,*a,**kw)
Path.write_text=lf
sys.argv=sys.argv[1:]
runpy.run_path(sys.argv[0],run_name='__main__')
"""
  commands=[]
  def call(*cmd,expect=0):
   j=sp.run([sys.executable,'-I','-S','-B','-X','utf8',*cmd],cwd=d,capture_output=True,encoding='utf8')
   commands.append(dict(cmd=cmd,exit=j.returncode,out=j.stdout[-220:],err=j.stderr[-300:].replace(str(d),'COPY')));print(commands[-1],flush=True)
   assert j.returncode==expect
  call('tests/judge.py')
  call('-c',wrap,'tests/corecheck.py','--record')
  new=p.read_bytes();assert old!=new and old.replace(b'\r\n',b'\n')==new and json.loads(old)==json.loads(new)
  call('tests/judge.py','--record',expect=1)
  assert 'stage aggregate counts or evidence drift' in commands[-1]['err']
  for key in ['audit/gate11.json','acceptance_matrix.csv','acceptance.json','audit/tests.json','audit/core/check.json']:shutil.copyfile(B/key,d/key)
  call('tests/judge.py','--record')
  save(A/'lf111.json',dict(platform=platform.system(),method='simulated text LF',before=len(old),after=len(new),crlf=old.count(b'\r\n'),old=hashlib.sha256(old).hexdigest(),new=hashlib.sha256(new).hexdigest(),commands=commands))
if __name__=='__main__':main()
