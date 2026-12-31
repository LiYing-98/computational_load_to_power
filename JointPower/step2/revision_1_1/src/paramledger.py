"""Trace consumers separately. A resolved candidate need not feed a model projection."""
from . import hosts

def context_role(k,q,relevant,info):
    aux=q['auxiliary']
    tail=k.removeprefix('context.')
    selector='features.resolve_source'
    if tail.startswith('deployment_dtype.') or tail=='static_deployment':
        val=aux.get('kv_bytes')
        source=aux.get('kv_source')
        key=tail.rsplit('.',1)[-1]
        configured=aux.get('deployment_dtype',{}).get(key)
        projected=sorted(k for k in relevant if 'auxiliary.kv_bytes' in q['ledger'].get(k,{}).get('dependencies',()))
        if key=='dtype' and source=='kv-cache-dtype':
            status,why='overridden','kv-cache-dtype wins only for KV byte derivation'
        elif val is None:
            status,why='missing','auto with no supported registered model default'
        elif key!=source and tail!='static_deployment':
            status,why='validated','auto delegates KV byte derivation to '+source
        else:
            status,why='used','frozen KV inference via '+source
        info.update(kv_bytes=val,kv_source=source,kv_status=aux.get('kv_status'),
                    priority='kv-cache-dtype > dtype > model config; auto falls through',
                    consumers=[dict(name='catalog.resolve_dtype',status=status,effective=val if status=='used' else None,unit='B',source=source),
                               dict(name='selected L/B via KV features',status='used' if projected and status=='used' else 'not_triggered',features=projected),
                               dict(name='benchmark weight precision',status='not_triggered',source=hosts.gpu.PREC)],
                    model_used=bool(projected and status=='used'))
        return status,'catalog.resolve_dtype',why
    if tail.startswith('model_profile.'):
        key=tail.split('.')[-1]
        selected=aux['model_profile']
        adopt=selected['adopt_benchmark']
        values={k:row['source'] for k,row in q['ledger'].items() if row.get('source') in ('Step8.architecture','Step8.benchmark_opt_in')}
        targets=sorted(k for k,src in values.items() if k in relevant and (key in ('model_id','config_revision') or src=='Step8.benchmark_opt_in'))
        info.update(model_used=bool(targets),projection=targets,profile_sha256=selected.get('config',{}).get('sha256'))
        if key=='basis':
            info['model_used']=False
            return ('validated','catalog.resolve_profile','documentation required for consent') if adopt else ('recorded','binding.json','no consent; documentation only')
        if key=='adopt_benchmark':
            return 'used','catalog.resolve_profile','explicit authorization gate, not a precision value'
        return 'used','catalog.resolve_profile','joint model and config identity; professional catalog lookup'
    if tail in ('as_of','prediction_time','length_unit','std_ddof','scope') or tail.startswith('units.'):
        return 'validated',selector,'pre-execution information contract'
    parents={p for name in relevant for p in q['ledger'].get(name,{}).get('dependencies',())}
    if k in parents or '.'.join(k.split('.')[:2]) in parents or tail=='length_summary_basis':
        return 'used',selector,'selected predictor dependency or summary selection'
    return 'not_triggered',selector,'not required for selected predictor columns'

def refine(raw,b,C,P,cfg,sel,end,lock,T,experiment,config):
    """Annotate already-resolved rows without changing calculation values or selecting defaults."""
    for row in raw:
        p=row['path']
        status=row['status']
        if status=='metadata':status='recorded'
        if status=='validated_only':status='validated'
        if p.startswith('runtime.'):
            status='recorded' if p in ('runtime.run','runtime.scenario') else 'validated' if p in ('runtime.history','runtime.dependencies') else status
        if p.endswith('.pool_mode') and p.startswith('groups.'):
            status='validated';row.update(consumer='business.validate_groups',reason='constrains supplied execution fractions')
        if p.startswith('hardware.training.') and not T and status=='used':
            status='not_triggered';row['reason']='no training job in the simulated interval'
        if p.startswith('stress.') and status=='used' and not any(t['N']>hosts.UPPER and t['method']=='above' for t in T.values()):
            status='not_triggered';row['reason']='no upper tier borrowed'
        if p.endswith('.gpu_profile_id') and 'group' in row:
            s=sel[row['group']]
            fields=[k for k,z in s['ledger'].items() if z['source']=='Step8.reference_profile']
            row['lookup_fields']=sorted(fields)
        row['status']=status
        v=row['effective']
        row.setdefault('original',None)
        row.setdefault('normalized',row['raw'])
        row.setdefault('accepted',v if v is not None else row['normalized'])
        row.setdefault('derived_value',v if row.get('derived') or p.startswith('training.') or row.get('source') in ('geometry/default','converted or unit × count') else None)
        row.setdefault('priority','declared or determined by documented contract')
        row.setdefault('condition',row['reason'])
        row['effective']=v if status in ('used','clipped') else None
        row['adopted']=row['effective']
        row['parsed']=True
        row.setdefault('model_used',bool(row.get('projection') or row.get('selected_dependencies')) and status=='used')
        row.setdefault('consumers',[dict(name=row['consumer'],status=status,effective=row['effective'])])
    return raw

