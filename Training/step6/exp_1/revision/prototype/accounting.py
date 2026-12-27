"""Unit-explicit offline calculations. No inference from templates, test IDs or hidden defaults."""
from decimal import Decimal as D, InvalidOperation, localcontext
import math,re
from fractions import Fraction as Fr
from decimal import getcontext
getcontext().prec=90

class Invalid(ValueError):
    pass

def need(ok,reason):
    if not ok:raise Invalid(reason)

def number(v,label='value',signed=False,positive=False,nullable=False):
    if nullable and v is None:return None
    need(type(v) in (int,float,D),label+' must be numeric')
    v=D(str(v))
    need(v.is_finite() and abs(v)<=D('1e40') and (v==0 or abs(v)>=D('1e-30')),label+' out of numeric range')
    need(signed or v>=0,label+' negative')
    need(not positive or v>0,label+' must be positive')
    return v

def count(x,label='count'):
    need(type(x)==int and 0<x<=10**10,label+' must be a positive integer')
    return x

def keys(obj,required,optional=()):
    need(type(obj)==dict,'expected an object')
    need(set(required)<=set(obj),'missing fields: '+str(sorted(set(required)-set(obj))))
    need(set(obj)<=set(required)|set(optional),'unexpected fields: '+str(sorted(set(obj)-set(required)-set(optional))))

def plain(v):
    if isinstance(v,D):
        need(v.is_finite() and abs(v)<D('1e290'),'non-finite result')
        return float(v)
    if isinstance(v,(list,tuple)):return [plain(x) for x in v]
    if isinstance(v,dict):return {k:plain(z) for k,z in v.items()}
    return v

def asdec(a):
    return D(a.numerator)/a.denominator
def limit_fields(h,n,k):
    gap=Fr(h)/n-Fr(k)
    # Never floor a previously rounded quotient. The exact rational and the actionable string are distinct.
    cents=(gap*100)//1
    text=f'{cents//100}.{cents%100:02d}' if gap>=0 else None
    rounded=(abs(gap)*200+1)//2
    disp=D(rounded).scaleb(-2).copy_sign(D(-1 if gap<0 else 1))
    return dict(limit_R_W=asdec(gap),limit_R_exact=str(gap),display_R_W=format(disp,'f'),
                executable_R_W=text,step_W='0.01',limit_reason=None if gap>=0 else '已知分项与预留已超过预算，即使试值为零也不足',
                rounding='display only: nearest cent; executable: exact rational floor to 0.01 W')
def trial_value(r):
    if type(r)is str and re.fullmatch(r'(?:0|[1-9][0-9]{0,40})\.[0-9]{2}',r):r=D(r)
    return Fr(number(r,'trial R',signed=True))
def capacity(limit_W,planned_hosts,known_per_host_W,trial_R_W,hosts_per_job=1):
    cap=Fr(number(limit_W,'limit_W',positive=True))
    n=count(planned_hosts);block=count(hosts_per_job,'hosts_per_job')
    need(n%block==0,'incomplete job block')
    k=Fr(number(known_per_host_W,'known_per_host_W'))
    need(type(trial_R_W)==list and len(trial_R_W)>0,'empty trials')
    cases=[trial_value(a)for a in trial_R_W]
    need(all(k+r>0 for r in cases),'nonpositive input')
    bins=[cap//((k+r)*block)for r in cases]
    slack=[cap-n*(k+r)for r in cases]
    return dict(**limit_fields(cap,n,k),max_hosts=[j*block for j in bins],max_jobs=bins,
                room_W=[asdec(j)for j in slack],room_exact=[str(j)for j in slack],possible=[j>=0 for j in slack],
                physical_trial=[r>=0 for r in cases],physical_possible=[r>=0 and h>=0 for r,h in zip(cases,slack)],
                excess_W=[asdec(max(Fr(),-j))for j in slack],hosts_per_job=block)

def budget(hosts,duration_h,reference_per_host_W,tolerance_fraction,overestimate_per_host_W):
    n=count(hosts);h=number(duration_h,'duration',positive=True,nullable=True)
    a=number(reference_per_host_W,'reference N',positive=True)
    tol=number(tolerance_fraction,'fraction');need(tol<=1,'tolerance exceeds one')
    d=overestimate_per_host_W;keys(d,('G','C','R'))
    g,c,r=(number(d[k],k,signed=True) for k in ('G','C','R'))
    left=a*tol-abs(g)-abs(c)
    shift=(g+c+r)*n/1000
    return dict(allow_R_W=max(left,D(0)),raw_allow_R_W=left,remaining_positive=left>0,
                single_R_W=tol*a,shortfall_W=max(-left,D(0)),delta_kW=shift,
                delta_kWh=shift*h if h is not None else None,within_budget=abs(g+c+r)<=a*tol,
                guaranteed_given_absolute_bounds=left>0 and abs(r)<=left)

def power_supply(dc,shares,efficiencies,ratings=None):
    d=number(dc,'dc')
    need(type(shares)==list and type(efficiencies)==list and len(shares)==len(efficiencies)>0,'supply count mismatch')
    s=[number(x,'share',positive=True) for x in shares]
    need(sum(s)==1,'output shares must sum to one')
    e=[number(x,'efficiency',positive=True) for x in efficiencies];need(max(e)<=1,'efficiency above 1')
    if ratings is not None:
        need(type(ratings)==list and len(s)==len(ratings),'ratings mismatch')
        need(all(d*w<=number(l,'rated W',positive=True) for w,l in zip(s,ratings)),'supply overload')
    ac=[d*w/q for w,q in zip(s,e)]
    return dict(input_by_branch_W=ac,N_W=sum(ac),loss_W=sum(ac)-d,branch_dc_W=[d*w for w in s])

def peak(t,p,starts,durations):
    need(len(t)==len(p)==len(starts)==len(durations)>0,'window length')
    need(all(v is not None for v in t+p),'incomplete paired windows')
    need(all(y>0 for y in durations) and all(x+y<=z for x,y,z in zip(starts,durations,starts[1:])),'overlapping windows')
    mt=max(t);mp=max(p)
    a=[i for i,v in enumerate(t) if v==mt];b=[i for i,v in enumerate(p) if v==mp]
    under=max(mt-p[i] for i in a)
    return dict(reference_peak_W=mt,estimated_peak_W=mp,true_peak_first_s=starts[a[0]],estimated_peak_first_s=starts[b[0]],
                own_peak_bias_W=mp-mt,true_peak_bias_W=-under,true_peak_under_W=max(0,under),common_peak=bool(set(a)&set(b)),
                energy_bias_kWh=sum((j-i)*s for i,j,s in zip(t,p,durations))/3600000)

DOMAIN='RAPL_top0+2_proxy'
def check_domain(d):
    need(type(d)==str and (d in ('package',DOMAIN) or
         (d.startswith('proxy_') and d[6:].strip() and d[6:].replace('_','').isalnum())),'unrecognized CPU scope')
    return d

def cards(v):
    need(type(v)==list and len(v)>0,'a reading for every installed position required')
    parts=[number(x,'card',nullable=True) for x in v]
    incomplete=[i for i,x in enumerate(parts) if x is None]
    total=None if incomplete else sum(parts,D(0))
    return total,incomplete

def assemble(x):
    # The caller declares all slots, including non-working ones. Null is an explicit missing slot.
    if 'B_W' in x:
        keys(x,['op','cards_W','B_W'])
        b=number(x['B_W'],'B_W',nullable=True);label='B_W'
    else:
        keys(x,['op','cards_W','C_W','C_domain','R_W','R_domain'])
        need(check_domain(x['C_domain'])==check_domain(x['R_domain']),'incompatible CPU scope')
        c,r=number(x['C_W'],'C_W',nullable=True),number(x['R_W'],'R_W',nullable=True)
        b=c+r if c is not None and r is not None else None;label='C_W or R_W'
    g,missing=cards(x['cards_W'])
    return dict(G_W=g,N_W=None if b is None or g is None else b+g),(['missing slots '+str(missing)]if missing else [])+([label]if b is None else [])

def dc_total(x):
    keys(x,['op','cards_W','C_W','other_dc_W','efficiency'])
    g,pos=cards(x['cards_W']);c=number(x['C_W'],'cpu',nullable=True)
    u=number(x['other_dc_W'],'other dc',nullable=True);e=number(x['efficiency'],'efficiency',positive=True,nullable=True)
    if e is not None:need(e<=1,'invalid efficiency')
    miss=[name for name,y in zip(('cards','cpu','other_dc','efficiency'),(g,c,u,e)) if y is None]
    if miss:return dict(loss_W=None,R_W=None,N_W=None),miss
    y=power_supply(g+c+u,[1],[e])
    return dict(loss_W=y['loss_W'],R_W=y['loss_W']+u,N_W=y['N_W']),[]

def energy(x):
    keys(x,['op','N','G','hosts'],['C','C_domain'])
    n=count(x['hosts']);factor={'J':1,'Wh':3600,'kWh':3600000}
    interval=None;v={}
    need('C' in x or 'C_domain' not in x,'unexpected CPU scope')
    domain=check_domain(x.get('C_domain','package')) if 'C' in x else None
    for name in ['N','G','C']:
        entry=x.get(name)
        if entry is None:continue
        need(type(entry)==list and len(entry)==4,'energy requires value, unit, start and end')
        z,unit,a,b=entry
        need(type(unit)==str and unit in factor,'unrecognized energy unit')
        a=number(a,'start',signed=True);b=number(b,'end',signed=True)
        need(b>a,'nonpositive energy interval')
        if interval is not None:need(interval==(a,b),'different energy intervals')
        interval=a,b
        v[name]=number(z,'meter reading')*factor[unit]
    missing=[k for k in ('N','G')if k not in v]
    if 'C' not in v:missing.append('C')
    val=None if 'N' not in v or 'G' not in v else (v['N']-v['G'])/(interval[1]-interval[0])
    rem=None if missing else val-v['C']/(interval[1]-interval[0])
    suffix='R_proxy_W'if domain and domain!='package'else'R_W'
    return dict(mean_B_W=val,**{'mean_'+suffix:rem,'host_'+suffix:rem if n==1 else None}),missing

def compute(x):
    """Research arithmetic shared by the CLI and the harness. No model or registry writes."""
    op=x.get('op')if type(x)==dict else None
    try:
        need(type(op)==str,'operation required')
        m=[];notes=[];units='W'
        if op=='sum':v,m=assemble(x)
        elif op=='dc':v,m=dc_total(x)
        elif op=='energy':
            v,m=energy(x);units='W, whole interval'
            if x['hosts']!=1:notes.append('aggregate only; per-host and sub-interval values withheld')
            if any(y is not None and y<0 for y in v.values()):notes.append('negative difference retained; investigate boundaries')
        elif op=='capacity':
            keys(x,['op','limit_W','planned_hosts','known_per_host_W','trial_R_W'],['hosts_per_job'])
            v=capacity(**{k:q for k,q in x.items()if k!='op'});units='W, physical hosts, complete jobs'
            if not all(v['physical_trial']):notes.append('negative trial is algebra only')
        elif op=='budget':
            keys(x,['op','hosts','duration_h','reference_per_host_W','tolerance_fraction','overestimate_per_host_W'])
            v=budget(**{k:q for k,q in x.items()if k!='op'});units='W/host, kW, kWh'
            if x['duration_h']is None:m.append('duration')
            if not v['remaining_positive']:notes.append('no remaining guarantee')
        else:raise Invalid('unknown operation')
        return dict(scope='synthetic_only',operation=op,status='partial' if m else 'ok',values=plain(v),units=units,reasons=m or ['declared boundary only'],notes=notes,path='accounting.compute/'+op)
    except (ValueError,ArithmeticError,TypeError)as exc:
        return dict(scope='synthetic_only',operation=op if isinstance(op,str) else None,status='reject',values={},units=None,reasons=[str(exc)],notes=[],path='accounting.compute')

def metered(request):
    """Additional firewall before accepting externally declared *research* interval data.
    The arithmetic op alone assumes a fictional meter and cannot cross this gate.
    """
    keys(request,['op','proof','energy'])
    need(request['op']=='meter_check','meter operation')
    p=request['proof'];req=request['energy']
    need(type(req)==dict and req.get('op')=='energy','energy request')
    keys(p,['source','assets','all_inlets','all_cards','exclusive','time_aligned','same_state','meter_reset_absent','physical_meter','counter_domain','node_boundary','quantity'])
    need(p['node_boundary']=='ac_inlet','require verified AC inlet boundary')
    need(p['quantity']=='active_energy','require active energy')
    need(type(p['source'])==str and p['source'].strip(),'missing provenance')
    assets=p['assets']
    need(type(assets)==list and all(type(y)==str and y and y==y.strip() for y in assets)
         and len(assets)==len(set(assets))==count(req.get('hosts')),'ambiguous physical inventory')
    for k in ('all_inlets','all_cards','exclusive','time_aligned','same_state','meter_reset_absent','physical_meter'):
        need(p[k] is True,k+' unconfirmed')
    need(req.get('N') is not None and req.get('G')is not None,'missing meter or all-card energy')
    if req.get('C')is not None:
        need(check_domain(req.get('C_domain'))==p['counter_domain'],'counter scope conflict')
    else:
        need(p['counter_domain']is None and req.get('C_domain')is None,'no measured CPU')
        req={k:v for k,v in req.items()if k not in ('C','C_domain')}
    v,m=energy(req)
    if m:v={'mean_B_W':v['mean_B_W']}
    neg=any(y is not None and y<0 for y in v.values())
    return dict(scope='declared_interval_only',status='partial'if m else 'ok',values=plain(v),units='W; aggregate only' if len(assets)>1 else 'W; single interval',
                hosts=len(assets),meter_point='ac_inlet',quantity='active_energy',cpu_domain=p['counter_domain'],
                interval_s=plain(req['N'][2:]),psu_loss_included=True,missing=m,negative=neg,
                notes=(['保留负差，需检查时钟、倍率和覆盖范围，禁止登记为训练标签']if neg else [])+
                      ['仅核声明区间的合计，不均摊，不推断峰值，B 已含 CPU'],
                independently_verified=False,approved=False,source=p['source'])
