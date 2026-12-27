"""Package only manifest-listed deliverables. Verify extracted bytes and independent local checks."""
import verify_delivery as audit
from common import *
import zipfile
def pack(label):
    assert re.fullmatch('[a-zA-Z0-9_-]+',label)
    root=B/'.runtime'/label
    assert root.resolve().is_relative_to(B/'.runtime') and not root.exists()
    root.mkdir(parents=True)
    base='Training_step6_exp_1'
    arc=root/(base+'_科研审查包.zip')
    origin=B/'reproducibility/files.csv'
    expected={r['path']:r['sha256']for r in rows(origin)}
    expected['reproducibility/files.csv']=sha(origin)
    assert set(expected)==set(audit.published())
    with zipfile.ZipFile(arc,'x',zipfile.ZIP_DEFLATED,compresslevel=7)as z:
        for f,checksum in sorted(expected.items()):
            path=B/f
            assert sha(path)==checksum and path.resolve().is_relative_to(B) and '.runtime' not in path.relative_to(B).parts
            item=zipfile.ZipInfo(base+'/'+f,(2026,12,27,0,0,0))
            item.compress_type=zipfile.ZIP_DEFLATED
            item.external_attr=0o100644<<16
            z.writestr(item,path.read_bytes())
    out=root/'audit_copy'
    with zipfile.ZipFile(arc)as z:
        assert z.testzip()is None and z.namelist()==sorted(base+'/'+f for f in expected)
        for f,s in expected.items():
            dest=out/base/f
            assert dest.resolve().is_relative_to(out.resolve())
            val=z.read(base+'/'+f)
            assert sha(val)==s
            dest.parent.mkdir(exist_ok=True,parents=True)
            with dest.open('xb')as v:v.write(val)
    proc=subprocess.run([sys.executable,'-I','-B','-S',out/base/'src/verify_delivery.py'],cwd=out,capture_output=True)
    if proc.returncode:
        print(redact(proc.stderr.decode('utf-8','replace'))[-650:]);raise SystemExit(proc.returncode)
    report=dict(archive=arc.name,sha256=sha(arc),bytes=arc.stat().st_size,entries=len(expected),CRC_and_SHA256='PASS',
                isolated_copy=json.loads(proc.stdout))
    (root/'archive_check.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    print(arc.name,report['sha256'],report['bytes'],report['entries'],report['isolated_copy']['result'])
if __name__=='__main__':pack(sys.argv[1])
