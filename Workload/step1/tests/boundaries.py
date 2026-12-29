"""Small fixtures for boundary behaviour. No production schedule is created."""
from decimal import Decimal as D
from fractions import Fraction as F
import numpy as np
from src.common import save, read_json, load
from src.inference import weeks, ratio, queue, annual, batch_rate

def toy_fifo(machines, jobs):
    ready=[0]*machines
    last=0
    log=[]
    for name,submit,n,run in sorted(jobs,key=lambda x:x[1]):
        if n>machines or n<1:
            raise ValueError('size out of pool')
        ready.sort()
        start=max(submit,last,ready[n-1])
        ready[:n]=[start+run]*n
        last=start
        log.append(dict(job=name,submit_s=submit,nodes=n,run_s=run,start_s=start,end_s=start+run,wait_s=start-submit))
    return log

def save_segments(seconds,period,span):
    return [(period*i,period*i+span) for i in range(1,int(seconds//period)+1) if period*i+span<=seconds]

def run(bundle,out):
    checks=[]
    def test(key,got,want=True):
        checks.append(dict(test=key,expected=want,observed=got,status='通过' if got==want else '失败'))
    def rejects(key,fn):
        try:
            fn()
        except ValueError:
            test(key,'拒绝','拒绝')
        else:
            test(key,'接受','拒绝')
    s=read_json(bundle/'inputs/bloom_summary.json')
    period=s['间隔分钟']['中位']*60
    span=s['耗时秒']['中位']
    days=toy_fifo(4,[('A',0,3,7200),('B',600,2,3600),('C',1200,1,3600)])
    save(out/'results/training/toy_fifo.csv',days)
    test('head_of_line_and_release',[d['start_s'] for d in days],[0,7200,7200])
    rejects('oversize',lambda:toy_fifo(4,[('X',0,5,3600)]))
    segments=[]
    for n,delta,expected in [(1,0,1),(1,-1,0),(2,0,2),(2,-1,1)]:
        end=period*n+span+delta
        events=save_segments(end,period,span)
        saved=sum((u-l for l,u in events),D(0))
        test(f'save_count_{n}_{delta}',len(events),expected)
        test(f'save_inside_{n}_{delta}',saved,span*expected)
        segments.append(dict(duration_s=end,save_count=len(events),saved_s=saved,compute_s=end-saved,events=str(events)))
    save(out/'results/training/toy_saves.csv',segments)
    rows=load(bundle/'inputs/burst_weeks.csv')
    starts=read_json(bundle/'experiment.json')['inference']['source_week_start_days']
    rejects('missing_hour',lambda:weeks(rows[1:],starts))
    rejects('duplicate_hour',lambda:weeks(rows+[rows[0]],starts))
    rejects('negative_batch_balance',lambda:batch_rate(F(1,2),[F(3,4)]))
    test('zero_source_week',ratio(0,0,F(9,10)),0)
    a=np.ones((1,168),dtype=int)
    a[0,0]=17
    _,v,p=annual(a,17,cut=48,length=120)
    test('cropped_peak',(v.max(),p.max()),(1,17))
    den,r,l=queue([F(3,4),F(0)],F(1,2))
    test('partial_then_oldest_first',l,[(0,0,'served',1),(0,1,'served',1),(1,1,'served',2)])
    den,r,l=queue([F(1)]*24+[F(0)],F(1))
    test('age24_expires_before_execution',l[:2],[(0,24,'expired',1),(1,24,'served',1)])
    test('end_of_year_carry',sum(a for _,_,k,a in l if k=='carry'),23)
    den,r,l=queue([F(1)]*23+[F(0)],F(1))
    test('age23_eligible',l[0],(0,23,'served',1))
    den,r,l=queue([F(6,5)],F(1,5))
    test('excess_online_separate',(r[0][4],r[0][7]),(1,1))
    test('integer_ceiling',[(num*8+den-1)//den for num,den in [(999,2000),(1,2),(1001,2000)]],[4,4,5])
    save(out/'audit/boundary_tests.csv',checks)
    return checks
