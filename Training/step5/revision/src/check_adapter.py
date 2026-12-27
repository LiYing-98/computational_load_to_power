"""Persist both real adapters before checking answers. No expected file enters the analyst code."""
from guard import K,O,save,sha
import sys,subprocess,json
def main():
 t=O/'tests'
 a=json.loads((t/'platform_actual.json').read_text(encoding='utf-8-sig'))
 a['W04']=json.loads((t/'W04.json').read_text(encoding='utf-8-sig'))
 p=t/'research_actual.json'
 save(p,a)
 cmd=[sys.executable,'-B','fixtures/check_research.py',str(p)]
 x=subprocess.run(cmd,cwd=K,capture_output=True,text=True,encoding='utf8')
 save(O/'audit/research_check.json',dict(program='fixtures/check_research.py',input='tests/research_actual.json',sha256=sha(p),rc=x.returncode,stdout=x.stdout,stderr=x.stderr))
 print(x.stdout);assert x.returncode==0,x.stderr
if __name__=='__main__':main()
