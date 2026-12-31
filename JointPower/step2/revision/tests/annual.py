"""Post-processing only. No reference in the production calculation process."""
from runner import *
import csv
def execute(c,k):
    prefix=c+'_'+k
    p=N/'results'/c/k
    case=read(p/'summary.json')['scenario_id']
    call('independent_'+prefix,N/'verify.py',c+'/'+k,'--record',offline=True)
    if c!='D':
        x=call('old_check_'+prefix,K/'prior/step2_task/controls/check_results.py','--case',c,'--export',p,'--audit',R/'Workload/step2/audit'/case,offline=True)
        assert json.loads(x['stdout'])['status']=='PASS'
def main():
    todo=[(r['case'],r['track']) for r in csv.DictReader((K/'reference/tracks.csv').open(encoding='utf-8-sig'))]
    pendingB=True
    if len(sys.argv)>1 and sys.argv[1]!='watch':
        for k in sys.argv[1:]:execute(*k.split('/'))
        return
    while todo:
        ready=[(c,k) for c,k in todo if (A/'processes'/('results_'+c+'_'+k+'.json')).exists()]
        if not ready:
            if 'watch' not in sys.argv:raise ValueError('incomplete '+repr(todo))
            time.sleep(12);continue
        for c,k in ready:
            execute(c,k);todo.remove((c,k))
        if pendingB and not any(c=='B' for c,k in todo):
            call('site_shortage',N/'tests/site_shortage.py')
            pendingB=False
    call('kit_full',K/'controls/check_runs.py','--original',O,'--runs',N/'results',offline=True)
    call('compare_full',N/'tests/compare.py','--record',offline=True)
    call('effects',N/'tests/effects.py','--record',offline=True)
    call('trace_all',N/'tests/check_queries.py','all')
if __name__=='__main__':main()
