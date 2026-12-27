"""Verify the sealed review copy offline. Standard library only. Run this file with python -B."""
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import unquote,urlsplit
from decimal import Decimal as D,getcontext
from fractions import Fraction
from collections import Counter,defaultdict
import base64,csv,hashlib,json,math,re,sys,ast
getcontext().prec=72
if not __debug__:raise SystemExit('Use Python with assertions enabled.')
B=Path(__file__).resolve().parents[1]
manifest='reproducibility/files.csv'
def formal():
    def walk(p):
        for q in sorted(p.iterdir()):
            if q.name in ('__pycache__','.pytest_cache','.git')or q==B/'.runtime' or q.suffix in ('.pyc','.pyo') or q.name.startswith('~$'):continue
            assert not q.is_symlink() and q.resolve().is_relative_to(B),q.name
            if q.is_dir():yield from walk(q)
            elif q.is_file()and q!=B/manifest:yield q.relative_to(B).as_posix()
    return sorted(walk(B))
def loc(n):
    p=(B/n).resolve();assert p.is_relative_to(B)and p.is_file()and p.stat().st_size,n
    return p
def sha(n):return hashlib.sha256(loc(n).read_bytes()).hexdigest()
def csvs(n):
    with loc(n).open('r',encoding='utf-8-sig',newline='')as f:
        rd=csv.DictReader(f,strict=True);rs=list(rd)
        assert len(set(rd.fieldnames))==len(rd.fieldnames)and rs and all(None not in x and None not in x.values()for x in rs),n
        return rs
def read(n):return json.loads(loc(n).read_bytes())
def verify_files():
    listing=csvs(manifest);names=formal();keys=[x['path']for x in listing]
    assert keys==names and len({s.casefold()for s in names})==len(names),('file set',sorted(set(keys)^set(names))[:8])
    for r in listing:
        p=loc(r['path'])
        assert p.stat().st_size==int(r['bytes']) and sha(p)==r['sha256'],r['path']
    return names
class Links(HTMLParser):
    def __init__(self):
        super().__init__();self.targets=[];self.ids=set();self.pictures=[];self.anchors=[]
    def handle_starttag(self,tag,attrs):
        v=dict(attrs)
        if 'id'in v:assert v['id']not in self.ids;self.ids.add(v['id'])
        if 'href'in v:self.targets.append(v['href'])
        if 'src'in v:
            assert tag=='img'and v['src'].startswith('data:image/png;base64,')
            self.pictures.append(hashlib.sha256(base64.b64decode(v['src'].split(',',1)[1],validate=True)).hexdigest())
def audit(names):
    count=0;sheets=0
    for n in names:
        p=loc(n);links=[];keys=None
        if p.suffix=='.md':
            links=re.findall(r'\]\(([^)\r\n]+)\)',p.read_text('utf-8-sig'))
        elif p.suffix=='.html'and n.startswith('reports/'):
            page=Links();page.feed(p.read_text('utf8'));page.close();links=page.targets;keys=page.ids
            if n=='reports/main.html':
                assert sorted(page.pictures)==sorted(x['sha256']for x in csvs('figures/index.csv'))
                assert set(t for t in links if t.startswith('https://'))==set(x['url']for x in csvs('audit/sources.csv'))
        elif p.suffix=='.json':read(n)
        elif p.suffix=='.jsonl':
            for r in p.read_text('utf8').splitlines():json.loads(r)
        elif p.suffix=='.py':ast.parse(p.read_text('utf-8-sig'),filename=n)
        elif p.suffix=='.csv':
            for x in csvs(n):
                if n in ('results/recheck.csv','audit/acceptance.csv','audit/gaps.csv','audit/checklist.csv','audit/corrections.csv'):
                    loc(x['evidence']);count+=1
                if n=='figures/index.csv':
                    assert sha(x['path'])==x['sha256']
                    loc(x['program'])
                    for y in x['data'].split('|'):loc(y)
            sheets+=1
        elif p.suffix=='.png':assert p.read_bytes()[:8]==b'\x89PNG\r\n\x1a\n'
        for t in links:
            u=urlsplit(t)
            if u.scheme in ('http','https','mailto'):continue
            assert not u.netloc and not u.scheme,(n,t)
            if u.path:loc(p.parent/unquote(u.path))
            if not u.path and u.fragment and keys is not None:assert unquote(u.fragment)in keys
            count+=1
    return dict(local_references=count,csv_files=sheets)
def sources():
    begin=read('audit/begin.json');end=read('audit/end.json')
    assert begin['protocol_sha256']==sha('audit/protocol.md')
    assert end['branch_commit_same']and end['upstream_bytes']=='PASS'and not end['issues']
    assert end['protected']==len(csvs('audit/protected.csv'))==918 and end['pinned_blobs']==332
    assert end['inputs']=={'exp':260,'fixed':72}and end['raw_inputs']==4
    assert all(v['exit']==0 for v in end['calls'].values())
    assert end['same_status']or(end['status_delta']['original_entries_intact']and end['status_delta']['all_differences_in_other_project'])
    pins=csvs('audit/inputs.csv')
    assert Counter(t['stage']for t in pins)==end['inputs']
    assert {r['path']for r in pins if r['local']!=r['expected']}==set(end['prior_distinct_versions'])
    assert len(end['prior_distinct_versions'])==2
    items={x['path']:x['expected']for x in pins if x['stage']=='exp'}
    for src,dst in [('config/catalog.csv','catalog.csv'),('results/boundary.csv','base_boundary.csv'),
                     ('results/known_groups.csv','base_known_groups.csv'),('results/psu.csv','base_psu.csv')]:
        assert items[src]==sha('config/'+dst)
    assert sha('audit/NOTICE.md')==begin['kit']['inputs/NOTICE.md']
    for t in ('tests/verify_local.json','tests/verify_copy.json'):
        v=read(t);assert v['result']=='PASS'and v['verified_files']==259 and v['manifest_sha256']==items['reproducibility/files.csv']
    fixed=read('tests/baseline_fixed.json')
    assert fixed['status']=='PASS'and fixed['counts']=={'EXACT':72}and len(fixed['plans'])==12
    base=read('tests/old_replay.json')
    assert (base['plans'],base['variants'],base['failed'])==(35,131,[])
    obs=read('audit/first_plot.json')
    assert obs['before_summary']and obs['image']==sha('figures/F01_windows.png')and obs['points']==sha('figures/windows.csv')
    assert obs['source_sha256']==items['results/quarter.csv']and obs['script']==sha('src/observe.py')
    return dict(protected=end['protected'],history=72,prior=260,entire_repo_state=end['status'],other_status_changes=end['status_delta']['added']['total'])
def research():
    ac=csvs('audit/acceptance.csv');assert {r['task']for r in ac}=={'R0'+str(i)for i in range(1,7)}and all(r['status']=='PASS'for r in ac)
    assert len(ac)==6 and len(csvs('audit/checklist.csv'))==49
    assert {'T04','T05'}<={r['id']for r in csvs('audit/gaps.csv')if r['status']=='BLOCKED'}
    handoff=read('reproducibility/handoff.json')
    assert handoff['tool_sha256']==read('audit/begin.json')['kit']['tools/check.py']
    assert handoff['exit']==0 and handoff['review']==dict(tasks={r['task']:'PASS'for r in ac},gate_ok=True,ref_differences=[])
    checks=csvs('results/recheck.csv')
    refs={r['metric']:r for r in csvs('tests/reference_comparison.csv')}
    assert len(refs)==len(checks)==len(set(x['metric']for x in checks))==29
    for r in checks:
        a=refs[r['metric']];assert D(r['actual'])==D(a['actual'])and abs(D(r['actual'])-D(a['reference']))<=D(a['tolerance'])
    jobs=csvs('results/runs.csv')
    assert len(set(x['run_id']for x in jobs))==len(jobs)==46
    assert Counter(x['state']for x in jobs)=={'COMPLETED':35,'CANCELLED':11}
    assert [sum(int(r[n])for r in jobs)for n in ('job_q','job_h','host_q','host_h')]==[334,62,1013,120]
    assert all(r['eligible_ac']=='False'and not r['raw_J']and not r['raw_Wh']for r in jobs)
    assert {k:sum(x['configuration']==k and x['state']=='CANCELLED'for x in jobs)for k in ['LoRA-02','LoRA-08']}=={'LoRA-02':5,'LoRA-08':6}
    raw=read('tests/raw.json')
    assert raw['result']=='PASS'and(raw['jobs'],raw['masks'],raw['components'],raw['raw_rows'],raw['streams'])==(46,1312,2624,10302889,598)
    assert len(csvs('tests/raw_windows.csv'))==1312 and len(csvs('tests/raw_jobs.csv'))==46
    assert all(not x['verified_ac_W']for x in csvs('results/boundary.csv'))
    rec=csvs('results/reconciliation.csv')
    assert D(rec[0]['N_or_scenario_W'])==3125 and D(rec[0]['R_W'])==415 and D(rec[1]['R_proxy_W'])==425
    assert D(rec[3]['R_proxy_W'])==D(rec[3]['other_equivalent_dc_W'])+D(rec[3]['loss_W'])
    details=csvs('results/windows.csv');ind=csvs('tests/independent_windows.csv')
    assert len(details)==1800 and len(ind)==4920 and len(csvs('results/scales.csv'))==60
    independent=read('tests/independent.json')
    assert independent['numeric_references']=='PASS'and independent['maximum_delta_W']<1e-6 and independent['max_cut_delta_W']<1e-6
    windows=defaultdict(list)
    for t in details:
        assert not t['observed_ac_W']
        if t['estimate_W']:
            assert (D(t['estimate_W'])>3000)==(t['over']=='True')
            assert abs(D(t['estimate_W'])*D(t['s'])/3600000-D(t['energy_kWh']))<D('1e-18')
        else:assert t['missing'] and not t['over']and not t['energy_kWh']
        windows[t['mode'],t['scale']].append(t)
    def metric(m,sc):
        ts=windows[m,sc]
        return (len(ts),sum(bool(t['estimate_W'])for t in ts),sum(t['over']=='True'for t in ts))
    for mode,counts in {'R240':(120,51,30,0),'flat_C':(120,51,30,0),'flat_G':(120,0,30,0),
                        'Delta_150':(120,65,30,18),'HPE_150':(120,55,30,6),'Delta_min':(24,8,6,0),
                        'Delta6_150':(0,0,0,0),'HPE6_150':(0,0,0,0)}.items():
        assert metric(mode,'q')==(120,*counts[:2])and metric(mode,'h')==(30,*counts[2:]),mode
    q=windows['R240','q'];h=windows['R240','h']
    assert len({t['run_id']for t in q})==5 and all(D(t['s'])>=855 for t in q)
    for r in h:
        ts=[v for v in q if v['run_id']==r['run_id']and int(v['i'])//4==int(r['i'])]
        assert sorted(int(v['i'])%4 for v in ts)==[0,1,2,3]
        assert sum(D(t['s'])for t in ts)==D(r['s'])
        assert abs(sum(D(t['energy_kWh'])for t in ts)-D(r['energy_kWh']))<D('1e-18')
    assert sum(D(t['s'])for t in q)==D('107920.447123')
    kwh=sum(D(t['energy_kWh'])for t in q)
    assert abs(kwh-D('88.10958131358441'))<D('1e-10')
    return dict(tasks=6,references=29,original_jobs=len(jobs),ac_labels=0,windows=len(details),all_scenario_records=len(ind),R240_kWh=float(kwh))
def capacity():
    grid=csvs('results/capacity_grid.csv');cuts=csvs('results/cuts.csv')
    assert len(grid)==192 and len(cuts)==36
    assert len({(r['case'],r['model'],r['U_W'],r['hosts'],r['allowance_ac_W'])for r in grid})==192
    for t in grid:
        if t['input_W']:
            p=D(t['input_W'])+D(t['allowance_ac_W']);n=int(t['hosts'])
            assert (n*p<=30000)==(t['within']=='True')
            assert D(30000)//p==int(t['max_single_jobs'])
            assert abs(D(t['room_W'])-(30000-p*n))<D('1e-15')
        else:
            assert t['missing']and not t['within']and not t['room_W']and not t['max_single_jobs']
    snap={t['model']:t['max_single_jobs']for t in grid if t['U_W']=='150'and t['hosts']=='10'and t['count12']=='1'and t['allowance_ac_W']=='0'}
    assert snap=={'Delta':'9','HPE':'10','Delta_nominal':'9'}
    cent=csvs('results/U_cent.csv');assert len(cent)==36
    assert sum(t['rounded_exceeds']=='True'for t in cent)==12
    assert [t['safe_U_W']for t in cent if t['n']=='10'and t['count12']=='1'and t['model']in ('Delta','HPE')]==['131.51','93.38','166.44','127.63']
    for t in cent:
        if t['safe_U_W']:assert D(t['safe_margin_W'])>=0>D(t['next_margin_W'])
        else:assert D(t['room_at_low_W'])<0
    crit=csvs('results/critical.csv');ret=csvs('results/returns.csv')
    assert len(crit)==54 and len(ret)==44
    assert sum(D(x['offset_W'])==0 for x in crit)==18
    assert Counter(t['test']for t in ret)=={'lower':13,'return':13,'higher':13,'zero_if_deficit':5}
    lim={}
    for t in crit:
        p=Fraction(t['K_exact_W']);v=Fraction(t['trial_W']);n=int(t['n']);m=int(t['m'])
        H=Fraction(t['published_total_W'])+Fraction(t['room_W'])
        # The published total may stop at the table's decimal resolution. Reconstruct the exact stated budget via the limit.
        total=(Fraction(t['theory_fraction'])+p)*n
        assert abs(H-total)<Fraction(1,10**12)
        assert (n*(v+p)<=total)==(t['possible']=='True') and (v>=0)==(t['physical']=='True')
        available=total//((v+p)*m)
        assert int(t['max_nodes'])==m*available and int(t['max_jobs'])==available
        if D(t['offset_W'])==0:lim[t['i']]=(total,p,n,m)
    for t in ret:
        H,k,n,m=lim[t['i']];v=Fraction(t['trial_W'])
        assert (n*(k+v)<=H)==(t['test']in ('lower','return'))==(t['possible']=='True')
        assert Fraction(t['room_W'])==H-n*(k+v)
        assert H//(m*(k+v))*m==int(t['max_nodes'])
    assert len(csvs('tests/anchor_boundaries.csv'))==36
    return dict(capacity_cells=len(grid),inverse=len(cuts),critical=len(crit),backfill=len(ret))
def programs():
    code={x.name:sha(x)for x in (B/'prototype').glob('*.py')}
    exam=read('tests/exam_receipt.json');diff=read('tests/regression.json');extra=read('tests/extended.json');portable=read('tests/portable.json')
    assert exam['program']==diff['program']==extra['program']==portable['program']==code
    assert all(sha('tests/'+n)==h for n,h in exam['artifacts'].items())
    assert [t['exit']for t in exam['commands']]==[0,0,0]
    assert len(read('tests/answers.json'))==15 and len(read('tests/old_15.json'))==15
    assert len(loc('tests/qa_raw.jsonl').read_text('utf8').splitlines())==15
    gate=read('tests/gate.json')
    assert gate['status']=='PASS'and gate['checks']==gate['passed']==len(gate['records'])==107 and gate['entry_sha256']==code['run.py']
    assert gate['calls']==len(gate['transcript'])==124
    assert all(t['passed']is True and 0<=t['call_start']<t['call_end_exclusive']<=124 for t in gate['records'])
    assert Counter(v['exit']for v in gate['transcript'])=={0:123,2:1}
    assert read('tests/probe_old.json')['passed']==70
    assert len(csvs('tests/changes.csv'))==diff['changed_fields']==590 and diff['unexpected']==0
    assert read('tests/initial_diff/regression.json')['unexpected']==2
    assert read('tests/checked_diff/regression.json')['unexpected']==0
    assert diff['plans']==35 and diff['variants']==131 and diff['distinct_variants']==94
    a=read('tests/before.json');b=read('tests/after.json');index=csvs('tests/calls.csv')
    assert len(a)==len(b)==len(index)==166
    for x,y,k in zip(a,b,index):
        assert x['stdin']==y['stdin']and x['name']==y['name']==k['name']and x['exit']==y['exit']==0
        assert int(k['unexpected'])==0
        p,r=json.loads(x['stdout']),json.loads(y['stdout'])
        for t in ('original','representative_block'):
            if t in p:assert p[t]==r[t]
        if k['kind']=='plan':
            assert all(r.get(t)is None for t in ('validated_kW','validated_kWh','full_kW','full_kWh'))
    assert all(t['result']=='PASS'for t in csvs('tests/challenges.csv'))
    assert len(read('tests/challenges.json'))==extra['live_cases']==101 and len(read('tests/environment.json'))==18
    assert len(portable['location'])==4 and len(portable['file_calls'])==32 and portable['status']=='PASS'
    assert read('tests/path_review.json')['same_results']
    for x,y in zip(csvs('examples/index.csv'),portable['file_calls'],strict=True):
        loc(x['request'])
        assert read(x['response'])==json.loads(y['stdout']) and x['name']==y['sample'] and y['exit']==0
    ui=read('tests/ui_02/interactions.json');web=read('tests/page_math.json')
    assert web['page']==sha('reports/decision.html')==ui['page']
    assert web['result']=='PASS'and web['same_old_grid']==216 and web['psu_comparisons']==96
    assert ui['steps']==len(ui['audit'])==36 and not ui['errors']and not ui['requests']
    assert {x['width']for x in ui['audit']}=={1366,390}
    pr=read('tests/print.json');post=read('tests/print_text.json')
    assert pr['html']==sha('reports/main.html')and pr['pdf']==sha('reports/main.pdf')==post['sha256']
    assert not pr['requests']and not pr['errors']and not pr['overflow']
    assert post['pages']==len(pr['checks'])==20 and len(post['sources'])==5
    assert all(x['has_title']and x['footer']and not x['replacement']for x in post['checks'])
    assert all(x['overflow']==x['nav_horizontal']==0 for x in pr['sizes'])
    return dict(qa=15,cli=107,regression=166,unexpected=0,additional=101,conditions=18,examples=32,ui=36,pages=20)
def replay():
    final='reproducibility/replay04/'
    proof=read(final+'summary.json');log=read(final+'steps.json');cmp=read(final+'comparison.json')
    assert proof['status']=='PASS' and proof['raw'] and proof['browser']and not proof['differences']
    assert proof['commands']==len(log)==28 and all(t['exit']==t['expected']for t in log)
    assert read(final+'diagnosis.json')['replay_script']==sha('src/replay.py')
    assert proof['compared']==len(cmp)==162 and proof['exact']==160
    for t in cmp:
        n=t['path'].replace('tests/ui/','tests/ui_02/')
        assert sha(n)==t['archive'],n
        if t['result']=='UTC_ONLY':
            q=final+'repeat_'+Path(n).name;assert sha(q)==t['replay']
            x,y=read(n),read(q);x.pop('utc');y.pop('utc');assert x==y
        else:assert t['result']=='EXACT' and t['replay']==t['archive']
    return dict(replay=len(cmp),exact=proof['exact'],utc_only=len(proof['utc_only']))
def verify(sealed=True):
    data=verify_files()if sealed else formal()
    result=dict(result='PASS',research='revision_complete_joint_validation_blocked',
        **audit(data),**sources(),**research(),**capacity(),**programs(),**replay(),
        checked_files=len(data),manifest_sha256=sha(manifest)if sealed else None)
    return result
if __name__=='__main__':
    print(json.dumps(verify(),ensure_ascii=False,indent=2))
