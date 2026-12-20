"""Offline table lookup. No deployment assumed when multiple rows match."""
import argparse,csv,json,os
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def rows(name):
    p=Path(os.environ.get('NODE2_OUT',ROOT)).resolve()
    if not p.is_relative_to(ROOT):raise ValueError('root')
    with (p/name).open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def selected(items,fields):
    out=[]
    for x in items:
        a={k:x.get(k) or None for k in fields.split()}
        for key,v in a.items():
            if v and key.endswith('_W'):
                try:a[key]=round(float(v),6)
                except ValueError:pass
        out.append(a)
    return out
def query(device,state,*,cards=None,software='',keyword='',analogy=False,all_rows=False,parameter=''):
    """Return matching alternatives, never synthesize an absent value or an unmatched pair."""
    dev=device.strip().casefold()
    scope=rows('coverage_scope.csv')
    names={r['device_id']:r['normalized']for r in scope}
    names.update({r['extension']:r['product']for r in rows('coverage_extensions.csv')})
    exact=[k for k,v in names.items() if dev in (k.casefold(),v.casefold())]
    picked=exact or [k for k,v in names.items() if dev and dev in v.casefold()]
    def missing(reason,**more):return dict(available=False,mid_W=None,reason=reason,**more)
    if len(picked)!=1:return missing('未精确定位，请使用设备ID' if picked else '设备未在本轮清单内',candidates={k:names[k]for k in picked})
    k=picked[0]
    states={s.casefold():s for s in ['S0','S1','M-post','M-engine','C-ctx','M-load','GAP','Sleep','Nb','N0','pair']}
    state=states.get(state.casefold())
    if not state:return missing('未知状态，请按状态字典查询',valid=list(states.values()))
    base=dict(device=k,product=names[k],state=state)
    m=next((i for i in rows('coverage_matrix.csv') if i['target_id']==k+'_'+state),{})
    if state in ('Nb','N0') and k.startswith(('N','X')):
        item=next((i for i in rows('analysis_server_bases.csv')if i['case_id']==k),{})
        if not item:return missing('此项非整机',**base)
        if state=='N0' or not item['mid_W']:return missing(item['constraint']+' '+item['prohibited'],**base,lower_bound_W=(item['strict_lower_W'] or None) if state=='Nb' else None,locator=item['locator'])
        opt=[item]
        fields='case_id configuration port grade mid_W unit constraint statistic locator source_id'
    elif state=='pair':
        opt=[i for i in rows('analysis_pairs.csv') if i['device_id']==k and i['comparable']=='True']
        reason=next((i['reason']for i in rows('coverage_pair_details.csv') if i['device_id']==k),'缺同组两端')
        if not opt:return missing(reason,**base)
        fields='pair_id grade cards devices S0_W S1_W delta_W delta_per_card_W s0_id s1_id policy method source_id'
    else:
        opt=[i for i in rows('analysis_parameters.csv') if i['device_id']==k and i['state']==state]
        if not opt:return missing(m.get('gap_reason') or '没有该对象和状态的合格参数',**base,observations=m.get('observations') or None)
        fields='parameter_id grade state measurement low_W mid_W high_W range_definition equivalent_cards unit group_W deployment model software policy power_limit_W statistic sample_meaning applicability prohibited bias_note eligibility_note donors donor_url source_id locator url'
    if state=='pair':
        byid={a['parameter_id']:a for a in rows('analysis_parameters.csv')}
        for r in opt:
            u=byid[r['s1_id']]
            for name in ('model','software','deployment','measurement','url','donor_url','applicability','prohibited','version'):
                r[name]=u[name]
        fields+=' deployment model software measurement version applicability prohibited url donor_url'
    elif state=='Nb':
        index={s['source_id']:s for s in rows('source_register.csv')}
        for r in opt:
            ref=index[r['source_id']];r['url']=ref['url'] or ref['file']
        fields+=' url'
    if not analogy:
        opt=[i for i in opt if i['grade']!='C']
        if not opt:return missing('只有未验证类比。方案比较可显式使用 --analogy',**base)
    if cards is not None:opt=[i for i in opt if (i.get('equivalent_cards') or i.get('cards'))==str(cards)]
    if parameter:opt=[i for i in opt if (i.get('parameter_id') or i.get('case_id') or i.get('pair_id'))==parameter]
    if software:
        ref={q['parameter_id']:q['software']for q in rows('analysis_parameters.csv')}
        opt=[i for i in opt if software.casefold() in (i.get('software') or ref.get(i.get('s1_id'),'')).casefold()]
    if keyword:
        opt=[i for i in opt if keyword.casefold() in ' '.join(str(i.get(t,''))for t in ('deployment','configuration','policy','devices','model','parameter_id','pair_id')).casefold()]
    if not opt:return missing('没有相符卡数、策略、软件或参数。未借用其他部署。',**base)
    opt.sort(key=lambda q:(q['grade'],int(q.get('priority_within_grade',5)),q.get('parameter_id','')))
    parts=opt if all_rows else opt[:8]
    return dict(available=True,**base,count=len(opt),shown=len(parts),note='各条独立选用，不相加。组总与单卡等价值分列。若只见部分请用 --all。',matches=parts if all_rows else selected(parts,fields))
if __name__=='__main__':
    ap=argparse.ArgumentParser(description='离线查功率。推荐设备编号，先核对状态与部署。')
    ap.add_argument('device');ap.add_argument('state')
    ap.add_argument('--cards',type=int);ap.add_argument('--software',default='')
    ap.add_argument('--keyword',default='');ap.add_argument('--parameter',default='')
    ap.add_argument('--analogy',action='store_true',help='同时显示未验证类比')
    ap.add_argument('--all',action='store_true',dest='all_rows',help='完整字段与全部匹配项')
    print(json.dumps(query(**vars(ap.parse_args())),ensure_ascii=False,indent=2))
