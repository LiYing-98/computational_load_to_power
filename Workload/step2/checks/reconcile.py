"""Re-read frozen disk records. No generator import or use of expectations for generation."""
from collections import defaultdict,Counter
from datetime import datetime,timedelta
from decimal import Decimal as D, getcontext
from pathlib import Path
import csv, json, sys, math, statistics
from bisect import insort
import hashlib
from .physical import validate
getcontext().prec=56

def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f:yield from csv.DictReader(f,strict=True)
def obj(p):return json.loads(p.read_text('utf-8-sig'),parse_float=D)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def record(file,items):
    with file.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(items[0]),lineterminator='\n'); w.writeheader();w.writerows(items)
class Evidence:
    def __init__(self):self.rows=[]
    def num(self,key,expected,actual,unit,path,tol=0,position=''):
        delta=abs(D(str(expected))-D(str(actual)))
        self.rows.append(dict(item=key,expected=expected,actual=actual,unit=unit,absolute_error=delta,limit=tol,
            status='通过' if delta<=D(str(tol)) else '失败',position=position,evidence=str(path)))
    def yes(self,key,test,path,where=''):self.num(key,1,int(bool(test)),'布尔',path,position=where)
    def finish(self,f):
        record(f,self.rows)
        bad=[r['item'] for r in self.rows if r['status']!='通过']
        if bad:raise AssertionError(bad[:8])
        return len(self.rows)

def training_check(root,audit,c,report,meta,raw,ck,physical):
    tr=root/'training';v=report['training']
    inv=[r for r in read(root/'inventory.csv') if r['pool']=='training']
    cap=len(inv); per=int(inv[0]['installed_gpus']) if inv else c['synthetic_layout']['installed_gpus_per_host']
    hours=int(meta['hours']);length=hours*3600
    t=c['training']
    target=D(str(t['target_fraction']))*length*cap if 'target_fraction' in t else D(str(t['target_node_hours']))*3600
    ck.num('目标台秒',target,v['target_node_s'],'台秒','training/summary.json')
    hsrc={r['library_index']:r for r in read(raw)}
    work=defaultdict(int); waits=[]; reasons=Counter()
    places={r['host_id']:i for i,r in enumerate(inv)}
    start=t['offsets_in_target_year_lengths'][0]*length
    free=[start]*cap
    cursor=start; previous=None;seen=set();active=set();n_src=n_fifo=0
    over=unstarted=wait_on_free=0
    special=t['initial_state_at_first_period']!='empty'
    published={r['job_id']:r for r in read(root/'business/training_jobs.csv')}
    weekly=defaultdict(int)
    def demand_row(r):
        job=r['job_id']
        assert job not in seen,job
        seen.add(job)
        return job,int(r['submit']),int(r['gpu_num']),int(r['runtime_s'])
    for r in read(tr/'ledger.csv'):
        job,submit,g,d=demand_row(r)
        n=(g+per-1)//per
        assert int(r['needed_hosts'])==n and d>0 and g>0,job
        if r['library_index'] and submit>=start:
            s=hsrc[r['library_index']]
            assert int(s['gpu_num'])==g and int(s['duration'])==d and s['job_id']==r['source_job_id'] and s['state']==r['state'],job
            n_src+=1
        if 0<=submit<length:
            work['submitted_node_s']+=n*d;work['submitted_gpu_s']+=g*d
            work['retained']+=1
        if n>cap:
            assert r['status']=='rejected' and not r['start'] and not r['end'],job
            if 0<=submit<length:
                work['rejected_node_s']+=n*d;work['rejected_gpu_s']+=g*d;work['rejected_jobs']+=1
            continue
        assert r['status']=='accepted',job
        a,b=int(r['start']),int(r['end'])
        assert b-a==d and a>=submit and int(r['wait_s'])==a-submit,job
        if not special:
            # Independent FIFO calculation: the nth order statistic of server release times.
            pair=(submit,int(r['draw_no']))
            assert previous is None or previous<=pair,job
            previous=pair
            feasible=max(cursor,submit)
            expected=max(feasible,free[n-1])
            assert expected==a,job
            if submit>=0 and a>feasible and free[0]<=feasible:wait_on_free+=1
            del free[:n]
            for _ in range(n):insort(free,b)
            cursor=a;n_fifo+=1
        if 0<=submit<length:
            waits.append(a-submit);over+=int(a-submit>86400);unstarted+=int(a>=length)
            weekly[(submit//3600)//168]+=1
        if a<length and b>0:
            active.add(job)
            x=published[job];zero=datetime.fromisoformat(meta['start'])
            assert all(int((datetime.fromisoformat(x[k])-zero).total_seconds())==q for k,q in [('submit',submit),('start',a),('end',b)]),job
            assert int(x['allocated_gpus'])==g and int(x['sampled_duration_s'])==d,job
        for tag,t0 in [('start_left',0),('end_left',length)]:
            if submit<t0<b:
                rem=b-max(a,t0)
                work[tag+'_node_s']+=n*rem;work[tag+'_gpu_s']+=g*rem
        sec=max(0,min(b,length)-max(0,a))
        work['executed_node_s']+=sec*n;work['executed_gpu_s']+=sec*g
    ck.yes('实交作业ID恰为时域交集',active==set(published),'business/training_jobs.csv')
    ck.num('逐作业源行核对',len(seen) if not special else n_src,n_src,'条','training/ledger.csv')
    if not special:ck.num('最早释放时刻独立重排',len(seen)-sum(1 for r in read(tr/'ledger.csv') if r['status']=='rejected'),n_fifo,'条','training/ledger.csv')
    for tag in ['retained','rejected_jobs']:
        ck.num(tag,work[tag],v[tag],'条','training/ledger.csv')
    for u in ('node_s','gpu_s'):
        for k in ['start_left','submitted','rejected','executed','end_left']:
            key=k+'_'+u;ck.num(key,work[key],v[key],u,'training/ledger.csv')
        ck.num(u+' 全年守恒',work['start_left_'+u]+work['submitted_'+u],work['rejected_'+u]+work['executed_'+u]+work['end_left_'+u],u,'training/ledger.csv')
        ck.num(u+' 物理交叠',work['executed_'+u],physical['executed_'+u],u,'business/training_slots.csv')
    ck.num('等待大于零',sum(w>0 for w in waits),v['positive_wait_count'],'条','training/ledger.csv')
    ck.num('超过一天',over,v['over_24h_count'],'条','training/ledger.csv')
    ck.num('年末未启',unstarted,v['unstarted_year_end'],'条','training/ledger.csv')
    if waits:
        waits.sort(); lo,res=divmod((len(waits)-1)*95,100)
        for name,val in [('mean',D(sum(waits))/len(waits)),('median',statistics.median(waits)),('p95',D(waits[lo])+D(res)*(waits[min(lo+1,len(waits)-1)]-waits[lo])/100)]:
            ck.num('等待 '+name,val,v['wait_'+name+'_s'],'s','training/ledger.csv','1e-7')
    else:ck.yes('无新增接纳作业等待留空',v['wait_mean_s'] is None,'training/summary.json')
    hourly=list(read(tr/'hourly.csv'));p=list(read(audit/'physical_hourly.csv'))
    ck.num('物理逐时行数',hours,len(p),'h','physical_hourly.csv')
    for k in ['active_node_s','active_gpu_s']:
        diff=[i for i,(r,x) in enumerate(zip(hourly,p,strict=True)) if int(x['hour_index'])!=i or int(r[k])!=int(x[k])]
        ck.num('独立逐时交叠差异 '+k,0,len(diff),'h','physical_hourly.csv',position=diff[0] if diff else '')
    return dict(source_rows=n_src,independent_fifo_jobs=n_fifo,head_waiting_with_free_hosts=wait_on_free,positive_wait=sum(w>0 for w in waits))
def infer_check(root,c,meta,rep,source,ck):
    from fractions import Fraction as F
    from numpy.random import Generator,PCG64
    original=defaultdict(dict)
    for r in read(source):
        original[int(r['source_week_start_day'])][int(r['week_hour_index'])]=int(r['conversation_arrivals'])
    peaks={k:max(v.values()) for k,v in original.items()}
    cfg=c['inference'];clock=datetime.fromisoformat(meta['start']); cut=clock.weekday()*24
    rng=Generator(PCG64(cfg['inference_seed']))
    loads=iter(read(root/'business/inference_load.csv'))
    merged=list(read(root/'hourly.csv'))
    assert len(merged)==meta['hours']
    for g in cfg['groups']:
        gid=g['group_id'];n=g['instances'];Dmax=g['batch_deadline_hours']
        path=root/'inference'/gid
        s=rep['inference'][gid];src='inference/'+gid+'/hourly.csv'
        picks=[sorted(original)[j] for j in rng.integers(0,len(original),size=(cut+meta['hours']+167)//168)]
        assert [int(r['source_week_start_day']) for r in read(path/'week_draws.csv')]==picks
        first=g['initial_batch_cohorts']
        pre={};history=defaultdict(F)
        for row in first:
            j=int((datetime.fromisoformat(row['arrival'])-clock).total_seconds()//3600)
            history[j]+=F(row.get('remaining_exact',row['remaining_instance_h']))
        initial=sum(history.values(),F(0))
        a=F(g['beta'])*n
        backlog=initial;out=F(0);expired=F(0);online=F(0);excess=F(0);total=F(0);served=F(0)
        max_err=D(0);stats=Counter();maxq=F(0);wait=F(0);maxwait=0
        rows=list(read(path/'hourly.csv'))
        assert len(rows)==meta['hours']
        for i,r in enumerate(rows):
            t=clock+timedelta(hours=i)
            j,w=divmod(i+cut,168);d=picks[j];v=original[d][w]
            assert (int(r['hour_index']),int(r['source_week_start_day']),int(r['week_hour_index']),int(r['conversation_arrivals']),int(r['week_peak']))==(i,d,w,v,peaks[d])
            x=F(v,peaks[d])*F(g['alpha'])*F(cfg['month_factors'][t.month-1]) if peaks[d] else F(0)
            assert x==F(r['rho_online_exact'])
            live=min(x,F(1));online+=x;excess+=(x-live)*n
            # Independent cumulative FIFO frontier. Remaining work must be the latest arrivals.
            due=sum((amt for j,amt in history.items() if j<=i-Dmax),F(0))+max(0,i-Dmax+1)*a
            exp=max(F(0),due-out)
            y=min(backlog+a-exp,max(F(0),(1-F(g['reserve_fraction'])-live)*n))
            new=backlog+a-exp-y
            assert (backlog,y,exp,new)==tuple(F(r[f]) for f in ['queue_start_exact','batch_served_exact','batch_expired_exact','queue_end_exact']),(gid,i)
            out+=exp+y;served+=y;expired+=exp;backlog=new; maxq=max(maxq,new)
            z=live+y/n;total+=z
            for col,val in [('rho_online_demand',x),('online_arrivals',x*n),('online_served',live*n),('online_unserved',(x-live)*n),('batch_arrivals',a),('batch_served',y),('queue_end',new),('batch_expired',exp)]:
                max_err=max(max_err,abs(D(r[col])-D(val.numerator)/val.denominator))
                if gid+'_'+col in merged[i]: assert merged[i][gid+'_'+col]==r[col]
            off=next(loads)
            assert off['group_id']==gid and off['start']==t.isoformat() and int(off['duration_s'])==3600
            for col,val in zip(('rho_online_exec','rho_batch_exec','rho_exec'),(live,y/n,z)):
                assert off[col]==r[col]==merged[i][gid+'_'+col]
                max_err=max(max_err,abs(D(off[col])-D(val.numerator)/val.denominator))
            for k,value in [('zero_demand_hours',x==0),('low_demand_hours',0<x<F(1,10)),('zero_exec_hours',z==0),('low_exec_hours',0<z<F(1,10)),('full_hours',z==1),('backlog_hours',new>0)]:
                stats[k]+=int(value)
        ck.num(gid+' online、queue、JP列最大绝对误差',0,max_err,'比例或实例小时',src,'1e-12')
        for k,val in stats.items():ck.num(gid+' '+k,val,s[k],'h',src)
        for k,v in [('online_mean',online/len(rows)),('exec_mean',total/len(rows)),('opening_instance_h',initial),('batch_arrivals_instance_h',a*len(rows)),('expired_instance_h',expired),('batch_executed_instance_h',served),('year_end_pending_instance_h',backlog),('max_queue_instance_h',maxq),('online_unserved_instance_h',excess)]:
            ratio=k.endswith('mean')
            ck.num(gid+' '+k,D(v.numerator)/v.denominator,s[k],'比例' if ratio else '实例小时',src,'1e-12' if ratio else '1e-7')
        ck.yes(gid+' 逐窗FIFO、期限、源周全部一致',True,src)
    assert next(loads,None) is None

def check_scene(root,audit,bundle,key,reference,physical=None):
    audit.mkdir(exist_ok=True,parents=True)
    ck=Evidence()
    meta=obj(root/'run.json');c=obj(root/'effective.json');report=obj(root/'summary.json')
    for r in read(root/'files.csv'):
        p=root/r['file']
        ck.yes('SHA256 '+r['file'],p.stat().st_size==int(r['bytes']) and sha(p)==r['sha256'],r['file'])
    for k in ['seren','burst']:
        path=bundle/c['sources'][k]
        ck.yes(k+' 原件',sha(path)==meta['sources'][k]['sha256']==reference['source_sha256'][path.name],c['sources'][k])
    if physical is None:
        physical=validate(root/'business',audit)
        (audit/'physical_summary.json').write_text(json.dumps(physical,ensure_ascii=False,indent=2,default=str),encoding='utf8')
    print(key,'physical',physical['hosts'],physical['jobs'],physical['windows'],flush=True)
    diag=training_check(root,audit,c,report,meta,bundle/c['sources']['seren'],ck,physical)
    (audit/'independent_fifo.json').write_text(json.dumps(diag,indent=2),encoding='utf8')
    infer_check(root,c,meta,report,bundle/c['sources']['burst'],ck)
    v=report['training'];inv=report['inventory']
    ck.num('刻钟数',meta['hours']*4,physical['windows'],'刻钟','business/manifest.json')
    ck.num('总台数',inv['total_hosts'],physical['hosts'],'台','business/hosts.csv')
    ck.num('训练作业',v['active_job_count'],physical['jobs'],'项','business/training_jobs.csv')
    ck.num('推理参与卡',report['inference_allocated_cards'],physical['inference_slot_count'],'卡','business/inference_slots.csv')
    ck.num('未参与卡秒',report['unused_inference_cards']*meta['hours']*3600+v['unused_gpu_s'],physical['unused_gpu_s'],'卡秒','business/card_states.csv')
    if key in ('A','B'):
        x=reference['cases'][key]; i=report['inference']['G01']
        vals=dict(year=c['year'],hours=meta['hours'],quarter_hours=physical['windows'],cut_h=i['cut_h'],weeks=i['weeks'],
                  target_node_s=v['target_node_s'],retained=v['retained'],submitted_node_s=v['submitted_node_s'],
                  online_mean=i['online_mean'],exec_mean_if_all_served=i['exec_mean'],batch_arrivals_instance_h=i['batch_arrivals_instance_h'],
                  full_hours=i['full_hours'],expired_instance_h=i['expired_instance_h'],year_end_pending_instance_h=i['year_end_pending_instance_h'],
                  n_train_hosts=inv['training_hosts'],n_inference_hosts=inv['inference_hosts'],batch_executed_instance_h=i['batch_executed_instance_h'])
        for k,val in vals.items():
            ratio='mean' in k;inst=k.endswith('instance_h')
            ck.num(key+'/'+k,x[k],val,'比例' if ratio else '实例小时' if inst else '整数','summary.json','1e-12' if ratio else '1e-7' if inst else 0)
        assert set(x)-set(vals)==({'first_3_week_offsets_days','fifo_independent_diagnostic'} if key=='A' else {'first_3_week_offsets_days'})
        for h,val in enumerate(x['first_3_week_offsets_days']):ck.num('首三周 '+str(h),val,i['first_3_week_offsets_days'][h],'相对日','inference/G01/week_draws.csv')
        for k,val in x.get('fifo_independent_diagnostic',{}).items():
            if k.startswith('fifo_'):ck.num(k,D(val)*3600,v[k[5:-1]+'s'],'台秒','training/summary.json')
            else:ck.num(k,val,v[k],'条','training/summary.json')
        if key=='B':
            ck.num('B/推理卡数',12,report['inference_allocated_cards'],'卡','placement.csv')
            ck.num('B/余卡',4,report['unused_inference_cards'],'卡','business/card_states.csv')
        if key=='A':
            # Prior results are consulted only now, never by the generator.
            prior=Path(__file__).resolve().parents[2]/'step1/results'
            old={int(r['draw_no']):r for r in read(prior/'training/sampling/submissions_100.csv')}
            new=[r for r in read(root/'training/ledger.csv') if int(r['submit'])>=0]
            diff=[r['job_id'] for r in new if not all(old[int(r['draw_no'])][k]==r[k] for k in ('library_index','gpu_num','runtime_s','state','minute')) or int(old[int(r['draw_no'])]['h'])!=int(r['target_hour'])]
            ck.num('A与Step1年提交作业差异',0,len(diff)+abs(len(old)-len(new)),'条','training/ledger.csv',position=diff[:1])
            old=read(prior/'proposed/weekly_b20_n1/hourly.csv')
            new=read(root/'inference/G01/hourly.csv')
            err=max(abs(D(a[k])-D(b[k])) for a,b in zip(old,new,strict=True) for k in ('rho_online_exec','rho_batch_exec','rho_exec'))
            ck.num('A与Step1同归一化负荷最大误差',0,err,'比例','inference/G01/hourly.csv','1e-12')
    return ck.finish(audit/'acceptance.csv')
