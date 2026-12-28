"""Compile T06 audit evidence and both figures from fresh CLI exports and a separate oracle."""
import argparse,csv,json,hashlib,gzip,shutil
from decimal import Decimal as D,getcontext
from pathlib import Path
getcontext().prec=60

def require(ok,context):
    if not ok:raise ValueError(context)
def load(p):
    return json.loads(p.read_bytes(),parse_float=D)
def digest(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rows(p):
    with p.open(encoding='utf-8-sig',newline='')as f:yield from csv.DictReader(f)
def emit(p,records):
    names=list(dict.fromkeys(k for r in records for k in r))
    with p.open('x',encoding='utf-8-sig',newline='')as f:
        w=csv.DictWriter(f,fieldnames=names,lineterminator='\n')
        w.writeheader();w.writerows(records)
def compress(source,target):
    with source.open('rb')as src,target.open('xb')as f:
        with gzip.GzipFile(filename='',mode='wb',fileobj=f,compresslevel=9,mtime=0)as z:
            shutil.copyfileobj(src,z)
    with gzip.open(target,'rb')as f:
        require(hashlib.file_digest(f,'sha256').hexdigest()==digest(source),str(source))
def layout(case,p,rec,host):
    sm=rec['summary']
    n=len(p['inventory']);jobs=len(p['jobs']);d=p['end_s']-p['start_s']
    return dict(case_id=case,configuration=host['configuration'],jobs=jobs,scheduled_s_per_job=d,
                inventory=n,cards=4*n,card_hours=D(d)*4*n/3600,
                G_W_per_card=D(host['G_W'])/4,Cp_W_per_host=host['Cp_W'],K_W_per_host=host['K_W'],
                K_W_per_job=D(host['K_W'])*(n//jobs),K_W=sm['known_avg_W'],N_W=sm['scenario_avg_W'],
                K_kWh=sm['known_covered_kWh'],N_kWh=sm['scenario_plan_kWh'],
                warning_codes='|'.join(rec['warning_codes']))
def compile_tables(opt):
    runs,output,proof=opt.runs,opt.out,opt.proof
    log=load(runs/'cal_run.json')
    require(len(log['cases'])==21,'case count')
    require(load(proof/'cal_independent.json')['status']=='PASS','independent reconciliation')
    diff=[]
    for f in ['cal_reference.csv','cal_run.json']:
        pre,now=((opt.before,proof)if f.startswith('cal_reference')else(opt.first,runs))
        a=digest(pre/f);b=digest(now/f)
        require(a==b,'Compare hashes before publishing: '+f)
        diff.append(dict(file=f,first_sha256=a,repeat_sha256=b,identical=True))
    output.mkdir(parents=True)
    tests=output/'tests';tests.mkdir()
    result=output/'results';result.mkdir()
    figures=output/'figures';figures.mkdir()
    annual=result/'cal_annual';annual.mkdir()
    emit(tests/'cal_repeat.csv',diff)
    for name in ['cal_reference.csv','cal_verify.csv','cal_year_check.csv','cal_independent.json']:
        shutil.copyfile(proof/name,tests/name)
    shutil.copyfile(runs/'cal_run.json',tests/'cal_run.json')
    host=[];window=[];summaries=[];layouts=[];week=[];controls=[]
    replies=tests/'cal_responses.jsonl.gz'
    with replies.open('xb')as f,gzip.GzipFile(filename='',mode='wb',fileobj=f,mtime=0)as g:
        for case,stamp in sorted(log['cases'].items()):
            inp=opt.examples/(case+'.json');src=runs/(case+'.reply.json')
            require(digest(inp)==stamp['request_sha256'] and digest(src)==stamp['reply_sha256'],case)
            req=load(inp);rec=load(src);s=rec['summary'];state=rec['status']
            reply=json.dumps(case).encode()+b':'+src.read_bytes().strip()
            g.write(b'{'+reply+b'}\n')
            summaries.append(dict(case_id=case,status=state,parameter_version=rec.get('parameter_version'),
                jobs=len(req['jobs']),inventory=len(req['inventory']),
                covered_card_hours=D(s['known_node_s'])/900 if s else None,
                warning_codes='|'.join(rec['warning_codes']),reject_reason=rec.get('reason'),**s))
            for filename,sha in stamp['exports_sha256'].items():
                path=runs/case/filename;unit=path.stem
                require(digest(path)==sha,filename)
                if case.endswith(('2027','2028')) and unit in ('hosts','event','q15','hour','rolling'):
                    compress(path,annual/(case+'_'+filename+'.gz'))
                    if case=='mixed_2028'and unit=='q15':
                        week=[dict(**r,occupied_avg_hosts=D(r['known_node_s'])/D(r['width_s']))
                              for r in rows(path) if 2*86400<=D(r['start_s'])<9*86400]
                    continue
                records=list(rows(path))
                if unit=='hosts':
                    host.extend(records)
                    if case.startswith('layout_'):layouts.append(layout(case,req,rec,records[0]))
                else:window.extend(records)
    with gzip.open(replies,'rb')as f:require([next(iter(json.loads(r)))for r in f]==sorted(log['cases']),'response archive')
    require(len(week)==7*96,'representative week')
    shifts=[r for r in summaries if r['case_id'].startswith('shift_')]
    lookup={r['case_id']:r for r in summaries}
    for cases in [['mixed','mixed_duplicate'],['newyear_base','newyear_move','newyear_reversed'],[r['case_id']for r in shifts]]:
        a=lookup[cases[0]]
        for b in cases[1:]:
            for key in ['expected_node_s','known_node_s','unassigned_node_s','known_covered_kWh','scenario_plan_kWh']:
                delta=D(lookup[b][key])-D(a[key])
                require(delta==0,(b,key,delta))
                controls.append(dict(case_a=cases[0],case_b=b,field=key,a=a[key],b=lookup[b][key],delta=delta))
    emit(tests/'cal_invariance.csv',controls)
    emit(result/'cal_layout.csv',layouts)
    emit(result/'cal_summary.csv',summaries)
    emit(result/'calendar.csv',window)
    emit(result/'cal_hosts.csv',host)
    emit(result/'cal_week.csv',week)
    return window,lookup,week

def plot(figdir,window,lookup,week,font):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import fontManager,FontProperties
    from matplotlib.lines import Line2D
    if font:
        fontManager.addfont(str(font))
        family=FontProperties(fname=font).get_name()
    else:
        family=['Microsoft YaHei','Source Han Sans SC','Noto Sans CJK SC','PingFang SC','WenQuanYi Micro Hei']
    navy='#10395A';teal='#007771';red='#B5372E';gold='#C57617';gray='#486078'
    plt.rcParams.update({'font.family':family,'font.size':11,'axes.unicode_minus':False,
        'text.color':navy,'axes.labelcolor':navy,'ytick.color':gray,'xtick.color':gray,
        'axes.spines.right':False,'axes.spines.top':False,'axes.spines.left':False,'axes.edgecolor':'#B8CAD4'})
    def style(ax):
        ax.tick_params(axis='both',length=0,pad=6)
        ax.set_axisbelow(True);ax.grid(axis='y',color='#DBE6EA',lw=.75)
    def step(ax,seq,key,den,t0,scale,color,lw,ls='-',**kw):
        x=[(float(r['start_s'])-t0)/scale for r in seq]+[(float(seq[-1]['end_s'])-t0)/scale]
        y=[float(r[key])/den for r in seq]
        ax.step(x,y+[y[-1]],where='post',lw=lw,color=color,ls=ls,**kw)
    def legends(fig,items,xy,cols):
        lines=[Line2D([],[],color=c,ls=s,lw=2.2,label=l)for l,c,s in items]
        fig.legend(handles=lines,loc='upper left',frameon=False,ncol=cols,columnspacing=1.8,
                   handlelength=2.3,bbox_to_anchor=xy,borderaxespad=0)
    fig,axs=plt.subplots(3,1,figsize=(13.6,8.4),sharex=True)
    fig.subplots_adjust(top=.786,bottom=.155,left=.092,right=.775,hspace=.38)
    fig.text(.052,.937,'错峰 30 分钟后，刻钟均值已达标，事件段仍有 10 分钟越线',fontsize=18,weight='bold')
    fig.text(.052,.886,'同一组 2 份 SD-02 作业，每份独占 2 台、运行 65 分钟。共 4 台，按 11.5 kW 在运预算比较。',color=gray)
    legends(fig,[('事件段 K',gray,'--'),('事件段条件 N',navy,'-'),('自然刻钟条件 N',teal,'-'),('预算',red,':')],(.046,.868),4)
    for ax,case,title in zip(axs,['shift_0','shift_1800','shift_3900'],['同步开工','第二份延迟 30 分钟','第二份延迟 65 分钟']):
        style(ax);ax.set_xlim(0,180);ax.set_ylim(-.35,13.25)
        ax.set_yticks([0,3,6,9,12]);ax.set_xticks(range(0,181,15))
        ax.set_ylabel('在运合计 (kW)');ax.set_title(title,loc='left',fontsize=12,weight='bold',color=navy)
        r=lookup[case]
        select=[q for q in window if q['case_id']==case]
        events=[q for q in select if q['scale']=='event']
        quarters=[q for q in select if q['scale']=='q15']
        for q in events:
            if q['within_budget']=='false':
                ax.axvspan(float(q['start_s'])/60,float(q['end_s'])/60,color='#FCEBEC',ec=None,zorder=-1)
        step(ax,events,'known_avg_W',1000,0,60,gray,1.2,'--')
        step(ax,events,'scenario_avg_W',1000,0,60,navy,1.9)
        step(ax,quarters,'scenario_avg_W',1000,0,60,teal,2)
        ax.axhline(float(r['budget_W'])/1000,ls=':',color=red,lw=1.8)
        for i,(label,key,duration) in enumerate([('事件段','scenario_peak_W','event_excess_s'),
                                                 ('自然刻钟','scenario_q15_peak_W','q15_excess_s')]):
            mins=float(r[duration])/60
            text=label+'  '+f'{float(r[key])/1000:.3f} kW'
            ax.text(1.034,.86-i*.49,text,color=[navy,teal][i],weight='bold',va='center',transform=ax.transAxes)
            ax.text(1.034,.65-i*.49,f'越线 {mins:.0f} 分钟',color=(red if mins else gray),va='center',transform=ax.transAxes)
    axs[-1].set_xlabel('2028 年 1 月 3 日零时起算 (分钟，UTC+8)',labelpad=8)
    fig.text(.052,.036,'浅红底标出超过预算的事件段。三案的 K 均为 11.295 kWh，M0 条件 N 均为 12.161 kWh。空档仅表示无在运作业。',color=gray,fontsize=10.5)
    fig.savefig(figdir/'cal_shift.png',dpi=180);plt.close(fig)
    fig,axs=plt.subplots(2,1,figsize=(13.6,7.5),sharex=True,gridspec_kw={'height_ratios':[1.6,1]})
    fig.subplots_adjust(top=.76,bottom=.166,left=.091,right=.963,hspace=.19)
    fig.text(.049,.931,'六台库存的合成日程中，周二和周四有五台同时在运',fontsize=18,weight='bold')
    fig.text(.049,.878,'2028 年 1 月 3 日至 9 日  |  工作日安排 SD-01，周二和周四加开 LoRA-04，周末安排 SD-02。',color=gray)
    legends(fig,[('在运 K',navy,'--'),('在运条件 N',teal,'-'),('13.5 kW 预算',red,':'),('平均在运台数',gold,'-')],(.044,.854),4)
    for i,ax in enumerate(axs):
        style(ax);ax.set_xlim(0,168)
        for d in range(7):
            if d in (1,3):ax.axvspan(24*d,24*(d+1),color='#F0F5F8',zorder=-1)
            ax.axvline(24*d,color='#D3E2E6',lw=.9,zorder=0)
            if i==0:
                ax.text(24*d+12,16.55,'周'+'一二三四五六日'[d],ha='center',color=gray)
    a,b=axs
    a.set_ylim(-.5,18.5);a.set_yticks(range(0,16,3));a.set_ylabel('在运刻钟均功率 (kW)')
    b.set_ylim(-.25,6.2);b.set_yticks(range(7));b.set_ylabel('刻钟平均在运量 (台)')
    step(a,week,'scenario_avg_W',1000,2*86400,3600,teal,2.25)
    step(a,week,'known_avg_W',1000,2*86400,3600,navy,1.35,'--')
    step(b,week,'occupied_avg_hosts',1,2*86400,3600,gold,1.9)
    a.axhline(float(lookup['mixed_2028']['budget_W'])/1000,ls=':',color=red,lw=1.8)
    b.set_xticks(range(0,169,12),['00'if i%2==0 else '12' for i in range(15)])
    b.set_xlabel('当地时刻 (小时，UTC+8)    每日从 00 时开始，最后一个 00 表示下一周起点',labelpad=8)
    fig.text(.049,.04,'每 15 分钟按覆盖秒数加权，交接刻钟可出现非整数台。只计算在运负荷，库存空闲用电未知。',fontsize=10.5,color=gray)
    fig.savefig(figdir/'cal_week.png',dpi=180);plt.close(fig)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for k in ('examples','runs','proof','out','before','first'):ap.add_argument('--'+k,type=Path,required=True)
    ap.add_argument('--font',type=Path)
    opt=ap.parse_args()
    a,b,c=compile_tables(opt)
    plot(opt.out/'figures',a,b,c,opt.font)
    print('Calendar export complete',len(a),'regular rows and',len(c),'representative quarters')
