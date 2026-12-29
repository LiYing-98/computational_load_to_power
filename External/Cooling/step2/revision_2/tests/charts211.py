"""Plot the published numerical outputs only. Times in the load step start at the IT increase."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from functools import lru_cache
import os,sys,json
root=Path(sys.argv[1])
folder=root/"figures"
folder.mkdir()
blue="#12354F";dx="#685098";fc="#007B70";gold="#BF571F";axis="#4D6577";tint="#E7F3F2";grid="#DAE5ED";ink="#223951"
fonts=Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"
@lru_cache(None)
def font(sz,bold):
    for path in [os.environ.get("C211_FONT"),fonts/("msyhbd.ttc" if bold else "msyh.ttc"),
                 fonts/("Dengb.ttf" if bold else "Deng.ttf"),"/System/Library/Fonts/PingFang.ttc",
                 "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"]:
        if path and Path(path).exists():return ImageFont.truetype(str(path),sz)
    raise RuntimeError("Set C211_FONT to a Chinese OpenType font")
def tx(x,y,s,size=29,c=ink,bold=False,anchor="lm"):
    draw.text((x,y),str(s),font=font(size,bold),fill=c,anchor=anchor)
def page(h):
    global img,draw
    img=Image.new("RGB",(1820,h),"white");draw=ImageDraw.Draw(img)
def line(points,c,w=5):
    draw.line(points,fill=c,width=w,joint="curve")
def get(v,tag):
    return json.loads((root/v/(tag+".json")).read_text("utf8"))
def leg(x,y,label,c):
    draw.rectangle((x,y-10,x+38,y+10),fill=c)
    tx(x+55,y,label,28,c,True)
page(785)
tx(15,44,"独立热上限 400 kW 时，两种微扰产生相同的冷源序列",43,blue,True)
tx(15,108,"C 组    /    每格 1 分钟    /    固定策略与能力策略逐分钟相同",30,axis)
leg(1320,110,"自然冷却",fc)
leg(1562,110,"机械制冷",dx)
labels=[("v2.1.0","old","0.0"),("v2.1.1   0%","new","0.0"),("v2.1.1   0.1%","new","0.001"),("v2.1.1   0.5%","new","0.005"),("v2.1.1   1%","new","0.01")]
x0=294
pitch=21
end=x0+62*pitch
draw.rectangle((x0+60*pitch-4,159,end+6,665),fill="#FCEFD9")
tx(1704,187,"前60分钟",25,axis,True,"mm")
for i in [1,10,20,30,40,50,60,62]:
    tx(x0+(i-.5)*pitch,187,str(i),24,axis,True,"mm")
for i,(label,v,b)in enumerate(labels):
    y=251+i*82
    tx(14,y,label,31,blue,i==3)
    data=[get(v,p+"_"+k+"_400_"+b) for p in ("fixed","capacity") for k in ("T","IT")]
    assert len({tuple(a["mode"]for a in d)for d in data})==1
    for n,a in enumerate(data[0]):
        x=x0+n*pitch
        draw.rectangle((x,y-24,x+pitch-3,y+24),fill=fc if a["mode"]=="FC" else dx)
    count=sum(a["switches"]for a in data[0][:60])
    tx(1704,y,str(count)+" 次",34,blue,True,"mm")
tx(15,642,"时间从 1 开始",26,axis)
tx(1510,641,"恢复段",25,gold,True,"rm")
line([(1525,640),(1575,640),(1575,618)],gold,3)
line([(14,682),(1790,682)],grid,3)
tx(14,736,"第 61 分钟 IT 降至 404 kW，0.5% 时恢复 FC。1% 需更大余量，到第 62 分钟 IT 降至 400 kW 才恢复。",29,blue)
img.save(folder/"reentry.png")
page(1125)
a=get("new","fixed_150_614_5s")["second"]
steps=a["segments"]
tx(10,40,"低温阶跃后的升温、限能力运行与恢复",43,blue,True)
tx(11,108,"14.99℃    /    IT 从 150 增至 614 kW    /    5 秒控制步    /    t = 0 为阶跃时刻",28,axis)
def panel(x,y,width,height,title,span,ticks,abscissa,values,zone=None):
    tx(x-66,y-58,title,30,blue,True)
    lo,hi=ticks[0],ticks[-1]
    def xx(t):return x+width*t/span
    def yy(v):return y+height*(hi-v)/(hi-lo)
    if zone:draw.rectangle((xx(zone[0]),y,xx(zone[1]),y+height),fill=tint)
    for tick in ticks:
        line([(x,yy(tick)),(x+width,yy(tick))],grid,2)
        tx(x-15,yy(tick),tick,25,axis,False,"rm")
    for tick in abscissa:
        tx(xx(tick),y+height+33,tick,25,axis,False,"mm")
    line([(x,y),(x,y+height),(x+width,y+height)],axis,2)
    for k,c,w in values:
        pts=[]
        for a in steps:
            t=a["start_s"]
            if t>=span:break
            pts.extend([(xx(t),yy(a["T0_C"] if k=="T1_C"else a[k])),
                        (xx(t+a["duration_s"]),yy(a[k]))])
        line(pts,c,w)
    return xx,yy
leg(100,186,"请求",dx);leg(290,186,"FC 上限",gold);leg(535,186,"热负荷",blue);leg(780,186,"实际移热",fc)
panel(100,300,930,266,"热功率（kW 热）   /   前 40 秒",40,[250,350,450,550,650],[0,5,10,15,20,25,30,35,40],
      [("Q_req_kW",dx,5),("Q_load_kW",blue,4),("Q_FC_max_kW",gold,8),("Q_act_kW",fc,4)])
panel(1175,300,577,266,"制冷电功率（kW）   /   前 40 秒",40,[40,60,80,100,120],[0,10,20,30,40],[("P_cool_kW",fc,6)])
leg(1170,186,"两侧输送合计",fc)
xx,yy=panel(122,754,1626,248,"室温（℃）   /   全部 900 秒",900,[24,24.03,24.06,24.09],[0,60,150,240,330,450,600,750,900],[("T1_C",blue,6)],(5,330))
tx(xx(30),yy(24.080),"峰值 24.081566℃",27,blue,True)
tx(xx(97),yy(24.022),"浅色区为限能力时段",26,fc,True)
tx(xx(350),yy(24.049),"330 秒后重新满足请求",28,fc,True)
tx(xx(890),yy(24.019),"末温 24.000912℃",27,blue,True,"rm")
tx(1750,1090,"阶跃后时间（s）",25,axis,False,"rm")
img.save(folder/"transient.png")
