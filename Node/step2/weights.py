"""Coverage on explicitly supplied disjoint inventory lines. No deployment matching by model name."""
import argparse,json,math,csv
from pathlib import Path
from query import rows

def calculate(lines):
    par={x['parameter_id']:x for x in rows('analysis_parameters.csv')}
    entries=[];ids=set()
    for a in lines:
        code=a['line_id'];n=int(a['cards'])
        if not code or code in ids:raise ValueError('清单行编号为空或重复')
        ids.add(code)
        h=float(a['hours']) if a['hours']!='' else None
        if n<=0 or h is not None and (h<0 or not math.isfinite(h)):raise ValueError('卡数或时长异常')
        if a['state'] not in ('S0','S1','M-post','M-engine'):raise ValueError('仅计算四种板级主状态')
        if not a['device_id']:raise ValueError('设备未给标识')
        pid=a['parameter_id'];accepted=a['condition_match'].lower()
        if accepted not in ('yes','no','unknown'):raise ValueError('请明示条件是否匹配')
        grade='D';why='条件不合、未知或参数缺失'
        if pid:
            p=par[pid]
            if (p['device_id'],p['state'])!=(a['device_id'],a['state']):raise ValueError('设备或状态与参数不符')
            if accepted=='yes':
                if p['equivalent_cards'] and n%int(p['equivalent_cards']):raise ValueError('不是所选部署的整组倍数')
                grade=p['grade'];why=p['usage']
        entries.append(dict(line_id=code,device_id=a['device_id'],state=a['state'],cards=n,card_hours=None if h is None else n*h,grade=grade,reason=why,parameter_id=pid))
    if not entries:raise ValueError('空清单')
    def score(group,field):
        total=sum(v[field] for v in group)
        d=dict(weight=field,denominator=total)
        for k in ['A','B','C','D','AB','ABC']:
            t=sum(x[field]for x in group if x['grade'] in k)
            d[k]=t;d[k+'_pct']=None if not total else round(t*100/total,5)
        return d
    results=[]
    for s in ('S0','S1','M-post','M-engine'):
        part=[x for x in entries if x['state']==s]
        results.append(dict(state=s,**score(part,'cards')))
        if part and all(x['card_hours'] is not None for x in part):
            results.append(dict(state=s,**score(part,'card_hours')))
    if all(x['card_hours'] is not None for x in entries):
        results.append(dict(state='all',**score(entries,'card_hours')))
    return dict(summary=results,lines=entries,note='同一时段各行须互斥，按用户逐项确认的部署核算。缺小时不合并跨状态权重，空分母为不适用。未以额定功率代替耗电。')
def load(path):
    with Path(path).open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
if __name__=='__main__':
    cmd=argparse.ArgumentParser()
    cmd.add_argument('file')
    print(json.dumps(calculate(load(cmd.parse_args().file)),indent=2,ensure_ascii=False))
