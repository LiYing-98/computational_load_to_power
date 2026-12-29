"""Isolated read of the unmodified historical J input checker on the same state fixtures."""
import sys, argparse
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from inventory import J,N,rows,table,js,sha,local,write
from make_cases import hashes
from collections import Counter
sys.path.insert(0,str(J))
import jp_io
def compare(entry,out):
    assert __debug__ and Path(jp_io.__file__).resolve()==J/'jp_io.py'
    out=local(out)
    out.mkdir(parents=True,exist_ok=False)
    data=[]
    for t in rows(entry/'entry_checks.csv'):
        cat=t['category']
        k=t['name']
        if cat not in ['state','hardware','pool'] and k not in ['explicit_off','idle_matching','standby_matching','scientific','plain']:continue
        case=entry/'inputs'/k
        before=hashes(case)
        try:jp_io.read(case)
        except Exception as err:old='rejected';detail=str(err)
        else:old='accepted';detail=''
        call=entry/'calls'/k
        assert hashes(case)==before
        if t['exit']=='0':
            new='accepted'
            assert js(call/'integration.json')['receipt_check']=='PASS'
        else:
            new='rejected'
            assert js(call/'rejection.json')['reason']==t['actual']
        data.append(dict(case=k,category=cat,old_preflight=old,new_entry=new,old_reason=detail,new_detail=t['actual'],
                         input_catalog_sha256=before['site/power_catalog.json']))
    table(out/'comparison.csv',data)
    change={x['case']:(x['old_preflight'],x['new_entry']) for x in data}
    for k in ['idle_kW_zero','standby_kW_zero','bound_to_B200_30','bound_to_B200_60','idle_source_numeric','standby_source_boolean','transfer_number']:
        assert change[k]==('accepted','rejected'),k
    assert change['scientific']==('rejected','accepted') and change['plain']==('accepted','accepted')
    summary=dict(status='PASS',scope='J jp_io.read only versus N public entry. Does not assert old downstream availability.',
                 checker_sha256=sha(J/'jp_io.py'),changes=Counter(' -> '.join(pair) for pair in change.values()),cases=len(data))
    write(out/'summary.json',summary)
    print(summary)
if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--entry',type=Path,default=N/'evidence/entry')
    cli.add_argument('--out',type=Path,required=True)
    args=cli.parse_args()
    compare(args.entry,args.out)
