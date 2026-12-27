"""Read-only integrity checks for this delivery, complementary to the supplied checks."""
from pathlib import Path
import argparse,json,csv,hashlib,re,ast,collections,struct,sys
ROOT=Path(__file__).resolve().parents[1]
def digest(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def data(p):return json.loads((ROOT/p).read_bytes())
def ix(p):
    with (ROOT/p).open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f,strict=True))
def inside(p):
    p=p.resolve()
    assert p.is_relative_to(ROOT) and p.is_file() and p.stat().st_size>0,p.name
    return p
def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--pre-manifest',action='store_true',help='only before the official manifest is generated')
    arg=cli.parse_args()
    if not __debug__:raise SystemExit('Disable -O')
    out=collections.Counter()
    manifest='reproducibility/files.csv';items=set()
    for p in sorted(ROOT.rglob('*')):
        assert not p.is_symlink(),p.name
        if '__pycache__'in p.parts or not p.is_file():continue
        k=p.relative_to(ROOT).as_posix();inside(p)
        if k==manifest:continue
        items.add(k)
        if p.suffix in ('.png','.pdf'):continue
        assert p.suffix in ('.py','.cjs','.md','.txt','.csv','.json'),k
        s=p.read_text(encoding='utf-8-sig')
        assert chr(0)not in s and '\ufffd'not in s,k
        if p.suffix=='.py':
            ast.parse(s);out['python_parsed']+=1
        if p.suffix=='.md':
            out['md']+=1
            for uri in re.findall(r'\]\(([^)\n]+)\)',s):
                if uri.startswith(('https://','http://','#')):continue
                q=(p.parent/uri.split('#')[0]).resolve()
                if arg.pre_manifest and q==ROOT/manifest:continue
                inside(q);out['local_links']+=1
        if p.suffix=='.json':
            json.loads(s);out['json']+=1
        if p.suffix=='.csv':
            out['csv']+=1
            with p.open(encoding='utf-8-sig',newline='')as f:
                csvin=csv.reader(f,strict=True);keys=next(csvin);assert len(keys)==len(set(keys))
                count=0
                for row in csvin:
                    count+=1
                    assert len(row)==len(keys),(k,count)
                    if 'evidence'in keys:
                        ev=row[keys.index('evidence')]
                        if ev:inside(ROOT/ev);out['evidence_links']+=1
                assert count,k
    figs=ix('figures/index.csv');assert len(figs)==12
    text=(ROOT/'reports/main.md').read_text(encoding='utf8')
    for z in figs:
        p=inside(ROOT/'figures'/z['file']);inside(ROOT/z['script'])
        assert text.count(z['file'])==1
        for t in z['data'].split('|'):inside(ROOT/t)
        with p.open('rb')as f:hdr=f.read(24)
        assert hdr[:8]==b'\x89PNG\r\n\x1a\n'and min(struct.unpack('>II',hdr[16:24]))>=950
        out['figures']+=1
    md=digest(ROOT/'reports/main.md')
    assert md==data('tests/report.json')['report_sha256']
    pdf=data('tests/pdf.json')
    assert digest(ROOT/'reports/main.pdf')==pdf['sha256']
    assert pdf['page_count']==30 and all(z['searchable'] and not z['invalid']and not z['missing_CJK']for z in pdf['pages'])
    assert pdf['layout']['images']==12 and pdf['layout']['tables']==29
    assert all(z['good'] and not z['overhang']for z in pdf['layout']['pages'])
    for f,total in [('full',386),('local',344)]:
        q=data(f'tests/{f}_rebuild.json')
        assert q['new_outputs']==q['identical']==total==len(q['outputs'])and not q['missing']and not q['changed']
        assert all(s['exit']==0 and s['stderr_bytes']==0 for s in q['steps'])
        for name,h in q['outputs'].items():assert digest(inside(ROOT/name))==h,name
        out[f+'_outputs']=total
    for suffix in ['','fixed_']:
        q=data(f'reproducibility/{suffix}before.json')
        z=data(f'reproducibility/{suffix}after.json')
        assert q['files']==z['files']and not z['differences']
        assert len(q['files'])==665 and z['pins_sha256']==digest(ROOT/'audit/pins.csv')
    assert {k for k,x in data('reproducibility/before.json')['files'].items()if x['state']!='EXACT'}=={r['path']for r in data('reproducibility/diff.json')}
    for z in ix('examples/index.csv'):
        assert digest(inside(ROOT/z['request']))==z['request_sha256']
        assert digest(inside(ROOT/z['response']))==z['response_sha256']
        r=data(z['response'])
        assert r['approved']is False and r['verified']is False
        out['cli']+=1
    assert out['cli']==145
    assert len(ix('audit/acceptance.csv'))==6 and all(r['status']=='PASS'for r in ix('audit/acceptance.csv'))
    assert not any(r['eligible_label']!='false'for r in ix('results/labels.csv'))
    assert all(not any(q[v]for v in ['mae_W','bias_W','mape_N_pct','energy_bias_kWh','peak_under_W','max_under_W','missed_windows','false_alarms','max_job_error'])and q['n_eval']=='0'for q in ix('results/models.csv'))
    assert all(r['approved']==r['default']=='false'for r in ix('results/registry.csv'))
    if not arg.pre_manifest:
        index=ix(manifest);assert len(index)==len(items)and {r['path']for r in index}==items
        for r in index:
            p=inside(ROOT/r['path'])
            assert p.stat().st_size==int(r['bytes'])and digest(p)==r['sha256'],r['path']
    print(json.dumps(dict(status='PASS',manifest_checked=not arg.pre_manifest,files_except_manifest=len(items),**out),ensure_ascii=False))
if __name__=='__main__':main()
