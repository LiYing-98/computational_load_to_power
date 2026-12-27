from base import *
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as pp
from matplotlib.font_manager import fontManager
from matplotlib.ticker import FuncFormatter
import numpy as np
names={f.name for f in fontManager.ttflist}
font=next((x for x in ('Microsoft YaHei','Noto Sans CJK SC','Source Han Sans SC','SimHei','PingFang SC') if x in names),None)
if not font:raise RuntimeError('Chinese sans serif font required')
ink='#142e40';blue='#185e9d';jade='#007b74';gray='#557080';red='#b9402e';gold='#b06619';light='#e6edf0'
mpl.rcParams.update({'font.family':font,'font.size':11,'axes.unicode_minus':False,'axes.spines.right':False,
  'axes.spines.top':False,'axes.spines.left':False,'axes.edgecolor':'#ccd8dc','xtick.color':gray,'ytick.color':gray,
  'text.color':ink,'axes.labelcolor':gray,'axes.titlecolor':ink,'axes.titleweight':'bold','axes.titlepad':12,
  'xtick.major.size':0,'ytick.major.size':0,'figure.dpi':100,'savefig.dpi':168})
def heading(fig,tag,title,sub):
    fig.text(.035,.945,tag,fontsize=11,color=jade,weight='bold',va='top')
    fig.text(.035,.899,title,fontsize=20,weight='bold',va='top')
    fig.text(.035,.834,sub,fontsize=11.5,color=gray,va='top')
def foot(fig,t):
    fig.text(.035,.035,t,fontsize=10,color=gray,va='bottom',linespacing=1.5)
def grid(ax,axis='y'):
    ax.set_axisbelow(True);ax.grid(True,axis=axis,color=light,lw=.85)
def finish(fig,n):
    fig.savefig(at('figures/'+n+'.png'),facecolor='white',metadata={'Software':'Training Step6 exp_1 revision'})
    pp.close(fig)
