"""Independent streaming power/energy integration of freshly sealed complete tracks.
The code does not import the predictor. All powers are kW, energies kWh and intervals [start,end).
"""
import csv, math, gzip, json
from datetime import datetime, timedelta
from itertools import zip_longest

POWER=('infer_gpu train_gpu bare cpu_split residual_split direct whole server shared it cooling aux loss center '
       'infer_pre train_pre infer_model train_cpu train_residual infer_cpu infer_residual').split()
COUNTERS=('duration_s active_node_s active_gpu_s unused_gpu_s inference_gpu_s whole_gpu_s train_capped_s infer_capped_s '
          'standby_s idle_s off_s center_valid_s valid_s unmet_s out_band_s DX_s FC_s switches shortfall_kWh heat_deficit_kWh '
          'server_valid_s shared_valid_s it_valid_s cooling_valid_s aux_valid_s loss_valid_s').split()
ENERGY=[k+'_kWh' for k in POWER]
TOTAL=ENERGY+COUNTERS
RATIOS={'load_factor','pue'}
EXACT={'quarters','hours','peak_15m_ties','duration_s','switches'}|{x for x in COUNTERS if x.endswith('_s')}

def demand(cond,msg):
    if not cond:
        raise ValueError(msg)

class Errors:
    def __init__(self):
        self.count=0; self.maxima={}; self.first=None
    def compare(self,field,x,y,place):
        self.count+=1
        if isinstance(y,bool) or isinstance(y,str) or y is None:
            if type(x) is not type(y) or x!=y:
                self.note(field,x,y,place,None)
            return
        x=float(x);y=float(y)
        demand(math.isfinite(x) and math.isfinite(y),f'non-finite {field} {place}')
        diff=abs(x-y)
        if diff>self.maxima.get(field,-1):
            self.maxima[field]=diff
        tol=0 if field in EXACT else 1e-10 if field in RATIOS else max(1e-6,1e-9*abs(y))
        if diff>tol:
            self.note(field,x,y,place,tol)
    def note(self,field,x,y,place,tol):
        if self.first is None:
            self.first={'period':place,'field':field,'observed':x,'expected':y,'limit':tol}
    def result(self):
        return {'count':self.count,'max_abs':self.maxima,'first_difference':self.first,'status':'FAIL' if self.first else 'PASS'}

def csvrows(path):
    with (gzip.open(path,'rt',encoding='utf-8-sig',newline='') if path.suffix=='.gz' else
          path.open(encoding='utf-8-sig',newline='')) as f:
        rows=csv.DictReader(f)
        demand(rows.fieldnames and len(set(rows.fieldnames))==len(rows.fieldnames),f'duplicate column {path.name}')
        for row in rows:
            demand(None not in row and None not in row.values(),f'malformed row {path.name}')
            yield row

def integrate(d,s,site,final):
    start=datetime.fromisoformat(s['start']); end=datetime.fromisoformat(s['end'])
    demand((end-start).total_seconds()==s['duration_s']==3600*s['hours']==900*s['quarters'],'duration')
    eta1,eta2=site['eta_IT'],site['eta_nonIT']
    errs=Errors(); summary_err=Errors()
    t=start
    qt=[]; when=[]; thermal=None; event_count=0; first_dx=first_switch=first_shortfall=None
    balances=[0.]*6
    # Accumulate each complete quarter first. The frozen event scheduler always cuts at quarter boundaries.
    qcursor=0; acc=[0.]*len(TOTAL); nq=len(ENERGY)
    event_iter=csvrows(d/'segments.csv.gz')
    for row in event_iter:
        event_count+=1
        stamp=t.isoformat()
        dt=int(row['duration_s'])
        demand(dt>0 and stamp==row['start'] and qcursor+dt<=900, f'gap, overlap, or uncropped quarter {stamp}')
        t+=timedelta(seconds=dt)
        demand(row['end']==t.isoformat() and float(row['center_valid_s'])==dt and not row['missing'], f'incomplete {stamp}')
        p=[float(row[k+'_kW']) for k in POWER]
        demand(all(x>=0 and math.isfinite(x) for x in p), f'invalid power {stamp}')
        server,shared,it,cool,aux,loss,center=p[7:14]
        residuals=(abs(math.fsum(p[:7])-server),abs(server+shared-it),abs(it/eta1+(cool+aux)/eta2-center),
                   abs(center-it-cool-aux-loss),abs(p[17]+p[19]-p[3]),abs(p[18]+p[20]-p[4]))
        if max(residuals)>1e-6:
            errs.compare('balance_kW',max(residuals),0,stamp)
        balances=list(map(max,balances,residuals))
        if thermal is not None:
            demand(thermal==row['thermal_before'],f'noncontiguous thermal state {stamp}')
        thermal=row['thermal_after']
        if row['mode_end']=='DX' and first_dx is None: first_dx=stamp
        if float(row['switches'])>0 and first_switch is None: first_switch=stamp
        if float(row['unmet_s'])>0 and first_shortfall is None: first_shortfall=stamp
        for j,x in enumerate(p):
            acc[j]+=x*dt/3600
        for j,key in enumerate(COUNTERS,nq):
            acc[j]+=float(row[key])
        qcursor+=dt
        if qcursor==900:
            qt.append(acc)
            when.append((t-timedelta(seconds=900)).isoformat())
            qcursor=0; acc=[0.]*len(TOTAL)
    demand(not qcursor and t==end and len(qt)==s['quarters'],'missing quarter')
    demand(json.loads(thermal)==final['thermal'] and final['thermal']['start']==s['end'],'terminal thermal state')
    demand(event_count==sum(p['events'] for p in final['parts']),'event count')
    def rollup(lo,hi):
        if hi==lo+1:
            return qt[lo]
        return [math.fsum(col) for col in zip(*qt[lo:hi])]
    # Verify chronological grouping, all energy components and coverage counters at four resolutions.
    counts={}
    for unit,n in [('quarter',16),('hour',13),('day',10),('month',7)]:
        i=0; g=0
        for r in csvrows(d/(unit+'.csv')):
            demand(i<len(qt) and r['start']==when[i], f'{unit} start {i}')
            j=i+1
            while j<len(qt) and when[j][:n]==when[i][:n]:
                j+=1
            demand(r['end']==(when[j] if j<len(qt) else s['end']),f'{unit} end {i}')
            group=rollup(i,j); tag=unit+'/'+r['start']
            for field,expected in zip(TOTAL,group):
                errs.compare(field,r[field],expected,tag)
            i=j;g+=1
        demand(i==len(qt),f'incomplete {unit}')
        counts[unit]=g
    vals=dict(zip(TOTAL,rollup(0,len(qt))))
    qcenter=[4*q[13] for q in qt]; peak=max(qcenter)
    vals.update(quarters=len(qt),hours=len(qt)//4,peak_15m_kW=peak,peak_15m_at=when[qcenter.index(peak)],
                peak_15m_ties=qcenter.count(peak),mean_kW=vals['center_kWh']/s['hours'],
                load_factor=vals['center_kWh']/s['hours']/peak,pue=vals['center_kWh']/vals['it_kWh'],
                cooling_satisfied=vals['unmet_s']==0,within_band=vals['out_band_s']==0,
                energy_complete=True,thermal_complete=True,formal=False)
    for k,v in vals.items():
        summary_err.compare(k,s[k],v,'summary')
    return {'status':'PASS' if not (errs.first or summary_err.first) else 'FAIL','events':event_count,
            'tables':counts,'table_errors':errs.result(),'summary_errors':summary_err.result(),
            'max_balance_kW':dict(zip(['server','it','center','loss','cpu','residual'],balances)),
            'thermal_chain':'verified','final_thermal_checksum':final['thermal']['checksum'],
            'first_dx':first_dx,'first_switch':first_switch,'first_shortfall':first_shortfall,
            'independent':vals,'eta_IT':eta1,'eta_nonIT':eta2}

