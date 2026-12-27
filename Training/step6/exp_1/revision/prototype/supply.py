"""Offline conditional PSU calculations. The curve is a condition, never an installed-part claim."""
from decimal import Decimal as D
from fractions import Fraction as F
from functools import lru_cache
from pins import local
import csv
MODEL=('Delta','HPE','Delta_nominal')
def require(a,t):
    if not a:raise ValueError(t)
def dec(x):return D(x.numerator)/D(x.denominator) if isinstance(x,F)else D(x)
@lru_cache(None)
def curve(model,rail):
    require(model in MODEL and rail in (12,54),'unknown supply family / rail')
    src='H665' if model=='HPE'else 'D'+str(rail)
    with local('source_points.csv').open(encoding='utf-8-sig',newline='')as f:
        rows=[r for r in csv.DictReader(f)if r['source']==src and int(r['rail_V'])==rail]
    pairs=[];rated=F(3000)
    for r in rows:
        require(F(r['ac_V'])==230 and F(r['rated_W'])==rated,'voltage / rating')
        x=F(r['observed_dc_W'] if model=='Delta'else r['declared_dc_W']);e=F(r['eff_pct'])/100
        special=(src=='D54' and model=='Delta' and r['part']=='DPS-3000AB-19 A'and x==3003 and r['pct']=='100')
        require(x>0 and 0<e<=1 and (x<=rated or special),'curve inconsistent with rated output')
        if pairs:
            a,b=pairs[-1]
            require(x>a and x*b>a*e,'expected increasing abscissa and positive incremental AC input')
        pairs.append((x,e))
    require(len(pairs)==4,'incomplete manufacturer data')
    return tuple(pairs)
def limits(model,rail):
    line=curve(model,rail)
    return line[0][0],min(F(3000),line[-1][0])
def branch(model,rail,dc,n):
    require(type(n)is int and n>0 and dc>=0,'load or count')
    d=F(dc)/n;lo,hi=limits(model,rail)
    flag='below_curve' if d<lo else 'above_rating' if d>3000 else 'above_curve' if d>hi else ''
    e=AC=None
    if not flag:
        cf=curve(model,rail)
        for (x,y),(a,b)in zip(cf,cf[1:]):
            if x<=d<=a:
                e=y+(d-x)*(b-y)/(a-x);break
        require(e and 0<e<=1,'unsupported interpolation')
        AC=d/e
    return dict(rail_V=rail,units=n,unit_dc_W=dec(d),low_W=dec(lo),high_W=dec(hi),
         eta=dec(e) if e else None,unit_ac_W=dec(AC) if AC else None,
         unit_loss_W=dec(AC-d)if AC else None,rail_input_W=dec(AC*n)if AC else None,
         rail_loss_W=dec((AC-d)*n)if AC else None,missing=flag),None if AC is None else AC*n
def exact_supply(model,g,c,u,n12=1,n54=2):
    g,c,u=map(F,(g,c,u));require(min(g,c,u)>=0,'negative DC load')
    bot,x=branch(model,12,c+u,n12);top,y=branch(model,54,g,n54)
    short=['%sV:%s'%(v['rail_V'],v['missing'])for v in (bot,top)if v['missing']]
    n=x+y if x is not None and y is not None else None
    need_dc=g+c+u
    return dict(model=model,source='H665 + H12 + H54' if model=='HPE'else 'D12 + D54',input_V=230,
       assumption='DC equivalence, loads disjoint, active supplies equally loaded per rail; actual installation unknown',
       branches=[bot,top],DC_W=dec(need_dc),AC_W=dec(n) if n else None,
       loss_W=dec(n-need_dc) if n else None,R_proxy_W=dec(n-g-c) if n else None,
       covered_AC_W=dec(sum(v for v in (x,y)if v is not None)) if x is not None or y is not None else None,missing=short),n
def inverse(model,g,c,n12,n54,budget):
    """Invert the piecewise efficiency law within support. AC=D/(s*D+t) is increasing for t>0."""
    c=F(c);cap=F(budget)
    _,gac=branch(model,54,g,n54)
    lo,hi=limits(model,12);start=max(F(0),lo*n12-c);end=hi*n12-c
    if gac is None or end<start:return None,None,None,'missing_rail'
    _,first=branch(model,12,c+start,n12);_,last=branch(model,12,c+end,n12)
    avail=(cap-gac)/n12
    if first>cap-gac:return start,end,None,'over_entire_supported_range'
    if last<=cap-gac:return start,end,end,'upper_support_binds'if last<cap-gac else 'at_upper_boundary'
    line=curve(model,12)
    for (x,y),(a,b)in zip(line,line[1:]):
        slope=(b-y)/(a-x);intercept=y-slope*x
        if x/y<=avail<=a/b:
            d=avail*intercept/(1-slope*avail)
            u=d*n12-c
            require(start<=u<=end,'unexpected inverse outside support')
            require(exact_supply(model,g,c,u,n12,n54)[1]==cap,'inverse failed')
            return start,end,u,'intersection'
    raise ValueError('no crossing inside support')
