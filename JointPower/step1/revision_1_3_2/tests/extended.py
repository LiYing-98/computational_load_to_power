"""Offline stable-key audit. The old evidence is read only after prediction sealing."""
import argparse,hashlib,json,gzip,math,runpy,copy
from collections import Counter,defaultdict
from pathlib import Path
N=Path(__file__).absolute().parents[1]
OLD=runpy.run_path(str(N/'task131/checks/compare_98.py'))
NEW=runpy.run_path(str(N/'tests/keys132.py'))
def sha(v):return hashlib.sha256(v).hexdigest()
def packed(x):return json.dumps(x,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(',',':')).encode()
def dig(x):return sha(json.dumps(x,allow_nan=False,sort_keys=True,separators=(',',':')).encode())
def read(p):return NEW['read'](p)
def leaf(x):
    if isinstance(x,dict):return sum(map(leaf,x.values()))
    if isinstance(x,list):return sum(map(leaf,x))
    return 1
def run(out,record=False):
    e=out/'evidence'
    sealed=read(e/'seal.json')
    ids=read(e/'joint/original_inputs.json')
    nohost=read(e/'nohost/index.json')
    assert len(ids)==98 and {p.stem for p in (out/'cases').glob('*.json')}==set(nohost)=={Path(k).stem for k in ids}
    paths=defaultdict(Counter)
    maxima=Counter()
    counts=Counter()
    rows=[]
    def register(path,kind,n):
        paths[path][kind]+=n;counts[kind]+=n
    def align(a,b,path):
        if isinstance(a,dict):
            assert isinstance(b,dict),path
            entity=isinstance(a,OLD['Index'])
            if entity:assert a.keys()==b.keys(),path
            for k,x in a.items():
                p=path+'/'+('*' if entity else str(k))
                if k in b:align(x,b[k],p)
                else:
                    assert (k=='weight' and '/_cards/' in path) or (k=='fraction' and '/allocation/' in path),(p,x)
                    register(p,'retired',1)
            for k in b.keys()-a.keys():register(path+'/'+str(k),'added',leaf(b[k]))
        elif isinstance(a,list):
            assert type(b)==list
            for i,(x,y) in enumerate(zip(a,b,strict=True)):align(x,y,path+'/'+str(i))
        else:
            k=path.rsplit('/',1)[-1]
            mode='replaced' if '/_cards/' in path else 'diagnostic' if k=='AC_W' else 'preserved'
            register(path,mode,1)
            if type(a) in (int,float):
                assert type(b) in (int,float) and math.isfinite(b),(path,a,b)
                isratio=k in OLD['RATIOS'] or k.endswith('_ratio')
                exact=(type(a)==int and type(b)==int or k in ('N','installed','slot','age_s','jobs','lower_cards','upper_cards','duration_s','switches','known_instances','instances','objects','active_slots','conflicts') or isratio and (a in (0,1) or b in (0,1)))
                assert (a==b if exact else math.isclose(a,b,abs_tol=1e-10 if isratio else 1e-6,rel_tol=1e-10 if isratio else 1e-9)),(path,a,b)
                maxima[path]=max(maxima[path],abs(a-b))
            else:assert type(a)==type(b) and a==b,(path,a,b)
    def strip(w):
        for k in ['resolved_hosts_kWh','known_resolved_hosts_kWh','resolved_hosts_valid_s']:del w[k]
    def modes(x,enabled):
        if enabled:
            for a in x['segments']:
                del a['power_kW']['resolved_hosts']
                for h in a['hosts']:del h['AC_W']
            for w in [x['summary'],*x['hour'],*x['quarter']]:strip(w)
        else:
            assert all('AC_W' not in h for a in x['segments'] for h in a['hosts'])
        cp=x['checkpoint']
        if cp:
            assert cp['signature']==dig(cp['lock']) and cp['checksum']==dig({k:v for k,v in cp.items() if k!='checksum'})
            assert cp['lock'].pop('emit_host_power') is enabled
            del cp['signature'],cp['checksum']
            if enabled:
                for a in cp['history']:del a['power_kW']['resolved_hosts']
                for w in cp['partial'].values():strip(w)
        return x
    for f in sorted(ids):
        k=Path(f).stem
        known=counts.copy()
        root=out/'results'/k
        prev=e/'previous'/(k+'.json.gz')
        if record:
            src=N.with_name('revision_1_3_1')
            assert ids[f]==sha((src/'cases'/f).read_bytes())
            assert sealed['results/'+k+'/segments.json']==sha((root/'segments.json').read_bytes())
            old={key:read(src/'results'/k/(key+'.json')) for key in ('segments','training_stats','quarter','hour','summary')}
            prev.parent.mkdir(exist_ok=True)
            with prev.open('xb') as stream:stream.write(gzip.compress(packed(old),compresslevel=4,mtime=0))
        else:old=json.loads(gzip.decompress(prev.read_bytes()))
        raw=gzip.decompress((e/'nohost'/(k+'.json.gz')).read_bytes())
        assert sha(raw)==nohost[k]['output'] and nohost[k]['input']==ids[f]
        disabled=json.loads(raw)
        live={key:read(root/(key+'.json')) for key in list(old)+['checkpoint']}
        live.update(read(root/'receipt.json'),previous_segments=0)
        keys=lambda z:{(a['start'],a['end']):a for a in z}
        x,y=map(keys,(old['segments'],live['segments']))
        assert x.keys()==y.keys() and len(x)==len(old['segments'])==len(live['segments'])
        for pair,a in x.items():
            b=y[pair]
            for key in b['power_kW'].keys()-a['power_kW'].keys():register('power_kW/'+key,'added',1)
            align(OLD['extended'](a),NEW['extended'](copy.deepcopy(b)),'segment')
        for key in ('total','methods','tags'):align(old['training_stats'][key],live['training_stats'][key],'training_stats/'+key)
        for key in ('summary','hour','quarter'):
            a,b=old[key],live[key]
            for before,after in zip([a] if key=='summary' else a,[b] if key=='summary' else b,strict=True):
                for extra in after.keys()-before.keys():register(key+'/'+extra,'added',leaf(after[extra]))
        on=modes(live,True);off=modes(disabled,False)
        assert on==off,(k,[a for a in on if on[a]!=off[a]])
        assert sha(packed(on))==sha(packed(off)),k
        rows.append(dict(case=k,counts=counts-known,matched_business_sha256=sha(packed(on)),segments=len(x),
             checkpoint=bool(on['checkpoint']),center_valid_s=on['summary']['center_valid_s'],center_kWh=on['summary']['center_kWh'],
             known_center_kWh=on['summary']['known_center_kWh']))
    total=sum(counts.values())-counts['added']
    assert total==1121175 and sum(row['checkpoint'] for row in rows)==89 and sum(row['segments'] for row in rows)==1445,(total,counts)
    return dict(status='PASS',prior=total,counts=counts,paths=paths,maxima=maxima,max_abs_diff=max(maxima.values()),rows=rows,
          note='Ext counts exclude core 182234. Added counts include the new window and cluster leaves. Replaced maps old limit pair to keyed card limit and source.')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--record',action='store_true')
    opt=p.parse_args()
    if opt.record:assert opt.out.resolve().is_relative_to(N/'local')
    result=run(opt.out,opt.record)
    target=opt.out/'evidence/extended.json'
    if opt.record:target.write_bytes(packed(result))
    else:assert result==read(target)
    print(result['prior'],result['counts'],result['max_abs_diff'])
