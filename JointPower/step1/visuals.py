"""Vector figures from one JointPower run, in local time, no time smoothing."""
import csv, os, json, subprocess
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.pagesizes import A4

def font(label,file):
    pdfmetrics.registerFont(TTFont(label,os.environ.get('JP_FONT_'+label,str(Path('C:/Windows/Fonts')/file))))
font('Regular','Deng.ttf')
font('Bold','Dengb.ttf')
font('Latin','arial.ttf')
font('Num','arialbd.ttf')
W,H=A4
L=39
B=W-2*L
NAVY='#142E4C'; INK='#1B344B'; GRAY='#496379'; PALE='#EEF4F7'; LINE='#D5E0E7'
OCEAN='#176C99'; BLUE='#2B80B1'; TEAL='#007D74'; AQUA='#5EC5B5'; AMBER='#F4B54C'
RED='#BF4A2B'; ORANGE='#E67636'; PURPLE='#7563A9'; WHITE='#FFFFFF'
STEP=Path(__file__).resolve().parent

def table(p):
    with p.open(encoding='utf-8-sig',newline='') as fp:return list(csv.DictReader(fp))
def cols(rows,k):return [float(x[k]) for x in rows]
def sub(a,b):return [x-y for x,y in zip(a,b,strict=True)]
def plus(a,b):return [x+y for x,y in zip(a,b,strict=True)]
def write(path,records):
    with path.open('w',encoding='utf8',newline='') as fp:
        w=csv.DictWriter(fp,records[0].keys());w.writeheader();w.writerows(records)

class Pen:
    def __init__(self,c,h=H,left=0,top=0):
        self.c=c;self.h=h;self.left=left;self.top=top
    def xy(self,x,y):return self.left+x,self.h-self.top-y
    def text(self,x,y,s,size=9,color=INK,style='Regular',align='left'):
        c=self.c
        c.setFillColor(HexColor(color));c.setFont(style,size)
        xx,yy=self.xy(x,y)
        {'left':c.drawString,'right':c.drawRightString,'center':c.drawCentredString}[align](xx,yy,str(s))
    def line(self,x,y,r,b,col=LINE,width=.55,dash=None):
        c=self.c;c.saveState();c.setStrokeColor(HexColor(col));c.setLineWidth(width)
        if dash:c.setDash(dash)
        c.line(*self.xy(x,y),*self.xy(r,b));c.restoreState()
    def box(self,x,y,w,h,color):
        self.c.setFillColor(HexColor(color))
        self.c.rect(*self.xy(x,y+h),w,h,fill=1,stroke=0)
    def dot(self,x,y,color,r=2.6):
        self.c.setFillColor(HexColor(color));self.c.circle(*self.xy(x,y),r,fill=1,stroke=0)

class Panel:
    def __init__(self,p,top,bottom,limits,ticks,label,clock=False):
        self.p=p;self.a=top;self.b=bottom;self.limits=limits
        p.text(0,top-8,label,9,GRAY,'Bold')
        for v in ticks:
            y=self.Y(v)
            p.line(self.X(0),y,self.X(24),y,GRAY if v==0 else LINE,.7 if v==0 else .48)
            p.text(33,y+2.9,f'{v:g}',8.3,GRAY,'Latin','right')
        for t in range(0,25,3):
            x=self.X(t)
            p.line(x,top,x,bottom,LINE,.38,[1.7,2])
            if clock:p.text(x,bottom+12,f'{t:02d}:00',8.2,GRAY,'Latin','center')
    def X(self,t):return 39+(B-52)*t/24
    def Y(self,v):
        lo,hi=self.limits
        return self.b-(self.b-self.a)*(v-lo)/(hi-lo)
    def path(self,v):
        pts=[]
        for i,n in enumerate(v):
            pts.extend([(self.X(i/4),self.Y(n)),(self.X((i+1)/4),self.Y(n))])
        return pts
    def trace(self,v,col,width=1.55,dash=None):
        p=self.p;c=p.c;c.saveState();c.setLineJoin(1);c.setStrokeColor(HexColor(col));c.setLineWidth(width)
        if dash:c.setDash(dash)
        g=c.beginPath();pts=self.path(v);g.moveTo(*p.xy(*pts[0]))
        for xy in pts[1:]:g.lineTo(*p.xy(*xy))
        c.drawPath(g);c.restoreState()
    def stack(self,fields):
        start=[0]*96;p=self.p;c=p.c
        for values,color in fields:
            end=plus(start,values)
            path=self.path(end)+self.path(start)[::-1]
            g=c.beginPath();g.moveTo(*p.xy(*path[0]))
            for xy in path[1:]:g.lineTo(*p.xy(*xy))
            g.close()
            c.setFillColor(HexColor(color));c.drawPath(g,stroke=0,fill=1)
            start=end
        return start
    def tag(self,v,i,text,col,dx,dy):
        x=self.X((i+.5)/4);y=self.Y(v[i]);p=self.p
        p.dot(x,y,col)
        p.line(x,y,x+dx,y+dy,col,.7)
        width=pdfmetrics.stringWidth(text,'Bold',8.8)
        left=x+dx+2 if dx>=0 else x+dx-2-width
        p.box(left-2,y+dy-7,width+4,12,WHITE)
        p.text(left,y+dy+2,text,8.8,col,'Bold')

def legend(p,labels,y=10,x=0,pad=15):
    for text,color,shape in labels:
        if shape=='box':p.box(x,y-7,11,7,color)
        else:p.line(x,y-3,x+12,y-3,color,1.8,[4,2] if shape=='dash' else None)
        p.text(x+16,y,text,8.8,INK,'Bold')
        x+=pdfmetrics.stringWidth(text,'Bold',8.8)+16+pad
    if x-pad>B+1:raise ValueError('legend too wide')

HEIGHTS={'01_mix':193,'02_jobs':292,'03_increment':214,'04_shift':237,'05_residual':112,'06_weather':310,'07_pue':279}

class Charts:
    def __init__(self,run,kit):
        self.run=run
        raw=table(run/'evidence.csv')
        self.cases={c:[r for r in raw if r['case_id']==c] for c in dict.fromkeys(r['case_id'] for r in raw)}
        self.demand=table(kit/'data/demand.csv')
        self.jobs=json.loads((kit/'data/train_base.json').read_text(encoding='utf8'))['jobs']
        self.pue=table(run/'pue.csv')
        self.figdata=[{**r,**{c+'_'+k:w[i][k] for c,w in self.cases.items() for k in
                       ('infer_kW','train_kW','active_train_hosts','shared_kW','it_kW','cooling_kW','other_aux_kW','supply_loss_kW','center_kW','T_out_C','T_end_C','Q_load_kWth','cop')},
                       'fixed_kW':self.pue[i]['fixed_kW'],'matched_kW':self.pue[i]['matched_kW']} for i,r in enumerate(self.demand)]
    def v(self,c,k='center_kW'):return cols(self.cases[c],k)
    def delta(self,c,k='center_kW',base='E3'):return sub(self.v(c,k),self.v(base,k))
    def draw(self,p,name):
        if name=='01_mix':
            series=[('推理服务器','infer',OCEAN),('训练服务器','train',ORANGE),('机外 IT','shared',PURPLE),
                  ('制冷','cooling',AQUA),('辅助','other_aux',AMBER),('损耗','supply_loss','#9CACC2')]
            legend(p,[(a,c,'box') for a,b,c in series]+[('入口',NAVY,'line')],pad=12)
            m=Panel(p,34,172,(0,900),[0,200,400,600,800],'平均有功功率  /  kW',True)
            top=m.stack([(self.v('E3',b+'_kW'),c) for a,b,c in series])
            e=self.v('E3')
            assert max(map(abs,sub(top,e)))<1e-8
            m.trace(e,NAVY,1.5)
            m.tag(e,53,'13:15   795.22 kW',NAVY,32,-13)
            p.text(54,135,'推理服务器',11,WHITE,'Bold')
        if name=='02_jobs':
            p.text(0,11,'各服务相对需求  /  %',9,GRAY,'Bold')
            p.text(B-4,11,'100% 对应该部署请求供应充分',8.5,GRAY,'Regular','right')
            for i,(k,color) in enumerate(zip('ABCD',(OCEAN,TEAL,PURPLE,RED))):
                y=18+38*i
                m=Panel(p,y,y+29,(0,105),[0,100],'')
                m.trace([a*100 for a in cols(self.demand,k)],color,1.65)
                p.text(2,y+17,k,10.5,color,'Num')
            p.text(0,180,'作业占用的主机',9,GRAY,'Bold')
            for i,name in enumerate(['T01–04','T05–08']):
                y=187+i*18
                p.text(0,y+10,name,8.3,GRAY,'Latin')
                p.box(m.X(0),y,m.X(24)-m.X(0),14,PALE)
                for job in self.jobs:
                    j=job['job']
                    if j.startswith('S' if i==0 else 'L'):
                        x=m.X(job['start_s']/3600);end=m.X(job['end_s']/3600)
                        p.box(x,y,end-x,14,TEAL if i==0 else RED)
                        p.text((x+end)/2,y+10,j,8.7,WHITE,'Num','center')
            m=Panel(p,242,274,(0,8),[0,4,8],'在运训练机  /  台',True)
            m.stack([(self.v('E3','active_train_hosts'),AMBER)])
            m.trace(self.v('E3','active_train_hosts'),RED,1.1)
        if name=='03_increment':
            legend(p,[('E2 纯训练入口',NAVY,'line'),('E3 减 E1 的入口增量',TEAL,'line'),('训练服务器',ORANGE,'dash')])
            m=Panel(p,36,116,(0,48),[0,15,30,45],'有功功率  /  kW')
            m.trace(self.v('E2'),NAVY)
            m.trace(self.delta('E3',base='E1'),TEAL)
            m.trace(self.v('E3','train_kW'),ORANGE,1.5,[3,2])
            m.tag(self.v('E2'),54,'13:30   41.90',NAVY,32,-9)
            a=Panel(p,146,195,(0,8),[0,4,8],'E3 减 E1 的设施用电增量  /  kW',True)
            a.stack([(self.delta('E3',k+'_kW','E1'),v) for k,v in [('cooling',AQUA),('supply_loss',PURPLE)]])
            legend(p,[('制冷',AQUA,'box'),('损耗',PURPLE,'box')],137,366)
        if name=='04_shift':
            legend(p,[('E3 基准',NAVY,'line'),('E4 提前 10 小时',RED,'dash')])
            m=Panel(p,36,131,(630,835),[650,700,750,800],'入口有功功率  /  kW')
            e=self.v('E3');a=self.v('E4')
            m.trace(e,NAVY,1.6);m.trace(a,RED,1.35,[4,2])
            m.tag(e,53,'E3   795.22',NAVY,-30,-13)
            m.tag(a,53,'E4   769.16',RED,34,-16)
            m.tag(a,15,'03:45   679.16',RED,7,-24)
            p.text(B-6,26,'两条曲线均在 13:15 达峰',9,GRAY,'Bold','right')
            m=Panel(p,163,218,(-32,32),[-25,0,25],'同窗差 E4 减 E3  /  kW',True)
            for i,n in enumerate(self.delta('E4')):
                if n:p.box(m.X(i/4),min(m.Y(n),m.Y(0)),m.X(.25)-m.X(0)+.02,abs(m.Y(n)-m.Y(0)),ORANGE if n>0 else TEAL)
            p.text(m.X(5.1),176,'移入凌晨',9,RED,'Bold')
            p.text(m.X(15),211,'移出午间',9,TEAL,'Bold')
        if name=='05_residual':
            legend(p,[('IT',OCEAN,'box'),('制冷',AQUA,'box'),('损耗',PURPLE,'box')],10,340)
            m=Panel(p,24,93,(0,2.45),[0,1,2],'同窗差 E6 减 E3  /  kW',True)
            m.stack([(self.delta('E6',k+'_kW'),col) for k,col in [('it',OCEAN),('cooling',AQUA),('supply_loss',PURPLE)]])
            m.tag(self.delta('E6'),55,'13:45   +2.101 kW',NAVY,18,-8)
        if name=='06_weather':
            legend(p,[('E5L  降温 3℃',BLUE,'line'),('E3  基准',NAVY,'line'),('E5H  升温 3℃',RED,'line'),('室温',TEAL,'dash')])
            for k,y,b,lim,ticks,lab in [('T_out_C',37,96,(21,40),[24,30,36],'室外干球与窗末室温  /  ℃'),
                ('cooling_kW',127,193,(75,185),[80,110,140,170],'制冷整机电输入  /  kW'),
                ('center_kW',224,291,(625,830),[650,700,750,800],'入口有功功率  /  kW')]:
                a=Panel(p,y,b,lim,ticks,lab,b==291)
                for c,col in [('E5L',BLUE),('E3',NAVY),('E5H',RED)]:
                    a.trace(self.v(c,k),col,1.35)
                if k=='T_out_C':
                    a.trace(self.v('E3','T_end_C'),TEAL,1.2,[4,2])
                    p.text(B-4,27,'三档室温均为 24℃',8.6,TEAL,'Bold','right')
        if name=='07_pue':
            legend(p,[('E3 联合计算',NAVY,'line'),('固定 1.30',RED,'line'),('同日匹配 1.292299',TEAL,'dash')])
            e=self.v('E3')
            m=Panel(p,38,140,(620,830),[650,700,750,800],'入口有功功率  /  kW')
            m.trace(e,NAVY,1.7)
            a=Panel(p,173,260,(-31,31),[-25,0,25],'固定比值法减 E3  /  kW',True)
            for k,col,dash in [('fixed_kW',RED,None),('matched_kW',TEAL,[4,2])]:
                v=cols(self.pue,k)
                m.trace(v,col,1.25,dash)
                a.trace(sub(v,e),col,1.35,dash)
            m.tag(e,53,'联合峰值 795.22',NAVY,19,-13)
            a.tag(sub(cols(self.pue,'fixed_kW'),e),12,'03:00   +27.14',RED,30,-10)
            a.tag(sub(cols(self.pue,'matched_kW'),e),58,'14:30   -24.72',TEAL,26,6)
    def export(self,dest):
        dest.mkdir(exist_ok=True,parents=True)
        write(dest/'curves.csv',self.figdata)
        write(dest/'jobs.csv',[{k:j[k] for k in ('job','configuration','start_s','end_s')} for j in self.jobs])
        for k,height in HEIGHTS.items():
            path=dest/(k+'.pdf')
            c=canvas.Canvas(str(path),pagesize=(B+22,height+24),invariant=True)
            c.setTitle('JointPower  |  '+k);c.setAuthor('JointPower')
            self.draw(Pen(c,height+24,11,12),k)
            c.showPage();c.save()
            subprocess.run(['pdftoppm','-png','-singlefile','-r','190',str(path),str(path.with_suffix(''))],check=True)
