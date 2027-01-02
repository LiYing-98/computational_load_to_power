"""Assemble a local, separate CPython tree using a positive list. No original virtual environment is copied."""
from base import *
import importlib.metadata as meta,platform,struct,locale,sysconfig,collections
pkgs='numpy pandas scipy scikit-learn joblib cloudpickle threadpoolctl pyarrow psutil six python-dateutil tzdata packaging pillow'.split()
def enroll(target,lock=None):
 b=Path(sys.base_prefix);v=Path(sysconfig.get_path('purelib'))
 if sys.platform!='win32' or sys.version_info[:2]!=(3,12):raise ValueError('requires original Windows CPython 3.12 source')
 if target.exists() and any(target.iterdir()) and not lock.exists():raise FileExistsError(target)
 target.mkdir(parents=True,exist_ok=True)
 entries={}
 def reg(p,owner,path=None):
  if not p.is_file():return
  dest=path or p.relative_to(b)
  if set(dest.parts)&{'__pycache__','tests','test','testing_private','benchmarks','idlelib','turtledemo','ensurepip','tkinter','lib2to3','venv','unittest_extra','examples'}:return
  if p.suffix in ('.pyc','.pyo','.pxd','.pyx','.cpp','.h','.hpp','.lib','.pyi','.ipynb','.pdb','.pth'):return
  if owner=='CPython' and p.name.startswith(('_test','_tkinter','tcl86','tk86')):return
  entries[dest.as_posix()]=(p,owner)
 for p in [b/'python.exe',b/'LICENSE.txt',*b.glob('*.dll'),*(b/'DLLs').glob('*')]:reg(p,'CPython')
 for p in (b/'Lib').iterdir():
  if p.name in ('site-packages','sitecustomize.py','usercustomize.py','__pycache__'):continue
  if p.is_file():reg(p,'CPython')
  elif p.name not in ('test','ensurepip','idlelib','tkinter','venv'):
   for f in p.rglob('*'):reg(f,'CPython')
 for n in pkgs:
  dist=meta.distribution(n)
  for item in dist.files or []:
   if '..' in item.parts or item.is_absolute():continue
   f=Path(dist.locate_file(item))
   if f.is_file() and f.is_relative_to(v):reg(f,n,Path('Lib/site-packages')/f.relative_to(v))
 print('runtime selection',len(entries),flush=True)
 def cp(k):
  p,n=entries[k];d=target/k;d.parent.mkdir(exist_ok=True,parents=True)
  if d.is_symlink() or not d.resolve().is_relative_to(target.resolve()):raise ValueError(k)
  if not d.exists():shutil.copyfile(p,d)
  h=sha(p)
  if sha(d)!=h:raise ValueError(k)
  return dict(path=k,package=n,size=d.stat().st_size,sha256=h,source='base' if n=='CPython' else 'site',licence='保留许可及第三方声明，未作再分发批准')
 with concurrent.futures.ThreadPoolExecutor(8) as pool:rec=list(pool.map(cp,sorted(entries)))
 if lock:write(lock,rec)
 print(len(rec),sum(r['size'] for r in rec))
def check(target,lock):
 for row in rows(lock):
  f=target/row['path']
  if not f.resolve().is_relative_to(target.resolve()) or not f.is_file() or sha(f)!=row['sha256']:raise ValueError(row['path'])
 print('runtime_verified',len(rows(lock)))
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('action',choices=['build','check']);a.add_argument('runtime',type=Path);a.add_argument('lock',type=Path)
 x=a.parse_args();(enroll if x.action=='build' else check)(x.runtime,x.lock)


