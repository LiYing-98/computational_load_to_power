from runner import *
if __name__=='__main__':
    while not all((A/'processes'/('results_'+c+'_compat750.json')).exists() for c in 'AB'):time.sleep(10)
    call('biz_expand',N/'tests/biz_run.py','expand')
    while len(list((A/'processes').glob('results_*.json')))<16:time.sleep(10)
    call('biz_cross',N/'tests/biz_run.py','cross')
