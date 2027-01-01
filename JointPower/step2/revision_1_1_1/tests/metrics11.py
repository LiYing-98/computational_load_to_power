"""Independent display tables from the sealed outputs. The table is rechecked byte-for-byte."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from semantic import *
def derive():
    data=[];dependencies={};episodes=[];bound=[];errors={};period=[]
    for k in plan():
        c,t=k.split('/');p=N/'results'/k;z=read(p/'summary.json')
        a=read(A/('independent_'+c+'_'+t+'.json'));q=read(A/('processes/results_'+c+'_'+t+'.json'))['processes']
        deps=read(p/'binding.json')['dependencies']
        for f,h in deps.items():
            dependencies.setdefault(f,{}).setdefault(h,[]).append(k)
        for u,e in a['max_abs'].items():
            if u not in errors or e['max']>errors[u]['max']:errors[u]=dict(track=k,**e)
        costs=[];runs=[]
        for s in q:
            r=read(L/(s['log']+'.json'));clock=read(p/('timing_'+str(s['start'])+'.json'))
            period.append((r['start_ns'],r['end_ns']))
            if 'peak_RSS' not in clock:clock['peak_RSS']=max(x['peak_RSS'] for x in clock['progress'])
            costs.append(clock);runs.append(r['elapsed'])
            bound.append(dict(track=k,process=s['worker_pid'],start=s['start'],end=s['end'],elapsed_s=r['elapsed'],peak_RSS_bytes=clock['peak_RSS'],
                L_calls=clock['calls']['L'],B_batches=clock['calls']['B_batch'],training=clock['calls']['training'],log=s['log'],sha256=s['sha256'],run_id=z['run_id']))
        row={m:z[m] for m in ('limit_W limit_origin hours quarters server_kWh shared_kWh it_kWh cooling_kWh aux_kWh loss_kWh center_kWh pue mean_kW peak_15m_kW peak_15m_at peak_15m_ties peak_hour_kW p50_15m_kW p95_15m_kW p99_15m_kW load_factor DX_s FC_s unmet_s shortfall_kWh out_band_s').split()}
        data.append(dict(track=k,**row,train_cap_card_h=z['train_capped_s']/3600,infer_cap_card_h=z['infer_capped_s']/3600,train_cut_kWh=a['clipped_kWh']['train'],infer_cut_kWh=a['clipped_kWh']['infer'],
            events=a['events'],processes=len(q),elapsed_s=sum(runs),peak_RSS_bytes=max(x['peak_RSS'] for x in costs),
            tree_bytes=sum(i.stat().st_size for i in p.rglob('*') if i.is_file()),run_id=z['run_id']))
        if c=='B':
            u=read(A/'site/shortage'/t/'summary.json')
            need(u['unmet_s']==u['ramp_limited_within_unmet_s']==row['unmet_s'] and not (u['out_band_s'] or u['thermal_short_within_unmet_s'] or u['cap_active_within_unmet_s']),k+' shortage')
    need(sum(r['quarters'] for r in data)==422208 and len(bound)==22,'trajectory totals')
    meta=dict(quarters=sum(r['quarters'] for r in data),tracks=len(data),events=sum(r['events'] for r in data),
        elapsed_s=sum(r['elapsed_s'] for r in data),wall_span_s=(max(r[1] for r in period)-min(r[0] for r in period))/1e9,
        peak_process_RSS_bytes=max(r['peak_RSS_bytes'] for r in bound),tree_bytes=sum(r['tree_bytes'] for r in data),processes=len(bound),
        worst_absolute=errors,dependency_paths=len(dependencies),variants=sum(len(r) for r in dependencies.values()))
    def table(t):
        stream=io.StringIO(newline='');w=csv.DictWriter(stream,list(t[0]));w.writeheader();w.writerows(t);return stream.getvalue().encode('utf-8-sig')
    def serial(d):return json.dumps(d,ensure_ascii=False,indent=1,allow_nan=False).encode()
    return {'reports/tracks.csv':table(data),'reports/processes.csv':table(bound),'reports/resources.json':serial(meta),'contracts/dependencies.json':serial(dependencies)}
if __name__=='__main__':
    for k,x in derive().items():
        if '--record' in sys.argv:stable111.atomic(N/k,x)
        else:need((N/k).read_bytes()==x,'incorrect display '+k)
        print(k,sha(N/k))

