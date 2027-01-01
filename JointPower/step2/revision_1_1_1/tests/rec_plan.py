"""Pre-registered recovery cases. Never read the new observations to create the plan."""
from pathlib import Path
import csv,json,hashlib,time,sys,os
N=Path(__file__).resolve().parents[1]
A=N/'audit/rec';L=N/'logs/rec';K=N/'JointPower_step2_revision_1_1_执行包'
T='C_crossday';RUN='compat750';HOUR=15.005264378628858;TAIL=b'power tail'
# label -> hook, end/instant, last trusted cursor, external process termination or raised I/O, auxiliary unknown
TRIPS={
    'first':('after_checkpoint',450,0,'io',False),
    'paused':('after_pointer',450,450,'kill',False),
    'segment':('after_segment',3600,450,'io',False),
    'block':('after_block',3600,450,'kill',False),
    'tmp':('checkpoint_tmp',3600,450,'kill',False),
    'checkpoint':('after_checkpoint',3600,450,'io',False),
    'point':('after_pointer',3600,3600,'kill',False),
    'generate':('before_generate',3600,3600,'io',False),
    'quarter':('after_quarter',3600,3600,'kill',False),
    'seal':('after_seal',3600,3600,'kill',False),
    'complete':('after_complete',3600,3600,'kill',False),
    'diagnostic':('before_generate',3600,3600,'io',True),
}
CLI=('block','point','quarter','seal')
# A field-level constraint and the corresponding class of failure. More than one
# ordering is possible because the pointer, static envelope and old chain overlap.
FILES={'cp':'checkpoints/450.json','segments':'segments.csv.gz','block':'blocks/450.json.gz',
       'training':'training.json','inference':'inference.csv.gz','weather':'weather.csv.gz',
       'static':'static.json','config':'hosts_C.json','history':'business/training_jobs.csv',
       'dependency':'Training/step7/revision/parameters/frozen.csv','foreign_cp':'checkpoints/450.json',
       'pointer':'committed.json','short':'segments.csv.gz','repeat':'segments.csv.gz',
       'shuffled':'segments.csv.gz','second':'segments.csv.gz','lost_window':'blocks/3600.json.gz',
       'missing':'segments.csv.gz','extra':'checkpoints/451.json','seal':'seal.json','quarter':'quarter.csv',
       'tail':'segments.csv.gz','summary':'summary.json','binding':'binding.json','job':'training.csv.gz'}
REASON={
 'cp':'checkpoints/450.json|altered checkpoint|checkpoint checksum',
 'foreign_cp':'checkpoints/450.json|altered checkpoint|checkpoint identity|checkpoint mismatch',
 'segments':'segments.csv.gz|history digest',
 'short':'segments.csv.gz|history digest|history offset|committed length',
 'config':'config|settings|hardware', 'history':'training_jobs.csv|workload drift|business history',
 'dependency':'dependency|dependencies', 'pointer':'committed.json|checkpoint|pointer',
 'extra':'checkpoint membership|unexpected checkpoint|checkpoints/451.json',
 'expired':'checkpoint|sealed output','outside':'checkpoint path|foreign checkpoint',
 'run':'mismatch run|run identity|requested run','stop':'backward|stop|checkpoint',
 'span':'checkpoint mismatch end|hours|span|checkpoint mismatch weather|checkpoint mismatch prediction',
 'detail':'checkpoint mismatch detail|detail identity',
 'changed_cuts':'checkpoint mismatch cuts|cuts identity',
 'old':'version|checkpoint|legacy','seal':'seal.json|seal checksum',
 'before':'no final receipt','repeat_done':'sealed output','diagnostic':'diagnostic=True',
 'complete':'complete.json|run identity|energy_complete|receipt',
}
for k,p in FILES.items():REASON.setdefault(k,p)
SESSIONS={'live':tuple(k for k in FILES if k in ('cp','segments','block','training','inference','weather','static','config','history','dependency','extra','pointer')),
 'pending':('cp','segments','block','training','inference','weather','static','config','history','dependency','foreign_cp','pointer','short','missing','extra','job'),
 'closed':('cp','segments','block','training','inference','weather','static','config','history','dependency','foreign_cp','pointer','short','missing','extra','job','seal','quarter','tail','summary','binding')}
END_BAD=('cp','segments','block','training','inference','weather','static','config','history','dependency','foreign_cp','pointer','short','missing','repeat','shuffled','second','lost_window','tail','job')
WRONG=('outside','run','stop','span','detail','changed_cuts','old')
EDGE=[86400,104476,104477,104478,172800,212571,212572,212573]
HOOK_EXIT=1 if os.name=='nt' else -15
def sha(f):
    with f.open('rb') as z:return hashlib.file_digest(z,'sha256').hexdigest()
sys.path.insert(0,str(N/"tests"))
from stable111 import atomic,compressed
def save(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    atomic(p,(json.dumps(obj,ensure_ascii=False,indent=1,allow_nan=False)+'\n').encode())
def read(p):return json.loads(p.read_bytes())
def build(host='nt'):
    with (K/'templates/acceptance_delta.csv').open(encoding='utf-8-sig') as f:
        old={r['id']:r['original_refs'] for r in csv.DictReader(f)}
    r={}
    def add(i,id,job,change,expected,why='',stage='readback',exit=0):
        tag=f'REC-{i:02}'
        assert id not in r
        r[id]=dict(id=id,criterion=tag,base=old[tag],entry=job,change=change,expected=expected,
            negative=bool(why),reason=why,stage=stage,process_exit=exit,target_exit=(1 if job.startswith('cli_negative') else exit),
            allow_null='only a missing diagnostic meter, never a missing observation',
            tolerance='byte equality or exact identity, counts, clock and state; max(1e-6,1e-9|ref|) for other physics; ratios 1e-10',
            units='kW,kWh,s,UTC+8',scenario='C/compat750',formula='left-closed interval intersection and power integral; compare independent C anchors and intact same-cut control',
            evidence='audit/rec/'+job+'.json.gz',log='logs/rec/'+job+'.json')
    add(1,'control','setup','one hour, 450 s interior checkpoint',HOUR)
    add(1,'pause','setup','same settings, stop at 450','450 s in both open windows; C1 age 4050')
    add(4,'power_tail','recover','append 10 uncommitted bytes after 450','truncate 10 bytes after proving prefix; exact five events')
    add(4,'tail_bad','recover','append 10, alter committed prefix','unchanged corrupted copy',REASON['segments'],'resume')
    for name,(hook,t,tip,mechanism,diag) in TRIPS.items():
        req=8 if diag else 2 if name in ('point','generate','quarter','seal') else 3
        add(req,name+'.fault','trip_'+name,hook+'@'+str(t),dict(last=tip,interruption=mechanism),stage='fault',
            exit=(1 if host=='nt' else -15) if mechanism=='kill' else 72)
        if name!='complete':
            for u in (0,3500):add(req,name+'.query'+str(u),'recover','ordinary query before completion at '+str(u),'reject',REASON['before'],'query')
        if not tip:
            add(3,name+'.early','recover','resume before pointer','reject','checkpoint|pointer|committed','resume')
            continue
        if name=='complete':
            add(3,name+'.bad','recover','after complete: alter summary','reject','summary.json','query')
        else:
            k='quarter' if name=='seal' else 'cp'
            add(req,name+'.bad','recover','change committed '+FILES[k]+' on same site','reject',REASON[k],'resume')
            if tip==3600:add(1,name+'.stale','recover','older 450 s point after terminal commit','reject',REASON['expired'],'resume')
        add(req,name+'.ok','recover','same remaining period from trusted cursor',dict(additional_s=3600-tip,diagnostic=diag))
        add(req,name+'.duplicate','recover','attempt second continuation of complete run','no writes',REASON['repeat_done'],'resume')
        if diag:add(8,'diagnostic.read','recover','only diagnostic access to incomplete energy','reject ordinary',REASON['diagnostic'],'query')
    for name in CLI:
        tip=TRIPS[name][2]
        add(1,name+'.cli','cli_'+name,'CLI after interruption from '+str(tip),'same physical output and run id')
        add(1,name+'.cli_bad','cli_negative_'+name,'CLI replay of completed state','return 1 with sealed output',REASON['repeat_done'],'resume',exit=1)
    for phase,kinds in SESSIONS.items():
        for k in kinds:
            which=6 if phase=='live' and k in ('cp','segments') else 4 if k in ('tail','short') else 5 if k in ('extra','pointer') else 7
            for mode in (('cold','warm') if phase!='live' else ('inflight',)):
                key=phase+'.'+mode+'.'+k
                add(which,key,'matrix_'+phase,mode+' alteration of '+FILES[k],'reject before accepting new data',REASON[k],
                    'simulate' if phase=='live' else 'resume' if phase=='pending' else 'query')
            if phase=='live':
                for sec in (0,3500):add(which,'live.'+k+'.read'+str(sec),'matrix_live','ordinary 1s query over unsealed run '+str(sec),'reject',REASON['before'],'query')
    for k in END_BAD:
        add(9 if k in ('training','inference','weather','static','config','history','dependency','job') else 5,'terminal.'+k,'terminal',
            'modify '+k+' before finalize', 'no successful completion',REASON[k],'resume')
    for k in WRONG:add(1,'wrong.'+k,'terminal','change '+k+' at paused resume','reject',REASON[k],'resume')
    add(1,'wrong.legacy_query','terminal','read previous version through new query','reject','version|legacy|checkpoint|receipt|seal','query')
    add(9,'seal.repair','terminal','original seal intact, public export edited','refuse resealing','quarter.csv','resume')
    add(9,'seal.corrupt','terminal','tampered seal after final write','refuse resealing','seal|integrity','resume')
    add(9,'export.repair','terminal','unsealed malformed quarter.csv','regenerate from committed segment and block only')
    add(5,'chain.proof','edge','72 h, two midnight and six transition cuts','9 ordered commitments and cumulative states')
    for sec in EDGE+[259200]:
        add(8,'edge.'+str(sec),'edge','C checkpoint at '+str(sec),'right-continuous except final snapshot from actual last interval')
    add(8,'edge.query','edge','query H01 104476..104479','C1 age 108076 covers 1 s; C2 age 0 covers 2 s')
    add(8,'thermal.diagnostic','edge','network count unknown','no checkpoint and no valid center seconds')
    add(8,'thermal.read','edge','attempt ordinary access to invalid thermal state','reject',REASON['diagnostic'],'query')
    add(8,'thermal.prefix','edge','isolated professional action B 0.1 kW, two consecutive control calls',
        '423.7087326169067 s prefix and 1.6944112460885845 kWh; second step no reset')
    add(9,'thermal.invalid_stop','edge','pause when no thermal continuation exists','reject','thermal|invalid state','simulate')
    return r
def locked():
    p=A/'plan.json'; x=read(p)
    if sha(p)!=(A/'plan.sha256').read_text().strip() or x['cases']!=build(x['host']):raise ValueError('plan changed')
    return x
if __name__=='__main__':
    p=A/'plan.json'
    if not p.exists():
        save(p,dict(version=1,host=os.name,created_ns=time.time_ns(),kit=sha(K/'templates/acceptance_delta.csv'),cases=build(os.name)))
        atomic(A/'plan.sha256',(sha(p)+'\n').encode())
    x=locked()
    print(len(x['cases']),sum(r['negative'] for r in x['cases'].values()),sha(p))

