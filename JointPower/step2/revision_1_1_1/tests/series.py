from runner import *
from log111_identity import process_fields,check_launch
import csv,concurrent.futures,gzip
def go(c,track,base=None,cuts=None,restore=None,cache=True,detail=False,hours=None,config=None):
    if base is None:base=N/'results'
    dst=base/c/track;label=base.name+'_'+c+'_'+track
    if cuts is None:cuts={'A':[15724800],'B':[5097600,5184000]}.get(c,[])
    if restore is None:restore=track.endswith('_resume')
    cfg=config or c+('_rated' if track.startswith('rated') else '')
    src=R/'Workload/step2/results'/read(N/'configs'/(cfg+'.json'))['scenario_id']
    if hours is None:hours={'A':8760,'B':8784,'C':72,'D':72}[c]
    args=['--config',cfg,'--out',dst,'--source',src,'--run',track,'--hours',hours]
    if track.startswith('stress_'):args+=['--stress',track.split('_')[1][:-3]]
    if cuts:args+=['--cuts',*cuts]
    if cache:args+=['--cache',N/'local/index']
    if detail:args+=['--emit-host-power']
    last=None;procs=[]
    for k,stop in enumerate((cuts if restore else [])+[None]):
        cmd=['resume','--checkpoint',dst/'checkpoints'/f'{last}.json'] if last else ['simulate']
        key=label+'_'+str(k)
        z=call(key,N/'run.py',*cmd,*args,*(['--stop',stop] if stop else []))
        record=dict(log=key,sha256=sha(L/(key+'.json')),pid=z['pid'],exit=z['exit'],start=last or 0,end=stop or hours*3600,elapsed=z['elapsed'])
        cp=dst/'checkpoints'/f"{record['end']}.json"
        state=read(cp)
        assert state['cursor']==record['end'] and state['lock']['run']==track
        rec=read(dst/f"timing_{record['start']}.json")
        assert rec['start']==record['start'] and rec['pid']>0
        process=process_fields(rec)
        assert z['launcher_pid']==os.getpid() and process==process_fields(state['execution'])
        assert process==process_fields(read(dst/f"registered_{record['start']}.json"))
        route=check_launch(process,z['pid'],os.getpid())
        record.update(worker_pid=rec['pid'],worker_ppid=rec['ppid'],host_os=rec['host_os'],
                      launcher_pid=os.getpid(),launch_route=route)
        record.update(checkpoint=sha(cp),prefix=state['parts'][-1],run_id=state['lock']['id'],start_iso=read(dst/'binding.json')['raw']['start'] if not last else read(dst/'checkpoints'/f'{last}.json')['time'])
        procs.append(record);last=stop
    summ=read(dst/'summary.json')
    assert summ['hours']==hours and summ['energy_complete'] and summ['run']==track
    assert (summ['limit_origin']=='omitted')==track.startswith('rated')
    with gzip.open(dst/'segments.csv.gz','rt') as f:
        want={x['start_iso']:x for x in procs}
        for row in csv.DictReader(f):
            if row['start'] in want:
                x=want.pop(row['start']);x.update(first={k:row[k] for k in ('start','end','thermal_before','jobs_sha256','center_kW')})
                if x['start']:assert json.loads(row['thermal_before'])==read(dst/'checkpoints'/f"{x['start']}.json")['thermal']
        assert not want
    save(A/'processes'/(label+'.json'),dict(status='PASS',processes=procs,seal=sha(dst/'seal.json'),receipt=sha(dst/'complete.json')))
    print('completed',c,track,summ['center_kWh'],flush=True)
def pool(jobs,workers):
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as x:
        for z in [x.submit(go,*k) for k in jobs]:z.result()
if __name__=='__main__':
    for op in sys.argv[1:]:
        if op=='short':
            pool([(c,k) for c in 'CD' for k in ('compat750','rated')],3)
            for case in 'CD':
                for k in ('compat750','rated'):call('kit_'+case+'_'+k,K/'controls/check_runs.py','--original',O,'--runs',N/'results','--one',case+'/'+k,offline=True)
        elif op=='cross':call('cross',N/'tests/cross.py',A/'cross')
        elif op=='state':
            cuts=[86400,104476,104477,104478,172800,212571,212572,212573]
            pool([('C','irregular',A/'state',cuts,False,False,True),('C','irregular_resume',A/'state',cuts,True,True,True)],2)
        elif op in ('A','B'):
            pool([(op,k) for k in ('compat750','rated','compat750_resume','rated_resume','stress_low750','stress_high750')],int(os.getenv('JP_WORKERS',3)))
        else:raise ValueError(op)
