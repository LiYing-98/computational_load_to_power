"""Run the unaltered package checks against the current live program. Always use a new folder."""
from base import *
def runexam(token,archive=False):
    k=kit();folder=at('tests/'+token).resolve() if not archive else at('tests')
    assert folder.is_relative_to(O)
    if not archive:folder.mkdir(exist_ok=False)
    env=dict(os.environ,EX1_FIXED=str(F),PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1')
    records=[];log=folder/'exam_receipt.json'
    assert not any((folder/n).exists()for n in ('gate.json','answers.json','qa_raw.jsonl','exam_receipt.json'))
    for argv in [[k/'qa/check.py','--run',B/'prototype/qa_adapter.py','--save',folder/'answers.json'],
                 [k/'tools/gate.py',E,F,B/'prototype/run.py',folder/'gate.json'],
                 [k/'qa/check.py','--answers',folder/'answers.json']]:
        redacted=[]
        for a in argv:
            val=str(a)
            for path,tag in [(k,'$KIT'),(folder,'$RECEIPT'),(B,'$STAGE'),(F,'$FIXED'),(E,'$EXP')]:
                if val.startswith(str(path)):val=val.replace(str(path),tag,1);break
            redacted.append(val)
        p=subprocess.run([sys.executable,'-B',*map(str,argv)],cwd=k,env=dict(env,EX1_TRACE=str(folder/'qa_raw.jsonl')),capture_output=True,timeout=1800)
        records.append(dict(arguments=redacted,exit=p.returncode,stdout=p.stdout.decode('utf8'),stderr=p.stderr.decode('utf8')))
        print(p.returncode,records[-1]['stdout'][:360],records[-1]['stderr'][:240],flush=True)
    out=dict(utc=now(),program={x.name:sha(x)for x in sorted((B/'prototype').glob('*.py'))},
        commands=records,artifacts={x.name:sha(x)for x in folder.glob('*')if x.name in ('answers.json','qa_raw.jsonl','gate.json')})
    save(log,out,True)
    assert all(r['exit']==0 for r in records)
    gate=read(folder/'gate.json')
    assert gate['passed']==gate['checks']==107
    assert len((folder/'qa_raw.jsonl').read_text('utf8').splitlines())==15
if __name__=='__main__':runexam(sys.argv[1],sys.argv[1]=='--archive')
