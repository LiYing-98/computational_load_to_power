"""Check the review copy in place. No regeneration or writes."""
from pathlib import Path
from collections import Counter
import csv, json, sys, os, re, math
V=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(V/'src'))
from baseline import read,digest,BASE
def obj(p):return json.loads(Path(p).read_bytes())
def tab(p):return read(Path(p))
def review():
    if not __debug__:raise RuntimeError("Assertions required")
    os.chdir(V)
    kk=V.parents[3]/'.runtime/Training_step4_revision_2_kit_ceb81968'
    counts={'acceptance':4,'selection':50,'paired_windows':1164,'paired_jobs':108,
            'cohorts':36,'catalog_delta':10,'cases':80,'regression':5510}
    assert {p.stem for p in (kk/'templates').glob('*.csv')}==set(counts)
    nlinks=nrefs=0
    for name,n in counts.items():
        with (kk/'templates'/f'{name}.csv').open(encoding='utf-8-sig') as f:
            req=next(csv.reader(f))
        t=tab(('audit/' if name=='acceptance' else 'results/')+name+'.csv')
        assert len(t)==n and set(req)<=set(t[0]),name
    for p in [Path('README.md'),*Path('reports').glob('*.md'),*Path('audit').glob('*.md')]:
        for li in re.findall(r'\]\(([^)]+)\)',p.read_text(encoding='utf8')):
            if not li.startswith(('http://','https://')):
                assert (p.parent/li.split('#')[0]).exists(),(p,li)
                nlinks+=1
    for sub in ('audit','results'):
        for p in Path(sub).rglob('*.csv'):
            with p.open(encoding='utf-8-sig',newline='') as f:
                rd=csv.DictReader(f)
                assert rd.fieldnames and len(rd.fieldnames)==len(set(rd.fieldnames)),p
                for z in rd:
                    assert None not in z and None not in z.values(),(p,rd.line_num)
                    if 'evidence' in z:
                        assert Path(z['evidence']).is_file(),(p,z['evidence'])
                        nrefs+=1
    for z in tab('audit/registration.csv'):
        assert digest(Path(z['path']))==z['sha256'],z['path']
    inp=obj('audit/preflight.json')
    assert inp['result']=='ALL_MATCH' and inp['baseline']==BASE and inp['counts']=={'PUBLIC':130}
    start,end=(obj('audit/'+x+'.json') for x in ('begin','end'))
    assert all(start[k]==end[k] for k in start if k!='time')
    assert Counter(t['source'] for t in tab('audit/protected.csv'))==dict(upstream=2991,public=857,revision=714,kit=21)
    assert {z['task']:z['status'] for z in tab('audit/acceptance.csv')}==dict.fromkeys(['M','I','B','REG'],'PASS')
    assert obj('audit/status.json')['status']=='completed'
    for log in ('commands','independent'):
        lines=obj(f'audit/{log}.json')
        assert lines and all(z['code']==0 for z in lines)
    c=tab('audit/compare.csv');keys=tab('audit/keys.csv')
    assert len(c)==len({z['path'] for z in c})==854
    for z in c:
        assert z['status']=='PASS' and z['formal_sha256']==z['replay_sha256']==digest(Path(z['path'])),z['path']
    assert len(keys)==20 and sum(int(z['formal']) for z in keys)==10921
    assert all(z['formal']==z['rebuilt'] and z['status']=='PASS' and
               z['missing']==z['extra']==z['changed']=='0' for z in keys)
    cases=tab('results/cases.csv')
    assert Counter((z['version'],z['verdict']) for z in cases)=={('corrected','PASS'):44,('frozen','REPRODUCED'):36}
    assert obj('audit/case_verdict.json')==dict(cases=44,differences=[],fields_match=True)
    assert Counter(z['actual'] for z in cases if z['version']=='corrected' and z['family']=='I')==dict(reject=18,verified=6,count_only=2,unverified=2)
    assert Counter(z['actual'] for z in cases if z['version']=='corrected' and z['family']=='B')==dict(known=3,reject=3,unknown=2)
    for file,col,n,val in [('m_reorder','identical',100,'1'),('m_isolation','passed',100,'1'),('ib_extra','result',40,'PASS'),
                           ('reg_independent','status',1531,'PASS'),('independent_ib','verdict',72,'PASS')]:
        t=tab('audit/'+file+'.csv')
        assert len(t)==n and all(z[col]==val for z in t),file
    assert obj('audit/independent_m.json')['status']==obj('audit/reg_summary.json')['status']=='PASS'
    assert all(z['status']=='PASS' for z in tab('results/regression.csv'))
    assert sum(int(z['changed']) for z in tab('results/catalog_delta.csv'))==6
    assert Counter(z['protocol'] for z in tab('results/selection.csv') if z['changed']=='1')=={'same':7}
    # Group errors are averaged after converting each job with its own card count.
    for r in tab('results/cohorts.csv'):
        if r['weighting']!='job':continue
        proto=r['cohort'].rstrip('0123456789')
        jobs=[z for z in tab('results/paired_jobs.csv') if z['protocol']==proto and z['method']==r['method']
              and (r['cohort']!='same11' or z['common11']=='1')]
        assert len(jobs)==int(r['n_jobs'])
        v=r['rule']
        kw=math.fsum(float(z[v+'_mae_W4'])*int(z['cards'])/4000 for z in jobs)/len(jobs)
        assert abs(kw-float(r['group_mae_kW']))<1e-8
        kwh=math.fsum(float(z[v+'_group_abs_kWh']) for z in jobs)
        assert abs(kwh-float(r['sum_abs_group_kWh']))<1e-9
    annual=tab('results/reg/scale0_roundoff.csv')
    assert len(annual)==2 and all(float(z['new_minus_old_scale0_kWh'])==0 and abs(float(z['annual_minus_decimal_kWh']))<=1e-9 and
            abs(float(z['scale0_minus_decimal_kWh']))>1e-9 for z in annual)
    print('PASS 8 schemas,',nlinks,'local links,',nrefs,'row references, 44 cases, 20 keyed tables, 854 replay hashes; scale0 exception documented')
if __name__=='__main__':review()
