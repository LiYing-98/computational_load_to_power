"""Conditional power supply paths. Cross-machine transfer is forbidden by the planning layer."""
from accounting import D,need,keys,number,count
def efficiency(points,dc):
    # Only interpolate between bracketing measured DC terminal outputs.
    for (a,ea),(b,eb) in zip(points,points[1:]):
        if a<=dc<=b:
            return ea+(eb-ea)*(dc-a)/(b-a)
    return None
def rails(branches):
    """Calculate conversion once on non-overlapping declared branches, in watts.
    If one curve does not support its load, return no total. Never imply auto-sharing.
    """
    need(isinstance(branches,list) and 0<len(branches)<=64,'branch count')
    labels=set();out=[];dc=D(0);ac=D(0);missing=[]
    for b in branches:
        keys(b,['id','DC_W','count','equal_share','curve','rating_W','source'])
        name=b['id'];need(isinstance(name,str) and name.strip() and name not in labels,'duplicate or missing rail')
        labels.add(name);n=count(b['count'])
        load=number(b['DC_W'],'DC_W');rating=number(b['rating_W'],'rating_W',positive=True)
        need(b['equal_share'] is True,'unequal sharing requires a row per supply')
        need(load<=rating*n,'rated output exceeded')
        pts=b['curve'];need(type(pts)==list and len(pts)>1,'supply curve required')
        points=[]
        for pt in pts:
            need(type(pt)==list and len(pt)==2,'DC W / efficiency pairs')
            x,y=number(pt[0],positive=True),number(pt[1],positive=True)
            need(y<=1 and (not points or points[-1][0]<x),'invalid supply curve')
            points.append((x,y))
        need(points[-1][0]<=rating,'unverified point exceeds rating')
        need(type(b['source'])==str and b['source'].strip(),'source required')
        p=load/n;e=efficiency(points,p)
        val=None if e is None else load/e
        if e is None:missing.append(name)
        else:ac+=val
        dc+=load
        out.append(dict(id=name,source=b['source'],count=n,unit_out_W=p,load_fraction=p/rating,efficiency=e,
                        branch_in_W=val,branch_loss_W=None if val is None else val-load))
    return dict(branches=out,covered_AC_W=ac if len(missing)<len(out)else None,DC_W=dc,AC_W=None if missing else ac,loss_W=None if missing else ac-dc,missing_curves=missing)
