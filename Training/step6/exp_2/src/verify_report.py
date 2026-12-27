"""Test displayed table values against machine-readable files. No primary functions."""
from pathlib import Path
import csv,re,sys,json,hashlib
from decimal import Decimal as D,getcontext
from functools import lru_cache
from collections import Counter
getcontext().prec=60
R=Path(__file__).resolve().parents[1]
@lru_cache(None)
def table(name):
    f=R/((name if '/'in name else 'results/'+name)+'.csv')
    with f.open(encoding='utf-8-sig',newline='')as src:return list(csv.DictReader(src))
def get(file,**kw):
    cand=[r for r in table(file)if all(r[k]==str(v)for k,v in kw.items())]
    assert len(cand)==1,(file,kw,len(cand))
    return cand[0]
def case(name):
    return json.loads((R/'examples/responses'/f'{name}.json').read_bytes(),parse_float=D)
def check():
    p=R/'reports/main.md'
    chapters=re.split(r'\n(?=## )',p.read_text(encoding='utf8').strip())
    assert len(chapters)==30
    parsed=[];comp=Counter();bad=[]
    for j,s in enumerate(chapters):
        if j:assert s.startswith(f'## {j:02d}　')
        rows=[]
        for line in s.splitlines():
            if line.startswith('|'):
                txt=re.sub(r'\[([^\]]+)\]\([^)]+\)',r'\1',line)
                rows.append([v.strip().replace('−','-') for v in txt.strip('|').split('|')])
        parsed.append(rows)
    def nums(s):return [D(v)for v in re.findall(r'[+-]?\d+(?:\.\d+)?',s)]
    def at(ch,row,col,*vals):
        ss=parsed[ch][row+2][col]
        values=nums(ss)
        if len(values)!=len(vals):bad.append((ch,row,col,ss,vals));return
        for z,v in zip(values,vals):
            prec=D(10)**z.as_tuple().exponent
            if v is None or abs(z-D(v))>prec/2:bad.append((ch,row,col,ss,vals))
            comp[ch]+=1
    def line(ch,row,*values,first=1):
        for i,z in enumerate(values,first):at(ch,row,i,*(z if type(z)==tuple else (z,)))
    scales=['frozen','full','hour','rolling','q15','all_q']
    def a(s,n,h):return get('allowance',scale=s,hosts=n,reserve_W=h)
    for i,s in enumerate(['frozen','q15','all_q']):
        line(0,i,*(a(s,10,h)[k]for h in [0,40]for k in ['B_fill_W','Rp_fill_W']))
    for i,v in enumerate(parsed[5][2:]):
        q=get('runs',run_id=v[0])
        line(5,i,*(q[k]for k in 'valid_s missing_s G_W_per_node Cp_W_per_node K_W_per_node'.split()))
    for i,v in enumerate(parsed[6][2:]):
        q=get('profile_stats',configuration='SD-01',target=v[0])
        line(6,i,q['mean_W'],q['median_W'],q['weighted_W'],(q['p10_W'],q['p90_W']),q['sd_pop_W'])
    for i,v in enumerate(parsed[7][2:]):
        s=v[0];q=get('audit/scope',configuration=s);d=get('frozen',configuration=s)
        line(7,i,(q['historical_completed'],q['historical_cancelled']),(q['job_q'],q['job_h']),d['G_W'],d['Cp_W'],d['K_W'])
        z=get('profile_stats',configuration=s,target='K')
        assert parsed[8][i+2][0]==s
        line(8,i,*(z[k]for k in 'node_h mean_W median_W weighted_W diagnostic_mae_W diagnostic_mape_pct'.split()))
    for i,r in enumerate(table('contrasts')):
        line(8,11+i,r['pairs'],r['unique_runs'])
        if r['median_abs_dK_W']:at(8,11+i,3,r['median_abs_dK_W'])
        at(8,11+i,4,r['B_pairs']);assert r['Rp_pairs']=='0'
    for i,d in enumerate(['S38','S76','S15a','S15b']):
        u=get('audit/module_points',key=d)
        line(12,i,*(u[k]for k in 'idle seq_read seq_write random_read random_write'.split()))
    for i,(k,v)in enumerate([('D12',12),('D54',54),('H665',12),('H665',54)]):
        q=[r for r in table('rails')if r['source']==k and r['rail_V']==str(v)]
        line(13,i,tuple(r['observed_dc_W']or r['declared_dc_W']for r in q),tuple(r['eff_pct']for r in q))
    w=case('idle_10_0');m=w['scenario']
    for i,v in enumerate([w['known_W'],m['U_effective_W'],m['dc_each12_W'],m['dc_each54_W'],m['node_W'],m['loss_W'],
                          (m['B_cond_W'],m['Rp_cond_W']),w['scenario_kWh']]):line(14,i,v,first=2)
    at(14,4,1,m['ac12_W'],m['ac54_W'])
    for i,s in enumerate(scales):
        row=a(s,10,0);v=a(s,11,0)
        line(15,i,row['windows'],a(s,9,0)['Rp_fill_W'],row['B_fill_W'],row['Rp_fill_W'])
        if v['Rp_fill_W']:at(15,i,5,v['Rp_fill_W'])
        else:assert parsed[15][i+2][5]=='负'and D(v['Rp_cap_W'])<0
        for t,(h,f)in enumerate([(0,'Delta'),(0,'HPE'),(40,'Delta'),(40,'HPE')],1):
            z=get('intervals',scale=s,hosts=10,reserve_W=h,family=f,count12=1)
            if z['verdict']=='OK':at(16,i,t,z['U_min_W'],z['U_max_W'])
            elif z['verdict']=='WINDOW_NO_POINT':at(16,i,t,z['no_point_windows'])
            else:assert parsed[16][i+2][t]=='分别可行'and z['verdict']=='EMPTY_INTERSECTION'
        q,r=[get('grid_summary',scale=s,hosts=10,reserve_W=h)for h in [0,40]]
        line(18,i,(q['permitted'],q['scenarios']),(r['permitted'],r['scenarios']),(q['min_batch_margin_W'],q['max_batch_margin_W']))
    for i in range(4):
        n,h,f=(10,0,'HPE')if i<2 else (9,40,'both')
        for j,rule in enumerate(['idle_typical','disk_typical','disk_and_nic_stress'],1):
            z=get('stability',scale='all_q'if i%2 else 'q15',hardware='K768',storage='S38',hosts=n,reserve_W=h,count12=1,family=f,states=rule)
            if z['result']=='COMMON':at(17,i,j,z['Y_low_W'],z['Y_high_W'])
            else:assert parsed[17][i+2][j]=='无交集'
    for i,m in enumerate(['M0','M3']):
        for j,s in enumerate(scales[2:],1):at(20,i,j,*(get('anchor',scale=s,hosts=10,model=m,reserve_W=h)['over']for h in [0,40]))
    for i,(f,z)in enumerate([('HPE','own_frozen'),('Delta','own_frozen'),('Delta','96%'),('HPE','94%')]):
        q=get('approximation',scale='q15',source=f,U_W=81,reserve_W=0,approximation=z)
        line(21,i,q['mean_abs_W'],q['max_abs_W'],(q['missed'],q['false_alarm']),q['delta_energy_kWh'])
    for i,y in enumerate(['Rp240','U81','U88.5','U141']):
        q=get('clock_summary',scale='civil_q15',condition=y,reserve_W=0)
        line(22,i,*(q[k]for k in 'peak_batch_kW peak_node_W over_batch over_any total_kWh'.split()))
    for i,m in enumerate(['M0','M3','M1','M2']):
        line(23,i,*(get('error_budget',pct=k,model=m)['remaining_AC_W']for k in [1,3,5]),first=2)
    for i,k in enumerate(['2x2','1x4','2x8','1x16']):
        q=case('lora_'+k);line(25,i,q['hosts'],q['known_batch_kW'],q['scenario_batch_kW'],q['scenario_kWh'],q['capacity']['max_jobs'])
    for i,m in enumerate([0,450,900]):
        q=case(f'mixed_{m}');line(26,i,D(q['scenario_plan_peak_W'])/1000,min(z['margin_W']for z in q['slices']if z['margin_W']is not None))
        assert (parsed[26][i+2][3]=='满足')==q['within_batch']and(parsed[26][i+2][4]=='满足')==q['within_per_host']
    if bad:
        for x in bad:print(x)
        raise SystemExit(1)
    out=dict(status='PASS',chapters=len(chapters),numeric_comparisons=sum(comp.values()),by_section=dict(comp),report_sha256=hashlib.sha256(p.read_bytes()).hexdigest())
    print(out)
    if '--write'in sys.argv:
        with (R/'tests/report.json').open('x',encoding='utf8')as f:json.dump(out,f,indent=2)
if __name__=='__main__':
    if not __debug__:raise SystemExit('Disable -O')
    check()
