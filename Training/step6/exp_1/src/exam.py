"""Official driver is external. Keep first evidence immutable and trace the unnumbered invocations."""
from common import *
def run():
    f=at('tests/answers.json');trace=at('tests/qa_raw.jsonl')
    assert not f.exists() and not trace.exists(),'use a fresh EX1_OUT; do not overwrite the first receipt'
    call('official_15',['qa/check.py','--run',B/'prototype/qa_adapter.py','--save',f],env={'EX1_TRACE':str(trace)})
    d=read(f);cases=read(K/'qa/cases.json')
    log=[json.loads(v)for v in trace.read_bytes().splitlines()]
    assert len(log)==len(cases)==len(d)==15
    out=[]
    for key,u in cases.items():
        v,=[x for x in log if x['input']==u]
        assert v['output']==d[key]
        out.append(dict(id=key,operation=u['op'],status=d[key]['status'],result='PASS',path=v['full_response']['path'],reasons=' / '.join(v['full_response']['reasons']),input_sha256=v['stdin_sha256']))
    table('tests/official.csv',out)
    call('official_verify',['qa/check.py','--answers',f])
    save('tests/first_receipt.json',dict(answers_sha256=sha(f),driver_sha256=sha(K/'qa/check.py'),input_sha256=sha(K/'qa/cases.json'),raw_trace_sha256=sha(trace),program={p.name:sha(p)for p in sorted((B/'prototype').glob('*.py'))},n=len(log)))
if __name__=='__main__':run()
