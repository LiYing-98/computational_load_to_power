from common5 import *
def git(*args):return subprocess.check_output(['git','--no-optional-locks',*args],cwd=R).rstrip(b'\n\r')
pre='--start'in sys.argv
path=R/'.runtime/revision5/frozen.json';status=git('status','-sb','--untracked-files=normal')
d=dict(HEAD=git('rev-parse','HEAD').decode(),branch=git('branch','--show-current').decode(),status_lines=len(status.splitlines()),sha256=hashlib.sha256(status).hexdigest())
if pre:
 assert not path.exists()
 save('revision/tests/start.json',dict(d,start=now()));(R/'.runtime/revision5/status.txt').write_bytes(status)
skip={'.runtime','.cache','.git','__pycache__','.venv','venv','node_modules','.pytest_cache','.ipynb_checkpoints','public'}
files={}
for name in ['step'+str(n)for n in range(1,9)]+['step8_exp_1','step8_exp_1_2','CPU','Node/step1','Node/step2','Node/step3','Node/step4']:
 for a,sub,fs in os.walk(REPO/name):
  sub[:]=[k for k in sub if k not in skip and not (Path(a)/k).is_symlink()]
  for f in fs:
   k=Path(a)/f
   if not k.is_symlink():files[k.relative_to(REPO).as_posix()]=sha(k)
if pre:save(path,files)
old=json.loads(path.read_bytes());diff=sorted(k for k in old.keys()|files.keys()if old.get(k)!=files.get(k))
s=json.loads((R/'revision/tests/start.json').read_bytes())
p=dict(before=len(old),after=len(files),changed=diff,exclude=sorted(skip),symlinks='skip',matched_git_status=all(s[k]==v for k,v in d.items()),baseline=sha(path),checked=now())
save('revision/tests/'+('first'if pre else'final')+'_history.json',p)
assert not diff;print(p)
