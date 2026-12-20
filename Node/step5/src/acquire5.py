"""Download only public artifacts. Off by default. Store raw objects outside release tables."""
from common5 import *
import urllib.request as url,urllib.error,concurrent.futures as cf,time
base=R/'.runtime/raw'
catalog={
 'cotTree':'https://api.github.com/repos/rapariciopardo/accuracy-energy_compressedCoT/git/trees/main?recursive=1',
 'greenTree':'https://api.github.com/repos/diebru/greenaisubmission/git/trees/main?recursive=1',
 'cotZen':'https://zenodo.org/api/records/21476858',
 'cooling':'https://arxiv.org/pdf/2507.16781',
 'tpTree':'https://api.github.com/repos/chenxuniu/TokenPowerBench/git/trees/main?recursive=1',
 'ml6':'https://raw.githubusercontent.com/mlcommons/inference_results_v6.1/main/summary.csv',
 'ml5':'https://raw.githubusercontent.com/mlcommons/inference_results_v5.1/main/summary.csv',
 'ml4':'https://raw.githubusercontent.com/mlcommons/inference_results_v4.1/main/summary.csv',
 'ml6a':'https://raw.githubusercontent.com/mlcommons/inference_results_v6.0/main/summary.csv',
 'atlas':'https://e.huawei.com/cn/products/computing/ascend/atlas-800i-a2',
 'ascend':'https://www.hiascend.com/developer/techArticles/20261128-5'}
def get(item):
 k,u=item;dest=base/k
 assert dest.resolve().is_relative_to(base.resolve())
 dest.parent.mkdir(exist_ok=True,parents=True)
 if dest.exists() and Path(str(dest)+'.meta').exists():return
 meta=dict(url=u,checked=now())
 for trial in range(2):
  try:
   with url.urlopen(url.Request(u,headers={'User-Agent':'Mozilla/5.0 Research-Node5'}),timeout=35)as h:
    data=h.read(48000000)
    if len(data)>=48000000:raise ValueError('size cap')
    if k.endswith('Tree') or k=='cotZen':json.loads(data)
    dest.write_bytes(data);meta.update(status=h.status,size=len(data),sha256=sha(dest),mime=h.headers.get_content_type(),etag=h.headers.get('ETag'))
    break
  except Exception as ex:meta['attempt']=str(type(ex).__name__)+' '+str(getattr(ex,'code',''));time.sleep(.6)
 save(str(dest)+'.meta',meta)
 print(k,meta.get('size'),meta.get('status')or meta.get('attempt'),flush=True)
def run(d):
 with cf.ThreadPoolExecutor(max_workers=5)as pool:list(pool.map(get,d.items()))
if __name__=='__main__':
 extra=R/'inputs/additional.json'
 if extra.exists():catalog.update(json.loads(extra.read_bytes()))
 run({k:catalog[k]for k in sys.argv[1:]} if sys.argv[1:]else catalog)
