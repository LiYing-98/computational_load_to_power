
from pins import local
from supply import exact_supply,dec,MODEL
from fractions import Fraction as Fr
from accounting import limit_fields
from frozen import read_csv,nonblank,schedule,snapshot,base_result
from accounting import D,DOMAIN,need,keys,count,number,capacity,Invalid
from conversion import rails
def specification(q):
    keys(q,['mode','platform','configuration','hosts','input_V','matched_spec'],['duration_s','limit_W'])
    need(q['platform']=='DGX_H100' and q['configuration']=='DGX_8' and q['matched_spec']is True,'no matched design bound')
    voltage=number(q['input_V'],positive=True)
    need(200<=voltage<=240,'unsupported input voltage')
    n=count(q['hosts']);d=number(q.get('duration_s'),positive=True,nullable=True)
    z=base_result(n,d);upper=D('10.2')*n
    z.update(scope='manufacturer maximum only; no operating mean',grade='engineering',parameter_ids=['DGX_MAX'],
        upper_kW=upper,upper_kWh=None if d is None else upper*d/3600,source_ids=['DGX'],missing=['operating mean','paired components'],
        conditions=['DGX H100 matched hardware 200-240 VAC only; no transfer','no upstream facilities or transients'])
    if 'limit_W' in q:z['within_stated_max_budget']=upper*1000<=number(q['limit_W'],positive=True)
    return z

def trial(q):
    keys(q,['mode','request','limit_W','trials'],['reserve_W'])
    need(type(q['request'])is dict,'embedded plan')
    inner=q['request'];z=snapshot(inner)
    a=inner.get('deployment',{})
    need(z['known_kW']is not None and a.get('business')=='SD'and a['job_nodes']==1 and z['cpu_domain']==DOMAIN,'trials require the supported standalone SD proxy route')
    need('workload'not in inner,'use snapshot or external occupancy duration for this trial')
    need(type(q['trials'])is list and q['trials'],'explicit case keys required')
    sources={r['case']:r for r in read_csv(local('trial_inputs.csv'))}
    n=z['hosts'];d=z['duration_s'];c=number(q['limit_W'],positive=True)
    margin=number(q.get('reserve_W',0),'AC reserve W')
    g=D(str(z['parts_W_per_host']['G']));cpu=D(str(z['parts_W_per_host']['C_proxy']))
    k=g+cpu;cases=[]
    for i,entry in enumerate(q['trials']):
        if nonblank(entry):
            need(entry in sources,'unknown trial')
            key=entry;s=sources[key];model='Delta'
            a,b,u=int(s['count_12']),int(s['count_54']),D(s['other_dc_W'])
            ids=s['source_ids'].split('|')
        else:
            keys(entry,['family','other_dc_W','count12','count54','equal_share'],['input_V'])
            model=entry['family']
            need(model in MODEL,'unknown family')
            a=count(entry['count12']);b=count(entry['count54'])
            need((a,b)in [(1,2),(2,4)]and entry['equal_share']is True,'unsupported or unknown sharing')
            need(number(entry.get('input_V',230))==230,'requires 230 VAC test condition')
            u=number(entry['other_dc_W'],'other DC W')
            ids=(['H665','H12','H54']if model=='HPE'else ['D12','D54'])+['FROZEN']
            key='conditional_'+model+'_'+str(i+1)
        flow,ac=exact_supply(model,g,cpu,u,a,b)
        v=dict(id=key,grade='scenario',source_ids=ids,**limit_fields(c,n,k+margin),
               parameter_id='AC_'+key,scenario_kW=None,scenario_kWh=None,within_budget=None,
               reserve_ac_W=margin,other_dc_W=u,conversion=flow,psu_loss_included=ac is not None or None,
               conditions='substitute supply curves, DC equivalence, no shared IT, concurrent equal mean, no component uncertainty allowance'
               if not margin else 'equal concurrent DC equivalent; per-node AC reserve applies to decision only')
        if ac is None:
            missing=['out-of-curve '+s for s in flow['missing']]
            if nonblank(entry) and model=='Delta':missing=['out-of-curve '+'|'.join('D'+s.split('V')[0]for s in flow['missing'])]
            v.update(missing=missing)
        else:
            whole=(ac+Fr(margin))*n
            p=dec(ac*n/1000)
            v.update(R_proxy_trial_W=flow['R_proxy_W'],scenario_kW=p,scenario_kWh=None if d is None else p*d/3600,
                     within_budget=whole<=Fr(c),room_W=dec(Fr(c)-whole),max_independent_jobs=Fr(c)//(ac+Fr(margin)),missing=[])
        cases.append(v)
    z['trial_cases']=cases
    z['conditions']+=['actual PSU, DC boundary and remainder unknown; trial outputs kept separate']
    if len(cases)==1:z.update(scenario_kW=cases[0]['scenario_kW'],scenario_kWh=cases[0]['scenario_kWh'])
    z['parameter_ids']+=[v['parameter_id']for v in cases]
    z['grade']='scenario'
    return z
def component_plan(q):
    keys(q,['mode','source','hosts','cards_W','C_W','items','declared_complete','rails'],['duration_s'])
    need(nonblank(q['source']),'assumption provenance required')
    n=count(q['hosts']);d=number(q.get('duration_s'),positive=True,nullable=True)
    z=base_result(n,d);z.update(grade='scenario',source=q['source'],scope='homogeneous per-server DC inventory, exclusive loads',
           conditions=['caller asserts rail mappings at DC terminals; checks do not validate incoming claims'],scenario_known_kW=None,scenario_known_kWh=None)
    from accounting import cards
    g,pos=cards(q['cards_W']);c=number(q['C_W'],'package dc',nullable=True)
    need(type(q['declared_complete'])is bool,'coverage declaration')
    items=q['items'];expected=['memory','fabric','storage','board','cooling']
    keys(items,[],expected)
    if g is None:z['missing'].append('all installed cards')
    if c is None:z['missing'].append('CPU package at DC boundary')
    if not q['declared_complete']:z['missing'].append('nonoverlap and complete inventory')
    used=set();loads={}
    if g is not None:loads['G']=g
    if c is not None:loads['C']=c
    for key in expected:
        u=items.get(key)
        if u is None:z['missing'].append(key);continue
        keys(u,['id','state','source'],['dc_W'])
        need(nonblank(u['id']) and nonblank(u['source']) and u['id']not in used,'duplicate or untraceable group')
        used.add(u['id'])
        if u['state']=='absent':
            need('dc_W'not in u,'absent device cannot have watts')
        elif u['state']=='included':
            loads[key]=number(u.get('dc_W'),key,positive=True)
        else:raise Invalid('unknown equipment state')
    dc=sum(loads.values(),D(0)) if loads else None
    z.update(covered_dc_W_per_host=dc,dc_detail=loads)
    if z['missing']:return z
    spec=q['rails']
    if not spec:z['missing'].append('rail load and curve');return z
    need(type(spec)is list,'rail map required')
    names=[];branch=[]
    for b in spec:
        electrical=('input_V','curve_input_V','rail_V','curve_rail_V')
        keys(b,['load_keys','count','id','equal_share','curve','rating_W','source'],electrical)
        if set(electrical)&b.keys():
            need(set(electrical)<=b.keys(),'incomplete AC / rail voltage evidence')
            ai,ci,rv,cv=(number(b[k],k,positive=True)for k in electrical)
            need(ai==ci and rv==cv,'AC / rail voltage not matched to curve')
            need(all('input_V' in other and ai==other['input_V'] for other in spec if type(other)is dict),'inconsistent declared feed voltage')
        tags=b['load_keys']
        need(type(tags)is list and tags and all(type(t)is str and t in loads for t in tags),'unknown or absent group')
        names.extend(tags)
        branch.append(dict({k:v for k,v in b.items()if k!='load_keys'and k not in electrical},DC_W=sum(loads[t]for t in tags)))
    need(sorted(names)==sorted(loads),'rail coverage not disjoint and complete')
    result=rails(branch);z['conversion']=result
    if result['AC_W']is None:z['missing'].extend('missing efficiency '+k for k in result['missing_curves']);return z
    p=result['AC_W']*n/1000
    z.update(status='ok',scenario_R_W=result['AC_W']-g-c,scenario_kW=p,scenario_kWh=None if d is None else p*d/3600,
             scenario_complete_hosts=n,scenario_unknown_node_h=0 if d is not None else None)
    return z
def portfolio(q):
    keys(q,['mode','limit_W','groups','purpose'])
    need(q['purpose']=='scenario'and type(q['groups'])==list and q['groups'],'explicit scenario required')
    limit=number(q['limit_W'],positive=True);seen=set();out=[];blocks={}
    for row in q['groups']:
        keys(row,['job','job_nodes','members','source'])
        name=row['job'];m=count(row['job_nodes'])
        need(nonblank(name) and name not in blocks and nonblank(row['source']),'group or source invalid')
        need(type(row['members'])is list and len(row['members'])==m,'all hosts required')
        group=D(0)
        for v in row['members']:
            keys(v,['host','known_W','R_W','cpu_domain','R_domain'])
            h=v['host'];need(nonblank(h)and h not in seen,'physical machine counted more than once')
            from accounting import check_domain
            need(check_domain(v['cpu_domain'])==check_domain(v['R_domain']),'invalid residual domain')
            seen.add(h)
            p=number(v['known_W'])+number(v['R_W']);group+=p
            out.append(dict(job=name,host=h,source=row['source'],assumed_W=p))
        blocks[name]=group
    total=sum(blocks.values())
    return dict(status='ok',grade='scenario',scope='simultaneous independent job blocks, no schedule or duration',hosts=len(seen),
        approved=False,scenario_kW=total/1000,scenario_kWh=None,blocks_W=blocks,ledger=out,within_budget=total<=limit,
        room_W=limit-total,validated_kW=None,validated_kWh=None,missing=['independent validation'])
def calculate(q):
    need(type(q)==dict,'object required')
    mode=q.get('mode','inventory')
    if mode in ('S01','synthetic','minimal'):return schedule(q)
    if mode=='inventory':return snapshot(q)
    if mode=='specification':return specification(q)
    if mode=='trial':return trial(q)
    if mode=='components':return component_plan(q)
    if mode=='portfolio':return portfolio(q)
    raise Invalid('unsupported mode')
