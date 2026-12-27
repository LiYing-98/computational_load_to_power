from common import *
from decimal import Decimal as D
def links():
    historical=rows(Q/'sources.csv')
    table('audit/inherited.csv',historical)
    more=[]
    for p in ['data_sources','hardware_sources']:
        for r in rows(B/f'audit/{p}.csv'):
            r.update(access_date='2026-12-27',license=('DOE/NLR/ALLIANCE — audit/NOTICE.md'if r['source_id']in ['KRAW','KCARD','MIR302','MIR312']else 'project evidence; upstream terms apply'if not r['url_or_path'].startswith('http')else 'public reference only; original terms apply'))
            more.append(r)
    extra={'VIN':'Tables 1,2,3 pp.11–12','S02':'Tables I–II pp.6–7','S01':'training archive 598 logs and metadata','KJOB':'see KRAW and KCARD','EGL':'paired900.csv, eg_n.csv and eg_g.csv','HW':'see EPAraw'}
    for t in historical:
        s=t['source_id']
        more.append(dict(source_id=s,group_id='EPA'if s=='HW'else t['family'],title=t['task'],version=t['source_version'],url_or_path=t['url'],
                   locator=extra.get(s,'Training/step6/revision/sources.csv#'+s)+' — '+t['artifact_id'][:120],
                   access_date=t['access_date'],license=t['license'],device=t['hardware'],coverage=t['accepted_targets'],
                   raw_value='historical index; see audit/inherited.csv and original files.csv',unit='by source',conversion=t['linkage'],limitations=t['limitation']))
    assert len({r['source_id']for r in more})==len(more)
    table('audit/sources.csv',more,'source_id group_id title version url_or_path locator access_date license device coverage raw_value unit conversion limitations'.split())
    # The older notice refers to a different archive layout. Provide a direct link index here.
    base='https://github.com/LiYing-98/computational_load_to_power/blob/'+REF+'/'
    text=['# 来源导航','','每项只登记一次。旧版检索仍按原访问日期和同源关系，新增证据详见 [登记表](sources.csv) 和 [实取分区回执](jobs.json)。','',
          '[原数据许可](NOTICE.md) 按交付包保留，原文件的相对路径应在[原版归属目录]('+base+'Training/step6/audit)解释。本阶段不发布传感器原件或调度明细。','']
    for v in more:
        p=v['url_or_path'];link=p if p.startswith('http')else '../'+p if p.startswith('audit/')else base+p
        text.append('- ['+v['source_id']+']('+link+')　'+v['title'].replace('\n',' ')+'。'+v['locator'])
    at('audit/index.md').write_bytes(('\n'.join(text)+'\n').encode())
    x=rows(B/'audit/literature_check.csv');old={r['condition']:r for r in rows(P/'audit/paper_columns.csv')if r['host']=='CML'}
    assert {r['paired_key']for r in x}==set(old)
    for r in x:
        v=old[r['paired_key']]
        r.update(old_group_G_W=v['gpu_values_or_total'],old_seconds=v['nominal_s'],delta_G_W=D(r['h100_mean_gpu_W'])*8-D(v['gpu_values_or_total']),
                 delta_s=D(r['h100_s'])-D(v['nominal_s']),matched_same_study='not independently verified',
                 scope='overlap suspected, no independent holdout',b200_N_W=None,b200_B_W=None)
    table('results/literature_overlap.csv',x)
    print('sources',len(more),'G deviations',[str(r['delta_G_W'])for r in x])
def trace():
    checks={r['id']:r for r in rows(Q/'plans/measurement_checks.csv')}
    jobs={r['run_id']:r for r in rows(O/'results/jobs.csv')}
    x=[]
    for r in rows(O/'results/runs.csv'):
        j=jobs[r['run_id']]
        for mid,meas in checks.items():
            state,found,gap,place={
               'M01':('partial','1 parent, exact complete node list, allocation and number of GPUs','attempt, historical asset version, exclusive use','jobs.csv'),
               'M02':('blocked','raw J and Wh absent, TDP discarded','inlets, real energy, meter range and resets','energy.csv'),
               'M03':('partial',f"{int(r['nodes'])*4} channels plus two top counters per host",'slot identities, complete package tree and refresh','slots.csv'),
               'M04':('partial','Denver compatibility only, ending after parent record','sync, offset uncertainty, measurement time and release time','jobs.csv'),
               'M05':('partial',j['state']+' / '+j['metadata_312'],'events, checkpoints, power caps, thermal control','runs.csv'),
               'M06':('partial',r['job_q']+' compatible component windows, no N','joint meter mask, measurement uncertainty, readable_at and lineage','quarter.csv')
            }[mid]
            x.append(dict(run_id=r['run_id'],attempt=r['attempt'],id=mid,stage=meas['stage'],actor=meas['owner'],join_key=meas['join_key'],check_status=state,
              found=found,still_missing=gap,eligible_for_R=False,pointer='results/'+place,requirement=meas['acceptance']))
    table('audit/measurement.csv',x)
    assert len(x)==46*6
    cc=[]
    def line(group,target,domain,period,unit,ok,n,clock,feed,cards,cpu,identity,reason,source):
        cc.append(dict(group_id=group,target=target,domain=domain,time_scale=period,unit=unit,eligible=ok,total=n,clock=clock,all_inputs=feed,all_cards=cards,cpu_domain=cpu,identity=identity,exclusion=reason,source_ids=source))
    for v in rows(O/'results/support.csv'):
        k=v['scope'];n=int(v['runs'])
        def met(target,time,unit,good,total,note,feed='unverified'):
            line(k,target,'Kestrel',time,unit,good,total,'stream local; scheduler UTC',feed,'4 recorded per host','RAPL_top0+2_proxy','job+node list only',note,'S01|KJOB|KCARD|KRAW')
        met('parent linkage','allocation','runs',n,n,'no retry or asset proof')
        met('G+C_proxy','900s','jobs windows including tails',v['job_q'],v['windows'],'900s nominal and >=855s intersection')
        met('G+C_proxy','900s','host windows including tails',v['host_q'],int(v['host_q'])+int(v['host_attempts']),'one short tail per job and host')
        met('G+C_proxy','4x900','job hours',v['job_h4q'],sum(int(r['job_q'])//4 for r in rows(O/'results/runs.csv') if k=='all' or k==r['group_id']or k=='first16'and int(r['priority'])<3 or k=='remaining'and int(r['priority'])==3),'non-overlapping aligned blocks; tails excluded')
        for target in ['N','B','R_proxy','R']:
            for scale,unit,col in [('900s','job quarters','job_q'),('900s','host quarters','host_q'),('4x900','job hours','job_h4q'),('4x900','host hours','host_h4q'),('same interval J','job groups','runs'),('same interval J','host-attempts','host_attempts')]:
                met(target,scale,unit,0,v[col],'no complete feed or counter'+('; no complete package'if target=='R'else''))
        met('historical peak evaluation','window and run','job groups',0,n,'no input reference')
    for u in rows(O/'results/eagle_support.csv'):
        if u['scope']not in ['all','span_ge24','span_ge48']:continue
        def eagle(obj,scale,n,z,reason):line('Eagle_'+u['scope']+'_'+u['author_final'],obj,'iLO and two monitored V100',scale,'records'if scale=='segment'else'quarters',n,z,'L/Z unresolved','not established','2 recorded','none','Eagle segments only',reason,'BT1|EGL|EJOB')
        eagle('B* diagnostic','900s',u['paired_q'],u['nominal_q'],'common full intervals only')
        eagle('B* shape','segment',u['multi_q_records'],u['records'],'at least two common quarters')
        eagle('B measured','900s',0,u['paired_q'],'no authoritative time and inlets')
    for sid,n,why in [('VIN',7,'means only, one idle'),('S02',16,'means only; CPU absent'),('ISCA',16,'GPU table, not per-run N'),('HW',969,'certification idle configurations')]:
        line(sid,'validated residual','outside S01','summary','conditions',0,n,'unverified','unverified','various','source specific','not independent',why,sid)
    table('results/coverage.csv',cc)
if __name__=='__main__':links();trace()
