"""Step6 offline planning prototype. Synthetic inputs and frozen components never mix."""
from __future__ import annotations
from collections import defaultdict
from decimal import Decimal
from functools import lru_cache
import json
import sys

from base import F,T,rows,sha
from meter import ZERO,J,inventory,number,require

P_FIELDS=('status','complete_hosts','unknown_hosts','subtotal_kW','total_kW','total_kWh')
PLATFORM='Kestrel_EPYC9554x2_H100x4'
PROXY='RAPL_top0+2_proxy'
BUSINESS={'LoRA':'Llama-2 70B LoRA','SD':'Stable Diffusion v2'}
GPU=T/'step4/revision/registry/parameters.csv'
CPU=F/'Training/step5/revision/registry/applicability.csv'
GPU_SHA='a5fdedf0753bd77d68b1f62e68d875126e1c3bbde15b9e23ad2339d408ee8110'
CPU_SHA='3f2a223526c0c0b0733edd9356a922a61a1af1781021d94a89e27e3ba2fa5814'


@lru_cache(maxsize=1)
def _registry():
    require(sha(GPU)==GPU_SHA and sha(CPU)==CPU_SHA,'frozen registry mismatch')
    g={}
    c={}
    for r in rows(GPU):
        if r['tier']=='B1' and r['gpu']=='H100' and r['model_id']=='F' and r['registry_id'].startswith('S01_'):
            require(r['domain']=='card_share' and r['parameter']=='base_W' and r['unit']=='W/card',
                    'unsupported GPU boundary')
            key=(r['business'],int(r['cards']))
            require(key not in g,'duplicate GPU key')
            g[key]=r
    for r in rows(CPU):
        if r['model']=='C1' and r['platform']==PLATFORM:
            require(r['cpu_scope']==PROXY and r['parameter']=='full_W' and r['unit']=='W/node',
                    'unsupported CPU boundary')
            require(r['business'] not in c,'duplicate CPU key')
            c[r['business']]=r
    return g,c


def _frozen(r,group):
    """Narrow demonstration only. Complete deployments, no pool aliases or C0 fallback."""
    n=r['job_nodes']
    biz=r['business']
    reasons=[]
    if not all(x['platform']==PLATFORM and x['state']=='active' and x['exclusive'] is True
               and x['slots']==x['active']==[0,1,2,3] for x in group):
        reasons.append('requires reference platform and exclusive four-card training on every host')
    if biz not in BUSINESS or r['model']!=BUSINESS[biz]:
        reasons.append('unsupported task or model')
    if len(group)!=n or n not in (1,2,4,8,16) or (biz=='LoRA' and n==1):
        reasons.append('requires complete supported job deployment')
    g,c=_registry()
    if (biz,4*n) not in g or biz not in c:
        reasons.append('missing matched reference')
    meta=dict(evidence='frozen_component_scenario',conditions='S01, '+PLATFORM+
              ', same job, exclusive, all four active, F/B1 + C1 proxy, supported job size',
              route='G+C_proxy+R_proxy',cpu_domain=PROXY,gpu_scope='installed four if all active',
              declared_hosts=n,named_hosts=len(group),missing_hosts=n-len(group),
              deployment_complete=len(group)==n,
              parameter_ids=[],reasons=reasons)
    parts={'G':None,'C_proxy':None,'R_proxy':None}
    if not reasons:
        gpu=g[biz,4*n]
        cpu=c[biz]
        meta['parameter_ids']=[gpu['registry_id'],cpu['params_id']]
        parts.update(G=float(gpu['value'])*4,C_proxy=float(cpu['value']))
        reasons.append('no qualified R_proxy for this domain')
    return parts,meta


def _hypothesis(r):
    """Only caller-declared arithmetic hypotheses, never real measurement labels."""
    def power(w):
        if w is not None:
            require(number(w)>=0,'negative planning component')
        return w
    parts={}
    if 'gpu_W' in r:
        require('all_gpu_W' not in r,'duplicate GPU aggregate')
        require(type(r['gpu_W']) is list and len(r['gpu_W'])==len(r['slots']),'missing card position')
        for i,w in zip(r['slots'],r['gpu_W'],strict=True):
            parts[f'G{i}']=power(w)
        gpu_scope='per installed slot including nonworking cards'
    else:
        parts['G']=power(r.get('all_gpu_W'))
        gpu_scope='all installed cards (declared sum)'
    proxy={'C_proxy_W','R_proxy_W','C_domain','R_domain'} & set(r)
    full={'C_W','R_W'} & set(r)
    require(sum([bool(proxy),bool(full),'B_W' in r])<=1,'mutually exclusive B, R or proxy routes')
    domain=None
    if proxy:
        cdom=r.get('C_domain')
        rdom=r.get('R_domain')
        require(cdom==rdom==PROXY,'missing or mismatched proxy boundary')
        parts.update(C_proxy=power(r.get('C_proxy_W')),R_proxy=power(r.get('R_proxy_W')))
        route='G+C_proxy+R_proxy'
        domain=cdom
    elif full:
        parts.update(C=power(r.get('C_W')),R=power(r.get('R_W')))
        route='G+C+R'
        domain='package'
    else:
        parts.update(B=power(r.get('B_W')))
        route='G+B'
    return parts,dict(route=route,gpu_scope=gpu_scope,cpu_domain=domain,
                      parameter_ids=[r.get('assumption_id','explicit_input')],
                      evidence='synthetic_only',conditions='declared hypothetical W/host, single AC boundary',
                      reasons=[])


def _identifier(x):
    return type(x) is str and bool(x.strip()) and x==x.strip()


def _expand(spec,mode):
    require(type(spec) is dict,'object required')
    if 'members' not in spec:
        require(_identifier(spec.get('host')),'missing physical host')
        yield spec
        return
    require(mode=='synthetic' and 'host' not in spec and _identifier(spec.get('pool'))
            and spec.get('homogeneous') is True and spec.get('independent') is True,
            'pool needs explicit homogeneous independent members')
    names=spec['members']
    require(type(names) is list and names and all(map(_identifier,names)) and len(names)==len(set(names)),
            'invalid or duplicated pool members')
    for name in names:
        yield dict({k:v for k,v in spec.items() if k not in ('members','independent','homogeneous')},host=name)


def _normalize(row,mode,lo,hi):
    r=row.copy()
    basic={'host','start_s','end_s','slots','active','state','job'}
    frozen={'platform','business','model','exclusive','job_nodes'}
    hypothesis={'gpu_W','all_gpu_W','C_W','R_W','B_W','C_proxy_W','R_proxy_W','C_domain','R_domain',
                'pool','assumption_id'}
    require(set(r)<=basic | (frozen if mode=='S01' else hypothesis),'unexpected field or power in frozen mode')
    for field in ('host','pool','assumption_id','state','job','platform','model','business'):
        if field in r:
            require(_identifier(r[field]),'invalid '+field)
    if mode=='S01':
        require(frozen|{'slots','active','state','job'}<=set(r),'incomplete S01 description')
        require(type(r['job_nodes']) is int and r['job_nodes']>0 and type(r['exclusive']) is bool,
                'invalid deployment')
    if 'slots' in r or 'active' in r or 'gpu_W' in r:
        inventory(r['slots'],r['active'])
        if 'gpu_W' in r:
            require(type(r['gpu_W']) is list,'ordered GPU values required')
            r['gpu_W']=[w for _,w in sorted(zip(r['slots'],r['gpu_W'],strict=True))]
        r['slots']=sorted(r['slots'])
        r['active']=sorted(r['active'])
    if mode=='synthetic':
        # Validate every input, including duplicates, before using numeric equality.
        # In particular, Python's comparison alone would accept True in place of 1.
        _hypothesis(r)
    if 'start_s' in r or 'end_s' in r:
        a,b=number(r.pop('start_s')),number(r.pop('end_s'))
        require(lo is not None and lo<=a<b<=hi,'outside horizon or mixed clock')
    else:
        a,b=lo,hi
    return a,b,r


def _clock(a,b):
    """Keep precise timestamps when a float would discard a real sub-second span."""
    if a is None:
        return dict(start_s=None,end_s=None)
    fields=dict(start_s=float(a),end_s=float(b))
    if number(fields['start_s'])!=a or number(fields['end_s'])!=b:
        fields.update(start_exact_s=str(a),end_exact_s=str(b))
    return fields


def _detail(row,group,mode,a,b,duplicates):
    parts,info=(_frozen(row,group) if mode=='S01' else _hypothesis(row))
    missing=[k for k,v in parts.items() if v is None]
    known=[number(p) for p in parts.values() if p is not None]
    kw=sum(known,ZERO)/1000 if known else None
    dt=b-a if b is not None else None
    if missing:
        info['reasons'].append('unknown '+', '.join(missing))
    return dict(host=row['host'],pool=row.get('pool'),job=row.get('job'),state=row.get('state','declared'),
                **_clock(a,b),
                duplicates=duplicates,slots=row.get('slots'),active=row.get('active'),
                other_cards=sorted(set(row['slots'])-set(row['active'])) if 'slots' in row else None,
                **info,parts_W=parts,missing=missing,status='unknown' if missing else 'ok',
                known_component_kW=float(kw) if kw is not None else None,
                subtotal_kW=0 if missing else float(kw),total_kW=None if missing else float(kw),
                total_kWh=None if missing or dt is None else float(kw*dt/3600),
                unknown_node_h=None if dt is None else float(dt/3600) if missing else 0)


def _unreported(host,slots,a,b):
    """A host listed anywhere belongs to the requested inventory for the full horizon."""
    return dict(host=host,pool=None,job=None,state='unreported',**_clock(a,b),
                duplicates=0,slots=slots,active=None,other_cards=None,route='unknown',
                gpu_scope='unverified',cpu_domain=None,parameter_ids=[],evidence='unknown',
                conditions='no occupancy row',reasons=['unreported host span'],
                parts_W={},missing=['occupancy'],status='unknown',known_component_kW=None,
                subtotal_kW=0,total_kW=None,total_kWh=None,unknown_node_h=float((b-a)/3600))


def _aggregate(detail,a,b):
    timed=b is not None
    dt=b-a if timed else None
    known=[]
    complete=[]
    unknown=set()
    hosts=set()
    missing_time=ZERO
    for d in detail:
        seconds=d['_duration'] if timed else 1
        host=d['host']
        hosts.add(host)
        if d['missing']:
            unknown.add(host)
            missing_time+=seconds
        for watts in d['parts_W'].values():
            if watts is not None:
                ws=number(watts)*seconds
                known.append(ws)
                if not d['missing']:
                    complete.append(ws)
    def kw(values):
        return float(sum(values,ZERO)/(dt if timed else 1)/1000)
    status='ok' if not unknown else ('partial' if complete else 'unknown')
    return dict(status=status,**_clock(a,b),
                complete_hosts=len(hosts-unknown),unknown_hosts=len(unknown),
                known_component_kW=kw(known) if known else None,
                known_component_kWh=float(sum(known,ZERO)/J) if timed and known else None,
                subtotal_kW=kw(complete),total_kW=None if unknown else kw(complete),
                subtotal_kWh=float(sum(complete,ZERO)/J) if timed else None,
                total_kWh=float(sum(complete,ZERO)/J) if timed and not unknown else None,
                unknown_node_h=float(missing_time/3600) if timed else None)


def _plan(data):
    require(set(data)<={'mode','rows','duration_s','origin_s','grid_s'},'unknown request field')
    mode=data.get('mode','synthetic')
    require(mode in ('synthetic','S01'),'unsupported evidence mode')
    timed=data.get('duration_s') is not None
    require(timed or not {'origin_s','grid_s'} & set(data),'no clock allowed on snapshot')
    if timed:
        lo=number(data.get('origin_s',0))
        hi=lo+number(data['duration_s'])
        width=number(data.get('grid_s',900))
        require(lo<hi and width>0,'invalid duration or grid')
        grid=[lo]
        while grid[-1]<hi:
            grid.append(min(grid[-1]+width,hi))
    else:
        lo=hi=None
        grid=[lo,hi]
    require(type(data['rows']) is list and data['rows'],'nonempty deployment required')
    records=[]
    edges=set(grid)
    properties={}
    assets={}
    for i,spec in enumerate(data['rows']):
        require(type(spec) is dict and ('pool' not in spec or 'members' in spec),'missing pool members')
        for entity in _expand(spec,mode):
            try:
                a,b,r=_normalize(entity,mode,lo,hi)
            except (KeyError,ValueError) as exc:
                raise ValueError(f'rows[{i}] host={entity["host"]}: {exc}') from exc
            if mode=='S01':
                key=tuple(r[k] for k in ('platform','business','model','job_nodes'))
                require(properties.setdefault(r['job'],key)==key,f'inconsistent job {r["job"]} at rows[{i}]')
            key=(r.get('platform'),r.get('slots'))
            require(assets.setdefault(r['host'],key)==key,f'physical inventory conflict for {r["host"]} at rows[{i}]')
            records.append((a,b,r))
            edges.update([a,b])
    edges=sorted(edges) if timed else grid
    ledger=[]
    bins=[]
    cursor=0
    batch=[]
    for a,b in zip(edges,edges[1:]):
        by_host=defaultdict(list)
        for x,y,r in records:
            if not timed or (x<=a and b<=y):
                by_host[r['host']].append(r)
        jobs=defaultdict(list)
        pools={}
        for h,recs in sorted(by_host.items()):
            # Card order and types were normalized above. Compare values without
            # rounding, text serialization, or conversion to lower precision.
            for other in recs[1:]:
                if recs[0]!=other:
                    differences=sorted(k for k in recs[0].keys() | other.keys()
                                       if k not in recs[0] or k not in other or recs[0][k]!=other[k])
                    raise ValueError(f'conflicting occupation of {h} at {a}: {", ".join(differences)}')
            pool=recs[0].get('pool')
            if pool:
                body={k:v for k,v in recs[0].items() if k!='host'}
                require(pools.setdefault(pool,body)==body,f'inconsistent homogeneous pool {pool} at {a}')
            jobs[recs[0].get('job')].append(recs[0])
        # Exactly one record per named host in each job for this atomic span.
        # Keep duration decimal until both grid and horizon have been integrated.
        dt=b-a if timed else None
        for h in sorted(assets):
            if h not in by_host:
                batch.append(dict(_unreported(h,assets[h][1],a,b),_duration=dt))
                continue
            recs=by_host[h]
            r=recs[0]
            group=jobs[r.get('job')]
            if mode=='S01':
                require(len(group)<=r['job_nodes'],f'deployment exceeds declared job size for {r["job"]} at {a}')
            batch.append(dict(_detail(r,group,mode,a,b,len(recs)-1),_duration=dt))
        if b==grid[cursor+1]:
            bins.append(dict(_aggregate(batch,grid[cursor],b),kind=(
                'snapshot' if not timed else 'full' if b-grid[cursor]==width else 'tail')))
            cursor+=1
            ledger.extend(batch)
            batch=[]
    result=_aggregate(ledger,lo,hi)
    for d in ledger:
        del d['_duration']
    if timed:
        for val in ('subtotal_kWh','total_kWh','known_component_kWh','unknown_node_h'):
            if result[val] is not None:
                err=abs(sum((number(x[val]) for x in bins if x[val] is not None),ZERO)-number(result[val]))
                require(err<=number(1e-11)*max(1,abs(number(result[val]))),'grid conservation: '+val)
    return dict(result,mode=mode,ledger=ledger,grid=bins,reasons=[])


def plan(data):
    """Summarize one snapshot or a complete external schedule. Reject atomically."""
    try:
        return _plan(data)
    except (ValueError,KeyError,TypeError,OverflowError) as exc:
        result=dict.fromkeys(P_FIELDS)
        result.update(status='reject',ledger=[],grid=[],reasons=[str(exc)])
        return result


def packing(cards, capacity, available=None):
    """Legal occupancy extremes, never an inferred deployment or a wattage prediction."""
    require(type(cards) is type(capacity) is int and cards>0 and capacity>0,'invalid card count')
    require(available is None or type(available) is int and available*capacity>=cards,'insufficient servers')
    dense=(cards+capacity-1)//capacity
    sparse=min(cards,available or cards)
    def split(n):
        q,r=divmod(cards,n)
        return [q+int(i<r) for i in range(n)]
    return dict(concentrated=split(dense),distributed=split(sparse))


def sensitivity(delta_W, hosts, hours):
    require(type(hosts) is int and hosts>0 and number(hours)>0,'invalid exposure')
    p=number(delta_W)*hosts/1000
    return dict(unit_bias_W=delta_W,hosts=hosts,hours=hours,bias_kW=float(p),bias_kWh=float(p*number(hours)))


if __name__=='__main__':
    from base import load
    answer=plan(load(sys.argv[1]))
    print(json.dumps(answer,ensure_ascii=False,allow_nan=False,indent=2))
    sys.exit(int(answer['status']=='reject'))
