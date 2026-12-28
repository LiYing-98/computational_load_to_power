"""R06. Redraw the nine figures from verified Step7 numeric source tables.
The historical Linux receipt and the local original replay remain separate.
"""
from pathlib import Path
from collections import Counter, defaultdict
from decimal import Decimal as D
import csv, hashlib, json, argparse, platform, shutil, warnings, re
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm, ft2font
from matplotlib.text import Text
from matplotlib.lines import Line2D
import numpy as np
import PIL
from PIL import Image

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))
def table(p,values):
    with p.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(values[0]),lineterminator='\n')
        w.writeheader();w.writerows(values)
def guard(condition,key):
    if not condition:raise ValueError(str(key))
def index(p):
    q=rows(p)
    d={r['path']:r for r in q}
    guard(len(d)==len(q)==121,p.name)
    return d
parser=argparse.ArgumentParser()
parser.add_argument('--work',type=Path,required=True,help='Prepared workspace with base, inspection and fixed')
parser.add_argument('--out',type=Path,required=True,help='Output root outside that workspace')
parser.add_argument('--font',help='Optional local CJK .ttf, .ttc or .otf')
parser.add_argument('--original',type=Path,help='Optional ORIGINAL Step7 replay.py --annual reproduced.csv')
args=parser.parse_args()
work=args.work.resolve();B=work/'base';out=args.out.resolve()
guard(not out.is_relative_to(work),'Do not write within the prepared workspace')
base=B/'audit/reproduced.csv';old=work/'inspection/reproduction/reproduced.csv'
checks=index(base);review=index(old)
pics={n for n,t in review.items() if n.endswith('.png')}
guard(len(pics)==9 and set(checks)==set(review),'comparison denominator')
guard({n for n,t in review.items() if t['identical']=='False'}==pics,'unexpected historical result')
guard(all(t['identical']=='True' and t['sha256']==checks[n]['sha256'] for n,t in review.items() if n not in pics),'historical non-image')
for n in pics:guard(digest(B/n)==checks[n]['sha256'],n)
A=out/'audit/redraw';F=out/'figures/redraw'
for k in (A,F):k.mkdir(parents=True)
shutil.copyfile(old,A/'inspection_original.csv')
if args.original:
    now=index(args.original)
    guard(checks==now,'Original replay comparison differed. Preserve its receipt and diagnose.')
    shutil.copyfile(args.original,A/'windows_original.csv')

def read(n):
    name=n+'.csv'
    p=B/name
    guard(digest(p)==checks[name]['sha256'],name)
    v=rows(p);inputs.append(dict(source=name,rows=len(v),sha256=digest(p),match_original=True,match_review=True))
    for line,r in enumerate(v,2):
        r['_path']=name;r['_line']=line
    return v

inputs=[];glyphs=[];report=[];source_points=[]
O=read('results/observation_support');S=read('results/hist_plot_segments')
E=read('audit/hist_events');Q=read('results/windows');H=read('results/hist_observations')
PAT=read('results/hist_sd02_pattern');C=read('results/critical')
G=read('results/host_gap');Z=read('results/sd08')
table(A/'sources.csv',inputs)
# Validate every segment against support or event tables. Only repeated artist
# data for the same curve and interval are removed, not observations or jobs.
support={(r['run_id'],int(r['start_us']),int(r['end_us'])):r for r in O}
windows={(r['run_id'],int(r['start_us']),r['branch']):r for r in Q}
events=defaultdict(list)
for r in E:events[r['run_id'],r['method']].append(r)
groups=defaultdict(dict)
for r in S:
    j,p,t=r['run_id'],r['part'],r['series']
    l,h=map(D,[r['start_s'],r['end_s']]);y=D(r['W_per_node'])
    if t in ('candidate','short_tail') or t.startswith('quarter_'):
        rec=support[j,round(l*10**6),round(h*10**6)]
        if t.startswith('quarter_'):
            src=windows[j,int(rec['i'])*900000000,t[8:]]
            val=D(src['predicted_'+p+'_W'])
        else:
            guard(rec['status']==t,'tail mismatch')
            val=D(rec[p+'_W'])
    else:
        val=D(0)
        for m in t.split('+'):
            blocks=[e for e in events[j,m]if D(e['start_s'])<=l and D(e['end_s'])>=h]
            guard(len(blocks)==1,'invalid phase')
            val+=D(blocks[0]['W_per_node'])
    guard(abs(y-val)<D('1e-7'),r['_line'])
    prev=groups[j,p,t].setdefault((l,h),r)
    guard(prev['W_per_node']==r['W_per_node'],'duplicate with conflicting values')
for k,v in groups.items():
    intervals=sorted(v)
    guard(all(a[1]<=b[0] for a,b in zip(intervals,intervals[1:])),k)
guard(len(Q)==390 and len(G)==199 and len(Z)==5 and len(C)==36,'source counts')
guard(all(abs(D(r['gap_W'])-D(r['dG_W'])-D(r['dCp_W']))<D('1e-7') for r in G),'decomposition')
byjob=defaultdict(list)
for r in H:byjob[r['run_id']].append(r)
for r in PAT:
    v=[a for a in byjob[r['run_id']]if a['status']=='candidate']
    guard(len(v)==int(r['windows']),'pattern denominator')
    guard(abs(float(v[0]['K_W'])-float(r['startup_K_W']))<1e-7,'pattern alignment')
for r in Z:
    for name in ('first45','total'):
        calc=D(r[name+'_valid_min'])*D(r[name+'_K_W'])*8/60000
        guard(abs(calc-D(r[name+'_group_kWh']))<D('1e-9'),'energy')
# Font resolution is explicit. Validate the concrete regular and bold faces,
# including tick labels, rather than inferring support from the family name.
if args.font:
    fm.fontManager.addfont(args.font)
    family=fm.FontProperties(fname=args.font).get_name()
else:
    candidates=['Microsoft YaHei','Noto Sans CJK SC','Source Han Sans SC',
                'Source Han Sans CN','PingFang SC','SimHei','WenQuanYi Zen Hei']
    family=next((n for n in candidates if n in {v.name for v in fm.fontManager.ttflist}),None)
guard(family,'No CJK font. Supply --font. Do not treat this as a pass.')
mpl.rcParams.update({'font.family':[family],'axes.unicode_minus':False,'font.size':10,
    'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,
    'axes.spines.bottom':False,'axes.axisbelow':True,'xtick.major.size':0,'ytick.major.size':0,
    'text.color':'#18364b','xtick.color':'#365468','ytick.color':'#365468','axes.labelcolor':'#365468'})
ink='#18364b';teal='#047968';blue='#3267ad';orange='#b74923';tail='#8c9aaa';grid='#d9e4ec'
warnings.simplefilter('always')
faces={};maps={};seen=set()
def register(fig,panel,r,label,x,u,y,v,end=''):
    source_points.append(dict(figure=fig+'.png',panel=panel,source=r['_path'],line=r['_line'],
           run_id=r.get('run_id',''),series=label,x=x,end=end,x_unit=u,y=y,y_unit=v))
def headers(f,title,sub,foot='有效段上的窗口均值与历史先结束预测，未调整原始功率'):
    f.text(.055,.958,title,va='top',weight='bold',fontsize=16)
    f.text(.055,.898,sub,va='top',color='#436079',fontsize=10)
    f.text(.055,.026,'数据来源  NLR、DOE、ALLIANCE  /  Step7 归档     ·     修订重绘  '+foot,fontsize=9,color='#536d81')
def key(f,items,cols=6):
    f.legend(handles=[Line2D([0],[0],color=c,lw=2.3,ls=s,label=t)for t,c,s in items],
             ncol=cols,loc='lower center',bbox_to_anchor=(.5,.052),frameon=False)
def finish(f,n):
    path=F/(n+'.png');original='figures/'+path.name
    guard(original in pics,n);seen.add(original)
    texts=0;chars=set();cjk=set();missing=set();fontnames=set()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        f.canvas.draw()
        for axis_object in f.axes:
            # Validate displayed levels including the low SD-02 startup and
            # short tail. The zoom on SD-02 intentionally narrows only time.
            if n not in ('hist_sd02_pattern','hist_sd08'):continue
            for line in axis_object.collections:
                for seg in line.get_segments():
                    xl,xr=axis_object.get_xlim();yl,yr=axis_object.get_ylim()
                    guard(all(xl<=x<=xr and yl<=y<=yr for x,y in seg),('axis clipping',n,seg))
        for obj in f.findobj(Text):
            s=obj.get_text()
            if not obj.get_visible() or not s:continue
            texts+=1
            font=Path(fm.findfont(obj.get_fontproperties(),fallback_to_default=False))
            if font not in maps:
                face=ft2font.FT2Font(str(font))
                maps[font]=set(face.get_charmap())
                faces[font]=dict(file=font.name,family=face.family_name,style=face.style_name,sha256=digest(font))
            fontnames.add(font.name)
            for ch in s:
                if ch.isspace():continue
                chars.add(ch)
                if '\u3400'<=ch<='\u9fff':cjk.add(ch)
                if ord(ch)not in maps[font]:missing.add(ch)
        f.savefig(path,dpi=165,facecolor='white')
    plt.close(f)
    miss=[w for w in caught if 'glyph' in str(w.message).lower() and 'missing'in str(w.message).lower()]
    with Image.open(path) as im:
        width,height=im.size
        im.verify()
    points=[t for t in source_points if t['figure']==path.name]
    guard(points and len(cjk)>0,'empty panel or no Chinese text')
    glyphs.append(dict(figure=path.name,faces='|'.join(sorted(fontnames)),text_objects=texts,
                       distinct_nonspace=len(chars),distinct_han=len(cjk),han=''.join(sorted(cjk)),
                       unavailable=''.join(sorted(missing)),glyph_warnings=len(miss),all_warnings=len(caught)))
    tabledata=dict(figure=path.name,original_sha256=checks[original]['sha256'],
               previous_review_sha256=review[original]['sha256'],historical_byte_match=review[original]['identical'],
               redraw_sha256=digest(path),width_px=width,height_px=height,point_rows=len(points),
               source_files='|'.join(sorted({k['source']for k in points})),
               y_unit='|'.join(sorted({k['y_unit']for k in points})),x_unit='|'.join(sorted({k['x_unit']for k in points})),
               render_status='PASS' if not missing and not miss else 'REVIEW')
    report.append(tabledata)
    print(n,len(points),len(cjk),len(miss),'missing',''.join(sorted(missing)),flush=True)

def start(r,c,w,h,**layout):
    fig,axs=plt.subplots(r,c,figsize=(w,h))
    box=dict(left=.09,right=.955,bottom=.17,top=.805,hspace=.60,wspace=.22)
    box.update(layout);fig.subplots_adjust(**box)
    for a in np.ravel(axs):a.grid(axis='y',color=grid,linewidth=.65)
    return fig,axs
def axis(a,xlim,col='K',unit='min'):
    a.set_xlim(*xlim);a.set_ylabel(col+' (W/台)');a.set_xlabel('距记录起点 ('+unit+')')
def draw(n,a,j,p,series,col,ls='-',divisor=60):
    segments=[r for _,r in sorted(groups[j,p,series].items())]
    guard(segments,(n,j,p,series))
    box=a.get_xlim()
    first=[];end=[];value=[]
    for r in segments:
        x=float(r['start_s'])/divisor;e=float(r['end_s'])/divisor
        if x>=box[1] or e<=box[0]:continue
        x=max(x,box[0]);e=min(e,box[1])
        register(n,f'{j}/{p}/{box[0]:g}-{box[1]:g}',r,series,x,'min' if divisor==60 else 's',r['W_per_node'],'W/node',e)
        first.append(x);end.append(e);value.append(float(r['W_per_node']))
    if not value:return
    if series in ['candidate','short_tail']or series.startswith('quarter_'):
        a.hlines(value,first,end,color=col,lw=2.3,ls=ls,zorder=4 if series in ['candidate','short_tail']else 3)
    else:
        guard(end[:-1]==first[1:],'phase discontinuity')
        a.stairs(value,first+[end[-1]],baseline=None,color=col,lw=1.75,ls=ls,zorder=3)
def history(n,a,j,p='K',divisor=60):
    for label,col in [('candidate',ink),('short_tail',tail)]:draw(n,a,j,p,label,col,divisor=divisor)
fixed=[('完整窗观测',ink,'-'),('短尾观测',tail,'-')]
methods=[('F',orange,'--'),('matched',teal,'-'),('blocks',blue,'-')]
def sd(a,j,p):
    for m,c,s in methods:draw(n,a,j,p,m if p=='G'else 'quarter_'+m+'+C1',c,s)

n='observation'
fig,axs=start(3,1,13.8,9,top=.822,bottom=.13,right=.824,hspace=.71)
headers(fig,'记录零点对齐后，同档作业仍有差异','每个线段是所在刻钟或短尾的有效段均值。空白处无共同支持，未插补。','按组内每台 K 比较，保留取消记录和短尾')
for a,cfg in zip(axs,('LoRA-02','SD-02','SD-08')):
    ids=sorted({o['run_id']for o in O if o['configuration']==cfg})
    for j,c in zip(ids,[teal,blue,orange,'#65568f','#b68b17',ink]):
        v=[o for o in O if o['run_id']==j]
        x=[int(o['start_us'])/6e7 for o in v];y=[int(o['end_us'])/6e7 for o in v]
        a.hlines([float(o['K_W'])for o in v],x,y,color=c,lw=2,label=j)
        for r,l,h in zip(v,x,y):register(n,cfg,r,r['status'],l,'min',r['K_W'],'W/node',h)
    a.set_title(cfg+f'   /   每次 {int(cfg[-2:])} 台，共 {len(ids)} 次'+('，均为取消前片段'if cfg=='LoRA-02'else ''),loc='left',weight='bold',fontsize=11)
    a.set_xlim(left=0);a.set_ylabel('K (W/台)');a.legend(loc='center left',bbox_to_anchor=(1,.5),frameon=False)
axs[-1].set_xlabel('距记录起点 (min)')
finish(fig,n)
n='hist_lora';j='N10742834'
fig,axs=start(3,2,14,10.8,bottom=.155,top=.822,hspace=.63)
headers(fig,'LoRA-04    启动阶段的 GPU 与 CPU 代理切换时刻不同','N10742834，四台均值。左列为全记录，右列为首刻钟。竖线来自供体参数，观测刻钟无法确定秒级切换时刻。')
for i,col in enumerate(('G','Cp','K')):
    for k,d in enumerate((60,1)):
        a=axs[i,k];axis(a,(0,900 if k else 70),col,'s' if k else 'min')
        history(n,a,j,col,d)
        for m,c,ls in {'G':[('F',orange,'--'),('H',blue,':'),('S',teal,'-')],
                'Cp':[('C1',orange,'--'),('C3B300',teal,'-')],
                'K':[('F+C1',orange,'--'),('S+C1',blue,':'),('S+C3B300',teal,'-')]}[col]:
            draw(n,a,j,col,m,c,ls,d)
        if k:
            for method,c in [('S','#8f4da0'),('C3B300',blue)]:
                r=events[j,method][0];x=float(r['end_s']);a.axvline(x,ls='--',color=c,alpha=.7)
                if not i:
                    a.text(x+(-13 if method=='S'else 13),1300,f'{x:.2f} s',ha='right'if method=='S'else 'left',color=c)
key(fig,fixed+[('F / C1 / F+C1',orange,'--'),('H / S+C1',blue,':'),('S / C3B300 / S+C3B300',teal,'-')])
finish(fig,n)
n='hist_sd02';j='N10742976'
fig,axs=start(3,1,13.8,11.3,bottom=.156,top=.797,hspace=.75)
headers(fig,'SD-02    原代表用尽后回退到主体水平','N10742976，每次两台，代表 N10742951。G 按事件分段，K 仅列完整有效刻钟的回放预测，CPU 使用 C1。')
fb=next(float(r['start_s'])/60 for r in events[j,'blocks']if r['fallback']=='1')
for i,(p,xlim,title)in enumerate([('G',(0,255),'供体事件曲线和观测均值'),('K',(0,255),'共同掩码上的刻钟均值'),('G',(180,255),'第 180 分钟起放大，浅色区域从模板用尽时开始')]):
    a=axs[i];axis(a,xlim,p);history(n,a,j,p);sd(a,j,p)
    a.axvspan(fb,255,color='#fbecd4',zorder=-2);a.axvline(fb,color=orange,ls=':')
    a.set_title(title,loc='left',fontsize=11,weight='bold')
key(fig,fixed+[('F',orange,'--'),('首块加平台',teal,'-'),('300 秒序列',blue,'-')])
finish(fig,n)
n='hist_sd02_pattern';fig,axs=start(3,2,13.8,10.2,top=.785,hspace=.84)
headers(fig,'SD-02    六次作业中的刻钟起伏','每次两台，横纵轴范围一致。不同作业的低窗间隔并不固定。','共同有效段上的刻钟与短尾，未将局部谷值拟合为周期')
for a,v in zip(axs.flat,sorted(PAT,key=lambda r:r['run_id'])):
    j=v['run_id'];axis(a,(0,255));history(n,a,j);a.set_ylim(1900,2860);a.set_xticks(range(0,256,45))
    a.set_title(j+'    '+byjob[j][0]['terminal'],loc='left',fontsize=10.5,weight='bold')
key(fig,fixed);finish(fig,n)
n='hist_sd08';fig,axs=start(5,1,13,12.4,top=.81,bottom=.14,hspace=.8)
headers(fig,'SD-08    五次八台作业的合计分项 K','同窗每台均值。竖线划出前 45 分钟，彩色线段限于有供体、可比的完整刻钟。')
for i,(a,v) in enumerate(zip(axs,Z)):
    j=v['run_id'];axis(a,(0,68));history(n,a,j);a.set_xticks(range(0,61,15));a.set_ylim(1210,2770)
    rep={r['representative']for r in Q if r['run_id']==j and r['branch']=='matched+C1'}
    if rep:
        guard(len(rep)==1,'ambiguous representative')
        sd(a,j,'K');caption='供体 '+next(iter(rep))
    else:caption='无先结束同档供体，仅列观测'
    a.set_title(j+'    '+caption,loc='left',fontsize=10.5,weight='bold')
    a.axvline(45,color='#8ea0a9',ls=':')
    if i<4:a.set_xlabel('')
key(fig,fixed+[('F+C1',orange,'--'),('matched+C1',teal,'-'),('blocks+C1',blue,'-')])
finish(fig,n)
n='hist_scatter';fig,axs=start(2,4,15.6,8.7,top=.8,bottom=.135,hspace=.32,wspace=.34,left=.072)
headers(fig,'刻钟 K 预测与观测    历史前推回放','每点为一条分支记录，涵盖 2、4、8、16 台配置。横纵范围一致，斜虚线为预测等于观测。','同窗每台已知分项均值，分支间重复作业相关')
for i,(cfg,branches) in enumerate([('SD',['F+C1','matched+C1','blocks+C1']),('LoRA',['F+C1','H+C1','S+C1','S+C3B300'])]):
    for a,b in zip(axs[i],branches):
        v=[r for r in Q if r['configuration'].startswith(cfg+'-') and r['branch']==b]
        a.set_xlim(1390,2940);a.set_ylim(1390,2940);a.set_aspect('equal')
        a.plot([1390,2940],[1390,2940],'--',color=tail)
        for tag,c,s in [('completed',teal,'o'),('cancelled',orange,'^')]:
            xy=[]
            for r in v:
                if r['cohort']!=tag:continue
                x,y=r['observed_K_W'],r['predicted_K_W']
                register(n,cfg,r,b,x,'W/node',y,'W/node')
                guard(1390<min(float(x),float(y))<=max(float(x),float(y))<2940,'scatter clipping')
                xy.append((float(x),float(y)))
            if xy:a.scatter(*zip(*xy),color=c,marker=s,s=21,alpha=.73,zorder=3)
        a.set_title(f'{cfg}    {b}   /   {len(v)} 窗',fontsize=10.5,loc='left',weight='bold');a.set_xlabel('观测 K (W/台)')
        if a==axs[i,0]:a.set_ylabel('预测 K (W/台)')
a=axs[0,3];a.axis('off')
for y,c,s in [(.72,teal,'●  正常完成片段'),(.56,orange,'▲  取消前片段'),(.35,ink,'K = G + Cp'),(.19,ink,'不含整机其余项')]:
    a.text(.08,y,s,color=c,transform=a.transAxes)
finish(fig,n)

n='eight'
fig,axs=start(1,3,14,6.6,bottom=.16,top=.721,right=.965,wspace=.37)
headers(fig,'SD-08    前 45 分钟和全段电量的排序反转','行号补前缀 N10742，颜色仅按编号作事后描述。左图为八台组均值，右图白点为前 45 分钟。','按有效秒积分，含各自短尾，八台电量按 K 计算')
for i,(a,k,label,u) in enumerate(zip(axs,['total_K_W','total_valid_min','total_group_kWh'],
        ['全段 K  (W/台)','全段有效时长  (min)','八台 K 电量  (kWh)'],['W/node','min','kWh/group'])):
    a.grid(False);a.grid(axis='x',color=grid);a.set_title(label,loc='left',fontsize=12,pad=16,weight='bold')
    y=[float(r[k])for r in Z];a.set_xlim(0,1.28*max(y));a.set_ylim(4.5,-.5)
    a.set_yticks(range(5),[r['run_id'][-3:]for r in Z])
    a.barh(range(5),y,height=.47,color=[blue]*2+[teal]*3)
    for j,(r,v)in enumerate(zip(Z,y)):
        register(n,k,r,k,r[k],u,r['run_id'],'job')
        a.text(v*1.023,j,f'{v:.0f}'if i==0 else f'{v:.2f}',va='center')
        if i==2:
            s=r['first45_group_kWh'];register(n,k,r,'first45_group_kWh',s,u,r['run_id'],'job')
            a.plot(float(s),j,'D',ms=6,color='white')
            a.text(float(s)-.76,j,f'{float(s):.2f}',color='white',ha='right',va='center')
finish(fig,n)
n='dispersion'
fig,axs=start(1,2,13.6,6.7,bottom=.185,top=.71,wspace=.28)
headers(fig,'多机作业    同窗最高单机的偏离与分项贡献','41 次多机作业，199 个完整相对刻钟。橙色为最高单机 K 超过组均 40 W 的刻钟。','按同期 K 最高的同一台取分项偏差，40 W 仅作描述')
for i,(x,y)in enumerate([('mean_K_W','gap_W'),('dG_W','dCp_W')]):
    a=axs[i];a.grid(axis='x',color=grid)
    v=[(r[x],r[y])for r in G]
    for r,(x0,y0)in zip(G,v):register(n,x+'-'+y,r,'above40='+r['above_40'],x0,'W/node',y0,'W/node')
    a.scatter([float(t[0])for t in v],[float(t[1])for t in v],color=[orange if r['above_40']=='True'else blue for r in G],s=27,alpha=.8,zorder=3,edgecolors='white',linewidths=.5)
    a.set_title(['同期组均水平与偏离','同一台的 G 与 Cp 偏离'][i],loc='left',fontsize=12,weight='bold',pad=13)
    a.set_xlabel(['同期组均 K (W/台)','该机 G 减组均 G (W)'][i],labelpad=11)
    a.set_ylabel(['同窗最高单机 K 减组均 K (W)','该机 Cp 减组均 Cp (W)'][i])
    if not i:a.axhline(40,color=orange,ls='--')
    else:a.plot([-8,42],[48,-2],ls='--',color=orange)
finish(fig,n)
n='budget';fig,axs=start(1,2,14,6.75,left=.07,bottom=.175,top=.706,wspace=.27)
headers(fig,'30 kW    十台 SD-01 同幅复制的供电临界点','每台预留 0 或 40 W。前 120 格为每次前六小时，滚动小时每刻钟推进。右图比较 18 项分路假设中的最大余量。','预算只作条件试算，未验证真实同期性与接入容量')
for i,a in enumerate(axs):
    k=['Rp_W','best_margin_W'][i]
    a.set_xticks(range(6),['冻结','各全段','小时','滚动小时','前 120 格','全部 135 格'],fontsize=9.5)
    a.set_title(['Rp 上限 (W/台)','整批最佳余量 (W)'][i],fontsize=12,weight='bold',pad=13,loc='left')
    for j,c in enumerate([teal,orange]):
        v=[t for t in C if t['hosts']=='10'and t['reserve_W']==str(j*40)]
        guard([t['scale']for t in v]==['frozen','full','hour','rolling','q15','all_q'],'scale order')
        series=[float(t[k])for t in v]
        a.plot(range(6),series,marker='o',lw=2,color=c,label=f'预留 {40*j} W/台')
        for idx,(y,r) in enumerate(zip(series,v)):
            register(n,k,r,'reserve_W='+r['reserve_W'],r['scale'],'scale',r[k],['W/node','W/batch'][i])
            a.annotate(f'{y:+.3f}'if i and abs(y)<3 else (f'{y:.2f}'if not i else f'{y:+.0f}'),
                       (idx,y),xytext=(0,10 if j==0 else -16),textcoords='offset points',ha='center',color=c,fontsize=9)
    a.set_xlim(-.45,5.45);a.set_ylim(*[(112,320),(-650,1100)][i])
    if i:a.axhline(0,color=ink,lw=1)
axs[0].legend(frameon=False,ncol=2,loc='lower left',fontsize=9.5)
finish(fig,n)
guard(pics==seen,'incomplete image set')
clipped=[]
for r in source_points:
    if r['figure']!='hist_sd02_pattern.png':continue
    if not 2120<=float(r['y'])<=2860:
        clipped.append(dict(**r,original_ylim_W='2120..2860',revision_ylim_W='1900..2860'))
guard(clipped,'expected original-axis diagnostic')
table(A/'axis_diagnostic.csv',clipped)
table(A/'points.csv',source_points)
table(A/'fonts.csv',glyphs)
table(A/'figures.csv',report)
env=dict(os=platform.system(),release=platform.release(),arch=platform.machine(),python=platform.python_version(),
        mpl=mpl.__version__,backend=mpl.get_backend(),numpy=np.__version__,pillow=PIL.__version__,
        freetype=ft2font.__freetype_version__,font_family=family,faces=list(faces.values()),
        input_version='ba7c2bb89321d3fa19677b863f71515d3445293b',previous_review_sha256=digest(old),
        original_manifest_sha256=digest(base),sources_verified=len(inputs),segments_verified=len(S),
        unique_segments=sum(len(v) for v in groups.values()),previous_non_png_equal=112,previous_png_different=9,
        redrawn=len(seen),point_rows=len(source_points),cross_system_tested=False)
(A/'environment.json').write_text(json.dumps(env,indent=2,ensure_ascii=False)+'\n',encoding='utf8',newline='\n')
guard(all(r['render_status']=='PASS'for r in report),'check fonts.csv for unavailable characters')
print('PASS',len(seen),len(source_points))
