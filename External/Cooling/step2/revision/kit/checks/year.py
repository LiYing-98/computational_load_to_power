"""Audit the R1 full-year comparison files. No simulator imports or data writes.
python -B checks/year.py <directory fixed or capacity> <fixed|capacity> [--fixture]
--fixture also checks the specified physical test configuration by hourly algebra.
"""
import argparse,csv,json,math
from pathlib import Path
from datetime import datetime,timedelta
from itertools import islice
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument("folder",type=Path)
ap.add_argument("policy",choices=["fixed","capacity"])
ap.add_argument("--fixture",action="store_true")
opt=ap.parse_args()
start=datetime.fromisoformat('2026-01-01T00:00:00+08:00')
def demand(ok,tag):
    if not ok: raise ValueError(f"{tag} @ {pos}")
def val(x):
    if isinstance(x,bool): raise ValueError("numeric expected")
    y=float(x)
    demand(math.isfinite(y),"nonfinite")
    return y
def eq(x,y,key,tol=1e-6):
    demand(math.isclose(val(x),val(y),abs_tol=tol,rel_tol=1e-11),f"{key}: {x} vs {y}")
def rows(name):
    with (opt.folder/(name+".csv")).open(encoding="utf-8-sig",newline="") as f:
        yield from csv.DictReader(f)
def stamp(r,t,dt):
    demand(r["start"]==t.isoformat(),"time")
    demand(r["complete"].lower() in ("true","1"),"coverage")
    eq(r["duration_s"],dt,"duration")
    eq(r["valid_s"],dt,"valid")
    demand(r["boundary"]=="site_IT_AC_input","meter")
    for k in ["E_cool_kWh","Q_cool_kWh","E_DX_kWh","E_FC_kWh","Q_DX_kWh","Q_FC_kWh","DX_s","FC_s","switches","protections","out_band_s","shortfall_kWh"]:
        demand(val(r[k])>=0,k)
    for k in ("switches","protections"): demand(val(r[k]).is_integer(),k)
    for k in ("E","Q"):
        eq(r[k+"_cool_kWh"],val(r[k+"_FC_kWh"])+val(r[k+"_DX_kWh"]),k)
    for k,e in (("P_cool_kW","E_cool_kWh"),("cooling_kW","E_cool_kWh"),("Q_cool_kW","Q_cool_kWh")):
        eq(r[k],val(r[e])*3600/dt,k)
    eq(r["known_cool_kWh"],r["E_cool_kWh"],"known")
    eq(r["cooling_kWh"],r["E_cool_kWh"],"alias")
    demand(val(r["DX_s"])+val(r["FC_s"])<=dt+1e-6,"mode seconds")
    x=r["first_out_s"]
    demand((x!="" and 0<=val(x)<dt+1e-6 and val(r["out_band_s"])>0) or
           (x=="" and val(r["out_band_s"])==0),"first outside")
def agg(rs):
    return {k:math.fsum(val(r[k]) for r in rs) for k in (
    'E_cool_kWh','Q_cool_kWh','E_DX_kWh','E_FC_kWh','Q_DX_kWh','Q_FC_kWh','DX_s','FC_s',
    'switches','protections','shortfall_kWh','out_band_s','valid_s','heat_deficit_kWh')}
def check_roll(r,ss):
    for k,v in agg(ss).items():eq(r[k],v,k)
    eq(r['T0_C'],ss[0]['T0_C'],'T0')
    eq(r['T1_C'],ss[-1]['T1_C'],'T1')
def first_in(rs,dt):
    return next((j*dt+val(v['first_out_s']) for j,v in enumerate(rs) if v['first_out_s']!=""),None)
def compare_first(raw,expected):
    if expected is None: demand(raw in ('',None),'no crossing')
    else: eq(raw,expected,"first_out_s")
quarters=rows("quarter")
hours=rows("hourly")
allhours=[]
prevT=None
source="DX"
prior_load=None
for pos in range(8760):
    h=next(hours,None)
    demand(h is not None,'missing hour')
    t=start+timedelta(hours=pos)
    stamp(h,t,3600)
    day,hour=divmod(pos,24)
    u=math.cos(math.tau*(hour-15)/24)
    it=450+50*u
    temp=15+19*math.cos(math.tau*(day-200)/365)+4*u
    solar=600*max(0,math.sin(math.pi*(hour-6)/12))
    q=list(islice(quarters,4))
    demand(len(q)==4,"missing quarter")
    for j,r in enumerate(q):
        stamp(r,t+timedelta(minutes=15*j),900)
        if prevT is not None: eq(prevT,r["T0_C"],"state")
        prevT=r["T1_C"]
    for r in [h]+q:
        for k,v in (("it_kW",it),("T_out_C",temp),("solar_W_m2",solar)): eq(r[k],v,k,1e-8)
    check_roll(h,q)
    compare_first(h['first_out_s'],first_in(q,900))
    if opt.fixture:
        # Only for the prescribed QA year. The first state is balanced and every hour's
        # demand fits both the selected source and the 150 kW one-step slew allowance.
        load=it+4+1.185*(temp-24)+0.02*solar
        demand(0<load<800 and (prior_load is None or abs(load-prior_load)<150),"outside steady proof")
        prior_load=load
        K=0.70*1.2*1005*90/1000
        a=0.70*1.2*1005*0.60/480
        can=-10<=temp<=25 and min(800,K*(24-temp))>=load
        fixed=opt.policy=="fixed"
        want=((not fixed or temp<18) if source=="FC" else
              ((not fixed or temp<=16) and K*(24-temp-2)>=load))
        dx=15<=temp<=45
        fc=can and (want or not dx)
        demand(fc or dx,"unexpected gap")
        mode="FC" if fc else "DX"
        power=load/(a*(24-temp) if fc else 132/(temp-2))
        for r in [h]+q:
            demand(r["mode_end"]==mode,"source")
            eq(r[mode+"_s"],r["duration_s"],"runtime")
            eq(r["T0_C"],24,"balanced")
            eq(r["T1_C"],24,"balanced")
            eq(r["Q_cool_kW"],load,"thermal")
            eq(r["P_cool_kW"],power,"electric")
        eq(h["switches"],int(pos>0 and mode!=source),"switch")
        source=mode
    allhours.append(h)
demand(next(quarters,None) is None and next(hours,None) is None,"extra rows")
monthly=list(rows("monthly"))
demand(len(monthly)==12,"month count")
for pos,m in enumerate(monthly,1):
    demand(m['month']==f"2026-{pos:02d}",'month')
    hh=[h for h in allhours if h['start'][:7]==m['month']]
    check_roll(m,hh)
    eq(m["IT_kWh"],math.fsum(val(h["it_kW"]) for h in hh),"monthly IT")
summary=json.loads((opt.folder/"summary.json").read_text(encoding="utf-8-sig"))
demand(summary["strategy"]==opt.policy and summary["formal"] is False and summary["complete"] is True,"scope")
if opt.fixture:
    eq(summary["K"],75.978,"K")
    eq(summary["a"],1.05525,"a")
check_roll(summary,allhours)
compare_first(summary['first_out_s'],first_in(allhours,3600))
eq(summary["IT_kWh"],3942000,"IT")
eq(summary["COP_cool"],val(summary["Q_cool_kWh"])/val(summary["E_cool_kWh"]),"COP")
print(json.dumps(dict(check="fixture" if opt.fixture else "aggregation",strategy=opt.policy,
                      hours=8760,quarters=35040,**agg(allhours),ok=True),allow_nan=False))
