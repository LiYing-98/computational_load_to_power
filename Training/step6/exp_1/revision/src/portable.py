"""Use the frozen override in a shallow-root simulation, and rerun every example as a real file from another CWD."""
from base import *
import tempfile
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(B/'prototype'))
import pins
def check():
    before=pins.HERE;env=os.environ.get('EX1_FIXED')
    tests=[]
    try:
        # Only the in-memory location changes. No writing or traversal at the drive root.
        pins.HERE=Path(B.anchor)/'extracted'
        assert len(pins.HERE.parents)==1
        os.environ['EX1_FIXED']=str(F)
        f,s=pins.pinned();assert f==F and s.is_file()
        tests.append(dict(root_depth=1,override='valid',outcome='pinned six inputs'))
        for override in ('','   ',None):
            if override is None:os.environ.pop('EX1_FIXED',None)
            else:os.environ['EX1_FIXED']=override
            try:pins.pinned()
            except FileNotFoundError:tests.append(dict(root_depth=1,override=override,outcome='required input unavailable'))
            else:raise AssertionError('unexpected fallback')
    finally:
        pins.HERE=before
        if env is None:os.environ.pop('EX1_FIXED',None)
        else:os.environ['EX1_FIXED']=env
    with tempfile.TemporaryDirectory()as name:
        def run(row):
            q=at(row['request']);p=at(row['response'])
            data,r=cli({},path=q,where=Path(name))
            expected=read(p)
            assert data==expected and not r['stderr'] and r['exit']==0
            assert data.get('approved')is False
            return dict(sample=row['name'],**r,parsed_identical=True)
        with ThreadPoolExecutor(max_workers=4)as pool:examples=list(pool.map(run,rows(at('examples/index.csv'))))
    assert len(examples)==32 and len(tests)==4
    out=dict(status='PASS',location=tests,program={p.name:sha(p)for p in sorted((B/'prototype').glob('*.py'))},file_calls=examples)
    save('tests/portable.json',out,True)
    print(out['status'],len(tests),'root cases',len(examples),'example calls')
if __name__=='__main__':check()
