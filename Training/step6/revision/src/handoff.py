"""Final external and internal acceptance. Keep the checker's mixed text as text."""
from common_rev import *
from verify import formal,inspect,verify
def run():
 assert O==B
 cmd('planning',['qa/planning/check.py',B/'tests/planning.json'])
 out=subprocess.run([sys.executable,'-B','tools/check.py','--handoff',str(B)],cwd=K,encoding='utf-8',capture_output=True)
 assert out.returncode==0 and 'STRUCTURE_OK' in out.stdout and 'KIT_OK' in out.stdout
 print(out.stdout)
 save('reproducibility/handoff.json',dict(args=['tools/check.py','--handoff','$OUT'],exit=out.returncode,stdout=out.stdout,stderr=out.stderr))
 table('reproducibility/files.csv',[dict(path=p.relative_to(B).as_posix(),bytes=p.stat().st_size,sha256=sha(p)) for p in formal()])
 inspect();verify()
if __name__=='__main__':run()
