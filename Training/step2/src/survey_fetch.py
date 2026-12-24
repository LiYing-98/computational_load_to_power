"""Network step, public read-only URLs. No downloaded program is executed."""
import urllib.request as ur, datetime, json, hashlib, re, csv, sys, concurrent.futures as cf, time
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
DATA=BASE/'.runtime/survey'
OLD=BASE.parent/'step1/.runtime/survey'
GH='https://api.github.com/repos/'
RAW='https://raw.githubusercontent.com/'
EXP='systems-power-review/AI-power-trace-explorer'
RR='RRZE-HPC/hpc-ai-perf-bench'
def catalog():
    old={json.loads(f.read_text(encoding='utf8').splitlines()[-1])['key']:json.loads(f.read_text(encoding='utf8').splitlines()[-1])['url'] for f in OLD.glob('*_log.jsonl')}
    keys=['S06_zen','S06_tree','S06_guide','S07_tree','S07_hf','S08_tree','S09_meta','S10_tree','S11_tree','S12_tree','S14_tree','S05_data','X01_tree','X02_tree','X03_zen','X05_zen','X04_tree','X04_readme','X04_web','X04_home','X04_release','X04_explorer']
    return {**{k:old[k] for k in keys},'X04_docs':RAW+EXP+'/HEAD/docs/google-drive-public-data.md','X04_info':'https://arxiv.org/abs/2610.38315','X04_org':'https://api.github.com/users/systems-power-review/repos','X04_license':RAW+EXP+'/HEAD/LICENSE-DATA','X04_paper':'https://arxiv.org/src/2610.38315v1','S06_release':GH+RR+'/releases','S06_zen2':'https://zenodo.org/api/records/20083679/versions/latest','S06_paper':'https://arxiv.org/abs/2603.16164','X06_info':'https://huggingface.co/api/datasets/simgar/h200-power-workload-traces-10MHz_5s','X06_card':'https://huggingface.co/datasets/simgar/h200-power-workload-traces-10MHz_5s/raw/main/README.md','X07_index':'https://raw.githubusercontent.com/gridpass/data-center-datasets/HEAD/README.md','X08_guide':'https://gpu2grid.io/openg2g/guide/data-pipeline/'}
def text(k):return (DATA/k).read_text(encoding='utf8')
def fetch(pair):
    key,url=pair
    path=DATA/key
    if path.is_file():return
    meta={'key':key,'url':url,'date':datetime.datetime.now().astimezone().isoformat(timespec='seconds')}
    try:
        req=ur.Request(url,headers={'User-Agent':'research data inventory/2.0'})
        with ur.urlopen(req,timeout=32) as r:
            buf=r.read(90_000_001)
            if len(buf)>90_000_000:raise ValueError('large file, require chunking')
            if r.headers.get('Content-Length') and len(buf)!=int(r.headers['Content-Length']):raise RuntimeError('short read')
            meta.update(code=r.status,bytes=len(buf),sha256=hashlib.sha256(buf).hexdigest(),mime=r.headers.get_content_type())
            if key=='X04_display':
                # Keep only the reviewed public catalogue identifier, no app code or keys.
                ids=re.findall(rb'["\x27](1[A-Za-z0-9_-]{24,44})["\x27]',buf)
                meta.update(public_documents=len(ids))
                buf=json.dumps([x.decode() for x in ids]).encode()
            path.write_bytes(buf)
    except Exception as err:
        meta.update(code=getattr(err,'code',type(err).__name__))
    with (DATA/(key+'.log')).open('a',encoding='utf8') as f: print(json.dumps(meta),file=f)
    print(key,meta['code'],meta.get('bytes'),flush=True)
def run(batch):
    with cf.ThreadPoolExecutor(max_workers=5) as pool:list(pool.map(fetch,batch.items()))
def get_drive(key,id):
    if not re.fullmatch(r'[a-zA-Z0-9_-]{20,70}',id):raise ValueError('invalid public document')
    return (key,'https://drive.usercontent.google.com/download?id='+id+'&export=download')
if __name__=='__main__':
    DATA.mkdir(parents=True,exist_ok=True)
    if 'index' in sys.argv:run(catalog())
    if 'website' in sys.argv:
        asset=re.search('src="(/AI-power-trace-explorer/assets/index-[A-Za-z0-9_-]+.js)"',text('X04_home'))[1]
        run({'X04_display':'https://systems-power-review.github.io'+asset})
    if 'more' in sys.argv:
        d={'S06_site':'https://github.com/'+RR+'/tree/main/llm/training','X04_site':'https://github.com/'+EXP,'X04_rel':'https://github.com/'+EXP+'/releases','S06_rel':'https://github.com/'+RR+'/releases'}
        for k in ['S07','S08','S10','S11','S12','S14','X01','X02']:
            u=json.loads((OLD/(k+'_readme_log.jsonl')).read_text().splitlines()[-1])['url']
            d[k+'_readme']=u
        run(d)
    if 'h200' in sys.argv:
        info=json.loads(text('X06_info'))
        files=sorted(x['rfilename'] for x in info['siblings'] if '_training_' in x['rfilename'] and x['rfilename'].startswith('corpus_wide_') and x['rfilename'].endswith(('000000000.json','000000000.npy')) and ('/nvml.power_w/' in x['rfilename'] or x['rfilename'].endswith('.json')))
        print('X06',len(files))
        run({f'X06_{n:03d}':'https://huggingface.co/datasets/'+info['id']+'/resolve/'+info['sha']+'/'+p for n,p in enumerate(files)})
    if 'public_index' in sys.argv:
        asset=re.search('src="(/AI-power-trace-explorer/assets/index-[A-Za-z0-9_-]+.js)"',text('X04_home'))[1]
        with ur.urlopen('https://systems-power-review.github.io'+asset,timeout=40) as f:display=f.read().decode()
        block=display[display.find('catalogFileId')-400:display.find('catalogFileId')]
        ids=re.findall(r't=`(1[A-Za-z0-9_-]{24,44})`',block)
        if len(set(ids))==1:fetch(get_drive('X04_catalog',ids[0]))
        else:print('unresolved',len(ids))
    if 'bundles' in sys.argv:
        z=json.loads(text('X04_catalog'))
        group=sorted(set(r['display_bundle_file_id'] for r in z if r['workload_type']=='Training'))
        run(dict(get_drive(f'X04_bundle{i:02d}',v) for i,v in enumerate(group)))
    if 'figshare' in sys.argv:
        run({'X09_meta':'https://api.figshare.com/v2/articles/31654879','X09_paper':'https://www.nature.com/articles/s41597-026-07496-6','X06_paper':'https://arxiv.org/html/2609.00309v1'})
    if 'figzip' in sys.argv:
        m=json.loads(text('X09_meta'))['files'][0]
        url=m['download_url']
        def chunk(n):
            start=n*10_000_000; end=min(start+10_000_000,m['size'])-1
            path=DATA/f'X09_part{n:02d}'
            if path.is_file():return
            for _ in range(2):
                try:
                    with ur.urlopen(ur.Request(url,headers={'Range':f'bytes={start}-{end}'}),timeout=60) as resp:
                        if resp.status!=206:raise ValueError('range not supported')
                        body=resp.read()
                        assert len(body)==end-start+1
                        path.write_bytes(body)
                        print(n,len(body),flush=True)
                        return
                except Exception as e:print(n,type(e).__name__,getattr(e,'code',''),flush=True)
        with cf.ThreadPoolExecutor(5) as pool:list(pool.map(chunk,[20]+list(range(20))))
        if len(list(DATA.glob('X09_part??')))==21:
            data=b''.join(p.read_bytes() for p in sorted(DATA.glob('X09_part??')))
            assert hashlib.md5(data).hexdigest()==m['computed_md5']
            (DATA/'X09_zip').write_bytes(data)
            (DATA/'X09_zip.log').write_text(json.dumps({'key':'X09_zip','url':url,'date':datetime.datetime.now().astimezone().isoformat(timespec='seconds'),'code':206,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}),encoding='utf8')
