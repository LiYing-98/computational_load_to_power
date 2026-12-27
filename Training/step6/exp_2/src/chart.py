"""Figure style shared by the observational and planning plates."""
from pathlib import Path
import os,csv
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
navy='#142f48';teal='#007c78';amber='#bd521e';blue='#1765a2';red='#b32639';dim='#475e71';gray='#dee6ea'
font=next((k for k in ['Microsoft YaHei','Noto Sans CJK SC','SimHei','Source Han Sans SC','PingFang SC']
           if k in {v.name for v in fm.fontManager.ttflist}),None)
if not font:raise ValueError('install a CJK font listed in chart.py')
plt.rcParams.update({'font.family':font,'font.size':10,'text.color':navy,'axes.labelcolor':dim,
'axes.edgecolor':gray,'ytick.color':dim,'xtick.color':dim,'axes.spines.right':False,
'axes.spines.top':False,'axes.unicode_minus':False,'figure.facecolor':'white',
'axes.titleweight':'bold','axes.titlecolor':navy,'grid.color':gray,'axes.axisbelow':True})
def table(n):
    with (ROOT/n).open('r',encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def plate(title,sub,id,h=7):
    f=plt.figure(figsize=(12,h))
    f.text(.045,1-.38/h,title,fontsize=18,weight='bold',ha='left')
    f.text(.045,1-.71/h,sub,fontsize=10.4,color=dim)
    f.text(.956,1-.39/h,id,ha='right',color=teal,fontsize=14,weight='bold')
    return f
def done(f,file,footer):
    f.text(.045,.14/f.get_figheight(),footer,color=dim,size=9,va='bottom',linespacing=1.55)
    f.savefig(ROOT/'figures'/file,dpi=170)
    plt.close(f)
