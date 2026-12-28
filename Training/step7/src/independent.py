"""No dependencies on the models or scoring routines. Independent, archived relative time."""
import argparse,csv,json,hashlib,struct,collections
from decimal import Decimal as D,getcontext
from pathlib import Path
getcontext().prec=55
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def csvread(p):
    with p.open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def write(p,d):
    with p.open('x',encoding='utf-8-sig',newline='')as f:
        w=csv.DictWriter(f,list(d[0]),lineterminator='\n');w.writeheader();w.writerows(d)
def hist(t,a,out):
    basis=a/'independent_folds.csv'
    m=t/'step4/revision_2/results/m'
    assert {f.name:digest(f) for f in [basis,m/'profiles.csv',m/'templates.csv']}==json.loads((a/'independent_lock.json').read_bytes())
    params={r['run_id']:r for r in csvread(basis)}
    profile={r['representative']:r for r in csvread(m/'profiles.csv')}
    power={(v['representative'],int(v['start_s'])):D(v['level_W4'])for v in csvread(m/'templates.csv')}
    # Establish keys from original archive. No lookup using step7 output.
    P={(r['target_key'],r['requested_method']):r for r in csvread(t/'step4/results/predictions.csv')
       if r['protocol']=='prior' and r['tier']=='B1' and r['eligible']=='1' and r['requested_method']in ('F','H','S')
       and r['target_key'] in params and params[r['target_key']]['business']=='LoRA'}
    wk={r['windows_key']:(j,b) for (j,b),r in P.items()}
    gpu={}
    for r in csvread(t/'step4/results/windows.csv'):
        if r['prediction_id']not in wk or r['domain']!='node4_mean' or r['clock']!='relative' or 'primary'not in r['slice'].split('|'):continue
        if r['tail']!='0' or r['eligible']!='1' or D(r['origin_s'])!=0 or D(r['scale_s'])!=900:continue
        j,b=wk[r['prediction_id']];assert r['target_key']==j
        gpu[j,int(r['start_s']),b]=(r['predicted_W'],r['actual_W'],r['valid_s'],r['min_minute_s'])
    for r in csvread(t/'step4/revision_2/results/paired_windows.csv'):
        if r['protocol']=='prior' and r['eligible']=='1' and D(r['origin_s'])==0:
            gpu[r['run_id'],int(r['start_s']),{'constant':'F'}.get(r['method'],r['method'])]=(r['corrected_pred_W4'],r['actual_W4'],r['valid_s'],r['min_minute_s'])
    cpu={(r['run_id'],int(r['start_s']),r['policy']):r for r in csvread(t/'step5/revision/results/windows.csv') if
         r['scheme']=='prior' and r['branch']=='direct' and r['view']=='native' and r['policy']in ('C1','C3B300')}
    ms=collections.defaultdict(list)
    for i in csvread(t/'step5/results/meter/masks.csv'):
        if i['mask']=='joint':ms[i['run_id']].append((int(i['start_us']),int(i['end_us'])))
    obs={};support={}
    for v in csvread(t/'step6/exp_2/audit/quarter.csv'):
        j=v['run_id'];s=int(v['start_us']);e=s+int(v['nominal_us'])
        parts=sorted((max(l,s),min(u,e)) for l,u in ms[j] if l<e and u>s)
        assert hashlib.sha256(b''.join(struct.pack('<qq',l,u)for l,u in parts)).hexdigest()==v['mask_sha256']
        assert sum(u-l for l,u in parts)==int(v['GC_proxy_us'])
        if v['status']=='candidate':obs[j,s//1000000]=v;support[j,s//1000000]=parts
    keys=set(obs)&{(j,k) for j,k,b in gpu if b=='F'}&{(j,k) for j,k,b in cpu if b=='C1'}
    audit=[];tol=D('1e-7')
    for j,k in sorted(keys):
        p=params[j];v=obs[j,k];micros=int(v['GC_proxy_us']);lora=p['business']=='LoRA'
        seg=support[j,k];oldg=D(v['G_W_per_node']);oldc=D(v['C_proxy_W_per_node'])
        def duration(left,right):
            return sum(max(0,min(y,right*1000000)-max(x,left*1000000)) for x,y in seg)
        assert min(duration(t,t+60) for t in range(k,k+900,60))>=57_000_000
        assert micros>=855_000_000
        for branch in (['F+C1','H+C1','S+C1','S+C3B300'] if lora else ['F+C1','matched+C1','blocks+C1']):
            b,c=branch.split('+')
            gp,go,valid,minute=gpu[j,k,b];cp=cpu[j,k,c]
            assert cp['support_sha256']==v['mask_sha256'] and int(cp['valid_us'])==micros==round(D(valid)*10**6)
            assert D(minute)>=57 and abs(oldg-D(go))<=tol and abs(oldc-D(cp['observed_W']))<=tol
            h=duration(0,300)
            cw=D(p['C1'])if c=='C1'else (h*D(p['head'])+(micros-h)*D(p['body']))/micros
            if b=='F':gw=D(p['F_W4'])
            elif lora:
                d=D(p['d_s']);head=duration(0,d)if b=='S' else 0
                gw=D(p['H_W4'])-D(3600)*D(p['deficit_Wh4'])*head/d/micros
            else:
                rep=p['representative'];prof=profile[rep];limit=int(prof['complete_s'])
                gs=D(0)
                for step in range(k,k+900,300):
                    if step>=limit:w=D(prof['fallback_W4'])
                    elif not step or b=='blocks':w=power[rep,step]
                    else:w=D(prof['plateau_W4'])
                    gs+=duration(step,step+300)*w
                gw=gs/micros
            audit.append(dict(run_id=j,configuration=p['business']+'-%02d'%int(p['nodes']),state=v['state'],start_s=k,branch=branch,
                      valid_us=micros,predicted_G_W=gw,predicted_Cp_W=cw,observed_G_W=oldg,observed_Cp_W=oldc,
                      delta_G_archive_W=gw-D(gp),delta_Cp_archive_W=cw-D(cp['predicted_W']),
                      K_error_W=gw+cw-oldg-oldc,nodes=p['nodes']))
    write(out/'independent_windows.csv',audit)
    print('Independent rebuilt',len(keys),len(audit),'max W',max(abs(r['delta_G_archive_W']) for r in audit),max(abs(r['delta_Cp_archive_W']) for r in audit))
    assert all(abs(r['delta_G_archive_W'])<=tol and abs(r['delta_Cp_archive_W'])<=tol for r in audit)
    summary=[]
    for branch in sorted(set(r['branch']for r in audit)):
        for cohort in ('all','completed','cancelled'):
            for cfg in ['ALL','LoRA','SD']+sorted({r['configuration']for r in audit}):
                for sec in (900,3600):
                    groups=collections.defaultdict(list)
                    for r in audit:
                        if r['branch']!=branch or (cohort!='all' and r['state'].lower()!=cohort):continue
                        if cfg!='ALL'and not r['configuration'].startswith(cfg):continue
                        groups[r['run_id'],r['start_s']//sec].append(r)
                    per=collections.defaultdict(list)
                    for (j,tick),rr in groups.items():
                        if len(rr)*900!=sec:continue
                        wt=sum(v['valid_us']for v in rr)
                        err=sum(v['K_error_W']*v['valid_us']for v in rr)/wt
                        per[j].append((wt,err,int(rr[0]['nodes'])))
                    if not per:continue
                    def avg(fun):return sum(sum(w*fun(e,m) for w,e,m in z)/sum(w for w,e,m in z)for z in per.values())/len(per)
                    summary.append(dict(cohort=cohort,configuration=cfg,branch=branch,scale_s=sec,jobs=len(per),windows=sum(map(len,per.values())),
                         valid_s=D(sum(w for z in per.values()for w,e,m in z))/10**6,mae_node_W=avg(lambda e,m:abs(e)),
                         bias_node_W=avg(lambda e,m:e),mae_group_kW=avg(lambda e,m:abs(e)*m/1000),
                         group_signed_kWh=sum(w*e*m for z in per.values() for w,e,m in z)/D('3.6e12'),
                         sum_abs_window_kWh=sum(w*abs(e)*m for z in per.values()for w,e,m in z)/D('3.6e12')))
    write(out/'independent_scores.csv',summary)
    for r in summary:
        if r['configuration']=='ALL'and r['scale_s']==900 and r['cohort']=='completed':
            print(r['branch'],r['jobs'],r['windows'],round(r['mae_node_W'],4),round(r['group_signed_kWh'],4))
if __name__=='__main__':
    q=argparse.ArgumentParser()
    for arg in ['training','audit','out']:q.add_argument('--'+arg,type=Path,required=True)
    a=q.parse_args();a.out.mkdir(parents=True);hist(a.training,a.audit,a.out)
