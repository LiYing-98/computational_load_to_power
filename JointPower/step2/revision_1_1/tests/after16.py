"""Fire independent downstream checks only once all run receipts exist."""
from runner import *
from concurrent.futures import ThreadPoolExecutor
Q=N/'JointPower_step2_revision_1_1_执行包'
def main():
    while len(list((A/'processes').glob('results_*.json')))<16:time.sleep(15)
    call('physical11',Q/'controls/compare_physical.py','--base',O/'revision','--candidate',N,offline=True)
if __name__=='__main__':main()
