"""Replay the previous planner's original bytes from an empty directory.

The old JSON texts and their published SHA-256 serve as immutable oracles.
Compare every original field recursively. Assert approved additions separately.
"""
from pathlib import Path
from decimal import Decimal
from tempfile import TemporaryDirectory
import argparse,csv,hashlib,json,subprocess,sys

ROOT=Path(__file__).resolve().parents[1]

def sha(data):return hashlib.sha256(data).hexdigest()

def loads(data):
    def pairs(seq):
        result=dict(seq)
        if len(seq)!=len(result):raise ValueError('duplicate')
        return result
    def invalid(token):raise ValueError('nonfinite '+token)
    return json.loads(data,object_pairs_hook=pairs,parse_float=Decimal,parse_constant=invalid)

def diff(old,new):
    adds=[];bad=[]
    def compare(a,b,path):
        if type(a)!=type(b):bad.append(path+':type');return
        if isinstance(a,list):
            if len(a)!=len(b):bad.append(path+':len')
            for i,(x,y) in enumerate(zip(a,b)):compare(x,y,path+f'[{i}]')
        elif isinstance(a,dict):
            for k,v in a.items():
                if k not in b:bad.append(path+'.'+k+':absent')
                else:compare(v,b[k],path+'.'+k)
            for k in sorted(set(b)-set(a)):
                adds.append(path+'.'+k)
                if path=='$' and a.get('status')=='reject':
                    ok=(k=='summary' and b[k]=={}) or (k=='warning_codes' and b[k]==[])
                elif path.startswith('$.candidate_profiles['):
                    ok=(k=='history_warnings' and type(b[k]) is list and bool(b[k]) and
                        (('NO_COMPLETED_RUN' in b[k])==(a['configuration'] in ('LoRA-02','LoRA-08'))))
                elif path.startswith('$.history['):
                    ok=(k in ('min_Rp_W','negative_Rp_windows','warning_codes') and
                        b['negative_Rp_windows']>=0 and b['negative_Rp_windows']<=b['samples'] and
                        ((b['min_Rp_W']<0)==(b['negative_Rp_windows']>0)==('B_BELOW_CPU_PROXY' in b['warning_codes'])))
                else:ok=False
                if not ok:bad.append(path+'.'+k+':extra')
        elif a!=b:bad.append(path+':value')
    compare(old,new,'$')
    return '|'.join(adds),'|'.join(bad)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--training',type=Path,required=True,help='fixed/Training')
    parser.add_argument('--out',type=Path,required=True,help='New external directory')
    parser.add_argument('--entry',type=Path,default=ROOT/'prototype/run.py')
    args=parser.parse_args();out=args.out.resolve()
    if not __debug__ or out.is_relative_to(args.training.resolve()):raise ValueError('use external output and enable assertions')
    src=args.training/'step6/exp_2/revision/tests/extra_calls.jsonl'
    tests=[loads(line) for line in src.read_bytes().splitlines()]
    assert len(tests)==len(set(t['case_id'] for t in tests))==62
    out.mkdir(parents=True,exist_ok=False)
    cases=[]
    with (out/'legacy_calls.jsonl').open('xb') as raw,TemporaryDirectory(dir=out) as wd:
        for t in tests:
            data=t['request_utf8'].encode();ref=t['response_utf8'].encode()
            assert sha(data)==t['request_sha256'] and sha(ref)==t['response_sha256']
            assert t['passed'] and not list(Path(wd).iterdir())
            p=subprocess.run([sys.executable,'-B',str(args.entry.resolve()),'-'],
                    cwd=wd,capture_output=True,input=data,timeout=120)
            try:
                new=loads(p.stdout);adds,bad=diff(loads(ref),new)
            except (ValueError,TypeError,KeyError):
                new={};adds='';bad='bad_response'
            cases.append(dict(case_id=t['case_id'],passed=not (bad or p.returncode or p.stderr or list(Path(wd).iterdir())),
                status=new.get('status'),byte_equal=ref==p.stdout,changed_or_missing=bad,
                added=adds,exit_code=p.returncode,stderr_bytes=len(p.stderr),
                request_sha256=sha(data),previous_sha256=sha(ref),response_sha256=sha(p.stdout)))
            obj=dict(cases[-1],request_utf8=t['request_utf8'],response_utf8=p.stdout.decode('utf-8','replace'))
            raw.write((json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\n').encode())
    with (out/'legacy_checks.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=cases[0].keys(),lineterminator='\n')
        w.writeheader();w.writerows(cases)
    print('OLD_FIELDS',sum(i['passed'] for i in cases),'BYTE_EQUAL',sum(i['byte_equal'] for i in cases),
          'ADDITIONS',sum(bool(i['added'])for i in cases),'FAILED',[i['case_id'] for i in cases if not i['passed']])
    if not all(i['passed'] for i in cases):raise SystemExit(1)

if __name__=='__main__':main()
