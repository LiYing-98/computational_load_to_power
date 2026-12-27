"""Standalone public-input smoke test in a new disposable tree. No raw/fixed cache, kit, registry changes or network."""
from common import *
def check(label):
    assert re.fullmatch(r'[a-zA-Z0-9_-]+',label)
    dest=B/'.runtime'/label
    assert not dest.exists() and dest.resolve().is_relative_to(B/'.runtime')
    repo=dest/'replica'
    stage=repo/'Training/step6/exp_1'
    running=dest/'separate_cwd'
    running.mkdir(parents=True)
    before={}
    def place(p,path):
        assert path.resolve().is_relative_to(dest.resolve())
        path.parent.mkdir(exist_ok=True,parents=True)
        with path.open('xb')as f:f.write(p.read_bytes())
        assert sha(path)==sha(p)
        before[path]=sha(path)
    for p in list(sorted((B/'prototype').glob('*.py')))+[B/n for n in ('audit/history.csv','config/catalog.csv','results/psu.csv')]:
        place(p,stage/p.relative_to(B))
    env={k:v for k,v in os.environ.items()if not k.startswith(('EX1_','REVR_','PYTHONPATH','PYTHONHOME'))}
    env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1')
    def call_local(request,program='run.py'):
        proc=subprocess.run([sys.executable,'-B','-S',str(stage/'prototype'/program)]+(['-'] if program=='run.py'else[]),cwd=running,env=env,
            input=request,timeout=130,capture_output=True)
        assert proc.returncode==0,proc.returncode
        return json.loads(proc.stdout)
    sd=(B/'plans/requests/SD.json').read_bytes()
    no_input=call_local(sd);assert no_input['status']=='reject'and 'frozen input' in str(no_input['reasons'])
    minimal=call_local(b'{"platform":"Kestrel_EPYC9554x2_H100x4","hosts":10}')
    assert len(minimal['branches'])==3 and minimal['known_kW']==minimal['known_kWh']==None and minimal['unit_kW_per_W']==.01
    spec=call_local((B/'plans/requests/one_sided.json').read_bytes());assert spec['upper_kW']==30.6 and not spec['within_stated_max_budget']
    trace=[]
    for line in (B/'tests/qa_raw.jsonl').read_bytes().splitlines():
        z=json.loads(line);request=json.dumps(z['input'],separators=(',',':')).encode()
        resp=call_local(request,'qa_adapter.py')
        assert resp==z['output']
        trace.append(dict(raw_input_sha256=z['stdin_sha256'],reformatted_request_sha256=sha(request),response_exact=True))
    paths=['Training/step6/revision/prototype/'+n for n in ('scenario.py','src/base.py','src/meter.py','src/planner.py')]+[
        'Training/step4/revision/registry/parameters.csv','Training/step5/revision/registry/applicability.csv']
    need={r['path']:r['selected']for r in rows(B/'audit/history.csv')}
    for n in paths:
        f=R/n if (R/n).is_file()and sha(R/n)==need[n] else F/n
        assert sha(f)==need[n];place(f,repo/n)
    plans={}
    for p in rows(B/'results/plans.csv'):
        y=call_local((B/p['request']).read_bytes())
        assert read(B/p['response'])==y,p['plan_id']
        plans[p['plan_id']]=dict(status=y['status'],full_response_exact=True)
    assert len(trace)==15 and len(plans)==35
    assert {p:sha(p)for p in dest.rglob('*')if p.is_file()}==before
    receipt=dict(status='PASS',stage_inputs=9,legacy_inputs=len(paths),separate_cwd=True,fixed_tree_env=False,missing_legacy_rejected=True,
                 minimal_without_history=True,spec_without_history=True,adapters=trace,plans=plans,unchanged_inputs=len(before),new_files=0)
    (dest/'receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('portable PASS',len(trace),len(plans),len(before))
if __name__=='__main__':check(sys.argv[1])
