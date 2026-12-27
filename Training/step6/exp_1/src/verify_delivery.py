"""Lightweight offline verifier. No Git, kit, CWD layout, raw files, pandas or optional packages needed."""
import base64,csv,collections,decimal,hashlib,html.parser,io,json,math,os,re,sys
from pathlib import Path
from urllib.parse import unquote,urlsplit
B=Path(__file__).resolve().parents[1]
D=decimal.Decimal
if not __debug__:raise SystemExit('Use Python with assertions enabled')
def sha(a):
    if isinstance(a,bytes):return hashlib.sha256(a).hexdigest()
    with Path(a).open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def unique(seq):
    res=dict(seq);assert len(res)==len(seq)
    return res
def js(s):
    def num(x):
        y=float(x);assert math.isfinite(y)
        return y
    return json.loads(s,parse_float=num,parse_constant=num,object_pairs_hook=unique)
def data(n):return js((B/n).read_bytes())
def table(n):
    with (B/n).open(encoding='utf-8-sig',newline='')as f:
        r=csv.DictReader(f,strict=True);assert len(set(r.fieldnames))==len(r.fieldnames)
        v=list(r)
        assert v and all(None not in a and None not in a.values()for a in v),n
        return v
def published():
    for d,dirs,names in os.walk(B,followlinks=False):
        dirs[:]=sorted(x for x in dirs if x not in ['.runtime','.git','.pytest_cache','__pycache__'])
        for x in sorted(names):
            p=Path(d)/x
            if p.suffix in ('.pyc','.pyo') or x.startswith('~$'):continue
            assert not p.is_symlink() and p.resolve().is_relative_to(B)
            yield p.relative_to(B).as_posix()
class Links(html.parser.HTMLParser):
    def __init__(self):
        super().__init__();self.refs=[];self.ids=set();self.images=[]
    def handle_starttag(self,tag,attrs):
        d=dict(attrs)
        if 'id'in d:
            assert d['id']not in self.ids
            self.ids.add(d['id'])
        if tag=='a':self.refs.append(d['href'])
        if tag=='script':assert 'src' not in d
        if tag=='img':
            src=d.get('src','')
            if src.startswith('data:image/png;base64,'):
                self.images.append(sha(base64.b64decode(src.split(',',1)[1],validate=True)))
            elif src:self.refs.append(src)
def links(n,stage=False,building=False):
    p=B/n;s=p.read_text('utf-8')
    if n.endswith('.html'):
        z=Links();z.feed(s)
        for x in z.refs:
            if x.startswith('#'):assert x[1:] in z.ids,x
        if n=='reports/main.html':
            assert len(z.images)==15 and sorted(z.images)==sorted(sha(p)for p in (B/'figures').glob('F*.png'))
        refs=z.refs
    else:refs=re.findall(r'\]\(([^)\s]+)\)',s)
    m=0
    for v in refs:
        t=urlsplit(v)
        if t.scheme:
            assert t.scheme in ['http','https'],(n,v)
            continue
        if not t.path:continue
        q=(p.parent/unquote(t.path)).resolve()
        if not q.is_relative_to(B):
            assert t.path=='../../revision/reports/timechain.md',v
            if stage:assert q.is_file()
            continue
        if n=='audit/NOTICE.md':continue # original license uses upstream relative links
        assert q.exists() or (building and q==B/'tests/delivery.json'),(n,v)
        m+=1
    return m
def numbers():
    q=table('results/quarter.csv');h=table('results/hours.csv')
    jobs=table('results/jobs.csv')
    assert len({r['run_id'] for r in jobs})==len(jobs)==46
    assert all(r['host_set_equal']=='True'and int(r['job_id_matches'])==1 and not(r['consumed_energy_raw_J']or r['raw_Wh'])for r in jobs)
    assert collections.Counter(x['state']for x in jobs)=={'COMPLETED':35,'CANCELLED':11}
    assert sum(int(x['hosts']) for x in jobs)==299
    assert len(table('results/slots.csv'))==1196 and len(table('audit/measurement.csv'))==276
    assert len(q)==380 and len(table('results/host_quarter.csv'))==1312
    good=[];hour=collections.defaultdict(list)
    for x in q:
        a=int(x['nominal_us']);b=int(x['GC_proxy_us'])
        assert b+int(x['gap_us'])==a and 0<=b<=a<=900000000
        assert not any(x[k]for k in ('N_W','B_W','R_proxy_W','R_W','NG_us','NGC_us','NGC_proxy_us'))
        flag=a==900000000 and b>=855000000
        assert (x['status']=='candidate')==flag
        if flag:
            good.append(x);hour[(x['run_id'],int(x['i'])//4)].append(x)
            w=float(x['G_W_per_node'])+float(x['C_proxy_W_per_node'])
            assert abs(w*b*int(x['nodes'])/3.6e12-float(x['components_only_group_kWh']))<1e-7
    full=[x for x in hour.values() if len(x)==4]
    assert (len(good),sum(int(x['nodes'])for x in good),len(h),len(full),sum(int(a[0]['nodes'])for a in full))==(334,1013,62,62,120)
    assert sum(int(x['priority'])<3 for x in good)==242
    assert sum(int(x['GC_proxy_us'])for x in good)==299908941413
    assert sum(int(x['GC_proxy_us'])*int(x['nodes'])for x in good)==906885267103
    assert all(not (x['N_W'] or x['R_proxy_W'] or x['R_W']) for x in h)
    assert len(table('results/energy.csv'))==46 and all(x['eligible']=='False' for x in table('results/energy.csv'))
    k=D('617.4074109131349')*4+D('241.561901349092')
    assert abs(k-D('2711.1915450016315'))<D('1e-10')
    assert [round(D(30000)/v-k,2) for v in (9,10,11)]==[D('622.14'),D('288.81'),D('16.08')]
    assert [D(3000)*i/100-40 for i in (1,3,5)]==[-10,50,110]
    for r in table('results/critical.csv'):
        level=D(r['limit_W'])/int(r['planned_nodes'])-D(r['known_W'])-D(r['allowance_G_C_W'])
        assert abs(level-D(r['critical_R_W']))<D('1e-12')
    assert data('results/peak_check.json')['true_peak_under_W']==200
    for r in table('results/psu.csv'):
        if not r['input_W']:assert r['out_of_range'];continue
        ac=D(r['total12_dc_W'])/D(r['eta12'])+D(r['total54_dc_W'])/D(r['eta54'])
        assert abs(ac-D(r['input_W']))<D('1e-10')
        assert abs(ac-k-D(r['R_proxy_trial_W']))<D('1e-9')
    assert [int(r['pass_count'])for r in table('results/feasibility.csv')if r['extra_bound_W']=='0'and r['reference'].startswith('conditional')]==[4,1,0]
    assert len(table('results/epa_keys.csv'))==969
    assert len(table('results/known_groups.csv'))==9
    for n in ('models','parameters'):
        r=table('results/'+n+'.csv')
        if n=='models':
            assert {x['model'] for x in r}=={'A','B','C','A_B'} and not any(x['mae_W']or x['bias_W']or x['worst_abs_W']for x in r)
        else:
            assert collections.Counter(x['grade']for x in r)=={'engineering':14,'scenario':12,'unresolved':21}
            assert all(x['approved']=='false'for x in r)
    assert data('audit/eagle.json')['paired']==34599
    assert len(table('audit/holdouts.csv'))==12 and all(x['eligible']=='0'for x in table('audit/holdouts.csv'))
    for x in table('results/eagle_support.csv'):
        if x['author_final']=='all' and x['scope']=='span_ge24':assert (x['records'],x['paired_q'],x['paired_blocks'])==('10','1047','2')
    coverage=table('results/coverage.csv')
    for target in ('N','B','R','R_proxy'):
        selected=[x for x in coverage if x['domain']=='Kestrel' and x['target']==target]
        assert selected and all(x['eligible']=='0'for x in selected)
        assert sorted(int(x['total'])for x in selected if x['group_id']=='all')==[46,62,120,299,334,1013]
    for value,group in ((260,'29.712'),(310,'30.212')):
        assert round((k+value)*10/1000,3)==D(group)
    assert ((k+260)*10<30000<(k+310)*10) and D(50)/D(3000)<D('.03')
    assert sum(r['APA_H100_positions']!=''for r in table('results/epa_keys.csv'))==108
    assert sum(r['H_by_protocol_W']!='' for r in table('results/epa_keys.csv'))==297
    return dict(jobs=len(jobs),job_q=len(good),hours=len(full),independent_joint_labels=0)

def receipts():
    first=data('tests/first_receipt.json');ans=data('tests/answers.json')
    trace=[js(x)for x in (B/'tests/qa_raw.jsonl').read_bytes().splitlines()]
    assert first['n']==len(trace)==len(ans)==15
    assert sha(B/'tests/qa_raw.jsonl')==first['raw_trace_sha256'] and sha(B/'tests/answers.json')==first['answers_sha256']
    for x in table('tests/official.csv'):
        it,=[r for r in trace if r['stdin_sha256']==x['input_sha256']]
        assert x['result']=='PASS' and it['output']==ans[x['id']] and it['full_response']['status']==x['status']
    r=data('tests/changed.json')
    assert len(r)==131 and len({v['test']for v in r})==94
    assert all(x['result']=='PASS'and x['actual_status']==x['expected_status']for x in table('tests/changed.csv'))
    reg=table('tests/regression.csv')
    assert len(reg)==12 and all(x['request_same']==x['original_return_same']=='True' and float(x['summary_max_abs'])<1e-12 for x in reg)
    t=table('tests/independent.csv')
    assert len(t)==9 and all(r['status']=='PASS'for r in t)
    raw=data('tests/raw_recheck.json')
    assert raw['result']=='PASS' and raw['streams']==598 and raw['records']==10302889 and raw['mean_checks']==2624
    assert raw['max_W_error']<5e-10 and raw['max_J_error']<6e-7
    page=data('tests/page.json')
    assert page['status']=='PASS' and page['page_sha256']==sha(B/'reports/decision.html')
    assert (page['valid'],page['rejected'])==(36,11)
    plans=table('results/plans.csv')
    assert len(plans)==35
    for x in plans:
        a=data(x['request']);z=data(x['response'])
        assert z['status']==x['status'] and z['approved']is False
        assert not x['validated_kW']and not x['validated_kWh']
        for f in ['known_kW','known_kWh','full_kW','full_kWh','unknown_node_h']:
            if x[f]:assert abs(float(x[f])-z[f])<1e-10
            else:assert z.get(f)is None
        if not x['duration_s']:assert not (x['known_kWh'] or x['full_kWh'] or x['validated_kWh'])
        if x['plan_id']in ('SD','LoRA'):
            assert a['mode']=='S01' and z['known_kW']==4*z['known_kWh'] and z['full_kW']is None
            assert round(z['known_kW'],6)==(2.711192 if x['plan_id']=='SD'else 5.254271)
    hist=table('audit/history.csv')
    assert len(hist)==72 and collections.Counter(x['status']for x in hist)=={'EXACT':70,'DIFFERENT':2}
    assert all(sha(B/'prototype'/n)==v for n,v in first['program'].items()if n!='frozen.py')
    assert data('reproducibility/official_15.json')['stdout']['passed']==15
    p=data('tests/portable.json')
    assert p['status']=='PASS' and len(p['plans'])==35 and len(p['adapters'])==15 and p['new_files']==0
    assert p['stage_inputs']==9 and p['legacy_inputs']==6 and p['missing_legacy_rejected'] and p['minimal_without_history']
    pdf=data('tests/print.json')
    assert pdf['result']=='PASS' and len(pdf['pages'])==20 and pdf['sha256']==sha(B/pdf['path'])
    assert sha(B/'results/known_comparison.csv')==data('reproducibility/null_correction.json')['after']
    assert sum(r['job_h']=='0' and r['h_min_W']==r['h_max_W']=='' for r in table('results/known_comparison.csv'))==22
    return dict(original_plans=len(reg),plans=len(plans),official=len(ans),extra_calls=len(r),independent=len(t),portable_plans=35,print_pages=20)
def collection(building=False):
    base=set(published())
    nlinks=0;ncsv=0;allcols=set()
    for n in sorted(base):
        p=B/n
        assert p.stat().st_size>0,n
        if n.endswith('.json'):data(n)
        if n.endswith('.jsonl'):
            for l in p.read_bytes().splitlines():js(l)
        if n.endswith('.csv'):
            vals=table(n);ncsv+=1
            for v in vals:
                assert not any(re.fullmatch(r'[-+]?(?:nan|inf|infinity)',z.strip(),re.I)for z in v.values()),n
            if n!='audit/columns.csv' and n.split('/')[0]in ('results','tests','audit','figures','config'):
                allcols.update((n,k,len(vals),sum(row[k]==''for row in vals))for k in vals[0])
        if n.endswith('.md')or n in ('reports/main.html','reports/decision.html'):nlinks+=links(n,building=building)
    col=table('audit/columns.csv')
    assert allcols=={(r['path'],r['column'],int(r['records']),int(r['empty']))for r in col}
    fig=table('figures/index.csv')
    assert len(fig)==15
    sources={x['source_id']for x in table('audit/sources.csv')};assert len(sources)==66
    for n in ['results/models.csv','results/parameters.csv','results/equipment.csv','results/coverage.csv','config/catalog.csv','figures/index.csv']:
        for x in table(n):
            ids=set(re.split('[|;]',x['source_ids']))-{''}
            assert ids<=sources,(n,ids-sources)
    for v in fig:
        assert v['path']in base and v['script']in base and set(v['data'].split(';'))<=base
        assert (B/v['path']).read_bytes()[:8]==b'\x89PNG\r\n\x1a\n'
    acceptance=table('audit/acceptance.csv')
    for issue in table('audit/failures.csv'):
        assert issue['check']in base or (building and issue['check']=='tests/delivery.json')
    assert [t['status']for t in acceptance]==['PASS','PASS','PASS','BLOCKED','BLOCKED','PASS']
    assert all(t['evidence']in base for t in acceptance)
    return dict(local_links=nlinks,column_checks=len(col),source_ids=len(sources),figures=len(fig))
def final_checks():
    rep=data('reproducibility/replay.json')
    assert rep['run']=='check_04' and rep['result']=='PASS'and rep['steps']==19 and rep['exact']==167 and rep['differences']==[]
    assert rep['identical_after_resolving_adapter']==['reproducibility/official_15.json']
    for v in table('reproducibility/replay_files.csv'):
        assert sha(B/v['path'])==v['first'],v['path']
    for v in data('reproducibility/replay_steps.json'):
        assert v['exit']==0 and sha(B/'src'/(v['cmd'].split()[0]+'.py'))==v['sha256']
    assert data('reproducibility/handoff.json')['exit']==0 and 'STRUCTURE_OK' in data('reproducibility/handoff.json')['stdout']
    after=data('reproducibility/start_end.json')
    assert after['end']['unchanged'] and after['end']['workspace']==after['workspace']
    second=data('reproducibility/second_receipt.json')
    assert all(sha(B/'prototype'/k)==s for k,s in second['program'].items())
    assert all(second[t]==data('tests/first_receipt.json')[t]for t in ('n','input_sha256','driver_sha256','answers_sha256','raw_trace_sha256'))
    end=data('audit/end.json')
    assert end['unchanged'] and end['protected']==918 and end['fixed']==72
    start=data('audit/begin.json')
    assert end['workspace_check']['restored']==start['workspace']
    assert sha(B/'audit/protocol.md')==start['protocol']
    kit=data('reproducibility/input_manifest.json')
    assert kit['archive_sha256']==start['zip'] and kit['original_manifest']==start['kit']
    assert len(kit['files'])==22 and len(kit['formal_documents'])==2
    assert after['workspace']==end['workspace_check']['raw']
    assert len(rep['by_role'])==2 and rep['by_role']['generated']==164 and rep['by_role']['hand-audited input']==4
    old=data('reproducibility/check_02/diagnosis.json')
    assert old['protected_exact'] and old['raw_command_exit']==1 and old['vs_initial']['untracked_additions']==380
    return dict(replay=rep['run'],exact=rep['exact'],adapter_path_only=1,protected=end['protected'],handoff='PASS')
def evaluate(building=False):
    return {'result':'PASS','research_status':'completed_with_blockers',**numbers(),**receipts(),**collection(building),**final_checks()}
def main():
    f='reproducibility/files.csv'
    rows=table(f);seen={x['path']for x in rows}
    assert len(seen)==len(rows) and f not in seen
    for r in rows:
        n=r['path'];p=B/n
        assert p.resolve().is_relative_to(B) and p.is_file()and p.stat().st_size==int(r['bytes']) and sha(p)==r['sha256'],n
    listed=set(published())-{f}
    assert seen==listed,('unexpected or missing',sorted(listed^seen)[:8])
    receipt=evaluate()
    assert receipt==data('tests/delivery.json')
    print(json.dumps(dict(receipt,verified_files=len(rows),manifest_sha256=sha(B/f)),ensure_ascii=False))
if __name__=='__main__':main()
