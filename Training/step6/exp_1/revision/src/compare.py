"""Full field diff across the 35 plans and 131 original calls. No test-name decision rules."""
from base import *
from before import cases,typed
from concurrent.futures import ThreadPoolExecutor
MISSING=object()
def data(x):
    if x is MISSING:return '<missing>'
    return json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def diffs(a,b,path='',seen=None):
    if type(a)is dict and type(b)is dict:
        if not a and not b:seen[0]+=1
        for k in sorted(set(a)|set(b)):yield from diffs(a.get(k,MISSING),b.get(k,MISSING),path+'.'+k if path else k,seen)
    elif type(a)is list and type(b)is list:
        if not a and not b:seen[0]+=1
        for i,(v,w)in enumerate(itertools.zip_longest(a,b,fillvalue=MISSING)):yield from diffs(v,w,f'{path}[{i}]',seen)
    elif a is MISSING or b is MISSING or not typed(a,b):
        yield path,a,b
    else:seen[0]+=1
def reason(q,path,a,b):
    op=q.get('op');mode=q.get('mode')
    if op=='meter_check' and not all(k in q.get('proof',{})for k in ('node_boundary','quantity')):
        if path in ('status','scope','values','source','reasons','missing','units','negative','independently_verified')or path.startswith('reasons['):return 'R01 | 缺交流测点或有功量型，收回旧差额或明确拒绝原因'
    if a is MISSING:
        if path=='history_warnings':return 'R05 | 单作业历史适用性，空数组代表无该项警示'
        if path in ('psu_loss_included','measurement','independently_verified','approved'):return 'R01 | 补充边界和证据元数据'
        if op=='capacity'and path.startswith('values.')and path.split('.')[1]in ('executable_R_W','display_R_W','limit_R_exact','limit_reason','step_W','rounding','room_exact','physical_trial','physical_possible','excess_W','hosts_per_job'):
            return 'R04 | 执行上限、精确余量及物理资格'
        if mode=='components'and path=='conversion.covered_AC_W':return 'R02 | 保留有曲线的可核小计'
        if mode=='trial'and re.fullmatch(r'trial_cases\[\d+\]\.(conversion|psu_loss_included|reserve_ac_W|other_dc_W|display_R_W|executable_R_W|limit_R_exact|limit_reason|rounding|step_W)',path):
            return 'R02/R04 | 逐路损耗与回填字段'
    if mode=='trial'and re.fullmatch(r'(trial_cases\[\d+\]\.)?(R_proxy_trial_W|scenario_kW|scenario_kWh|room_W|limit_R_W)',path) and type(a)is type(b)is float and abs(a-b)<1e-9:
        return 'R02 | 直接用分段曲线复算产生的浮点显示末位'
    return 'UNEXPECTED'
def run(label):
    loc='tests/'+label+'/'if label else 'tests/'
    before=read(at('tests/before.json'));source=cases()
    assert len(before)==len(source)
    def one(pair):
        i,t=pair
        group,name,entry,q,actual=t;orig=before[i]
        assert orig['stdin']==q and orig['entry']==entry and typed(json.loads(orig['stdout']),actual)
        result,log=cli(q,B,entry)
        assert orig['exit']==log['exit']==0 and not log['stderr']
        old=json.loads(orig['stdout']);req=json.loads(q)if isinstance(q,str)and q.startswith('{')and '"NaN"'not in q else {}
        if type(req)!=dict:req={}
        if req.get('op')=='meter_check':assert result['status']=='reject'and not result.get('values')
        for k in ('original','representative_block'):
            if k in old:assert typed(old[k],result[k]),(i,k)
        matched=[0];items=[]
        for path,a,b in diffs(old,result,seen=matched):
            rule=reason(req,path,a,b)
            items.append(dict(i=i,kind=group,name=name,entry=entry,field=path,old=data(a),new=data(b),why=rule))
        obs=dict(i=i,kind=group,name=name,entry=entry,status_before=old['status'],status_after=result['status'],
              request_sha256=sha(q.encode()),same_leaves=matched[0],difference_count=len(items),
              unexpected=sum(x['why']=='UNEXPECTED'for x in items),exact=not items,old_exit=orig['exit'],new_exit=log['exit'],
              history_warnings=len(result.get('history_warnings',[])),original_ledger_unchanged=True if 'original'in old else None)
        return obs,dict(group=group,name=name,**log),items
    with ThreadPoolExecutor(max_workers=4)as pool:res=list(pool.map(one,enumerate(source)))
    counts,out,details=zip(*res);diff=list(itertools.chain(*details))
    save(loc+'after.json',out,True);write(loc+'changes.csv',diff);write(loc+'calls.csv',counts)
    result=dict(plans=35,variants=131,distinct_variants=len(set(r['name']for r in counts[35:])),
        matched_fields=sum(c['same_leaves']for c in counts),changed_fields=len(diff),unexpected=sum(c['unexpected']for c in counts),
        exact_calls=sum(c['exact']for c in counts),status_changes=sum(c['status_before']!=c['status_after']for c in counts),
        reason_counts=Counter(x['why']for x in diff),program={p.name:sha(p)for p in (B/'prototype').glob('*.py')})
    save(loc+'regression.json',result,True)
    print({k:v for k,v in result.items()if k!='program'})
    assert not result['unexpected']
if __name__=='__main__':run(sys.argv[1]if len(sys.argv)>1 else '')
