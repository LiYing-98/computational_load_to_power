"""Independent offline review, stdlib only. Does not import prediction or analytic modules."""
import csv,sys,json,hashlib,math,struct
from pathlib import Path
from collections import Counter
D=Path(__file__).resolve().parent
R=D.parent
sys.path.insert(0,str(D))
import check_metrics,check_non
def sha(p):
    h=hashlib.sha256()
    with p.open('rb')as f:
        while (b:=f.read(2**20)):h.update(b)
    return h.hexdigest()
def rows(p):
    with p.open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
def read(p):return json.loads(p.read_bytes())
def inventory():
    return {p.relative_to(R).as_posix():p for p in R.rglob('*')if p.is_file() and not {'.runtime','__pycache__','.pytest_cache','.git'}&set(p.relative_to(R).parts) and p!=D/'manifest.csv'}
def schema(out):
    res=out/'results'
    d=rows(res/'field_dictionary.csv')
    fields={(r['table'],r['field'])for r in d}
    assert len(fields)==len(d)and all(all(r.values())for r in d)
    data=set()
    for p in res.glob('*.csv'):
        if p.stem=='field_dictionary':continue
        with p.open(encoding='utf-8-sig',newline='')as f:
            reader=csv.reader(f);names=next(reader)
            assert len(set(names))==len(names),p
            data.update((p.stem,n)for n in names)
            n=0
            for r in reader:
                assert len(r)==len(names) and not set(r)&{'NaN','nan','inf','-inf','None'},(p,n)
                if 'formal' in names:assert r[names.index('formal')]=='False',p
                n+=1
            assert n,p
    assert fields==data,fields^data
    h=rows(res/'handoff_rows.csv')
    assert len(h)==len({x['row_id']for x in h})==18329
    assert all(x['permissions_open']=='0'and x['link_verified']=='True' and x['interface_version']=='5.1'and x['formal']=='False'and x['observed_event']=='False'for x in h)
    demand=[x for x in h if x['row_type']=='demand']
    assert len(demand)==5502 and sum(t['applicable']=='True'for t in demand)==4944
    for m in 'PKX':
        for c in 'BR':
            t=[r for r in demand if r['use_mode']==m and r['component'].startswith(c) and r['applicable']=='True']
            assert len(t)==824 and sum(x['demand_calculable']=='True'for x in t)==(6 if m=='X'else 0),(m,c,len(t))
    del h
    figs=rows(out/'figures/index.csv')
    assert len(figs)==6
    for r in figs:
        f=out/'figures'/r['figure']
        assert len(rows(out/'figures'/r['source']))==int(r['rows'])
        with f.open('rb') as s:
            assert s.read(8)==b'\x89PNG\r\n\x1a\n'
            s.read(8);w,h=struct.unpack('>II',s.read(8))
            assert w>=1600 and h>=850
    sources=rows(out/'audit/sources.csv')
    src={r['path']:r['sha256']for r in sources}
    assert len(src)==len(sources)and all(len(t)==64 for t in src.values())
    pins=rows(R/'audit/pinned_inputs.csv');assert len(pins)==33 and all(src[r['path']]==r['sha256']for r in pins)
    return dict(sources=len(sources),columns=len(fields),handoff=18329,demand=len(demand),figures=len(figs))
def independent(out):
    assert __debug__
    results=dict(gpu=check_metrics.check(out),non_gpu=check_non.check(out),schema=schema(out))
    z=rows(out/'results/absolute_runs.csv')
    assert len(z)==596
    for l in ['L0','L0A','L1','L2','L3','L4']:
        v=[abs(float(x['pred_W'])-float(x['actual_W']))for x in z if x['level']==l]
        y,=[x for x in rows(out/'results/absolute_scores.csv')if x['level']==l and x['weighting']=='run' and x['support']=='all_runs']
        assert len(v)==int(y['n'])and abs(sum(v)/len(v)-float(y['mae_W']))<1e-7
    return results
def raw_checks():
    win=rows(R/'audit/raw_windows.csv');byhost=rows(R/'audit/raw_occupancy.csv')
    assert len(win)==len({x['window_id']for x in win})==10752 and len(byhost)==14
    stats={}
    for mask in ('NG','NGC'):
        for z in (v for v in byhost if v['mask']==mask):
            mins=[w for w in win if w['host_id']==z['host_id'] and float(w['duration_s'])==60]
            assert len(mins)==1440
            assert all((w['strict_negative_'+mask+'_s']=='')==(float(w['valid_'+mask+'_s'])==0) for w in mins)
            mins=[w for w in mins if float(w['valid_'+mask+'_s'])>0]
            good=[w for w in mins if float(w['valid_'+mask+'_s'])>=57]
            for subset,key,expected in [(mins,'valid','valid_s'),(mins,'strict_negative','strict_negative_s'),(good,'valid','pass95_minute_s'),(good,'strict_negative','pass95_negative_s')]:
                total=math.fsum(float(w[key+'_'+mask+'_s'])for w in subset)
                assert abs(total-float(z[expected]))<1e-6
            assert all(0<=float(w['strict_negative_'+mask+'_s'])<=float(w['valid_'+mask+'_s'])+1e-8 for w in mins)
        stats[mask]=dict(passed=sum(r['pass95_'+mask]=='True'for r in win),strict_seconds=sum(float(r['strict_negative_s'])for r in byhost if r['mask']==mask))
    return stats
def publication():
    a=read(R/'audit/frozen_after.json')
    assert not a['changes'] and a['git_unchanged'] and a['protocol_match']
    assert sha(R/'audit/protocol.md')==read(R/'audit/start.json')['protocol_sha256']
    evidence=rows(R/'audit/acceptance.csv')
    assert len(evidence)==len({x['id']for x in evidence})==20
    for x in evidence:
        assert x['actual'] and x['status'] in ['DONE','LIMITED','BLOCKED']and (x['status']=='DONE'or x['limitation'])
        assert (R/x['evidence']).is_file()
    for t in ('kit','before','after'):
        files=sorted((R/'audit').glob('verify6_'+t+'*.json'),key=lambda p:read(p)['time'])
        r=read(files[-1]);assert r['exit_code']==0 and 'PASS '+t in r['stdout']
    for name in ('batch','units','build','repeat','review_step5','trace','samples'):
        assert read(R/('audit/'+name+'.json'))['exit_code']==0,name
    def load(p):return [json.loads(l)for l in p.read_text('utf-8-sig').splitlines()]
    tests=load(R/'tests/kit_outputs.jsonl')
    assert len(tests)==53 and [x['case_id']for x in tests]==[x['case_id']for x in load(R/'tests/kit_inputs.jsonl')]
    for q in tests+load(R/'examples/responses.jsonl'):
        assert q['formal'] is False and q['guaranteed_cut_W']is None
        if q['status']in ('partial','rejected'):assert q['reason']and q.get('N_W')is None
        if q['status']=='rejected':assert not any(v is not None for k,v in q.items()if k.endswith(('_W','_kW','_MWh')))
    return dict(matrix=Counter(r['status']for r in evidence),batch=Counter(t['status']for t in tests),upstream=a['count'])
def main():
    if not __debug__:raise RuntimeError('do not use -O')
    docs=inventory();m=rows(D/'manifest.csv')
    assert len(m)==len({r['path']for r in m})and {r['path']for r in m}<=docs.keys()
    for r in m:assert sha(docs[r['path']])==r['sha256'],r['path']
    print(json.dumps(dict(status='PASS',verified_files=len(m),extra_unsealed=sorted(docs.keys()-{r['path']for r in m}),release=publication(),raw=raw_checks(),**independent(R)),ensure_ascii=False))
if __name__=='__main__':main()
