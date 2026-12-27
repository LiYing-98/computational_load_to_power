"""Match original log members by SHA-256. Never export real hostnames or zip members."""
from common import *
import zipfile,io,re,numpy as np,pandas as pd
def main():
    ref=keyed(CACHE/'index.csv','file_hash');a=keyed(N/'channels.csv','original_file_sha256')
    assert len(ref)==598 and set(ref)==set(a)
    rows=[];real={};reverse={}
    with zipfile.ZipFile(ARCHIVE) as h:
        chosen=[p for p in h.namelist() if '/training_' in p and p.endswith('.log')]
        assert len(chosen)==598
        for idx,n in enumerate(chosen):
            B=h.read(n);sig=sha(B);u=ref[sig];r=a[sig]
            header=B.split(b'\n',1)[0].decode().strip().split()
            assert header[0]=='#' and str(u['job_id']) in n and r['run_id']=='N'+str(u['job_id'])
            assert r['channel']==u['channel'] and r['node_id']==u['host_id']
            vals=['cpu-0[uJ]','cpu-0-core[uJ]','cpu-1[uJ]','cpu-1-core[uJ]'] if u['channel']=='rapl' else ['gpu-'+str(i)+'[mW]' for i in range(4)]
            assert header[3:7]==vals,header
            src=n.rsplit('_node_',1)[1].rsplit('.log',1)[0]
            assert real.setdefault(src,r['node_id'])==r['node_id'] and reverse.setdefault(r['node_id'],src)==src
            a0=pd.read_csv(io.BytesIO(B),sep=r'\s+',comment='#',header=None,usecols=[0,2,3,4,5])
            t=pd.to_datetime(a0[0],format='%Y-%m-%d_%H:%M:%S.%f').to_numpy(dtype='datetime64[us]').astype('int64')
            p=CACHE/(u['cache_id']+'.npz')
            assert digest(p)==u['array_sha256']==r['cache_sha256']
            with np.load(p,allow_pickle=False) as q:
                assert np.array_equal(q['t'],t) and np.array_equal(q['v'][:,:4],a0.iloc[:,1:].to_numpy(float))
                bad_W=int((~np.isfinite(q['v'][:,4:])).sum())
            assert len(t)==int(r['raw_rows']) and t[0]==int(u['t0_us']) and t[-1]==int(u['t1_us'])
            rows.append(dict(run_id=r['run_id'],host_id=r['node_id'],channel=r['channel'],orig_sha256=sig,array_sha256=u['array_sha256'],
                rows=len(t),used_columns='0,2' if r['channel']=='rapl' else '0,1,2,3',header='|'.join(vals),unit=r['raw_unit'],invalid_unused_columns=bad_W,
                exact_t_us=1,exact_four_raw_columns=1,stable_source_alias=1))
            if (idx+1)%150==0:print('checked streams',idx+1,flush=True)
    assert len(real)==len(reverse)==62 and len({q['orig_sha256'] for q in rows})==598
    put('audit/raw_match.csv',sorted(rows,key=lambda x:x['orig_sha256']))
    print('original training files match all input series',len(rows),'unique aliases',len(real))
if __name__=='__main__':main()
