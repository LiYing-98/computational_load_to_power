from baseline import *
def public():
 lines=[]
 def go(p,*cmd):
  cp=subprocess.run([sys.executable,'-B',*cmd],cwd=p,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',env={**os.environ,'PYTHONUTF8':'1'})
  lines.append(f"{p.name} python -B {cmd[0]} | return={cp.returncode}\n"+cp.stdout)
  print(lines[-1],flush=True)
  if '--read-only' not in sys.argv:(A/'baseline.log').write_text('\n'.join(lines),encoding='utf8')
  cp.check_returncode()
 go(K,'tools/check.py','--baseline',str(P))
 go(P,'review.py')
 go(Q,'review.py')
if __name__=='__main__':public()
