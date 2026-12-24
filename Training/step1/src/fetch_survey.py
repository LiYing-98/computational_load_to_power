"""Download only the listed public catalogs and datasets. Never import fetched code."""
from pathlib import Path
import os, io, urllib.request as u, urllib.parse as up, hashlib, sys, datetime, csv, json, time, concurrent.futures, shutil
ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/'.runtime/survey'
REPO={'S05':'MIT-AI-Accelerator/MIT-Supercloud-Dataset','S06':'RRZE-HPC/hpc-ai-perf-bench','S07':'InternLM/AcmeTrace','S08':'alibaba/clusterdata','S10':'sashavor/co2_inference','S11':'hm-green-it-lab/hotc2026','S12':'jaayala/energy_edge_AI_dataset','S14':'chenxuniu/TokenPowerBench','X01':'FAIRC-Research/slmtrainbench','X02':'vellankisathwik/Generative-AI-Workload-Power-Profiles'}
def targets():
    yield 'H0_root','https://raw.githubusercontent.com/LiYing-98/computational_load_to_power/45aa89f4d9b39fa46b67d375d905f86f101cb536/'+up.quote('数据集来源总结.txt')
    for s,r in REPO.items():
        yield s+'_tree','https://api.github.com/repos/'+r+'/git/trees/HEAD?recursive=1'
        yield s+'_readme',f'https://raw.githubusercontent.com/{r}/HEAD/README.md'
    yield 'S06_zen','https://zenodo.org/api/records/20083679'
    yield 'S06_guide','https://raw.githubusercontent.com/RRZE-HPC/hpc-ai-perf-bench/main/llm/training/README.md'
    yield 'S08_schema','https://raw.githubusercontent.com/alibaba/clusterdata/master/cluster-trace-gpu-v2026/docs/schema.md'
    yield 'S08_guide','https://raw.githubusercontent.com/alibaba/clusterdata/master/cluster-trace-gpu-v2026/README.md'
    yield 'S09_meta','https://huggingface.co/api/datasets/ml-energy/benchmark-v3'
    for k,key in [('S05','LICENSE'),('S07','LICENSE.txt'),('S07','data/job_trace/trace_kalos.csv'),('S07','data/job_trace/trace_seren.csv'),('S08','cluster-trace-gpu-v2026/docs/data_download.md'),('X01','data/benchmark-data.json')]:
        yield k+'_'+key.split('/')[-1].split('.')[0],f'https://raw.githubusercontent.com/{REPO[k]}/HEAD/{key}'
    yield 'S05_release','https://api.github.com/repos/MIT-AI-Accelerator/MIT-Supercloud-Dataset/releases'
    yield 'S05_web','https://dcc.mit.edu/'
    yield 'X03_zen','https://zenodo.org/api/records/16401633'
    yield 'X04_web','https://arxiv.org/html/2610.38315v1'
    yield 'X05_zen','https://zenodo.org/api/records/24245206'
    yield 'S06_paper','https://arxiv.org/html/2603.16164v1'
    if 'S06_zip' in sys.argv:yield 'S06_zip','https://zenodo.org/api/records/20083679/files/hpc-ai-perf-bench-efficiency.zip/content'
    yield 'S05_data','https://dcc.mit.edu/data/'
    yield 'S05_demo','https://raw.githubusercontent.com/MIT-AI-Accelerator/MIT-Supercloud-Dataset/HEAD/notebooks/Generating-the-labelled-dataset.ipynb'
    yield 'S05_intro','https://raw.githubusercontent.com/MIT-AI-Accelerator/MIT-Supercloud-Dataset/HEAD/notebooks/Intro-to-MIT-Supercloud-Dataset.ipynb'
    yield 'X04_tree','https://api.github.com/repos/systems-power-review/training-power-trace-explorer/git/trees/HEAD?recursive=1'
    yield 'X04_explorer','https://systems-power-review.github.io/training-power-trace-explorer/'
    yield 'X04_readme','https://raw.githubusercontent.com/systems-power-review/training-power-trace-explorer/HEAD/README.md'
    yield 'S07_hf','https://huggingface.co/api/datasets/Qinghao/AcmeTrace'
    yield 'S08_tail','https://tre-clusterdata.oss-cn-hangzhou.aliyuncs.com/cluster-trace-gpu-v2026/data/asi_opensource_job_execution_summary.zip','1188229495-1188295030'
    yield 'S05_list','https://mit-supercloud-dataset.s3.amazonaws.com/?list-type=2&delimiter=/&prefix=datacenter-challenge/202201/'
    yield 'S05_bucket','https://mit-supercloud-dataset.s3.amazonaws.com/?list-type=2&prefix=datacenter-challenge/202201/'
    for k,key in [('guide','docs/google-drive-public-data.md'),('public','github-pages/public-data.ts'),('license','LICENSE-DATA')]:
        yield 'X04_'+k,'https://raw.githubusercontent.com/systems-power-review/training-power-trace-explorer/HEAD/'+key
    yield 'X04_home','https://systems-power-review.github.io/AI-power-trace-explorer/'
    yield 'S08_head','https://tre-clusterdata.oss-cn-hangzhou.aliyuncs.com/cluster-trace-gpu-v2026/data/asi_opensource_job_execution_summary.zip','0-1023'
    base='https://mit-supercloud-dataset.s3.amazonaws.com/'
    for suffix in ('LICENSE','labelled_jobids.csv','slurm-log.csv','tres-mapping.txt'):
        yield 'S05_d_'+suffix.split('.')[0],base+'datacenter-challenge/202201/'+suffix
    for field in ('gpu','cpu'):
        yield 'S05_'+field,base+'?list-type=2&max-keys=50&prefix=datacenter-challenge/202201/'+field+'/'
    yield 'S08_footer','https://tre-clusterdata.oss-cn-hangzhou.aliyuncs.com/cluster-trace-gpu-v2026/data/asi_opensource_job_execution_summary.zip','1187639671-1188295030'
    yield 'X04_archive','https://api.github.com/repos/systems-power-review/AI-power-trace-explorer/commits?path=github-pages/public-data/catalog.json&per_page=5'
    yield 'X04_release','https://api.github.com/repos/systems-power-review/AI-power-trace-explorer/releases'
    for n in range(100):
        yield f'S05_g{n:02d}',base+f'?list-type=2&prefix=datacenter-challenge/202201/gpu/{n:04d}/'
    yield 'S06_tail','https://zenodo.org/api/records/20083679/files/hpc-ai-perf-bench-efficiency.zip/content','297900651-298424938'
    if 'ali' in sys.argv:
        import pyarrow.parquet as pq
        footer=(CACHE/'S08_footer').read_bytes()[:-121]
        md=pq.read_metadata(io.BytesIO(footer))
        for n in range(0,md.num_row_groups,20):
            rg=md.row_group(n)
            start=83+rg.column(3).dictionary_page_offset
            end=83+rg.column(9).dictionary_page_offset+rg.column(9).total_compressed_size-1
            yield f'S08_rg{n:03d}','https://tre-clusterdata.oss-cn-hangzhou.aliyuncs.com/cluster-trace-gpu-v2026/data/asi_opensource_job_execution_summary.zip',f'{start}-{end}'
    yield 'S06_cfg','https://zenodo.org/api/records/20083679/files/hpc-ai-perf-bench-efficiency.zip/content','1184470-1197170'
    import re,collections
    if 'mit' in sys.argv:
        labels={r['id_job']:r['model'] for r in csv.DictReader((CACHE/'S05_d_labelled_jobids').open()) if 'bert' in r['model']}
        files=collections.defaultdict(list)
        for i in range(100):
            part=(CACHE/f'S05_g{i:02d}').read_text(encoding='utf8')
            for k in re.findall(r'<Key>([^<]+)</Key>',part):
                idx=k.split('/')[-1].split('-')[0]
                if idx in labels:files[idx].append(k)
        for m in ['bert-base-uncased','distilbert-base-uncased']:
            sample=sorted((i for i in files if labels[i]==m and len(files[i])==1),key=lambda i:hashlib.sha256(i.encode()).hexdigest())[:4]
            for n,i in enumerate(sample):
                key='S05_'+m[0]+str(n)
                yield key,base+files[i][0]
                yield key+'cpu',base+files[i][0].split('/gpu/')[0]+'/cpu/'+files[i][0].split('/gpu/')[1].split('/')[0]+'/'+i+'-timeseries.csv'
    if 'list2' in sys.argv:
        for i in range(100):
            part=(CACHE/f'S05_g{i:02d}').read_text(encoding='utf8')
            k=re.findall(r'<Key>([^<]+)</Key>',part)[-1]
            yield f'S05_p{i:02d}',base+f'?list-type=2&prefix=datacenter-challenge/202201/gpu/{i:04d}/&start-after='+k
    for k in ('S10','S12'):
        yield k+'_LICENSE',f'https://raw.githubusercontent.com/{REPO[k]}/HEAD/LICENSE'
    yield 'S09_card','https://huggingface.co/datasets/ml-energy/benchmark-v3/raw/main/README.md'
    yield 'S09_old','https://huggingface.co/api/datasets/ml-energy/benchmark-v3/revision/fea6cb99d037d11f86f9c45a6991b9e5764f4529'
def fetch(it):
    k,url=it[:2]
    p=CACHE/k
    if p.is_file():return
    if len(sys.argv)>1 and k not in sys.argv[1:]:
        import re
        modes={'list2':r'S05_p[0-9]{2}', 'mit':r'S05_[bd][0-3](cpu)?','ali':r'S08_rg[0-9]{3}'}
        if not any(name in sys.argv and re.fullmatch(pattern,k) for name,pattern in modes.items()):return
    req=u.Request(url,headers={'User-Agent':'training-power-research/1.0'})
    if len(it)==3:req.add_header('Range','bytes='+it[2])
    for trial in range(2):
        meta={'key':k,'url':url,'accessed_at':datetime.datetime.now().astimezone().isoformat(timespec='seconds')}
        try:
            with u.urlopen(req,timeout=50) as f, p.with_suffix(f'.{os.getpid()}.part').open('wb') as out:
                if len(it)==3:
                    meta['range']=f.headers.get('Content-Range','')
                    if f.status!=206:raise ValueError('Range unsupported')
                digest=hashlib.sha256()
                while b:=f.read(524288):
                    out.write(b);digest.update(b)
                if k=='S06_zip' and out.tell()!=298424939:raise ValueError('short download')
                meta.update(status=f.status,bytes=out.tell(),sha256=digest.hexdigest(),mime=f.headers.get_content_type())
            p.with_suffix(f'.{os.getpid()}.part').replace(p)
        except Exception as ex:
            meta.update(status=getattr(ex,'code',type(ex).__name__))
        with (CACHE/(k+'_log.jsonl')).open('a',encoding='utf8') as log:
            print(json.dumps(meta,ensure_ascii=False),file=log)
        print(k,meta['status'],meta.get('bytes'),flush=True)
        if p.is_file() or meta['status'] in (404,401,403):break
        time.sleep(1)
if __name__=='__main__':
    CACHE.mkdir(parents=True,exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        list(pool.map(fetch,targets()))
