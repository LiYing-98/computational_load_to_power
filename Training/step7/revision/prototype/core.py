"""Shared accounting for declared observations, explicit scenarios and full-host plans."""
import csv,json,math
from decimal import Decimal, localcontext
from fractions import Fraction as Q
from pathlib import Path
from functools import lru_cache

BASE=Path(__file__).resolve().parents[1]
PROXY='RAPL_top0+2_proxy'
PLATFORM='Kestrel_EPYC9554x2_H100x4'
def need(ok,s):
    if not ok:raise ValueError(s)
def exact_keys(row,required,optional=''):
    need(isinstance(row,dict),'字段集合须为对象')
    req=set(required.split());allowed=req|set(optional.split())
    need(not req-set(row),'缺少字段 '+' '.join(sorted(req-set(row))))
    need(not set(row)-allowed,'字段冲突或未知 '+' '.join(sorted(set(row)-allowed)))
def num(x,kind='nonneg'):
    need(type(x) in (int,Decimal,Q),'需要有限数字，不能用布尔或字符串')
    if type(x) is Decimal:
        need(x.is_finite() and abs(x.as_tuple().exponent)<=160 and len(x.as_tuple().digits)<=160,'数值超出表示范围')
    v=Q(x)
    need(abs(v)<=10**100,'超出工程表示范围')
    need(kind=='signed' or (v>=0 if kind=='nonneg' else v>0),'数值符号不适用')
    return v
def integer(v,limit=10**9):
    need(type(v) is int and 0<v<=limit,'数量必须是正整数')
    return v
def unique(pairs):
    d=dict(pairs);need(len(d)==len(pairs),'JSON 字段重复');return d
def bad(x):raise ValueError('不接受非有限量')
def parse(raw):
    return json.loads(raw,parse_float=Decimal,object_pairs_hook=unique,parse_constant=bad)
def textnum(v,digits=34):
    with localcontext()as c:
        c.prec=digits;return str(Decimal(v.numerator)/Decimal(v.denominator))
def output(x):
    if isinstance(x,dict):return '{'+','.join(json.dumps(k,ensure_ascii=False)+':'+output(v)for k,v in x.items())+'}'
    if isinstance(x,(tuple,list)):return '['+','.join(map(output,x))+']'
    if type(x) is Q:return textnum(x,45)
    if type(x) is Decimal:return str(x)
    return json.dumps(x,ensure_ascii=False,allow_nan=False)
@lru_cache(None)
def table(name):
    with (BASE/'parameters'/name).open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def down(v):return Q((v*100)//1,100) if v>=0 else None
def up(v):return Q(-((-v*100)//1),100)
def energy(w,s):return None if w is None or s is None else w*s/3600000
def capacity(n,per_job,p,budget,h,duration=None):
    need(n%per_job==0 and p>0 and budget>0 and h>=0,'作业须完整，功率及预算须为正，预留非负')
    j=budget//(per_job*(p+h))
    return dict(node_W=p,total_W=n*p,energy_kWh=energy(n*p,duration),
                within=n*(p+h)<=budget,max_jobs=int(j),max_hosts=int(j)*per_job,
                margin_W=budget-n*(p+h),budgeted_W=n*(p+h))
def power(model,g,c=None,*,r=None,b=None,slope=None,u=None,eta=None):
    if model=='M3':p=g+b
    elif model=='M2':
        need(0<eta<=1,'效率仅允许 (0,1]');p=(g+c+u)/eta
    elif model=='M0':p=g+c+r
    elif model=='M1':p=g+c+r+slope*g
    else:raise ValueError('模型未识别')
    need(p>0,'功率须为正')
    return p
def trial(row):
    common='op synthetic model hosts hosts_per_job G_W budget_W reserve_W'
    model=row.get('model');ext={'M0':'C_W C_domain R_W R_domain','M1':'C_W C_domain a_W b R_domain',
                                'M2':'C_W C_domain U_W eta','M3':'B_W'}
    need(model in ext,'模型未识别')
    exact_keys(row,common+' '+ext[model],'duration_s')
    if model!='M3':
        need(row['C_domain'] in ('package','proxy'),'CPU 域未知')
        if model!='M2':need(row['C_domain']==row['R_domain'],'差额域不匹配')
    args={}
    for k,v in [('R_W','r'),('a_W','r'),('b','slope'),('B_W','b'),('U_W','u'),('eta','eta'),('C_W','c')]:
        if k in row:args[v]=num(row[k],'signed' if k in ('a_W','b') else 'nonneg')
    p=power(model,num(row['G_W']),**args)
    dur=num(row['duration_s'],'pos')if 'duration_s'in row else None
    return dict(status='ok',**capacity(integer(row['hosts']),integer(row['hosts_per_job']),p,num(row['budget_W'],'pos'),num(row['reserve_W']),dur))
def label(x):
    exact_keys(x,'N_W G_W proof','C_domain C_W')
    q=x['proof'];flags='all_inlets all_cards same_host same_window'
    exact_keys(q,'node_boundary quantity '+flags)
    need(q['node_boundary']=='ac_inlet' and q['quantity']=='active_power' and all(q[k] is True for k in flags.split()),
         '必须同机同窗、全部进线交流有功与全部实装卡')
    pair='C_W'in x;need(pair==('C_domain'in x),'CPU 与域须同时提供')
    b=num(x['N_W'],'pos')-num(x['G_W']);r=rp=None
    if pair:
        v=b-num(x['C_W'])
        if x['C_domain']=='proxy':rp=v
        elif x['C_domain']=='package':r=v
        else:raise ValueError('CPU 域未知')
    result=dict(B_W=b,R_W=r,R_proxy_W=rp,status='ok' if pair else 'partial')
    if any(a is not None and a<0 for a in (b,r,rp)):
        result.update(status='anomaly',reason='负差保留，请复核测点、时间交集、设备和单位')
    return result

@lru_cache(None)
def points(source,rail):
    need(source in ('HPE','Delta')and rail in (12,54),'未收录支路')
    key='H665' if source=='HPE' else 'D'+str(rail)
    t=[r for r in table('rails.csv')if r['source']==key and int(r['rail_V'])==rail]
    need(len(t)==4 and all(int(z['ac_V'])==230 and int(z['rated_W'])==3000 for z in t),'候选曲线资料不全')
    knots=[(Q(v['observed_dc_W']or v['declared_dc_W']),Q(v['eff_pct'])/100)for v in t]
    for (a,u),(b,v) in zip(knots,knots[1:]):
        need(0<a<b and 0<u<=1 and 0<v<=1 and u*b>v*a,'曲线或输入非单调')
    return knots
def eta_at(source,rail,x):
    if x>3000:return None
    t=points(source,rail)
    for (a,u),(b,v) in zip(t,t[1:]):
        if a<=x<=b:return u+(v-u)*(x-a)/(b-a)
    return None
def ac(source,rail,x):
    e=eta_at(source,rail,x)
    return x/e if e else None
def split_supply(source,g,c,u,bridge=Q(0),count=1):
    """The signed bridge is explicitly assigned to 12 V, never silently clipped."""
    need(type(count)is int and count in (1,2),'只支持相应 1+2 或 2+4 均分情景')
    p12=(c+u+bridge)/count;p54=g/(2*count)
    need(p12>=0 and p54>=0,'分路输出为负')
    a=ac(source,12,p12);b=ac(source,54,p54)
    p=count*(a+2*b) if a is not None and b is not None else None
    return dict(node_W=p,dc_each12_W=p12,dc_each54_W=p54,
                ac12_W=None if a is None else count*a,ac54_W=None if b is None else 2*count*b,
                loss_W=None if p is None else p-g-c-u-bridge,
                B_cond_W=None if p is None else p-g,Rp_cond_W=None if p is None else p-g-c)
def interval(source,g,c,limit,count=1):
    """Closed feasible interval in signed additional 12 V output beyond Cp."""
    a=ac(source,54,g/(2*count))
    if a is None:return None,None,'54V_OUT'
    t=points(source,12);lo=t[0][0];hi=min(t[-1][0],Q(3000))
    budget=limit/count-2*a
    if budget<lo/t[0][1]:return count*lo-c,None,'BELOW_SUPPORT'
    if budget>=ac(source,12,hi):return count*lo-c,count*hi-c,'RATED_OR_CURVE'
    for (x,u),(y,v) in zip(t,t[1:]):
        if x/u<=budget<=y/v:
            s=(v-u)/(y-x);cap=budget*(u-s*x)/(1-budget*s)
            return count*lo-c,count*cap-c,'LIMIT'
    raise AssertionError('missing crossing')
