"""Draw unpooled curves before any window summaries. Short tails kept visible."""
from draw import *
def main():
    orig=[r for r in get('quarter.csv')if r['group_id']=='single_SD']
    data=[]
    for x in orig:
        a=D(x['start_us'])/D('3.6e9');b=a+D(x['nominal_us'])/D('3.6e9')
        g=D(x['G_W_per_node']);c=D(x['C_proxy_W_per_node'])
        data.append(dict(run_id=x['run_id'],i=x['i'],start_h=a,end_h=b,valid_s=D(x['GC_proxy_us'])/10**6,
             status=x['status'],G_W=g,C_proxy_W=c,known_W=g+c,conditional_W=g+c+240,mask_sha256=x['mask_sha256']))
    write('figures/windows.csv',data)
    runs=sorted({v['run_id']for v in data})
    fig,aa=pp.subplots(len(runs),3,figsize=(14,9.4),gridspec_kw={'width_ratios':[1.42,1,1]})
    fig.subplots_adjust(left=.144,right=.976,bottom=.16,top=.74,wspace=.20,hspace=.32)
    heading(fig,'01    /    共同时间窗      •      先看单次轨迹','五次单机扩散训练的刻钟功率','每行一个作业，起点各自对齐。左列仅作预算试算，另两列为同窗的已知分项。功率单位为 W。')
    specs=[('conditional_W','分项加 240 W 与单机预算',blue,(2620,3100),[2700,3000]),('G_W','四卡 GPU 合计',jade,(2150,2610),[2250,2500]),('C_proxy_W','CPU 代理，独立纵轴',gold,(210,265),[225,250])]
    for i,key in enumerate(runs):
        vs=sorted((r for r in data if r['run_id']==key),key=lambda r:int(r['i']))
        for j,(k,lab,col,lim,ticks)in enumerate(specs):
            ax=aa[i,j];grid(ax)
            ax.set(xlim=(0,7),ylim=lim,yticks=ticks,xticks=range(8))
            if i==0:ax.set_title(lab,loc='left',fontsize=13)
            if i==len(runs)-1:ax.set_xlabel('距各自起点的小时数')
            else:ax.set_xticklabels([])
            if not j:
                ax.text(-.16,.52,key,transform=ax.transAxes,va='center',ha='right',fontsize=10.3,weight='bold')
                ax.axhline(3000,lw=1.05,color=red,ls='--')
            ax.axvspan(6,7,color='#f1f3f5',zorder=-1)
            for t,r in enumerate(vs):
                x,y,v=map(float,[r['start_h'],r['end_h'],r[k]])
                assert lim[0]<v<lim[1],(k,v)
                use=r['status']=='candidate'
                ax.plot([x,y],[v,v],color=col if use else gray,lw=1.9 if use else 1.3,ls='-'if use else ':')
                if t and use and vs[t-1]['status']=='candidate'and vs[t-1]['end_h']==r['start_h']:
                    ax.plot([x,x],[float(vs[t-1][k]),v],color=col,lw=1.1)
    foot(fig,'红虚线为 3,000 W。240 W 假设已含电源损耗。灰底超出前 6 小时，点线为短尾。各列纵轴刻度不同。'+'\n'+'源自原版 quarter.csv。完整刻钟的共同有效时间至少为 855 秒。阶梯仅表示窗均，未测得整机交流输入或跨机同时峰值。')
    finish(fig,'F01_windows')
    save('audit/first_plot.json',dict(source_sha256=sha(E/'results/quarter.csv'),points=sha(at('figures/windows.csv')),image=sha(at('figures/F01_windows.png')),script=sha(B/'src/observe.py'),utc=now(),before_summary=not (O/'results/scales.csv').exists()))
if __name__=='__main__':main()
