"""Use only independently computed cuts and vendor points to verify state robustness."""
import sys,csv,collections
from pathlib import Path
from decimal import Decimal as D
base=Path(__file__).resolve().parents[1]
def data(filename):
    with (base/filename).open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def cents(w):
    y=D(w)*100
    assert y==int(y)
    return int(y)
def main():
    cuts={(r['scale'],r['hosts'],r['reserve_W'],r['count12'],r['family']):r for r in data('tests/independent_limits.csv')}
    assert len(cuts)==144
    spec={x['key']:x for x in data('audit/module_points.csv')}
    fam=['Delta','HPE'];seq='idle seq_read seq_write random_read random_write'.split()
    result=collections.Counter();keys=set()
    for x in data('results/stability.csv'):
        k=tuple(x[t]for t in 'scale hosts reserve_W count12'.split());unit=x['storage']
        key=k+tuple(x[t] for t in 'hardware storage family states'.split())
        assert key not in keys;keys.add(key)
        m=1 if x['hardware']!='K1536' else dict(S38=4,S76=2,S15a=1,S15b=1)[unit]
        states=x['states']
        powers=[m*cents(spec[unit][s])+2*cents(spec['NIC'][n])
                for s in (seq[:1]if states=='idle_typical'else seq)
                for n in (['typical','max'] if states=='disk_and_nic_stress'else ['typical'])]
        rows=[cuts[k+(v,)]for v in (fam if x['family']=='both'else [x['family']])]
        unsupported=sum(r['status']!='OK'for r in rows)
        assert int(x['alternatives'])==len(powers)*len(rows)and int(x['unsupported'])==unsupported*len(powers)
        intervals=[(cents(row['cent_low']),cents(row['cent_high'])) for row in rows if row['status']=='OK']
        # Independent direct coordinate extremes. A single Y must satisfy both extremes on every curve.
        lo=max((v[0]for v in intervals),default=0)-min(powers)
        hi=min((v[1]for v in intervals),default=0)-max(powers)
        mode='UNSUPPORTED_OPTION' if unsupported else 'NO_COMMON_CENT'if lo>hi else 'COMMON'
        assert x['result']==mode;result[mode]+=1
        def valid(y):return all(a<=w+y<=b for w in powers for a,b in intervals)
        if mode=='COMMON':
            assert cents(x['Y_low_W'])==lo and cents(x['Y_high_W'])==hi
            assert valid(lo)and valid(hi)and not valid(lo-1)and not valid(hi+1)
            if hi>=0:assert cents(x['X_low_bridge0_W'])==max(0,lo)and cents(x['X_high_bridge0_W'])==hi
            else:assert not x['X_low_bridge0_W']and not x['X_high_bridge0_W']
        else:assert not any(x[f]for f in ('Y_low_W','Y_high_W','X_low_bridge0_W','X_high_bridge0_W'))
    assert len(keys)==6*3*2*2*6*3*3
    grid=data('results/grid_summary.csv');assert len(grid)==36
    for x in grid:
        k=x['scale'],x['hosts'],x['reserve_W'],'1'
        pts=[8100,8850,10000,14100,14850,15000,17000,18100,21000]
        count=0
        for v in fam:
            cut=cuts[k+(v,)]
            if cut['status']=='OK':
                count+=sum(cents(cut['cent_low'])<=p<=cents(cut['cent_high'])for p in pts)
        assert count==int(x['permitted'])
        rec=[r for r in data('results/pathways.csv')if r['scale']==k[0]and r['reserve_W']==k[2]]
        peaks=[D(r['peak_W'])+D(k[2])for r in rec]
        for what,x0 in [('min',max(peaks)),('max',min(peaks))]:
            assert abs(D(x[what+'_batch_margin_W'])-(30000-D(k[1])*x0))<D('1e-19')
            assert int(x[what+'_jobs'])==int(D(30000)//x0)
    summary=dict(groups=len(keys),independent_grid=len(grid),statuses=dict(result),adjacent_tests=4*result['COMMON'],status='PASS')
    print(summary)
    if '--write'in sys.argv:
        import json
        with (base/'tests/stability.json').open('x',encoding='utf8')as f:json.dump(summary,f,indent=2)
if __name__=='__main__':
    if not __debug__:raise SystemExit('Disable -O')
    main()
