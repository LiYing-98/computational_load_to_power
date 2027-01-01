"""Semantic guards shared by the final evidence reader and its isolated negative controls."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0,str(_Path(__file__).resolve().parents[1]/'tests'))
import stable111
from pathlib import Path
import json,sys,gzip,hashlib,csv,math,io
N=Path(__file__).resolve().parents[1];K=N/'JointPower_step2_revision_执行包'
def need(b,why):
    if not b:raise ValueError(why)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):
    def unique(q):
        need(len(q)==len(dict(q)),'duplicate key');return dict(q)
    if p.suffix=='.gz':
        with gzip.open(p,'rb') as f:return json.load(f,object_pairs_hook=unique)
    return json.loads(p.read_bytes(),object_pairs_hook=unique)
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def plan():return [r['case']+'/'+r['track'] for r in rows(K/'reference/tracks.csv')]
def old():
    f=N/'logs/old_offline.log'
    z={name:read(N/'logs'/(name+'.json')) for name in ('jp132_check_files','jp132_independent','jp132_live')}
    stable111.save_text(f,json.dumps(z,ensure_ascii=False,indent=1),'utf8')
def critical(kind,p):
    if kind=='J01':
        q=read(p)
        for k in ('jp132_check_files','jp132_independent','jp132_live'):
            need(q[k]['exit']==0 and q[k]==read(N/'logs'/(k+'.json')),'failed run '+k)
        need('Verified SHA256 1940 entries' in q['jp132_check_files']['stdout'] and '"cases": 98' in q['jp132_independent']['stdout'],'baseline coverage')
        m=read(N/'audit/baseline/external/external.json')
        need(m['external_checks_ok'] and all(x['ok'] and x['exit']==0 and ('tested' not in x or x['met']==x['tested']>0) for x in m['checks']),'JP132 live checks')
        need({x['name'] for x in m['checks']}=={'check_precision','check_checkpoint','check_cluster','compare_98'},'coverage')
        for x in m['checks']:
            q=N/'audit/baseline/external'/(x['name']+'.json')
            need(sha(q)==x['output_sha256'],'JP132 digest '+q.name)
        return len(m['checks'])
    if kind=='J08':
        z=read(p)
        need(z['status']=='PASS','state status')
        need(z['matched'] and all(r['compared_checkpoints'] and r['max_error']==0 and r['first_difference'] is None for r in z['matched']),'state matches')
        need(len(z['resume'])==2 and z['resume'][-1]['starts'][1:]==[q[0] for q in z['matched'][0]['compared_checkpoints'][:-1]],'state restart trajectory')
        need(z['interior']==dict(age=108076,window_s=76,phase_us=1000000),'state interior')
        return sum(len(x['compared_checkpoints']) for x in z['matched'])
    if kind=='J10':
        q=read(p)
        need(set(q)==set('ABCD'),'trace membership')
        for c,a in q.items():
            for k,v in a.items():
                b=N/'results'/c/'compat750'
                need(v['run_id']==read(b/'summary.json')['run_id'] and v['ledger_sha256']==sha(b/'effective.json'),'trace version')
                need(v['segments'] and all(r['overlap_s']>0 for r in v['segments']),'trace segments')
                if k=='training':need(v['segments'][0]['training']['row']['job_id'] in v['segments'][0]['active_jobs'],'trace job')
            need(set(a)=={'training','inference'},'trace kind')
        return len(q)
    if kind in ('J03','J04'):
        x=read(p);need(x['status']=='PASS','choices')
        for name,h in x['receipt_sha256'].items():need(sha(N/'audit/choices'/name)==h,'choices receipt')
        v=x['negatives']
        need(all(type(v[k])==int and v[k]>0 for k in ('binding','precision','fractions','out_of_range')),'zero rejections')
        need(x['probes']['layer_selections']==36 and x['probes']['single_and_batch_vectors']==5*x['probes']['layer_selections'],'choices shape')
        return v['binding'] if kind=='J03' else sum(v[k] for k in ('precision','fractions','out_of_range'))
    raise ValueError('unknown key')
FILES={'J01':'logs/old_offline.log','J08':'audit/state/proof.json','J10':'audit/traces.json.gz','J03':'audit/choices/check.json','J04':'audit/choices/check.json'}
def ledger(d):
    cfg=read(d/'binding.json');z=read(d/'summary.json');e=read(d/'effective.json')
    need(e['run_id']==cfg['lock']['id']==z['run_id'],'ledger run_id')
    def leaves(v,p=''):
        if isinstance(v,(dict,list)) and v:
            for k,u in (v.items() if isinstance(v,dict) else enumerate(v)):yield from leaves(u,(p+'.' if p else '')+str(k))
        else:yield p
    paths=set(leaves(cfg['explicit']))
    for k in ('site','hardware'):
        raw=read(N/'configs'/cfg['explicit'][k]);paths.update(leaves(raw,k))
    found={r['path'] for r in e['rows']}
    need(paths<=found and e['user_fields']==len(paths),'unaccounted user paths')
    for r in e['rows']:
        need(all(r.get(k) for k in ('path','consumer','status','version','evidence','scope')) and 'raw' in r and 'effective' in r and r['run_id']==z['run_id'],'ledger malformed '+str(r.get('path')))
    limit=[r for r in e['rows'] if r['path']=='hardware.limit_W']
    need(len(limit)==1 and limit[0]['effective']==z['limit_W'],'limit mismatch')
    return [len(paths),len(e['rows'])]
def tracks(table):
    need(len(table)==len(set(x['id'] for x in table))==len(plan()) and {x['id'] for x in table}==set(plan()),'track set')
    for k in ('run_id','directory'):need(len({x[k] for x in table})==len(table),'duplicate '+k)
    for x in table:
        d=N/'results'/x['id'];z=read(d/'summary.json')
        need(x['directory']==x['id'] and x['run_id']==z['run_id'] and z['run']==d.name,'wrong trajectory')
        need(x['version']=='JP2R-state-4' and x['version']==read(d/'checkpoints'/(str(z['duration_s'])+'.json'))['version'],'wrong state version')
        need(x['complete']==sha(d/'complete.json') and read(d/'complete.json')['seal']==sha(d/'seal.json'),'old result or changed receipt')
        need(x['unmet_s']==z['unmet_s'] and (z['unmet_s']==0)==x['met']==z['cooling_satisfied'],'cooling flag')
    return len(table)
def track_table():
    result=[]
    for k in plan():
        d=N/'results'/k;z=read(d/'summary.json')
        result.append(dict(id=k,run_id=z['run_id'],directory=d.relative_to(N/'results').as_posix(),version=read(d/'checkpoints'/(str(z['duration_s'])+'.json'))['version'],unmet_s=z['unmet_s'],met=z['unmet_s']==0,complete=sha(d/'complete.json')))
    tracks(result);return result
def window_test(k,p):
    d=N/'results/C/compat750'
    def close(a,b):return math.isclose(float(a),float(b),abs_tol=1e-6,rel_tol=1e-9)
    z=read(p if k=='summary' else d/'summary.json')
    q=rows(p if k=='quarter' else d/'quarter.csv');h=rows(p if k=='hour' else d/'hour.csv')
    need(len(q)==z['quarters']==4*z['hours'],'quarter count')
    need(len(h)==z['hours'],'hour count')
    peaks=[float(x['center_kWh'])*4 for x in q]
    need(close(max(peaks),z['peak_15m_kW']),'peak value')
    need(peaks.count(max(peaks))==z['peak_15m_ties'],'peak ties')
    need((sum(float(x['unmet_s']) for x in q)==0)==z['cooling_satisfied'],'cooling flag')
    for r in q:need(close(r['center_kWh'],sum(float(r[k+'_kWh']) for k in ('it','cooling','aux','loss'))),'component sum')
    need(z['run']=='compat750' and 'run_id' in z and z['run_id']==read(d/'complete.json')['run_id'],'old summary')
    return len(q)
def probe(tag,p):
    if tag in FILES:return critical(tag,p)
    if tag=='tracks':return tracks(read(p))
    if tag=='receipt':
        a=read(p);need(a['generation']=='rev' and a['package']==sha(N/'run.py'),'stale revision')
        need(len(a['tests'])==len({r['id'] for r in a['tests']})>0,'receipt IDs')
        for r in a['tests']:need(r['status']=='PASS' and r['exit']==0 and r['actual']==r['expected'],'failed subtest')
        return len(a['tests'])
    return window_test(tag,p)
if __name__=='__main__':
    if sys.argv[1]=='--old':old()
    else:
        tag=sys.argv[1]
        try:
            n=probe(tag,Path(sys.argv[2]))
            print(json.dumps(dict(item=tag,status='PASS',total='PASS',tested=n)))
        except (OSError,ValueError,KeyError,EOFError) as ex:
            print(json.dumps(dict(item=tag,status='FAIL',total='FAIL',reason=type(ex).__name__+': '+str(ex))))
            sys.exit(1)
