"""Offline C1–C3 and C5 calculations, using only declared inputs."""
from .io1 import E,HOME,write,project,load,digest,lines
from .engine import Grid,solve
from .aggregation import aggregate,first,grid_audit
from .scenarios import bound,sites,contributions,compare,shared,write_time
from .stress import stress
from pathlib import Path
from math import fsum
import argparse

def parameters(out,grid):
    params=[];maps=[]
    for file in ('layout.json','states.json'):
        layouts={'constant':load(E/file)} if file=='layout.json' else load(E/file)
        for state,layout in layouts.items():
            for g in layout['groups']:
                group=g['id'];tag=file+'#'+state+'/'+group
                n=g.get('n',len(g.get('host_ids',[])))
                start='2026-01-01T00:00:00+08:00' if file=='layout.json' else '2026-01-02T00:00:00+08:00'
                end='2026-01-02T00:00:00+08:00' if file=='layout.json' else '2026-01-02T01:00:00+08:00'
                def add(key,value,qty,scope,source=None):
                    params.append(dict(parameter_id=tag+'/'+key,equipment_scope=scope,hardware_key=g['hardware'],
                      context_key=tag,component=key,unit='W',quantity_basis=qty,value=value,lower=None,upper=None,
                      source_type='published_prediction' if source else 'explicit_assumption',
                      source_path=source['source_path'] if source else 'examples/'+file,
                      source_key=source['prediction_key'] if source else tag,version='Node6.1 L1' if source else 'kit v1.0',
                      applicability='only specified template and selected state',boundary='GPU group' if source else 'AC_input scenario',
                      valid_from=start,valid_to=end,info_mode='P',formal=False,assumed=not bool(source),
                      notes='B 替代 C+R；禁止叠加' if key=='B' else '状态时间依 switch.csv 或全日布局；禁止迁移'))
                for k in ['C','R']:add(k,g['ng'][k+'_W'],'host_all_packages' if k=='C' else 'host',group)
                add('B',g['ng']['C_W']+g['ng']['R_W'],'host',group)
                for i,u in enumerate(g['gpu']):
                    m=dict(site='planning_site',group_id=group,context_key=tag,hardware=g['hardware'],boundary=layout['boundary'],
                           hosts=n,host_ids=g.get('host_ids'),gpu_model=g['gpu_model'],slots=g['slots'],sockets=g['sockets'],cpu_model=None,
                           rack_group=g['rack_group'],rack_id=None,cooling=g['cooling'],local_instance_or_set=i,kind=u['kind'],ids=u['ids'])
                    if u['kind']=='run':
                        ref=u['ref_id'];row=grid.rows[ref,'L1',1]
                        f=load(E/'upstream'/f'profile_{ref}.json')['anchor']['features']
                        m.update(service=u['service'],ref_id=ref,model=row['model'],task='gpqa reference setting',
                          precision=f['x_model_benchmark_weight_precision'],max_num_seqs=f['x_deployment_max_num_seqs'],
                          **{k:f['x_deployment_'+k+'_parallel'] for k in ['tensor','data','expert']},
                          feature_sha256=digest(f),task_source='step8_exp_1_2/reports/prediction_api.md',balanced_replicas=True)
                        add('reference_'+str(i),row['reference_W'],'instance_group',u['ids'],row)
                    else:add(u['kind']+'_'+str(i),u['per_card_W'],'card',u['ids'])
                    maps.append(m)
    for label,value in [('zero',0),('site_assumption',12000),('network_only',12000)]:
        params.append(dict(parameter_id='external/'+label,equipment_scope='planning_site',hardware_key='external_IT',
            context_key=label,component='network' if label=='network_only' else 'shared',unit='W',quantity_basis='site',
            value=value,lower=None,upper=None,source_type='explicit_assumption',source_path='src/scenarios.py',
            source_key='shared',version='cluster_step1',applicability='day only',boundary='outside servers',
            valid_from='2026-01-01T00:00:00+08:00',valid_to='2026-01-02T00:00:00+08:00',
            info_mode='P',formal=False,assumed=True,notes='单项网络不代表机外全部已知'))
    write(out/'parameters.csv',params);write(out/'deployment.csv',maps)

def run(root):
    out=root/'results';grid=Grid(E/'upstream/profile_grid.csv')
    grid_audit(grid,out);first(grid,out);parameters(out,grid)
    series=[];assets=[];calls=[];facility=[];check=[];services=[];comp=[];alt=[];ext=[];days=[];inputs=[]
    for q in bound():
        x=solve(q,grid)
        assert x['status']!='rejected',x['reason']
        k=dict(scenario_id=q['case_id'],series=q['series'],slot=q['slot'],start=q['start'],duration_s=q['duration_s'])
        inputs.append(dict(**k,sha256=digest(q),status=x['status'],formal=x['formal'],identity=x['identity_basis']))
        series.append(project(q,x))
        for t in x['calls']:calls.append({**k,**t})
        for d in x['details']:assets.append({**k,**d})
        facility.extend(sites(q,x))
        if q['series'] not in ('day','ref'):continue
        assert x['status']=='scenario',x['reason']
        assert abs(fsum(t['server_kW'] for t in x['details'])-x['server_kW'])<1e-6
        aggregate(q,x,grid,check)
        parts=contributions(q,x);services.extend(parts.values())
        if q['series']=='day':
            days.append((q,x,parts));shared(q,x,grid,ext);compare(q,x,parts,comp,alt)
    examples=lines(E/'uncertain.jsonl')+[load(E/(s+'.json')) for s in ('V12','V13','P13','new_plan')]
    extra=[solve(q,grid) for q in examples]
    assert [x['status'] for x in extra]==['partial','scenario','scenario','partial','scenario','scenario','partial','scenario']
    assert extra[4]['server_kW']==extra[5]['server_kW'] and extra[0]['known_server_kW']==series[0]['server_kW']
    write(out/'boundary_examples.jsonl',extra)
    write_time(out,series,alt,comp)
    stress(days,out,grid)
    for name,records in [('inventory',assets),('gpu_calls',calls),('facility_input',facility),('aggregation_check',check),
            ('services',services),('external',ext),('input_index',inputs)]:write(out/(name+'.csv'),records)

if __name__=='__main__':
    if not __debug__:raise SystemExit('Run without -O')
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=HOME)
    run(p.parse_args().out)
