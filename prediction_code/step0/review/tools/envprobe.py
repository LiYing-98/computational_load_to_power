"""Collect actual imports and roles, then exercise the public preflight."""
import sys,os,sysconfig,struct,hashlib,platform,locale,json,time,argparse,importlib,importlib.metadata as md
from pathlib import Path
a=argparse.ArgumentParser();a.add_argument('--root',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--lab',action='store_true');x=a.parse_args()
r=x.root.resolve();d=x.out.resolve();d.mkdir(exist_ok=False,parents=True)
sys.path.insert(0,str(r))
def alias(p):
 p=Path(p).resolve()
 for root,n in [(r,'ROOT'),(Path(sys.prefix),'ENV'),(Path(sys.base_prefix),'CPython'),(Path(os.environ['SystemRoot']),'Windows')]:
  if p.is_relative_to(root):return n+'/'+p.relative_to(root).as_posix()
 return 'external/'+p.name
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(name,z):(d/name).write_text(json.dumps(z,ensure_ascii=False,allow_nan=False,indent=1),encoding='utf8')
start=time.time()
import psutil
from JointPower.step2 import revision_1_1_1 as jp
sel=jp.resolve_bindings(r/'Workload/step2/results/C_crossday','C')
pre={k:{t:q[t] for t in ('L','B','weight_issues','readiness')} for k,q in sel.items()}
save('preflight.json',pre)
if any(q['weight_issues'] for q in sel.values()):
 assert all('L1' in str(q['weight_issues']) and 'FileNotFoundError' in str(q['weight_issues']) and not q['readiness']['instance_metering_ready'] for q in sel.values())
 print('verified L1 FileNotFoundError 3/3 groups')
 sys.exit(0)
from step8.scripts.engine import _backend_packages
_backend_packages()
names='numpy pandas scipy sklearn joblib cloudpickle threadpoolctl pyarrow psutil xgboost catboost PIL dateutil six packaging tzdata'.split()
imports={}
for name in names:
 module=importlib.import_module(name);f=Path(module.__file__);version=str(module.__version__)
 pkg={'sklearn':'scikit-learn','PIL':'pillow','dateutil':'python-dateutil'}.get(name,name)
 try:
  dist=md.distribution(pkg);lic=dist.metadata.get('License-Expression') or dist.metadata.get('License') or ''
  licenses=[str(f) for f in dist.files or [] if any(s in f.name.upper() for s in ['COPYING','LICENSE','NOTICE']) and Path(dist.locate_file(f)).is_file()]
  if not lic:lic=' '.join(c for c in dist.metadata.get_all('Classifier',[]) if c.startswith('License'))
 except md.PackageNotFoundError:lic='项目附带模块，未见 dist-info';licenses=[]
 imports[pkg]=dict(version=version,file=alias(f),sha256=sha(f),licence_hint=lic.splitlines()[0][:160] if lic else '见本地许可文件',notices=licenses[:10],release='本次无发布批准，按目标平台另审原生库、第三方声明与许可')
from PIL import ImageFont
fonts={}
for name in ('msyh.ttc','msyhbd.ttc'):
 f=Path(os.environ['SystemRoot'])/'Fonts'/name
 if f.exists():fonts[name]=dict(face=ImageFont.truetype(str(f),16).getname(),sha256=sha(f),role='可选绘图，使用系统安装，无随附授权')
import threadpoolctl
pools=[{**m,'filepath':alias(m['filepath'])} for m in threadpoolctl.threadpool_info()]
info=dict(start=start,end=time.time(),sys_version=sys.version,platform=platform.platform(),arch=platform.machine(),cpu=platform.processor(),bits=struct.calcsize('P')*8,cpu_count=os.cpu_count(),locale=locale.getlocale(),encoding=locale.getencoding(),io=sys.stdout.encoding,fs=sys.getfilesystemencoding(),threads={s:os.getenv(s) for s in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS')},pools=pools,utf8=sys.flags.utf8_mode,optimize=sys.flags.optimize,isolated=sys.flags.isolated,executable=alias(sys.executable),sha256=sha(Path(sys.executable)),venv=sys.prefix!=sys.base_prefix,paths=[alias(t) for t in sys.path],memory=psutil.virtual_memory()._asdict(),disk=psutil.disk_usage(str(r))._asdict(),fonts=fonts,modules=imports,installed={a.name:a.version for a in md.distributions()})
if x.lab:
 v=json.loads((r/'JointPower/step2/revision_1_1_1/audit/protect/before.json').read_bytes())['meta']
 info['recorded']={k:v.get(k) for k in ('head','tree','platform','cpu','packages')}
 info['package_diff']={k:(w,info['installed'].get(k)) for k,w in v['packages'].items() if info['installed'].get(k)!=w}
save('probe.json',info)
print('imports',len(imports),'numpy',imports['numpy']['version'],'fonts',len(fonts),'runtime',info['executable'])
