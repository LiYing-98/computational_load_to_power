"""Typeset the reviewed fixed results. Re-evaluate the prose before using with other data."""
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor as color
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.lib.textsplit import wordSplit
from jp_io import *
import os, re, subprocess, argparse,shutil
from pypdf import PdfReader
for name,file in [('D','Deng.ttf'),('B','Dengb.ttf'),('L','arial.ttf'),('N','arialbd.ttf')]:
    fm.registerFont(TTFont(name,os.environ.get('JP_FONT_'+name,'C:/Windows/Fonts/'+file)))
W,H=A4
M=43;A=W-2*M
ink='#122F43';grey='#466373';teal='#007969';gold='#B75222';line='#D4E2E6';pale='#EAF5F3'
def txt(x,y,s,size=10,font='D',c=ink,how='left'):
    d.setFillColor(color(c));d.setFont(font,size)
    {'left':d.drawString,'right':d.drawRightString,'center':d.drawCentredString}[how](x,y,str(s))
def rect(x,y,w,h,c):
    d.setFillColor(color(c));d.rect(x,y,w,h,stroke=0,fill=1)
def rule(x,y,w,c=line,h=.6):rect(x,y,w,h,c)
def split(s,w,size,font):
    bits=re.findall(r'[A-Za-z0-9_./%:+,×⁻¹³-]+|.',s);result=[];cur=''
    for bit in bits:
        if fm.stringWidth(cur+bit,font,size)>w and bit not in '、，。：；！）。':
            result.append(cur);cur=''
        cur+=bit
    if cur:result.append(cur)
    return result
def para(y,s,f='D',sz=11.1,c=ink,leading=18):
    for text in split(s,A-4,sz,f):
        txt(M,y-sz,text,sz,f,c);y-=leading
    return y-10
def grid(y,lines):
    data=[z.strip('|').split('|') for z in lines];align=data.pop(1)
    f=10.6
    def calc():
        return [max(fm.stringWidth(r[i],'B' if j==0 else 'D',f) for j,r in enumerate(data))+14 for i in range(len(align))]
    while sum(calc())>A:f-=.2
    assert f>8,(f,lines)
    widths=calc();bonus=(A-sum(widths))/len(widths)
    for j,row in enumerate(data):
        height=25 if j==0 else 24
        if j==0 or j%2:rect(M,y-height,A,height,ink if not j else '#F0F5F7')
        x=M
        for i,t in enumerate(row):
            right=align[i].endswith(':');w=widths[i]+bonus
            txt(x+(w-7 if right else 7),y-height+7,t,f,'B' if j==0 else 'D','#FFFFFF' if j==0 else ink,'right' if right else 'left')
            x+=w
        y-=height
    rule(M,y,A)
    return y-14
def day():
    base=R/'results/batch_A/mixed'
    rows=table(base/'windows_15min.csv')
    assert len(rows)==96
    left=29;bot=23;wd=A-40;ht=119
    for v in (0,10,20,30,40):
        y=bot+ht*v/45;rule(left,y,wd);txt(left-7,y-3,v,8,'L',grey,'right')
    for v in range(0,25,3):txt(left+wd*v/24,7,f'{v:02d}:00',8,'L',grey,'center')
    txt(0,160,'kW',9,'N',grey)
    for i,(k,label,col) in enumerate([('center','入口',ink),('it','IT 合计',teal),('cooling','制冷电功率',gold)]):
        x=267+74*i;rule(x,164,12,col,2);txt(x+17,161,label,9,'B',col)
        path=d.beginPath()
        for j,r in enumerate(rows):
            x=left+wd*j/96;y=bot+ht*float(r[k+'_kW'])/45
            (path.lineTo if j else path.moveTo)(x,y);path.lineTo(x+wd/96,y)
        d.setStrokeColor(color(col));d.setLineWidth(1.65);d.drawPath(path)
    x=left+wd*48.5/96;y=bot+ht*40.267941/45
    d.setFillColor(color(gold));d.circle(x,y,3,fill=1,stroke=0)
    txt(x+7,y+6,'12:00   40.268 kW',9,'N',gold)
def methods():
    rows=table(R/'results/batch_A/mixed/method_coverage.csv')
    for i,g in enumerate(('A','D')):
        y=56-i*25
        rr=[r for r in rows if r['group_id']==g]
        e=[float(r['gpu_kWh']) for r in rr]
        vals=[sum(e[:2]),sum(e[2:4]),sum(e[4:6])]
        x=72;txt(0,y+6,'A   P0010' if i==0 else 'D   P0123',9,'N',ink)
        for j,(v,col) in enumerate(zip(vals,(ink,teal,gold))):
            w=v/sum(vals)*355
            rect(x,y,w-1,18,col)
            txt(x+w/2,y+6,f'{100*v/sum(vals):.1f}%',8.5,'N','#FFFFFF','center')
            x+=w
        txt(A-2,y+6,f'{sum(vals):.3f} kWh',9,'N',ink,'right')
    for j,(name,col) in enumerate([('原模型与参考',ink),('低负荷与零需求代理',teal),('内插与高段插值',gold)]):
        x=72+j*134;rect(x,7,8,8,col);txt(x+13,7,name,9,'D',grey)
def domain():
    rows=table(R/'results/batch_A/mixed/raw_inference/support_intervals.csv')
    left=62;wd=A-85
    for j,g in enumerate(('P0010','P0123')):
        y=58-j*22;sr=[r for r in rows if r['ref_id']==g]
        txt(0,y+3,g,9.5,'N')
        rect(left,y,wd,13,'#E99B68');rect(left,y,wd*float(sr[0]['rho_min']),13,'#9DB4C5')
        for r in sr:
            a,b=map(float,[r['rho_min'],r['rho_max']])
            rect(left+wd*a,y,wd*(b-a),13,teal)
        rect(left+wd-1,y-1,2,15,ink)
    for v in range(0,101,20):txt(left+wd*v/100,24,str(v)+'%',8.4,'L',grey,'center')
    for j,(label,col) in enumerate([('低段及零需求代理','#9DB4C5'),('原模型可用',teal),('插值','#E99B68'),('参考点',ink)]):
        x=left+110*j;rect(x,3,8,8,col);txt(x+12,3,label,9,'D',grey)
charts={'day':(day,176),'methods':(methods,83),'domain':(domain,78)}
def page(no,title,body):
    d.bookmarkPage(str(no));d.addOutlineEntry(title,str(no))
    rect(M,H-34,20,4,teal)
    txt(M+28,H-35,'算电协同研究    /    JointPower   Step1',10,'B',ink)
    txt(W-M,H-35,'R1a   +   R1b      /      2026.12.29',9,'N',grey,'right')
    rule(M,H-49,A)
    if no==1:
        txt(M,H-86,'训练与在线推理混合站的单日功率联算',23,'B',ink)
        txt(M,H-113,'专项修订研究报告     /     原基准复算与规划接口验证',12,'B',teal)
        y=H-134
    else:
        txt(M,H-86,title,20,'B',ink)
        y=H-106
    foot=''
    for el in body.strip().split('\n\n'):
        el=el.strip().replace('**','')
        if el.startswith('> '):
            foot=el[2:];continue
        if el.startswith('|'):y=grid(y,el.splitlines())
        elif el.startswith('### '):
            txt(M,y-16,el[4:],14,'B',teal);y-=28
        elif el.startswith('!['):
            caption,name=re.fullmatch(r'!\[(.*)\]\(figures/(.+)\.png\)',el).groups()
            txt(M,y-10,caption,10,'B',grey);y-=16
            plot,height=charts[name];d.saveState();d.translate(M,y-height);plot();d.restoreState()
            y-=height+8
        else:
            lead=el==body.strip().split('\n\n')[0].replace('**','')
            y=para(y,el,'B' if lead else 'D',12.5 if lead else 12,ink,20.8 if no in (4,6,7) else 21.4)
    text=split(foot,A-20,9.1,'D')
    top=56+13*len(text)
    print(no,round(y-top,1),'pt bottom margin')
    rect(M,47,A,top-47,pale);rule(M,47,2.2,teal,top-47)
    for i,r in enumerate(text):txt(M+10,top-13-i*13,r,9.1,'D',grey)
    txt(M,26,'人工情景与数学复算    /    供独立科研审查',9,'D',grey)
    txt(W-M,26,f'{no:02d}   /   08',9,'N',teal,'right')
    d.showPage()
    return round(y-top,1)
if __name__=='__main__':
    cli=argparse.ArgumentParser();cli.add_argument('--out',type=Path,required=True)
    out=cli.parse_args().out;out.mkdir(parents=True,exist_ok=False);fig=out/'figures';fig.mkdir()
    md=(R/'report.md').read_text('utf8')
    (out/'report.md').write_text(md,'utf8')
    for name,(plot,height) in charts.items():
        d=canvas.Canvas(str(fig/(name+'.pdf')),pagesize=(A,height),invariant=1);plot();d.showPage();d.save()
        subprocess.run(['pdftoppm','-png','-r','200','-singlefile',str(fig/(name+'.pdf')),str(fig/name)],check=True)
    dest=out/'report.pdf';d=canvas.Canvas(str(dest),pagesize=A4,invariant=1)
    d.setTitle('JointPower Step1 专项修订研究报告');d.setAuthor('JointPower · 算电协同研究')
    margins=[]
    for n,b in enumerate(re.split(r'(?m)^## ',md)[1:],1):
        title,body=b.split('\n',1);margins.append(page(n,title,body))
    d.save()
    reader=PdfReader(dest)
    assert len(reader.pages)==8
    assert all(len(x.extract_text())>300 for x in reader.pages)
    assert min(margins)>0
