"""Local-only review copy. Seal once, read back every stored byte, and validate the extracted tree.
Rerun creation in a new directory, never overwrite an existing review or manifest.
"""
from pathlib import Path
import argparse,csv,datetime,hashlib,json,os,subprocess,sys,zipfile,re,collections
from verify_delivery import B,manifest,formal,loc,sha,verify
if not __debug__:raise SystemExit('Assertions required')
def receipt(path,obj):
    with path.open('x',encoding='utf-8',newline='\n')as out:json.dump(obj,out,ensure_ascii=False,indent=2);out.write('\n')
def seal():
    rows=[dict(path=k,bytes=loc(k).stat().st_size,sha256=sha(k),section=k.split('/')[0]if '/'in k else 'root')for k in formal()]
    with (B/manifest).open('x',encoding='utf-8-sig',newline='')as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader();w.writerows(rows)
    print('Sealed',len(rows),sha(manifest),flush=True)
def package(label,pinned=None):
    assert re.fullmatch(r'[A-Za-z0-9_]+',label)
    checked=verify();print(json.dumps(checked,ensure_ascii=False),flush=True)
    dest=B/'.runtime'/label
    assert dest.resolve().is_relative_to(B)and not dest.exists()
    dest.mkdir(parents=True)
    prefix='Training_step6_exp_1_revision/'
    archive=dest/'Training_step6_exp_1_revision_科研审查包.zip'
    names=sorted([*formal(),manifest])
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=8,strict_timestamps=True)as w:
        for n in names:w.write(loc(n),arcname=prefix+n)
    location=dest/'readback'/prefix
    with zipfile.ZipFile(archive)as z:
        assert z.testzip()is None and z.namelist()==[prefix+n for n in names]
        for n in names:
            x=(location/n).resolve()
            assert x.is_relative_to(location.resolve())
            data=z.read(prefix+n);assert hashlib.sha256(data).hexdigest()==sha(n)
            x.parent.mkdir(exist_ok=True,parents=True)
            with x.open('xb')as f:f.write(data)
    proc=subprocess.run([sys.executable,'-B',str(location/'src/verify_delivery.py')],cwd=dest,env=dict(os.environ,PYTHONUTF8='1'),capture_output=True)
    assert proc.returncode==0,proc.stderr[-600:]
    result=json.loads(proc.stdout)
    assert result==checked
    if pinned:
        from handoff import verify as additional
        external=additional(location,pinned)
        assert external['exit']==0
        receipt(dest/'readback_handoff.json',external)
    deliver=dict(state='PASS',utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),archive_name=archive.name,
         sha256=sha(archive),compressed_bytes=archive.stat().st_size,files_including_manifest=len(names),
         file_bytes=sum(loc(n).stat().st_size for n in names),categories=collections.Counter(x.split('/')[0] if '/'in x else 'root'for x in names),
         crc='PASS',all_member_bytes='PASS',verification=result,external_recheck='PASS'if pinned else None)
    receipt(dest/'delivery.json',deliver)
    with (dest/'SHA256SUMS').open('x',encoding='utf-8',newline='\n')as out:out.write(sha(archive)+'  '+archive.name+'\n')
    print('archive',len(names),sha(archive),archive.stat().st_size,flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seal',action='store_true');p.add_argument('--name',default='review_ready')
    p.add_argument('--pinned',type=Path,help='Exp root for external package check. Set EXR_KIT to package directory.')
    a=p.parse_args()
    if a.seal:seal()
    package(a.name,a.pinned.resolve()if a.pinned else None)
