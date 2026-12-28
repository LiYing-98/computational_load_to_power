"""Independent SQL reconstruction from archived valid windows. No main code or reference tables."""
import argparse
import csv
from pathlib import Path
import json
from statistics import mean
import sqlite3


def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f, strict=True))


def middle(seq):
    v=sorted(seq)
    n=len(v)
    return (v[(n-1)//2]+v[n//2])/2


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base',required=True,type=Path)
    parser.add_argument('--results',required=True,type=Path)
    parser.add_argument('--save',required=True,type=Path)
    arg=parser.parse_args()
    if not __debug__ or any(arg.save.resolve().is_relative_to(d.resolve()) for d in [arg.base,arg.results]):
        parser.error('use assertions and a new file outside input folders')
    db=sqlite3.connect(':memory:')
    db.row_factory=sqlite3.Row
    for name,path in [('q','audit/host_q.csv'),('v','tests/raw_host_check.csv'),('r','results/runs.csv')]:
        data=rows(arg.base/path)
        db.execute('create table '+name+'('+','.join(data[0].keys())+')')
        db.executemany('insert into '+name+' values ('+','.join(['?']*len(data[0]))+')',
                       [tuple(x.values()) for x in data])
    # Independent keys and weights from validation receipt, not the main script's job table.
    db.executescript("""
    create table host as
      select r.configuration as cfg, v.run_id as j, v.host as h,
             sum(v.valid_us) as t, count(*) as n, count(*) - 1 as full,
             sum((q.G_W+q.C_proxy_W)*v.valid_us)/sum(v.valid_us) as k,
             sum(q.G_W*v.valid_us)/sum(v.valid_us) as g,
             sum(q.C_proxy_W*v.valid_us)/sum(v.valid_us) as cp,
             sum(case when cast(v.i as integer)<3 then v.valid_us else 0 end) as first_us,
             sum(case when cast(v.i as integer)<3 then (q.G_W+q.C_proxy_W)*v.valid_us else 0 end) as first
      from v join q on q.run_id=v.run_id and q.host_alias=v.host and q.i=v.i
      join r on v.run_id=r.run_id
      where v.mask_identical='True' and q.GC_proxy_us=v.valid_us
      group by v.run_id,v.host,r.configuration;
    create table pairing as
      select a.cfg as cfg,a.j ja,b.j jb,a.h ha,b.h hb,
             case when a.j=b.j then 'same_run_other_code' else 'same_profile_other_code' end kind,
             b.g-a.g dg, b.cp-a.cp dc, b.k-a.k dk, abs(b.k-a.k) ak,
             case when a.full=b.full then 'same_group' else 'different_group' end grp
      from host a join host b on a.cfg=b.cfg and a.h!=b.h
      where (a.j,a.h)<(b.j,b.h);
    """)
    assert tuple(db.execute('select count(*),sum(n) from host').fetchone())==(299,1312)
    errors=[]
    def check(left,right):
        d=abs(float(left)-float(right))
        assert d<1e-8,(left,right)
        errors.append(d)
    pairs={(p['ja'],p['jb'],p['ha'],p['hb']):p for p in db.execute('select * from pairing')}
    npairs=len(pairs)
    for r in rows(arg.results/'host_pairs.csv'):
        x=pairs.pop((r['job_a'],r['job_b'],r['host_a'],r['host_b']))
        assert x['kind']==r['contrast'] and x['cfg']==r['configuration']
        for k,f in [('dg','delta_G_W'),('dc','delta_Cp_W'),('dk','delta_K_W'),('ak','abs_delta_K_W')]:
            check(x[k],r[f])
    assert not pairs
    units={(r['contrast'],r['job_a'],r['job_b']):r for r in rows(arg.results/'host_units.csv')}
    summary=rows(arg.results/'host_summary.csv')
    assert len(summary)==20
    for s in summary:
        a=s['configuration']
        ps=db.execute("select ja,jb,ak from pairing where kind=? and (cfg=? or ?='ALL')",
                      (s['contrast'],a,a)).fetchall()
        assert len(ps)==int(s['pairs'])
        groups={}
        for p in ps:
            groups.setdefault((p['ja'],p['jb']),[]).append(p['ak'])
        assert len(groups)==int(s['units'])
        assert len({j for ab in groups for j in ab})==int(s['unique_runs'])
        if ps:
            check(middle([p['ak'] for p in ps]),s['median_abs_delta_K_W'])
            check(middle([middle(v) for v in groups.values()]),s['median_of_unit_medians_W'])
        else:
            assert s['median_abs_delta_K_W']==s['median_of_unit_medians_W']==''
        if a!='ALL':
            for (i,j),vs in groups.items():
                u=units.pop((s['contrast'],i,j))
                assert len(vs)==int(u['pairs']) and u['configuration']==a
                check(middle(vs),u['median_abs_delta_K_W'])
    assert not units
    sd=[dict(r) for r in db.execute("""
       select j,full,avg(t)/60000000.0 as valid_min,avg(k) K_W,avg(g) G_W,avg(cp) Cp_W,
              sum(k*t)/3.6e12 known_8_kWh,sum(first)/sum(first_us) first45_K_W,
              sum(first)/3.6e12 first45_known_8_kWh
       from host where cfg='SD-08' group by j,full order by j""")]
    ref={v['job']:v for v in rows(arg.results/'sd08.csv')}
    keys=[k for k in sd[0] if k not in ('j','full')]
    for j in sd:
        rec=ref.pop(j['j'])
        for k in keys:
            check(j[k],rec[k])
    assert not ref
    record=dict(status='PASS',engine='Python SQLite',numeric_checks=len(errors),
                max_abs_delta=max(errors),pair_rows=npairs,summary_rows=len(summary),
                power_unit='W/node',energy_unit='kWh per 8 installed hosts, G + Cp only',
                sd08_grouping='post hoc by observed full quarters',sd08_groups={},sd08_cross={})
    for n in sorted({j['full'] for j in sd}):
        grp=[j for j in sd if j['full']==n]
        record['sd08_groups'][str(n)]=dict(jobs=[j['j'] for j in grp],
                                            means={k:mean(v[k] for v in grp) for k in keys})
    for label in ['same_group','different_group']:
        xs=[x[0] for x in db.execute("select ak from pairing where cfg='SD-08' and ja!=jb and grp=?",(label,))]
        record['sd08_cross'][label]=dict(pairs=len(xs),median_abs_delta_K_W=middle(xs))
    arg.save.parent.mkdir(exist_ok=True,parents=True)
    with arg.save.open('x',encoding='utf-8',newline='\n') as f:
        json.dump(record,f,indent=2)
        f.write('\n')
    print(record['status'],npairs,'pairs',len(errors),'values; max abs diff',max(errors))


if __name__=='__main__':
    main()
