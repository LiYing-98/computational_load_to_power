"""Compare complete responses, without access to the grading oracle."""
import subprocess,sys,tempfile,argparse
from collections import Counter
from pathlib import Path
from src.engine import solve,Grid
from src.io1 import HOME,E,write,lines,decode,digest

def check(inputs,batch,out):
    qs=lines(inputs);xs=lines(batch)
    grid=E/'upstream/profile_grid.csv';provider=Grid(grid)
    rows=[]
    (HOME/'.runtime').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=HOME/'.runtime')as tmp:
        f=Path(tmp)/'request.json'
        for q,y in zip(qs,xs,strict=True):
            x=solve(q,provider)
            write(f,q)
            p=subprocess.run([sys.executable,'-B','-X','utf8',str(HOME/'run.py'),'single','--input',str(f),'--grid',str(grid)],
                cwd=tmp,capture_output=True,encoding='utf8')
            z=decode(p.stdout) if p.returncode==0 else {}
            rows.append(dict(case_id=q['case_id'],exit=p.returncode,status=x['status'],memory=digest(x),
                batch=digest(y),single=digest(z),agree=digest(x)==digest(y)==digest(z),stderr=p.stderr))
    write(out,rows)
    print(len(rows),Counter(r['status'] for r in rows))
    if not all(r['agree'] for r in rows):raise SystemExit(1)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('inputs','batch','out'):p.add_argument('--'+key,required=True)
    check(**vars(p.parse_args()))
