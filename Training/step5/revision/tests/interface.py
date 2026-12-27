"""R1/R2/R5 entry point. Run with Python 3.12 -B and assertions on."""
from pathlib import Path
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE/'src'))
from common import S, O, K, read, save, load, put, root, sha, digest, stamp
from guard import P
import planner
import groups
import contracts
import legacy_score
from interface_cases import extra, dynamic, model_cases, permutations
from interface_checks import compare

assert S == BASE and __debug__ and sys.version_info[:2] == (3,12)
assert not os.getenv('STEP5_OUT')
PY = [sys.executable, '-B', '-X', 'utf8']
ENV = dict(os.environ, STEP5_KIT=str(K), REV_BASE=str(P), REV_OUT=str(O),
           PYTHONDONTWRITEBYTECODE='1', PYTHONUTF8='1')
LOG = []
D = 'tests/interface/'

def execute(args, payload=None, cwd=S):
    cmd = [*PY,*map(str,args)]
    raw = None if payload is None else json.dumps(payload,allow_nan=False).encode()
    proc = subprocess.run(cmd, cwd=cwd, env=ENV, capture_output=True, input=raw, timeout=120)
    rec = dict(argv=cmd, cwd='$REV_OUT' if cwd==O and cwd!=S else str(cwd),
               stdin_sha256=sha(raw) if raw else None, returncode=proc.returncode,
               stdout_sha256=sha(proc.stdout), stderr=proc.stderr.decode())
    # Keep the literal invocation with a portable name for the one replay-dependent argument.
    rec['argv']=['$REV_OUT/tests/actual.json' if x==str(O/'tests/actual.json') else '$REV_OUT/tests/interface/example.json' if x==str(O/'tests/interface/example.json') else x for x in cmd]
    return proc.stdout, rec

def checked(tag, args, dest=None, payload=None, cwd=S):
    out, rec = execute(args,payload,cwd)
    LOG.append(dict(step=tag,**rec))
    if dest:
        root(dest).write_bytes(out)
    save(D+'commands.json',LOG)
    assert not rec['stderr'] and rec['returncode']==0,(tag,rec)
    return out

def pin():
    paths = [Path(m.__file__).resolve() for m in (planner,groups,contracts,legacy_score)]
    assert paths == [S/n for n in ('src/planner.py','src/groups.py','tests/contracts.py','tests/legacy_score.py')]
    assert contracts.call is planner.call and contracts.select is groups.select
    assert planner.PARAMETERS==S/'registry/candidates.csv'
    assert digest(planner.PARAMETERS)==digest(P/'registry/candidates.csv')
    for rec in read(K/'inputs/files.csv'):
        if rec['scope'] in ('R1-R2','R5') or rec['repo_path'].endswith('/src/score.py'):
            p=P/rec['repo_path'].removeprefix('Training/step5/')
            assert digest(p)==rec['sha256'],p
    code=(P/'src/score.py').read_text(encoding='utf8')
    assert code[code.index('def arithmetic('):code.index('def duration(')] in paths[3].read_text(encoding='utf8')
    paths.extend([S/'src/common.py', S/'tests/interface.py', S/'tests/interface_cases.py',
                  S/'tests/interface_checks.py', S/'tests/probe.py', planner.PARAMETERS])
    save(D+'imports.json',dict(loaded={str(path):digest(path) for path in paths},base=str(P),kit=str(K),
         STEP5_OUT=os.getenv('STEP5_OUT'),python=sys.version,assertions=__debug__,output='REV_OUT',
         exact_candidate_sha256=digest(P/'registry/candidates.csv')))

def cases():
    scope = load(K/'fixtures/scope_requests.json')
    plans = load(P/'plans/requests.json')
    new = load(O/'tests/interface_log.json')
    labels = [r['case'] for r in read(O/'tests/boundary_cases.csv')]
    synthetic = load(O/'tests/synthetic_calls.json')
    suites = {}
    for name,items in [('scope',scope),('plan',plans),('transition',dynamic()),
                       ('extra',extra()),('parameter',model_cases(planner.index_library()))]:
        qs=list(items)
        suites[name]={q['plan']['plan_id']:q for q in qs}
        assert len(suites[name])==len(qs)
    suites['boundary']=dict(zip(labels,new['requests'],strict=True))
    suites['synthetic']={name+'_'+str(i):req for name,z in synthetic.items()
                         for i,req in enumerate(z.get('requests',()))}
    assert list(map(lambda n:len(suites[n]),['scope','plan','transition','parameter','boundary','synthetic']))==[27,19,4,15,39,11]
    for suite,items in suites.items():
        save(D+suite+'_requests.json',items)
    save('tests/interface/example.json',plans[0])
    return suites

def evaluate(version, base, items, singles):
    labels=list(items)
    qs=list(items.values())
    src=base/'src/planner.py'
    # All cases enter batch CLI, call(), and the applicable direct function.
    batch=json.loads(checked(version+'_array',[src,'-'],payload=qs,cwd=base))
    probe=json.loads(checked(version+'_api',[S/'tests/probe.py',base],payload=qs,cwd=base))
    assert stamp(batch)==stamp([z['response'] for z in probe['results']])
    assert probe['paths']['planner']['sha256']==digest(src)
    assert probe['paths']['candidates']['sha256']==digest(planner.PARAMETERS)
    save(D+version+'_paths.json',probe['paths'])
    answers=dict(zip(labels,probe['results'],strict=True))
    # Single requests use distinct OS processes. Keep JSON once after exact, typed comparison.
    def one(key):
        out,rec=execute([src,'-'],items[key],base)
        answer=answers[key]['response']
        assert rec['returncode']==int(answer['status']=='reject') and not rec['stderr'],(key,rec)
        assert stamp(json.loads(out))==stamp(answer),key
        return dict(version=version,key=key,**rec)
    with ThreadPoolExecutor(max_workers=4) as pool:
        logs=list(pool.map(one,singles))
    save(D+version+'_single.json',logs)
    print(version,'batch/API/direct',len(items),'CLI single',len(logs),flush=True)
    return answers

def run():
    pin()
    checked('contracts',[S/'tests/contracts.py'],D+'contracts.txt')
    suites=cases()
    items={f'{suite}/{label}':q for suite,group in suites.items() for label,q in group.items()}
    singles=list(items)
    variants={}
    for key,q in list(items.items()):
        if 'plan' not in q:
            continue
        for transform,other in permutations(q):
            # Seven separate swaps on the formal 27. Combined reversal elsewhere.
            if not key.startswith('scope/') and transform!='servers_periods_cards':
                continue
            label=key+'/'+transform
            items[label]=other
            variants[label]=key
    save(D+'order_requests.json',{k:items[k] for k in variants})
    save(D+'invocation_order.json',list(items))
    old=evaluate('baseline',P,items,singles)
    new=evaluate('target',S,items,list(items))
    for suite,group in suites.items():
        for version,answers in [('baseline',old),('target',new)]:
            save(D+suite+'_'+version+'.json',{name:answers[suite+'/'+name] for name in group})
    # Multiple orders can produce a large table. Preserve all actual responses compactly.
    root(D+'order_responses.json').write_bytes((json.dumps(
        {k:dict(original=key,baseline=old[k],target=new[k]) for k,key in variants.items()},
        ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n').encode())
    file_result=checked('file_example',[S/'src/planner.py',O/'tests/interface/example.json'],D+'file_response.json')
    assert stamp(json.loads(file_result))==stamp(new['plan/single_SD']['response'])
    file_array=checked('file_array',[S/'src/planner.py',P/'plans/requests.json'])
    assert stamp(json.loads(file_array))==stamp([new['plan/'+key]['response'] for key in suites['plan']])
    # Fixtures check observed outputs only. No program under test reads a reference answer.
    checked('scope_target',[K/'fixtures/check_scope.py','--mode','target',S/'src/planner.py'],'tests/target.jsonl',cwd=K)
    checked('legacy_examples',[K/'examples/check.py',O/'tests/actual.json'],D+'examples.txt',cwd=K)
    compare(suites,old,new,variants)

if __name__=='__main__':
    run()
