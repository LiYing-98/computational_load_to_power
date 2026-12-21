"""First release only. Rebuild in isolation; existing scientific outputs are never replaced."""
from rebuild import build,review,X,R
from pathlib import Path
import tempfile,os,shutil,json
def main():
    if not __debug__:raise RuntimeError('do not use -O')
    assert not any((R/v).exists() for v in ['results','examples','figures']),'已有交付请用 rebuild.py'
    X.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=X,prefix='release_') as tmp:
        out=Path(tmp)
        build(out)
        payload=sorted(f.relative_to(out) for f in out.rglob('*') if f.is_file())
        for v in payload:
            if (R/v).exists():assert review.sha(R/v)==review.sha(out/v),v
        for v in payload:
            if v.parts[0]=='audit'and not (R/v).exists():os.replace(out/v,R/v)
        for v in ['figures','examples','results']:os.replace(out/v,R/v)
        print('Published staged artifacts',len(payload))
if __name__=='__main__':main()
