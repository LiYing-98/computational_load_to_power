"""Extract the local historical subset (no directory enumeration or writes in older stages)."""
from lib import *
import argparse,shutil
def extract(repo):
    h=repo/'Training/step6';e=h/'exp_1';v=e/'revision'
    pins={r['path']:r['sha256']for r in rows('audit/pins.csv')}
    audit=[]
    def data(p,js=False):
        k=p.relative_to(repo).as_posix();digest=sha(p)
        if k in pins:assert digest==pins[k],k
        audit.append(dict(path=k,sha256=digest,bytes=p.stat().st_size,pinned=k in pins))
        return read(p) if js else rows(p)
    gpu=data(repo/'Training/step4/revision/registry/parameters.csv')
    cpu=data(repo/'Training/step5/revision/registry/applicability.csv')
    auditchecks=data(v/'config/base_known_groups.csv');scope=data(v/'results/profiles.csv')
    energy=data(e/'results/energy.csv');jobs=data(e/'results/jobs.csv')
    old=data(v/'results/runs.csv');raw=data(v/'tests/raw_jobs.csv')
    q=data(e/'results/quarter.csv');hq=data(e/'results/host_quarter.csv')
    refs=data(e/'results/known_comparison.csv')
    psu=data(e/'results/psu.csv')
    old_step6=data(h/'revision/plans/frozen.json',True)
    host_index=defaultdict(set)
    for w in hq:host_index[w['run_id']].add(w['host_alias'])
    sd=next(p for p in psu if p['case']=='min_10')
    ret=[]
    for r in scope:
        config=r['configuration'];m=int(r['nodes']);work=config.split('-')[0]
        g,=[a for a in gpu if a['model_id']=='F' and a['tier']=='B1'and a['business']==work and int(a['cards'])==m*4 and a['gpu']=='H100']
        c,=[a for a in cpu if a['model']=='C1'and a['business']==work]
        b,=[x for x in auditchecks if x['configuration']==config]
        # Keep the archived numeric wire value for SD-01. The card table was exported independently.
        total=sd['G_dc_W'] if config=='SD-01'else str(Q(g['value'])*4)
        gx=Q(total);cx=Q(c['value'])
        assert abs(gx-4*Q(g['value']))<Q('1e-9')and abs(gx+cx-Q(b['frozen_W']))<Q('1e-9')
        support=[x for x in refs if x['configuration']==config]
        assert {s['run_id'] for s in support}==set(g['run_ids'].split())
        assert len(support)==int(g['n_groups'])==int(r['runs'])and all(a['gpu_ref']==g['registry_id']and a['cpu_ref']==c['params_id']for a in support)
        assert c['cpu_scope']=='RAPL_top0+2_proxy'
        if config=='SD-01':
            wire=old_step6['SD']['response']['ledger'][0]['parts_W']
            assert Q(str(wire['G']))==gx and Q(str(wire['C_proxy']))==cx
        ret.append(dict(configuration=config,platform=c['platform'],workload='Stable Diffusion v2' if work=='SD' else 'Llama-2 70B LoRA',
           job_nodes=m,total_cards=m*4,installed=4,active=4,card_W=g['value'],G_W=gx,Cp_W=cx,K_W=gx+cx,
           g_id=g['registry_id'],cp_id=c['params_id'],cpu_domain=c['cpu_scope'],G_jobs=g['n_groups'],Cp_jobs=c['support_jobs'],
           finished=r['completed'],cancelled=r['cancelled'],restriction=r['restriction'],wire_delta_W=gx-4*Q(g['value']),source_id='G4|C5|E1|E1R'))
    save('results/frozen.csv',ret)
    save('results/rails.csv',data(v/'config/source_points.csv'))
    save('audit/measured_paper.csv',data(h/'audit/paper_columns.csv'))
    save('audit/hardware_prior.csv',data(e/'results/equipment.csv'))
    save('audit/prior47.csv',data(e/'results/parameters.csv'))
    save('audit/psu_input.csv',[dict(case=sd['case'],G_dc_W=sd['G_dc_W'],C_proxy_dc_W=sd['C_proxy_dc_W'])])
    save('audit/quarter.csv',[{k:r[k] for k in 'run_id group_id nodes state i start_us nominal_us GC_proxy_us status mask_sha256 G_W_per_node C_proxy_W_per_node matched_meter_nodes NG_us N_W'.split()}for r in q])
    save('audit/host_q.csv',[{k:r[k] for k in 'run_id host_alias i status GC_proxy_us G_W C_proxy_W'.split()} for r in hq])
    save('audit/history_jobs.csv',[{k:r[k]for k in 'run_id attempt state hosts scheduler_start_utc scheduler_end_utc eligible_N consumed_energy_raw_J raw_Wh exclusive_verified host_set_equal partition other_jobs_positive_intersection attempt_in_302 all_inlets clock'.split()}for r in jobs])
    for name,data0 in [('raw_prior',raw),('prior_runs',old),('prior_profiles',scope),('prior_energy',energy),('ref_K',auditchecks)]:save('audit/'+name+'.csv',data0)
    # Restricted to planning-relevant fields, not raw hardware names.
    prior=data(e/'results/plans.csv')
    save('audit/old_plans.csv',[{k:r[k]for k in 'plan_id known_kW known_kWh duration_s full_kW status'.split()}for r in prior])
    save('audit/bindings.csv',audit)
    print('read-only inputs',len(audit),'jobs',len(jobs),'configurations',len(ret),'quarter rows',len(q))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True)
    extract(p.parse_args().repo.resolve())
