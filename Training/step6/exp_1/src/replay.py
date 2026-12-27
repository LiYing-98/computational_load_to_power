"""Full rerun in an empty stage-local working directory. No network or writes to history."""
from common import *
def run(label):
    assert O==B and re.fullmatch(r'[A-Za-z0-9_-]+',label)
    dest=B/'.runtime'/label
    assert not dest.exists(),'choose a new directory name; no receipt is overwritten'
    dest.mkdir(parents=True)
    # All observations, literature notes and protocols remain historical fixed inputs.
    for file in ('models.csv','boundary.csv','equipment.csv','field_roles.csv'):
        p=dest/'results'/file;p.parent.mkdir(exist_ok=True);p.write_bytes((B/'results'/file).read_bytes())
    cmds=['common start','decisions','plots','hosts','jobs','observe','support','supply','dynamics','contrast','evidence','registry','exam','plans','challenge','figures','verify_raw','crosscheck','common finish']
    receipts=[]
    e=dict(os.environ,EX1_OUT=str(dest),EX1_FIXED=str(F),EX1_KIT=str(K),MPLCONFIGDIR=str(B/'.runtime/mpl'),PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',
           OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    for code in cmds:
        name,*args=code.split();s=B/'src'/f'{name}.py'
        print(code,utc(),flush=True)
        p=subprocess.run([sys.executable,'-B','-X','utf8',s,*args],capture_output=True,cwd=B,env=e)
        data=dict(cmd=code,sha256=sha(s),exit=p.returncode,stdout=redact(p.stdout.decode('utf8','replace')),stderr=redact(p.stderr.decode('utf8','replace')))
        receipts.append(data)
        (dest/'runlog.json').write_text(json.dumps(receipts,ensure_ascii=False,indent=2),encoding='utf8')
        if p.returncode!=0:
            print(data['stderr'][-900:]);raise SystemExit(p.returncode)
    compare(dest)
def compare(dest):
    assert dest.resolve().is_relative_to(B/'.runtime')
    diff=[];proof=[];path_only=[];base={'audit/begin.json','audit/end.json','runlog.json','compare.json','tests/first_receipt.json'}
    for p in sorted(dest.rglob('*')):
        if not p.is_file():continue
        n=p.relative_to(dest).as_posix()
        if n in base or n.startswith('comparison/'):continue
        a=B/n;same=a.is_file() and sha(a)==sha(p)
        typ='hand-audited input'if n in ['results/'+t+'.csv'for t in ('models','boundary','equipment','field_roles')]else 'generated'
        proof.append(dict(path=n,role=typ,first=sha(a)if a.is_file()else None,second=sha(p),equal=same))
        if not same and n=='reproducibility/official_15.json':
            # Only the recorded adapter path is allowed to differ. In run 1 STAGE and OUT coincide.
            first_run=read(a);repeat_run=read(p);sep=os.sep
            suffix=sep+'prototype'+sep+'qa_adapter.py'
            assert first_run['args'][2]=='$OUT'+suffix and repeat_run['args'][2]=='$STAGE'+suffix
            assert first_run['args'][1]=='--run' and (B/'prototype/qa_adapter.py').is_file()
            repeat_run['args'][2]=first_run['args'][2]
            assert first_run==repeat_run and p.read_bytes().replace(b'$STAGE',b'$OUT',1)==a.read_bytes()
            path_only.append(n)
        elif not same:diff.append(n)
    assert set(v['path'] for v in proof if v['path'].startswith('results/'))=={p.relative_to(B).as_posix()for p in (B/'results').glob('*')if p.is_file()}
    # A fresh replay must preserve its own workspace from start to end.
    # Also verify the complete protected set against the original campaign.
    rec=read(dest/'audit/begin.json')
    end=read(dest/'audit/end.json')
    assert rec['protected']==read(B/'audit/begin.json')['protected']
    assert end['unchanged'] and end['workspace']==rec['workspace']==state()
    assert rec['kit']==read(B/'audit/begin.json')['kit'] and rec['protocol']==read(B/'audit/begin.json')['protocol']
    first=read(B/'tests/first_receipt.json');second=read(dest/'tests/first_receipt.json')
    assert all(first[k]==second[k]for k in ('n','answers_sha256','raw_trace_sha256','driver_sha256','input_sha256'))
    changed=sorted(k for k in first['program']if first['program'][k]!=second['program'][k])
    assert not set(changed)&{'qa_adapter.py','accounting.py'}
    log=read(dest/'runlog.json')
    assert all(not item['exit']and sha(B/'src'/(item['cmd'].split()[0]+'.py'))==item['sha256'] for item in log)
    summary=dict(run=dest.name,result='PASS'if not diff else 'CHECK',protected_files=len(rec['protected']),steps=len(log),exact=sum(v['equal']for v in proof),identical_after_resolving_adapter=path_only,by_role=collections.Counter(v['role']for v in proof),
             differences=diff,first_receipt_program_updates=changed,remaining_exclusions=sorted(base),
             receipt_scope='first official input/response and traces identical, first program snapshot kept, only external planner changes permitted')
    print(summary)
    (dest/'compare.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    prefix=dest.relative_to(B).as_posix()+'/comparison/'
    table(prefix+'replay_files.csv',proof)
    save(prefix+'replay.json',summary)
    save(prefix+'replay_steps.json',log)
    save(prefix+'second_receipt.json',second)
    save(prefix+'start_end.json',dict(start=rec['utc'],protected=len(rec['protected']),workspace=rec['workspace'],end=end))
    assert not diff
if __name__=='__main__':run(sys.argv[1])
