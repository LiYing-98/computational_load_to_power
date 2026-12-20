from common4 import *
skip={'.runtime','__pycache__','.venv','.cache','.git','node_modules','.pytest_cache','venv','.ipynb_checkpoints','public'}
base=R/'.runtime/before.json'
files={}
for d in ['step'+str(i)for i in range(1,9)]+['step8_exp_1','step8_exp_1_2','CPU','Node/step1','Node/step2','Node/step3']:
 for a,sub,ff in os.walk(REPO/d):
  sub[:]=[n for n in sub if n not in skip and not (Path(a)/n).is_symlink()]
  for n in ff:
   p=Path(a)/n
   if not p.is_symlink():files[p.relative_to(REPO).as_posix()]=sha(p)
if '--start'in sys.argv:
 assert not base.exists()
 save(base,files)
else:
 pre=json.loads(base.read_bytes());delta=[k for k in files.keys()|pre.keys()if files.get(k)!=pre.get(k)]
 save('audit/history.json',dict(before=len(pre),after=len(files),changes=sorted(delta),excluded=sorted(skip),links='skip',fingerprint=sha(base)))
 assert not delta,delta[:5]
print(len(files))
