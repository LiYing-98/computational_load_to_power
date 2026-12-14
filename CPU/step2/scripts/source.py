"""Provenance for the acquired public archive, local reference materials and actual selected members."""
from common import *
from bs4 import BeautifulSoup
def main():
    check_archive()
    info=read(A/'archive_receipt.json')
    ref=R/'01_sources/references'
    refs=read(ref/'external_sources.json')
    lookup=read(ref/'script_lookup.json')
    catalog='https://data.nlr.gov/submissions/312'
    license_url='https://data.nlr.gov/node/312/license'
    doi='10.7799/3025227'
    paper='https://arxiv.org/pdf/2604.07345v1'
    citation=BeautifulSoup((ref/'catalog.html').read_bytes(),'html.parser').select_one('.field--name-cite-this-dataset').get_text(' ',strip=True).removeprefix('Cite This Dataset ')
    notice=BeautifulSoup((ref/'license.html').read_bytes(),'html.parser').find('main').get_text('\n\n',strip=True)
    assert 'Alliance' in notice and doi in citation
    license_text=f"""# NLR 数据归属与许可

{citation}

[目录]({catalog}) · [许可原页]({license_url}) · [论文 v1]({paper})

本地副本限本研究使用。数据来自美国能源部 DOE 所属 National Laboratory of the Rockies，由 Alliance for Energy Innovation, LLC 运营。研究者自行完成分域、时间窗、代理量和模型分析。后续使用应核对原许可并保留完整声明。上游程序、论文及其他参考实现分别遵守各自许可。

## Original notice

{notice}
"""
    (P/'upstream_license_and_citation.md').write_text(license_text,encoding='utf8')
    (A/'raw/LICENSE.md').write_text(license_text,encoding='utf8')
    items=[]
    def add(p,url,version,kind,lic,**extra):
        items.append(dict(path=p.relative_to(R).as_posix(),url=url,version=version,kind=kind,license=lic,
            bytes=p.stat().st_size,sha256=sha(p),local_mtime_utc=datetime.fromtimestamp(p.stat().st_mtime,timezone.utc).isoformat(),**extra))
    add(ZIP,info['url'],'2','archive',license_url,doi=doi)
    add(ref/'catalog.html',catalog,'updated 2026-07-17','catalog',license_url,doi=doi)
    add(ref/'license.html',license_url,'2026-12-14 snapshot','notice',license_url)
    add(ref/'paper.pdf',paper,'v1','paper','arXiv record; citation only')
    for r in refs['sources']:
        if not r.get('path') or R/r['path']==ref/'paper.pdf':continue
        add(R/r['path'],r['url'],r['version'],'reference implementation',r['license'])
        assert items[-1]['sha256']==r['sha256']
    total=sum(i['bytes'] for i in items)+sum(i['bytes'] for i in lookup.values())
    assert total<1500000000
    selected=set(pd.read_csv(B/'training_boundary.csv').member)
    selected.update(['README.md','requirements.txt','01_aggregated_datasets/utilities.py','01_aggregated_datasets/training/metadata.csv'])
    lookup_results={}
    with archive() as z:
        for n in z.namelist():
            if any(n.startswith(prefix(f)) for f in FAMS for prefix in (raw,agg)) and not n.endswith('/'):selected.add(n)
        for n in sorted(selected):
            m=z.getinfo(n)
            with z.open(n) as src:digest=hashlib.file_digest(src,'sha256').hexdigest()
            items.append(dict(path='01_data/raw/dataset.zip!/'+n,url=info['url'],doi=doi,version=2,kind='member',license=license_url,bytes=m.file_size,sha256=digest,zip_local=datetime(*m.date_time).isoformat(),crc32=f'{m.CRC:08x}'))
        for n,source in lookup.items():
            if n=='serve.py':continue
            code=z.read('01_aggregated_datasets/'+n)
            blob=hashlib.sha1(b'blob %d\0'%len(code)+code).hexdigest()
            lookup_results[n]=dict(git=source['url'],archive_blob=blob,match=blob==source['sha'])
    csv(pd.DataFrame(items),A/'source_manifest.csv')
    recs=[json.loads(l) for l in (R/'.runtime/parts/requests.jsonl').read_text().splitlines()]
    blocks=sorted(tuple(map(int,k['content_range'].split('/')[0].split(' ')[1].split('-'))) for k in recs)
    assert blocks[0][0]==0 and blocks[-1][1]+1==info['total'] and all(u[1]+1==v[0] for u,v in zip(blocks,blocks[1:]))
    save(A/'acquisition_receipt.json',dict(**info,catalog=catalog,doi=doi,citation=citation,license_url=license_url,
        initial_free_D_bytes=58869370880,local_check='Project, current working tree, downloads and HF cache inspected. No matching archive found. Existing literature copies not used as data.',
        inventory='ZIP central directory using disjoint suffix and directory requests before large download. Read selected members via streams; no execution of archived code.',
        budget_bytes=1500000000,known_payload_bytes=total,archive_bytes=info['received_bytes'],selected_sha256_count=len(selected),
        transfer_scope='Successful local body bytes + public connector source sizes. Headers, redirects, browsing and service transport overhead not measured. No other experimental data obtained.',
        ranges=recs,continuous=True,reference_blobs='01_sources/references/script_lookup.json',script_match=lookup_results))
    save(P/'source_versions.json',dict(catalog=catalog,doi=doi,resource_version=2,archive_last_modified=info['last_modified'],archive_sha256=info['sha256'],paper=paper,
       script_lookup=lookup,implementation_manifest='01_sources/references/external_sources.json',local_stage_history='reproducibility/history_before.json',
       task_sha256=sha(P/'Codex_CPU_step2_研究任务书.md'),data_sources='01_data/source_manifest.csv',attribution='00_protocol/upstream_license_and_citation.md'))
    print(total,len(selected),[(k,r['match']) for k,r in lookup_results.items()])
if __name__=='__main__':main()
