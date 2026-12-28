"""Independent analytical oracle for the delivered T06 family of plans (not a planner).

Input set, upstream coefficients, and observed CLI files are the only dependencies.
Integrates rectangular jobs by prefix areas and uses a separate direct job ledger for
annual checks. Does not import the program or use its event times as truth.
"""
from pathlib import Path
import argparse, json, csv, bisect, hashlib
from decimal import Decimal as D,getcontext
from datetime import date,timedelta
from collections import defaultdict, Counter
getcontext().prec=60
UNIT=D(3600000)
EPS=D('1e-8')

def check(cond,msg):
    if not cond:raise ValueError(msg)
def rows(path):
    with path.open(encoding='utf-8-sig',newline='')as f:yield from csv.DictReader(f)
def doc(path):
    return json.loads(path.read_bytes(),parse_float=D)
def hashfile(path):
    with path.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def csvout(path,records):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8-sig',newline='')as f:
        w=csv.DictWriter(f,fieldnames=records[0],lineterminator='\n');w.writeheader();w.writerows(records)
def put(path,x):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf8',newline='\n')as f:
        json.dump(x,f,ensure_ascii=False,indent=2,default=str);f.write('\n')
def inputs(fixed):
    indexed=['step4/revision/registry/parameters.csv','step4/revision_2/results/m/templates.csv','step5/revision/registry/candidates.csv']
    gpu={(r['registry_id'],r['parameter']):D(r['value']) for r in rows(fixed/indexed[0]) if r['tier']=='B1' and r['business'] in ('SD','LoRA')}
    cpu={(r['params_id'],r['parameter']):D(r['value']) for r in rows(fixed/indexed[2]) if r['business']in('SD','LoRA') and r['model'] in ('C1','C3B300')}
    sd={int(r['start_s']):D(r['level_W4']) for r in rows(fixed/indexed[1]) if r['representative']=='N10742977'}
    return dict(gpu=gpu,cpu=cpu,sd=sd),{k:hashfile(fixed/k) for k in indexed}

def pieces(j,par):
    """Break each of these synthetic jobs at its own profile boundaries only."""
    check(j['scenario']['model']=='M0' and j['scenario']['Rp_W']==200,'T06 assumption changed')
    task,size=j['configuration'].split('-');n=int(size)
    tag=f'S01_{task}_{4*n}_'
    gpu=par['gpu'];cpu=par['cpu']
    c=cpu[f'candidate.C1.{task}.all','full_W']
    a=D(j['start_s']);b=D(j['end_s'])
    if j['gpu_mode']=='F':
        check(j['cpu_mode']=='C1','F scope');yield a,b,4*gpu[tag+'full','base_W'],c;return
    check(j['age_s']==0,'phase initialisation')
    if j['gpu_mode']=='blocks':
        check(j['representative']=='N10742977' and task=='SD' and n==2,'SD representative')
        for t in range(0,int(b-a),300):
            yield a+t,min(a+t+300,b),par['sd'][t],c
        return
    check(j['gpu_mode']=='S' and j['cpu_mode']=='C3B300' and task=='LoRA','entry scenario')
    h,d,e=[gpu[tag+'headless',k] for k in ('base_W','start_s','loss_Wh')]
    c0,c1=[cpu['candidate.C3B300.LoRA.all',k] for k in ('start300_W','body300_W')]
    check(0<d<300<b-a,'LoRA timing scope')
    yield a,a+d,4*h-14400*e/d,c0
    yield a+d,a+300,4*h,c0
    yield a+300,b,4*h,c1

class Area:
    """Vector integral of expected, mapped, bad, collateral, G, Cp, N."""
    def __init__(self,p,par):
        self.p=p;self.lo=D(p['start_s']);self.hi=D(p['end_s']);self.budget=D(p['budget_W'])
        check(p['reserve_W']==0 and p['utc_offset_min']==480,'calendar scope')
        self.n=len(p['inventory'])
        deploy=defaultdict(set);asset=defaultdict(set)
        for r in p['deployments']:
            ok=int(r['exclusive'] and r['state']=='active' and sorted(r['active'])==[0,1,2,3])
            signature=(D(r['start_s']),D(r['end_s']),r['host'],ok)
            deploy[r['job']].add(signature)
            asset[r['host']].add((D(r['start_s']),D(r['end_s']),r['job']))
        for seg in asset.values():
            v=sorted(seg)
            if any(a[1]>b[0] for a,b in zip(v,v[1:])):raise RuntimeError('overlap')
        changes=defaultdict(lambda: [D(0)]*7)
        def add(a,b,vec):
            for k,v in enumerate(vec):
                changes[a][k]+=v;changes[b][k]-=v
        self.solo=[]
        for j in p['jobs']:
            h=int(j['configuration'].split('-')[1]);mapping=deploy[j['job']]
            for a,b,g,c in pieces(j,par):
                cuts=sorted({a,b}|{s for m in mapping for s in m[:2] if a<s<b})
                self.solo.append((a,b,h,g,c))
                for left,right in zip(cuts,cuts[1:]):
                    states=[ok for f,t,_,ok in mapping if f<=left<t]
                    miss=h-len(states);bad=states.count(0)
                    full=h if sum(states)==h else 0
                    add(left,right,[h,miss,bad,h-miss-bad-full,full*g,full*c,full*(g+c+200)])
        self.cuts=sorted({self.lo,self.hi}|set(changes))
        self.area=[[D(0)]*7];self.level=[];val=[D(0)]*7
        for a,b in zip(self.cuts,self.cuts[1:]):
            val=[u+v for u,v in zip(val,changes[a])]
            self.level.append(val)
            self.area.append([v+(b-a)*x for v,x in zip(self.area[-1],val)])
    def at(self,x):
        if x==self.hi:return self.area[-1]
        i=bisect.bisect_right(self.cuts,x)-1
        return [u+v*(x-self.cuts[i]) for u,v in zip(self.area[i],self.level[i])]
    def outcome(self,a,b):
        dt=b-a
        expected,miss,bad,partial,g,c,n=[v-u for u,v in zip(self.at(a),self.at(b))]
        h=expected-miss-bad-partial;idle=self.n*dt-expected
        covered=expected==h
        return dict(expected_node_s=expected,known_node_s=h,scenario_node_s=h,missing_node_s=miss,
            unsupported_node_s=bad,partial_job_support_node_s=partial,
            outside_jobs_node_s=idle,unassigned_node_s=idle+miss,unknown_scenario_node_s=expected-h,
            unknown_inventory_node_s=self.n*dt-h,G_kWh=g/UNIT,Cp_kWh=c/UNIT,known_covered_kWh=(g+c)/UNIT,
            scenario_covered_kWh=n/UNIT,scenario_plan_kWh=n/UNIT if covered else None,
            scenario_inventory_kWh=n/UNIT if self.n*dt==h else None,
            known_avg_W=(g+c)/dt if covered else None,scenario_avg_W=n/dt if covered else None,
            within_budget=(n<=dt*self.budget if covered else None))
    def grids(self,scale):
        a,b=self.lo,self.hi
        if scale=='event':
            yield from zip(self.cuts,self.cuts[1:]);return
        if scale.endswith('_tail'):
            width=900 if scale=='q15_tail' else 3600
            for k in range(int(a//width)*width,int(b)+1,width):
                start,end=max(a,D(k)),min(b,D(k+width))
                if 0<end-start<width:yield start,end
            return
        if scale in ('month','year'):
            base=date.fromisoformat(self.p['midnight_date'])
            cuts=[a]
            for k in range(1,int(b//86400)+1):
                dt=base+timedelta(days=k)
                if dt.day==1 and (scale=='month' or dt.month==1) and a<k*86400<b:cuts.append(D(k*86400))
            cuts.append(b);yield from zip(cuts,cuts[1:]);return
        width=900 if scale=='q15' else 86400 if scale=='day' else 3600
        stride=900 if scale=='rolling' else width
        for k in range(int(a//stride)*stride,int(b)+1,stride):
            if a<=k and k+width<=b:yield D(k),D(k+width)
            elif scale=='day' and k<b:yield max(D(k),a),min(D(k+width),b)
    def summary(self):
        z=self.outcome(self.lo,self.hi)
        z.update(inventory_node_s=self.n*(self.hi-self.lo),card_hours=z['known_node_s']/900)
        complete=z['unknown_scenario_node_s']==0
        for scale in ['event','q15','hour','rolling']:
            vals=[(self.outcome(a,b),b-a) for a,b in self.grids(scale)]
            z['n_'+scale]=len(vals)
            for label in ['known','scenario']:
                p=[v[label+'_avg_W']for v,_ in vals if v[label+'_avg_W']is not None]
                z[label+'_'+scale+'_peak_W']=max(p) if complete and p else None
            over=[dt for v,dt in vals if v['within_budget'] is False]
            z[scale+'_excess_windows']=len(over) if complete else None
            if scale!='rolling':z[scale+'_excess_s']=sum(over) if complete else None
        return z
def oracle(src,fixed):
    par,manifest=inputs(fixed);cases={};totals=[]
    for q in sorted(src.glob('*.json')):
        case=q.stem
        try:calc=Area(doc(q),par)
        except RuntimeError as e:
            check(case=='mixed_conflict' and str(e)=='overlap',case)
            continue
        cases[case]=calc;z=calc.summary();totals.append(dict(case_id=case,**z))
    check(len(cases)==20,'scope')
    return cases,totals,manifest

def independent_year(case,calc,output):
    """No timeline from engine. Aggregate each input job once, using constant power."""
    t=D(31622400 if case.endswith('2028') else 31536000)
    check(calc.lo==0 and calc.hi==t and len(calc.solo)==len(calc.p['jobs']),case)
    node=sum((b-a)*n for a,b,n,g,c in calc.solo)
    energy=sum((b-a)*n*(g+c) for a,b,n,g,c in calc.solo)/UNIT
    ac=energy+200*node/UNIT
    full=calc.n*t
    for scale in ['event','q15','hour','day','month','year']:
        acc=defaultdict(D);count=0;uncovered=0
        for row in rows(output/(scale+'.csv')):
            count+=1
            for k in ['expected_node_s','unassigned_node_s','known_node_s','scenario_node_s',
                      'unknown_inventory_node_s','known_covered_kWh','scenario_plan_kWh']:
                if row[k]:acc[k]+=D(row[k])
            if not row['scenario_inventory_kWh']:uncovered+=1
        if scale!='event':
            expected={'q15':int(t/900),'hour':int(t/3600),'day':int(t/86400),'month':12,'year':1}
            check(count==expected[scale],(case,scale,count))
        check(acc['known_node_s']==acc['expected_node_s']==acc['scenario_node_s']==node,(case,scale,acc))
        check(acc['unknown_inventory_node_s']==acc['unassigned_node_s']==full-node,(case,scale,acc))
        check(abs(acc['known_covered_kWh']-energy)<EPS and abs(acc['scenario_plan_kWh']-ac)<EPS,(case,scale,acc))
        check(uncovered==(0 if full==node else count),(case,scale,'inventory support'))
        yield dict(case_id=case,scale=scale,count=count,inventory_node_s=full,**acc,direct_job_K_kWh=energy,
            direct_job_N_kWh=ac,delta_K_kWh=acc['known_covered_kWh']-energy,delta_N_kWh=acc['scenario_plan_kWh']-ac,
            inventory_kWh=ac if full==node else None,unknown_inventory_rows=uncovered,status='PASS')

def verify(outputs,cases,totals):
    met=[];annual=[]
    for case,calc in cases.items():
        d=outputs/case
        rec=doc(outputs/(case+'.reply.json'));w=rec['summary'];z=next(t for t in totals if t['case_id']==case)
        check(rec['status']==('scenario' if z['unknown_scenario_node_s']==0 else 'partial'),(case,rec['status']))
        keys=['known_node_s','scenario_node_s','expected_node_s','missing_node_s','unsupported_node_s',
              'partial_job_support_node_s','unknown_scenario_node_s','unknown_inventory_node_s',
              'inventory_node_s','outside_jobs_node_s','unassigned_node_s',
              'known_covered_kWh','scenario_plan_kWh','scenario_inventory_kWh']
        for unit in ('event','q15','hour','rolling'):
            keys.extend(['known_'+unit+'_peak_W','scenario_'+unit+'_peak_W','n_'+unit])
            if z['unknown_scenario_node_s']==0 and z['n_'+unit]>0:
                keys.append(unit+'_excess_windows')
                if unit!='rolling':keys.append(unit+'_excess_s')
                check(w['within_'+unit] is (z[unit+'_excess_windows']==0),(case,unit,'budget'))
        for name in keys:
            v=z[name];key=name.replace('_event_peak','_peak')
            check((w[key]is None if v is None else w[key]is not None and abs(D(w[key])-v)<=EPS),(case,key,w[key],v))
        if case.startswith('newyear_') and case!='newyear_base':
            incoming=[r for r in rows(d/'hosts.csv') if r['host']=='h5']
            age=260 if case.endswith('gap') else 160
            check(min(D(r['age_s']) for r in incoming)==age,(case,'handover'))
            check(all(D(r['start_s'])-calc.lo==D(r['age_s']) for r in incoming),(case,'age continuity'))
        if case.endswith(('2028','2027')):
            annual.extend(independent_year(case,calc,d))
        for scale in ['event','q15','hour','rolling','day','month','year','q15_tail','hour_tail']:
            grids=iter(calc.grids(scale));last=calc.lo;nv=0;errors=Counter();high=D(0);tested=0
            for r in rows(d/(scale+'.csv')):
                a,b=D(r['start_s']),D(r['end_s'])
                if scale!='event':
                    check((a,b)==next(grids,None),(case,scale,nv,a,b))
                else:
                    check(a==last and b>a,(case,a,b,last));last=b
                    check(calc.cuts[bisect.bisect_right(calc.cuts,a)]>=b,(case,'merged event',a,b))
                check(D(r['width_s'])==b-a,(a,b,r['width_s']))
                row=calc.outcome(a,b)
                for k,v in row.items():
                    if k not in r:raise ValueError('Missing field '+k)
                    val=r[k]
                    if k=='within_budget':
                        if v is not None and row['expected_node_s']:
                            check(val.lower()==str(v).lower(),(case,scale,a,k,val,v))
                        elif v is None:check(val.lower()!='true',(case,scale,k,val))
                        continue
                    if v is None:
                        check(not val,(case,scale,a,k,val,v));continue
                    if not row['known_node_s'] and k in ('G_kWh','Cp_kWh','known_covered_kWh','scenario_covered_kWh'):
                        check(not val,(case,scale,a,k,val,'zero support'))
                        continue
                    check(val!='',(case,scale,a,k,val,v))
                    e=abs(D(val)-v)
                    check(e<=EPS,(case,scale,a,k,val,v))
                    tested+=1
                    if e:errors[k]+=1
                    high=max(high,e)
                nv+=1
            if scale=='event':
                check(last==calc.hi,(case,last))
            else:
                check(next(grids,None)is None,(case,scale,'truncated'))
            met.append(dict(case_id=case,scale=scale,rows=nv,compared_values=tested,
                            max_absolute_numeric_delta=high,status='PASS'))
    check(doc(outputs/'mixed_conflict.reply.json')['status']=='reject','collision')
    return met,annual

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--fixed',type=Path,required=True,help='Path ending in fixed/Training')
    cli.add_argument('--examples',type=Path,required=True);cli.add_argument('--runs',type=Path)
    cli.add_argument('--out',type=Path,required=True)
    arg=cli.parse_args();dest=arg.out.resolve()
    check(not dest.is_relative_to(arg.fixed.resolve()),'keep inputs read only')
    dest.mkdir(parents=True)
    cases,totals,sources=oracle(arg.examples,arg.fixed)
    csvout(dest/'cal_reference.csv',totals)
    print('Analytical controls',len(cases),'and one rejected collision',flush=True)
    if arg.runs:
        met,annual=verify(arg.runs,cases,totals)
        csvout(dest/'cal_verify.csv',met)
        csvout(dest/'cal_year_check.csv',annual)
        put(dest/'cal_independent.json',dict(sources=sources,cases=21,compare_rows=sum(r['rows']for r in met),
            compared_numeric_values=sum(r['compared_values'] for r in met),max_abs_delta=max(r['max_absolute_numeric_delta']for r in met),
            annual_reconciliations=len(annual),status='PASS'))
        print('Crosscheck passed',len(met),len(annual))
if __name__=='__main__':main()
