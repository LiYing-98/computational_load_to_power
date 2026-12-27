"""Account for one concurrent workspace producer. Never ignore a directory or change its contents."""
from common import *
def status_bytes():
    return git(R,'status','-z','--porcelain=v1','-uall','--','.',':(exclude)Training/step6/exp_1')
def describe(v):
    return dict(sha256=sha(v),counts=collections.Counter(x[:2].decode()for x in v.split(b'\0')if x),head=git(R,'rev-parse','HEAD').decode().strip(),branch=git(R,'branch','--show-current').decode().strip())
def match(raw,before):
    assert raw[-1:]==b'\0' or not raw
    prev=before['workspace'];now=describe(raw)
    assert prev['head']==now['head'] and prev['branch']==now['branch']
    if prev==now:return dict(raw_status_equal=True,raw=now,restored=prev,untracked_additions=0,tracked_changes=0)
    # Retain even pre-existing untracked entries in this path. A removal, rename, tracked
    # update or unrelated addition cannot pass the final exact SHA-256 comparison.
    prefix=b'?? External/IT/step1/'
    initial=datetime.datetime.fromisoformat(before['utc']).timestamp()
    additions=[]
    lines=raw.split(b'\0')
    for line in lines:
        if not line.startswith(prefix):continue
        p=R/line[3:].decode('utf-8')
        assert p.resolve().is_relative_to((R/'External/IT/step1').resolve()) and p.is_file()
        created=p.stat().st_birthtime if hasattr(p.stat(),'st_birthtime') else p.stat().st_ctime
        if created>initial:additions.append((line,created))
    extra={line for line,ts in additions}
    assert len(extra)==now['counts']['??']-prev['counts']['??']>0
    pruned=b'\0'.join(line for line in lines if line not in extra)
    restored=describe(pruned)
    assert restored==prev,'unexplained changes outside the study directory'
    assert not any(x[3:].decode('utf8') in before['protected']for x in extra)
    return dict(raw_status_equal=False,raw=now,restored=restored,untracked_additions=len(additions),
        exclusive_prefix='External/IT/step1/',only_new_untracked_after_UTC=before['utc'],tracked_changes=0,
        delta_path_list_digest=sha(b'\0'.join(sorted(extra))),last_added_utc=datetime.datetime.fromtimestamp(max(v for _,v in additions),datetime.timezone.utc).isoformat(),
        check='All earlier paths remain. Exact initial git status bytes after subtracting newly created, untracked paths only. No changes to those files.')
def forensic():
    dest=B/'.runtime/check_02';log=read(dest/'runlog.json')
    assert len(log)==19 and all(r['exit']==0 for r in log[:-1]) and log[-1]['cmd']=='common finish' and log[-1]['exit']==1 and 'AssertionError' in log[-1]['stderr']
    assert all(sha(B/'src'/(item['cmd'].split()[0]+'.py'))==item['sha256'] for item in log)
    v=(B/'.runtime/status-now.bin').read_bytes()
    first=read(B/'audit/begin.json');second=read(dest/'audit/begin.json')
    t=targets()
    assert t==first['protected']==second['protected'] and len(t)==918
    p1=match(v,first);p2=match(v,second)
    changes=[];items=[]
    for p in sorted(dest.rglob('*')):
        if not p.is_file():continue
        n=p.relative_to(dest).as_posix()
        if n in ('audit/begin.json','runlog.json','tests/first_receipt.json'):continue
        q=B/n
        ok=sha(p)==sha(q)
        if not ok:
            assert n=='reproducibility/official_15.json' and p.read_bytes().replace(b'$STAGE',b'$OUT',1)==q.read_bytes()
            changes.append(n)
        items.append(dict(path=n,first=sha(q),second=sha(p),equal=ok))
    assert len(items)==168 and len(changes)==1
    assert all(read(dest/'tests/first_receipt.json')[k]==read(B/'tests/first_receipt.json')[k]for k in ('n','answers_sha256','driver_sha256','raw_trace_sha256','input_sha256'))
    table('reproducibility/check_02/replay_files.csv',items)
    save('reproducibility/check_02/steps.json',log)
    save('reproducibility/check_02/diagnosis.json',dict(raw_command_exit=1,status='original guard alarm retained; research equivalence verified separately',earlier_utc=first['utc'],second_utc=second['utc'],protected=len(t),
        protected_exact=True,vs_initial=p1,vs_second=p2,steps_before_guard=18,exact=167,path_only=changes))
    print('verified additions outside scope',p1['untracked_additions'],p2['untracked_additions'],'protected',len(t))
def finish_stage():
    first=read(B/'audit/begin.json')
    t=targets()
    assert t==first['protected'] and first['protocol']==sha(B/'audit/protocol.md') and first['kit']==sha(K/'SHA256SUMS')
    baseline=rows(B/'audit/history.csv')
    for item in baseline:
        assert sha(F/item['path'])==item['selected']==sha(R/item['source'])
    raw=status_bytes()
    record=match(raw,first)
    save('audit/end.json',dict(utc=utc(),protected=len(t),fixed=len(baseline),unchanged=True,
         unchanged_scope='protected input files, fixed copies, protocol, kit digests, tracked state and all original status entries. See raw_status_equal and additions separately.',
         workspace_check=record))
    print('protected',len(t),'fixed',len(baseline),'unrelated new untracked',record['untracked_additions'])
if __name__=='__main__':{'forensic':forensic,'finish':finish_stage}[sys.argv[1]]()
