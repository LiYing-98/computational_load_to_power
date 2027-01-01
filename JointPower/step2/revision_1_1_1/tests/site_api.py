"""Negative/diagnostic public API probes, isolated from 16 formal trajectories."""
from pathlib import Path
import sys,time,shutil,math
from runner import N,R,A,save,sha,read
sys.path.insert(0,str(R))
from JointPower.step2 import revision_1_1_1 as api
root=A/'site/api';root.mkdir(parents=True,exist_ok=True)
def main():
    result={}
    for case in ('aux_unknown','unknown_count'):
        target=root/case; target.mkdir(exist_ok=True)
        for f in ('C.json','hosts_C.json'):shutil.copyfile(N/'configs'/f,target/f)
        cfg=target/'C.json';s=read(N/'configs/site_C.json')
        aux=case=='aux_unknown'
        if aux:s['aux_kW']=None
        else:s['plan']['groups']['network'][0]['count']=None
        save(target/'site_C.json',s)
        sub=target/('out'+str(time.time_ns()))
        kw=dict(hours=1,run='diagnose_'+case,cache=N/'local/site_index',cuts=(450,))
        if aux:
            cp=api.simulate_annual(None,cfg,sub,stop=450,**kw)
            assert cp['paused']==450
            snap=sub/'checkpoints/450.json'
            assert read(snap)['quarter']['aux_valid_s']==0 and read(snap)['thermal']
            z=api.resume_annual(snap,None,cfg,sub,**kw)
        else:
            z=api.simulate_annual(None,cfg,sub,**kw)
            assert not (sub/'checkpoints/450.json').exists()
        assert not z['energy_complete'] and z['center_kWh'] is z['pue'] is z['peak_15m_kW'] is None
        assert z['thermal_complete']==aux and z['it_valid_s']==(3600 if aux else 0)
        try:api.query_window(None,cfg,sub,s['spec']['start'],3600,cache=kw['cache'])
        except ValueError as e:
            if 'diagnostic=True' not in str(e):raise
            refusal=str(e)
        else:raise AssertionError('incomplete accepted')
        response=api.query_window(None,cfg,sub,s['spec']['start'],3600,cache=kw['cache'],diagnostic=True)
        assert response['diagnostic'] and response['run_id']==z['run_id']
        r=[x['record'] for x in response['segments']]
        assert sum(int(i['duration_s']) for i in r)==3600
        assert math.isclose(sum(float(i['known_it_kWh']) for i in r),z['known_it_kWh'])
        assert all(i['missing'] and not i['center_kWh'] and i['known_server_kWh'] for i in r)
        save(target/'query.json',response)
        result[case]=dict(output=sub.relative_to(N).as_posix(),query=sha(target/'query.json'),refusal=refusal,
                          ledger=response['ledger_sha256'],segments=len(r),run=z['run_id'],it=z['known_it_kWh'],
                          thermal_complete=z['thermal_complete'],resumed=aux,seal=sha(sub/'seal.json'))
    save(root/'checks.json',result)
    print(result)
if __name__=='__main__':main()
