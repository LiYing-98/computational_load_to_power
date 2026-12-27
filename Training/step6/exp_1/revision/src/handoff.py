"""Call the unmodified external handoff validator and retain actual outputs."""
from base import *
def verify(root,exp):
    k=kit();p=k/'tools/check.py'
    x=subprocess.run([sys.executable,'-B',str(p),'--exp',str(exp),'--handoff',str(root)],cwd=k,capture_output=True)
    out=x.stdout.decode('utf8');err=x.stderr.decode('utf8')
    print(out,end='');print(err,end='',file=sys.stderr)
    entry=dict(utc=now(),tool_sha256=sha(p),command='python -B $KIT/tools/check.py --exp $EXP --handoff $STAGE',
        stdout=out,stderr=err,exit=x.returncode)
    if x.returncode==0:
        verdict=json.loads(next(t.split(' ',1)[1]for t in out.splitlines()if t.startswith('HANDOFF_REVIEW ')))
        assert not verdict['ref_differences']and verdict['gate_ok']and len(verdict['tasks'])==6 and set(verdict['tasks'].values())=={'PASS'}
        entry['review']=verdict
    return entry
if __name__=='__main__':
    p=verify(B,E)
    if '--record'in sys.argv:save('reproducibility/handoff.json',p,True)
    raise SystemExit(p['exit'])
