"""Create an allowlisted local review package. Run from the original project."""
from pathlib import Path
import hashlib, zipfile, sys, re, json
BASE=Path(__file__).resolve().parents[1]
def members():
    for pat in ('*.py','*.md','report.pdf','sources/execution/**/*','inputs/**/*','tests/*.py','figures/*','upstream/**/*',
               'results/run_01/**/*','results/run_02/**/*','audit/*.md','audit/upstream_*','audit/live/**/*','audit/one_case_check.json',
               'audit/dev_fac/test_01.log','audit/dev_train/test_01.log','audit/dev_infer/tests_01.txt',
               'audit/slice_check/*.txt','audit/slice_check/check.json','audit/example_01/calls/E3/facility/projection.json',
               'review/*.py','review/验收对照.md','review/kit_01.json','review/kit_batch.json','review/accept_01.json','review/chain_01.json',
               'review/*.txt','review/tests_01.log','review/execution.jsonl'):
        for p in BASE.glob(pat):
            if p.is_file() and '__pycache__' not in p.parts and p.name!='SHA256SUMS.txt.tmp':
                yield p.relative_to(BASE).as_posix()
def archive(path):
    names=sorted(set(members()))
    records=[]
    with zipfile.ZipFile(path,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=8) as z:
        for name in names:
            p=BASE/name
            if p.is_symlink() or not p.resolve().is_relative_to(BASE) or p.suffix.lower() in ('.zip','.joblib','.env','.pyd','.dll','.exe','.pem','.pyc','.key'):raise ValueError(name)
            data=p.read_bytes()
            if re.search(rb'(?:github_pat_|gh[pousr]_|sk-proj-|-----BEGIN [A-Z ]*PRIVATE KEY-----)[a-zA-Z0-9_-]{18,}',data):
                raise ValueError(name)
            records.append(hashlib.sha256(data).hexdigest()+'  '+name+'\n')
            z.writestr(name,data)
        z.writestr('SHA256SUMS.txt',''.join(records).encode())
    print(json.dumps(dict(members=len(names)+1,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),bytes=path.stat().st_size,
           longest=max(names,key=len)),ensure_ascii=False))
if __name__=='__main__':archive(Path(sys.argv[1]))
