"""Preflight. Round-trip the staged, independently tested calculation payload first."""
from pathlib import Path
import sys,hashlib,json,zipfile
N=Path(__file__).resolve().parents[1];sys.path.insert(0,str(N/'review'))
from restore import digest,restore,extract
def main():
    actual=N/'local/offline_first'
    f=N/'local/trial';f.mkdir(exist_ok=False)
    index={}
    for path in actual.rglob('*'):
        if not path.is_file():continue
        key=path.relative_to(actual).as_posix()
        if not key.startswith(('audit/','results/','src/','tests/','configs/','JointPower_step2_执行包/')) and key not in ('review/offline.py','verify.py'):continue
        if not (N/key).is_file() or digest(path)!=digest(N/key):raise ValueError(key)
        index[key]=digest(path)
    packed=f/'study.zip'
    with zipfile.ZipFile(packed,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for name in index:z.write(actual/name,name)
        z.writestr('index.json',json.dumps(index,ensure_ascii=False))
    parts=[]
    with packed.open('rb') as src:
        while v:=src.read(78*2**20):
            j=len(parts)+1;part=f/f'test.{j:03d}';part.write_bytes(v)
            parts.append(dict(name=part.name,index=j,bytes=len(v),sha256=digest(part)))
    obj=dict(bytes=packed.stat().st_size,sha256=digest(packed),parts=parts)
    (f/'parts.json').write_text(json.dumps(obj),'utf8')
    result=restore(f,f/'verify.zip');checks=extract(result,f/'out')
    assert checks==len(index)
    for i,type_ in enumerate(['order','size','hash']):
        z=json.loads(json.dumps(obj));k=z['parts'][0]
        if i==0:k['index']=4
        elif i==1:k['bytes']+=1
        else:k['sha256']='0'*64
        (f/'parts.json').write_text(json.dumps(z),'utf8')
        try:restore(f,f/(type_+'.zip'))
        except ValueError as e:assert 'part' in str(e)
        else:raise AssertionError(type_)
    (f/'parts.json').write_text(json.dumps(obj),'utf8')
    (N/'audit/delivery/roundtrip.json').write_text(json.dumps(dict(status='PASS',tested=checks,scope='trial calculation payload; final issue uses separate receipt',trials=3,verified_parts=len(parts),**obj),indent=1),'utf8')
    print(checks,len(parts))
if __name__=='__main__':main()
