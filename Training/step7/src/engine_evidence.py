"""Package the comparator receipts, legacy replay and byte-for-byte rerun audit."""
from pathlib import Path
import argparse,csv,hashlib,json
from collections import Counter

ROOT=Path(__file__).resolve().parents[1]
def digest(blob):return hashlib.sha256(blob).hexdigest()
def sha(p):return digest(p.read_bytes())
def index(p):return {q.relative_to(p).as_posix():sha(q) for q in sorted(p.rglob('*')) if q.is_file()}
def reader(path):return [json.loads(x) for x in path.read_bytes().splitlines() if x.strip()]

def main():
    parser=argparse.ArgumentParser()
    for name in 'kit training portable first repeat legacy1 legacy2 out'.split():
        parser.add_argument('--'+name,required=True,type=Path)
    args=parser.parse_args()
    out=args.out.resolve();p=out/'tests/blackbox';a=out/'audit'
    if not __debug__ or out.is_relative_to(args.training.resolve()) or out.is_relative_to(args.kit.resolve()):
        raise ValueError('Use fresh external output and enable assertions')
    portable={}
    for name in ('parameters','prototype'):
        portable[name]=index(ROOT/name)
        assert portable[name]==index(args.portable/name)
    assert index(args.first)==index(args.repeat) and index(args.legacy1)==index(args.legacy2)
    bk=args.repeat/'results.json';report=json.loads(bk.read_bytes())
    assert report['passed']==report['total']==39 and report['entry_sha256']==portable['prototype']['run.py']
    checks={row['id']:row for row in report['cases']}
    assert len(checks)==39
    actions=[]
    out.mkdir(parents=True,exist_ok=False);p.mkdir(parents=True);a.mkdir()
    def publish(path,target,original):
        assert sha(original)==sha(path)
        target.write_bytes(path.read_bytes())
        actions.append(dict(path=target.relative_to(out).as_posix(),first_sha256=sha(original),
                    repeated_sha256=sha(path),delivered_sha256=sha(target),same=sha(original)==sha(target)))
    publish(bk,p/bk.name,args.first/bk.name)
    tests=args.kit/'tests/cases.jsonl'
    for test in reader(tests):
        name=test['id'];item=checks[name]
        data=json.dumps(test['input'],ensure_ascii=False,separators=(',',':')).encode()
        output=name+'.out'
        assert digest(data)==item['input_sha256'] and sha(args.repeat/output)==item['reply_sha256'] and item['passed']
        (p/(name+'.in')).write_bytes(data)
        publish(args.repeat/output,p/output,args.first/output)
    calls=reader(args.legacy2/'legacy_calls.jsonl')
    assert len(calls)==62 and all(i['passed'] for i in calls)
    for file in ['legacy_calls.jsonl','legacy_checks.csv']:publish(args.legacy2/file,p.parent/file,args.legacy1/file)
    with (a/'engine_repeat.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=actions[0].keys(),lineterminator='\n')
        w.writeheader();w.writerows(actions)
    manifest=dict(original_checker_sha256=sha(args.kit/'tools/check.py'),fixture_sha256=sha(tests),
                  legacy_evidence_sha256=sha(args.training/'step6/exp_2/revision/tests/extra_calls.jsonl'),
                  portable=portable,external_passed=report['passed'],legacy_no_changed_fields=len(calls),
                  legacy_byte_equal=sum(i['byte_equal'] for i in calls),
                  legacy_added_field_groups=Counter(i['added'].split('|')[0].split('.')[1].split('[')[0] for i in calls if i['added']),
                  repeated_files=len(actions),byte_equal_files=sum(i['same']for i in actions))
    (a/'engine_index.json').write_bytes((json.dumps(manifest,indent=2)+'\n').encode())
    print('PORTABLE',manifest['legacy_added_field_groups'],manifest['byte_equal_files'],'matched')
if __name__=='__main__':main()
