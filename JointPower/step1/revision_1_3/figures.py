"""Rebuild the two report plots using the archived numeric series."""
import json,csv
from pathlib import Path
N=Path(__file__).resolve().parent
def draw(caption,note,body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 480" width="960" height="480">
<title>{caption}</title><rect width="960" height="480" fill="white"/>
<g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif" font-size="15" fill="#133047">
<text x="42" y="42" font-size="24" font-weight="bold">{caption}</text>
<text x="42" y="72" fill="#486475">{note}</text>{body}</g></svg>"""
def label(x,y,s,extra=''):
    return f'<text text-anchor="middle" x="{x}" y="{y}" {extra}>{s}</text>'
def save(folder):
    folder.mkdir(exist_ok=True)
    d=N/'results'
    main=json.loads((d/'matched_mixed/quarter.json').read_bytes())
    absent=json.loads((d/'matched_off_control/quarter.json').read_bytes())
    b=''
    for i in range(0,31,5):
        y=409-9*i
        b+=label(47,y+5,i)+f'<path d="M76 {y}H920" stroke="#dce4eb"/>'
    for i in range(0,25,3): b+=label(76+844*i/24,438,f'{i:02d}:00')
    for j,(data,k,text,color) in enumerate([(main,'it_kWh','IT 交流输入','#329882'),(absent,'center_kWh','去掉训练作业的入口对照','#7993a9'),(main,'center_kWh','混合日入口','#184b91')]):
        path='M76 '+' '.join(f'{409-36*r[k]} H{76+(i+1)*844/96}'+(' V' if i<95 else '') for i,r in enumerate(data))
        b+=f'<path d="{path}" stroke="{color}" fill="none" stroke-width="2.5" '+('stroke-dasharray="6 4"' if j==1 else '')+'/>'
        b+=label(186+j*280,110,text,f'fill="{color}" font-weight="bold"')
    b+=label(610,148,'12:00 起  27.880 kW','font-weight="bold"')+'<path d="M504 156 l21 -13" stroke="#184b91"/>'
    b+=label(498,469,'北京时间 · 每个台阶代表一个完整刻钟')
    (folder/'day.svg').write_text(draw('六台服务器混合日的刻钟平均功率  /  kW','人工站点与相同气象、调度时刻。对照只将 11:50 至 12:10 的训练主机改为关闭。',b),'utf8')
    with (N/'evidence/joint/center36.csv').open(encoding='utf8') as f: rows={r['case']:float(r['center_kW']) for r in csv.DictReader(f)}
    lo,hi=min(rows.values()),max(rows.values())
    b=''
    for j in range(6): b+=label(194+j*131,113,'B'+str(j))
    for i,l in enumerate(['L0','L0A','L1','L2','L3','L4']):
        y=127+49*i
        b+=label(87,y+28,l)
        for j in range(6):
            x=132+131*j
            v=rows[l+'_B'+str(j)]
            weight=(v-lo)/(hi-lo)
            color='#'+''.join('%02x'%round(a+(b-a)*weight) for a,b in zip((228,245,243),(15,70,109)))
            ink='white' if weight>.54 else '#062c40'
            b+=f'<rect x="{x}" y="{y}" width="125" height="44" rx="3" fill="{color}"/>'
            b+=label(x+62,y+29,f'{v:.4f}',f'fill="{ink}" font-size="19"')
    b+=label(510,455,'深色表示入口功率较高。同一组合的四条资料路径和单路需求对照重合。')
    (folder/'matrix.svg').write_text(draw('36 种层级组合下的中心入口功率  /  kW','单台四卡 B200，执行比例 23%，相同机内参数、天气、热初态和 900 秒窗口。',b),'utf8')
if __name__=='__main__': save(N/'figures')
