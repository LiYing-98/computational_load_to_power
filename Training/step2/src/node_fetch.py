"""Acquire public MLCommons source metadata or stratified measurement logs.
Usage: python src/node_fetch.py --phase roots|trees|sample. No code execution.
"""
import argparse,hashlib,json,os,re,urllib.request,urllib.error,concurrent.futures,time
from pathlib import Path
from collections import defaultdict
P=Path(__file__).resolve().parents[1]/'.runtime/node' if '__file__' in globals() and not __file__.startswith('<') else Path('.runtime/node')
P.mkdir(parents=True,exist_ok=True)
VERS=('4.1','5.0','5.1','6.0','6.1')
def get(url,file,expected=None):
    path=P/file
    if not path.exists():
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'TrainingNodeStudy/2.0'})
            with urllib.request.urlopen(req,timeout=22) as r: raw=r.read()
            if expected:assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==expected
            path.write_bytes(raw)
        except Exception as e:
            with (P/'failed.txt').open('a',encoding='utf8') as f:f.write(file+'|'+url+'|'+str(getattr(e,'code',type(e).__name__))+'\n')
            print(file,str(getattr(e,'code',type(e).__name__)),flush=True)
            return
    if file.endswith('.json'):return json.loads(path.read_bytes())
    return path
def api(v):return 'https://api.github.com/repos/mlcommons/training_results_v'+v
def root(v):return get(api(v)+'/git/trees/main',v+'_root.json')
def parallel(fn,items,n=4):
    with concurrent.futures.ThreadPoolExecutor(max_workers=n) as pool:return list(pool.map(fn,items))

import subprocess
def trees(v):
    path=P/('git_'+v)
    url='https://github.com/mlcommons/training_results_v'+v
    full=get(url,v+'_root.html')
    if not full:return
    rev=re.search(r'"currentOid":"([a-f0-9]+)"',full.read_text(encoding='utf8'))[1]
    if not (P/(v+'_paths.txt')).exists():
        def do(*args):
            return subprocess.run(['git','-c','credential.interactive=false','-c','credential.helper=','-c','core.hooksPath=NUL',*args],timeout=95,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env={**os.environ,'GIT_TERMINAL_PROMPT':'0'})
        if not path.exists():do('init','--bare',str(path))
        g=do('-C',str(path),'fetch','--filter=blob:none','--depth=1','--no-tags',url+'.git',rev)
        if g.returncode:
            print(v,'metadata unavailable',g.returncode,g.stderr.decode(errors='replace')[-200:]);return
        x=do('-C',str(path),'ls-tree','-r',rev); assert not x.returncode
        (P/(v+'_paths.txt')).write_bytes(x.stdout)
    files=(P/(v+'_paths.txt')).read_text(encoding='utf8').splitlines()
    p=[x.split('\t')[-1] for x in files if '/power/' in x.lower() and '/results/' in x.lower()]
    print(v,len(files),len(p),sorted(set(i.split('/')[0] for i in p)),p[:2],flush=True)

def entries(v):
    paths=(P/(v+'_paths.txt')).read_text(encoding='utf8').splitlines()
    keys={x.split('\t')[-1]:x.split('\t')[0].split()[-1] for x in paths}
    prefixes=sorted(set(x.split('/power/')[0] for x in keys if '/power/' in x and '/results/' in x))
    systems={x.split('/')[0]+'/systems/'+x.split('/')[2]+'.json' for x in prefixes}
    rev=re.search(r'"currentOid":"([a-f0-9]+)"',(P/(v+'_root.html')).read_text(encoding='utf8'))[1]
    for path,key in keys.items():
        if path in systems or path.lower().startswith('license') or any(path.startswith(z+'/') for z in prefixes):
            yield v,rev,path,key
def sample(job):
    v,rev,path,key=job
    target='obj/'+key
    url='https://raw.githubusercontent.com/mlcommons/training_results_v'+v+'/'+rev+'/'+path
    if not get(url,target,key):
        time.sleep(2)
        return get(url,target,key)
    return target
if __name__=='__main__':
    pa=argparse.ArgumentParser()
    pa.add_argument('--phase',choices=('roots','trees','sample'),required=True)
    op=pa.parse_args().phase
    if op=='roots':parallel(root,VERS)
    elif op=='trees':parallel(trees,VERS,2)
    else:
        (P/'obj').mkdir(exist_ok=True)
        jobs={key:(v,rev,path,key) for v in VERS for v,rev,path,key in entries(v)}
        print('verified',sum(bool(x) for x in parallel(sample,jobs.values(),6)),len(jobs))
