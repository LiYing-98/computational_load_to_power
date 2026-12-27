"""Synthetic, not forecast accuracy evidence. No measured and artificial parameter mixing."""
from common import *
from planner import call,packing
from datetime import timedelta
import subprocess
def main():
    t=datetime(2026,1,1,23,58)
    def f(s):return (t+timedelta(seconds=s)).isoformat()
    def active(x,k,**kw):return dict(entity=x,task=k,state='running',**kw)
    def pool(k,n):return dict(id=k,pool_size=n,independent=True)
    plans=[]
    def make(pid,servers,periods,model='auto',step=900,left=0,right=3600):
        r=dict(plan_id=pid,platform=PLATFORM,servers=[dict(id=h) if isinstance(h,str) else h for h in servers],periods=periods,model=model,step_s=step)
        if right is not None:r.update(start=f(left),end=f(right))
        plans.append(dict(plan=r))
    make('single_SD',['A'],[active('A','s',cards=[0,1,2,3],business='SD',job_nodes=1)],right=900)
    make('power_only',['A'],[active('A','u')],right=None)
    make('scale_only',[pool('occupied',1000)],[active('occupied','separate_jobs')],right=3600)
    for step in (900,3600):
        servers=[pool('batch_A',8),pool('batch_B',4)]
        tasks=[active('batch_A','a',active_cards=4,business='LoRA',job_nodes=8),active('batch_B','b',business='SD',active_cards=4,job_nodes=4)]
        make('parallel_'+str(step),servers,tasks,step=step,right=7500)
        make('changing_'+str(step),['A','B'],[active('A','in',business='LoRA',start=f(0),end=f(880)),active('A','next',business='SD',start=f(880),end=f(3750)),
            active('B','b',business='SD')],step=step,right=3750)
    for k,u,v in [('all',0,900),('left',0,120),('right',120,900)]:
        make('midnight_'+k,[pool('occupied',8)],[active('occupied','a',active_cards=4,job_nodes=8,business='LoRA',start_at=f(0))],'C3B300',left=u,right=v)
    make('missing_anchor',[pool('occupied',8)],[active('occupied','a',active_cards=4,job_nodes=8,business='LoRA')],'C3B300',right=900)
    make('mixed_known_subtotal',['A','B'],[active('A','one',cards=[0,1]),active('A','two',cards=[2,3]),active('B','three',business='SD')],right=900)
    make('offload_unsupported',['A'],[active('A','x',business='LoRA',offload='disabled')],right=900)
    make('idle_unknown',['A'],[dict(entity='A',state='idle')],right=900)
    make('overlap_rejected',['A'],[active('A','x',cards=[0,1]),active('A','y',cards=[1,2])],right=900)
    for n in (7,8):
        for layout in packing(n):
            hs=[];jobs=[]
            for kind,amount,ncard in [('full',layout['four_card_nodes'],4),('partial',layout['partial_nodes'],layout['active_per_partial'])]:
                if amount:
                    hs.append(pool(kind,amount))
                    jobs.append(active(kind,kind,active_cards=ncard))
            make(f'cards_{n}_'+layout['label'],hs,jobs,right=900)
    save('plans/requests.json',plans);save('plans/example.json',plans[0])
    out=[call(q) for q in plans]
    cmd=[sys.executable,'-B','-X','utf8',str(S/'src/planner.py'),str(O/'plans/requests.json')]
    r=subprocess.run(cmd,capture_output=True,cwd=S);assert r.returncode==0 and not r.stderr and json.loads(r.stdout)==out
    raw=[{'plan_id':q['plan']['plan_id'],**s} for q,s in zip(plans,out)]
    unique={a['plan_id']:a for a in raw}
    for a in raw:
        assert (a['status']=='reject')==(a['plan_id']=='overlap_rejected'),a
    for pref in ('parallel','changing'):
        close(unique[pref+'_900']['total_kWh'],unique[pref+'_3600']['total_kWh'],1e-9)
    close(unique['midnight_all']['total_kWh'],unique['midnight_left']['total_kWh']+unique['midnight_right']['total_kWh'],1e-9)
    assert unique['mixed_known_subtotal']['status']=='partial'
    assert unique['power_only']['total_kWh'] is None and unique['cards_7_compact']['total_kWh'] is None
    save('plans/result.json',raw)
    put('plans/balance.csv',[r for x in raw for r in x.get('balance',[])])
    put('plans/windows.csv',[r for x in raw for r in x.get('windows',[])])
    put('plans/summary.csv',[{k:v for k,v in x.items() if k not in ('windows','balance')} for x in raw])
    put('plans/packing.csv',[dict(total_cards=n,**x) for n in (7,8) for x in packing(n)])
    test=[]
    for pos in (0,250,500,750,1000):
        signed_W=10*(pos-(1000-pos));total=10*1000
        test.append(dict(nodes=1000,positive_10W=pos,negative_10W=1000-pos,absolute_sum_kW=total/1000,signed_kW=signed_W/1000,
            net_quarter_kWh=signed_W/4000,net_24h_kWh=signed_W*24/1000,cancel_fraction=1-abs(signed_W)/total,
            origin='specified arithmetic scenario only, no independence assumption'))
    put('plans/cancellation.csv',test)
    for row in raw:print(row['plan_id'],row['status'],row.get('total_kWh'),row.get('unknown_node_h'))
if __name__=='__main__':main()
