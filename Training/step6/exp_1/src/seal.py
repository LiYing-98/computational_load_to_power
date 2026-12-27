"""Assemble the delivery inventory in this directory. For verification alone, use verify_delivery.py."""
import verify_delivery as audit
from common import *
def manifest():
    assert O==B
    data=[]
    for n in sorted(audit.published()):
        if n=='reproducibility/files.csv':continue
        q=B/n;data.append(dict(path=n,bytes=q.stat().st_size,sha256=sha(q)))
    table('reproducibility/files.csv',data)
if __name__=='__main__':
    manifest()
    proof=audit.evaluate(building=True)
    save('tests/delivery.json',proof)
    manifest()
    audit.main()
