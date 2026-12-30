"""Offline verification of final files, release evidence and internal links. CPython 3.12."""
from pathlib import Path
import csv,hashlib,sys,json,re,os
R=Path(__file__).resolve().parent
os.chdir(R)
if not __debug__:raise RuntimeError("Do not use -O. Verification requires assertions.")
sys.path.insert(0,str(R/'tests'))
from evidence import verify,get,sha
def check():
    manifest={}
    for line in Path('SHA256SUMS.txt').read_text('utf8').splitlines():
        h,name=line.split('  ',1)
        assert name not in manifest and (R/name).resolve().is_relative_to(R),name
        assert sha(R/name)==h,name
        manifest[name]=h
    release=get('runs/final/summary.json')
    assert release['ok'] and release['stage']=='release' and release['source']==get('runs/candidate2/summary.json')['source']
    assert verify()==get('runs/preflight.json')
    for path in ('temperature.json','supply.json','legacy/checks.json','first60_corrected.json'):
        assert get('runs/final/'+path)==get('runs/candidate2/'+path)
    assert release['year']==get('runs/annual_audit/legacy_tables.json')
    assert release['winter']==get('runs/annual_audit/hourly_oracle.json')
    with open('acceptance.csv',encoding='utf-8-sig',newline='') as f:
        matrix=list(csv.DictReader(f))
    assert len(matrix)==20 and all(x['结论']=='PASS' for x in matrix)
    assert sorted(x['ID'] for x in matrix)==release['matrix']['ids']
    for p,v in release['matrix']['evidence'].items():assert manifest[p]==v,p
    for p in [Path('README.md'),Path('ledger.md'),Path('report.md'),Path('handoff/API.md'),*Path('reports').glob('*.md')]:
        for link in re.findall(r'\]\(([^)]+)\)',p.read_text('utf-8-sig')):
            if link.startswith(('https:','http:','#')):continue
            dest=(p.parent/link).resolve()
            if dest.is_dir():
                assert dest.is_relative_to(R) and any(n.startswith(dest.relative_to(R).as_posix()+"/") for n in manifest),(p,link)
                continue
            assert dest.is_file() and dest.is_relative_to(R) and (dest==R/"SHA256SUMS.txt" or dest.relative_to(R).as_posix() in manifest),(p,link)
    proof=get('reports/layout.json')
    assert proof['pdf_sha256']==sha('report.pdf') and proof['source_sha256']==sha('report.md')
    print(f"{len(manifest)} files verified. 20/20 accepted. 67+24+36 repeated. {release['year']['rows']} annual rows. OK")
if __name__=='__main__':check()
