"""Read-only historical reproduction. Temporary trials use copies of each configuration."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
from pathlib import Path
import hashlib,json,subprocess,sys,os
N=Path(__file__).resolve().parents[1];ROOT=N.parents[2]
KIT=N/"JointPower_step2_revision_执行包"
d=N/"audit/site"; d.mkdir(exist_ok=True,parents=True)
for script in ("prior/pa_site/probe_site.py","prior/energy/probe_missing.py"):
    f=KIT/script
    p=subprocess.run([sys.executable,"-B","-X","utf8",str(f),"../../.."],cwd=N,capture_output=True,encoding="utf8",env=dict(os.environ,TMP=str(d),TEMP=str(d)))
    meta=dict(script=script,args=["-B","-X","utf8","KIT/"+script,"../../.."],exit=p.returncode,sha256=hashlib.sha256(f.read_bytes()).hexdigest(),stderr=p.stderr,stdout=json.loads(p.stdout) if not p.returncode else p.stdout)
    stable111.save_text(d/("old_"+f.stem+".json"),json.dumps(meta,indent=1,ensure_ascii=False),"utf8")
    p.check_returncode()
    print(script,meta["stdout"].get("n",meta["stdout"].get("cases",{}).get("unknown_count")))

