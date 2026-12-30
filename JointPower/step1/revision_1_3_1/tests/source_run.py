"""Pre-run inputs only. Export actual results including exceptions and evidence."""
import argparse,csv,sys,json,hashlib
from pathlib import Path
from copy import deepcopy
from ..src.schema import N,ROOT,read,save
from ..src import gpu,backend
from ..src.catalog import registry
from .feature_contract import export
from .guard import protect
L,B=gpu.LS,gpu.BS
F=dict(enumerate(gpu.COLS['L4']+['rho_request'],1))
I={k:i for i,k in F.items()}
HW={10,12,13,14,15}
BASE={1,2,3,4,5,6,7,16,*range(19,23),*range(29,38),*range(46,54)}
DERIVED=set(range(1,64))-HW-BASE
def table(p,rows):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def inventory(out):
    c=out/'contracts'
    layers={**{l:gpu.L_SPEC[l]['columns'] for l in L},**{b:gpu.B_SPEC[b]['columns'] for b in B}}
    save(c/'matrices.json',layers)
    rows=[]
    for i,k in F.items():
        src=gpu.DICT.get(k,{})
        group='基础资料' if i in BASE else '型谱查询' if i in HW else '动态需求' if i==64 else '条件派生'
        rows.append(dict(id=i,feature_name=k,归类=group,单位=src.get('canonical_unit','fraction'),
          模型='|'.join((['B0接口'] if i==64 else [])+[l for l,cols in layers.items() if k in cols]),
          kind=src.get('kind','numeric'),formula=src.get('formula','rho_online_exec + rho_batch_exec'),
          unknown=src.get('unknown_rule','required'),structural=src.get('structural_na_rule','none')))
    table(c/'fields64.csv',rows)
    pairs=[]
    def join(z):return '|'.join(str(i) for i in sorted(z))
    for l in L:
        for b in B:
            lset,bset=({I[k] for k in gpu.COLS[level]} for level in (l,b))
            union=lset|bset
            pairs.append(dict(L=l,B=b,L列数=len(lset),B静态列数=len(bset),B矩阵列数=len(layers[b]),静态并集=len(union),
                基础资料=len(union&BASE),型谱查询=len(union&HW),条件派生=len(union&DERIVED),
                基础字段编号=join(union&BASE),查询字段编号=join(union&HW),派生字段编号=join(union&DERIVED),
                L之外B增量编号=join(bset-lset),L投影顺序='|'.join(layers[l]),B投影顺序='|'.join(layers[b])))
    table(c/'pairs36.csv',pairs)
    export(out)
def run(out):
    protect()
    from ..src.features import resolve_source
    inventory(out)
    root=out/'evidence/sources'
    inp={x['case_id']:x['source'] for x in read(N/'task13/inputs/resolution.json')}
    def src(k):return deepcopy(inp[k])
    actual=[]
    for k,x in inp.items():
        y=gpu.resolve(x)
        save(out/'configs/sources'/(k+'.json'),x)
        save(root/(k+'.json'),y)
        actual.append(dict(case_id=k,available_pairs=y['available_pairs'],values=y['values']))
    save(out/'resolution_actual.json',actual)
    records={}
    def probe(g,name,x,expected='valid'):
        assert name not in records
        row=records[name]=dict(id=name,gate=g,source=deepcopy(x),expected=expected)
        try:
            y=resolve_source(x)
        except (ValueError,TypeError) as exc:
            row.update(rejected=True,why=str(exc))
            return
        row.update(rejected=False,values=y['values'],available_pairs=y['available_pairs'],
                   selected=y['available'],missing_inputs=y['missing_inputs'],auxiliary=y['auxiliary'],
                   ledger=y['ledger'],levels=y['levels'])
    def edit(k='base_L4',changes=None,ctx=None,drop=(),remove=(),**kwargs):
        x=src(k)
        for i,v in (changes or {}).items():x['features'][F[i]]=v
        if ctx:x.setdefault('context',{}).update(ctx)
        for i in drop:del x['features'][F[i]]
        for key in remove:del x['context'][key]
        return dict(x,**kwargs)
    for label,ids in [(str(i),[i]) for i in sorted(DERIVED)]+[('hardware',HW),('six',range(38,44)),('physics',range(57,64)),('all',DERIVED|HW)]:
        x=src('base_L4')
        x['features']=src('legacy_ready')['features']
        for i in ids:del x['features'][F[i]]
        probe('R03','strip_'+label,x)
    for label,i in [('activation',16),('capacity',19),('structure',30),('p90',49)]:
        probe('R03','missing_'+label,edit(drop=[i],L='L1' if i in (16,19) else 'L4',B='B3'))
    probe('R03','key_absent',dict(features=src('base_L4')['features'],context=src('base_L4')['context']))
    for k in ('moe_intermediate_size','active_expert_count','shared_absence_basis','deployment_dtype'):
        probe('R07','missing_'+k,edit(remove=[k]))
    probe('R03','reversed',dict(features=dict(reversed(list(src('base_L4')['features'].items()))),
                               context=src('base_L4')['context'],gpu_profile_id=src('base_L4')['gpu_profile_id']))
    for i in sorted(DERIVED|HW):
        x=src('base_L4')
        x['features']=src('legacy_ready')['features']
        x['features'][F[i]]+=max(1.,abs(x['features'][F[i]])*.001)
        probe('R07' if i>=57 else 'R06' if i>=54 else 'R05' if i>=38 else 'R04','contradiction_'+str(i),x,'reject')
    for name,key,val in [('zeroDP',21,0),('fracDP',21,1.5),('no_division',21,3),('EP',22,5),
                         ('TP',20,5),('A_exceeds_T',16,245),('nonpositive_N',6,0),('negative_C',19,-1),
                         ('bool_N',6,True),('unknown_conflict',10,None),('HBM',7,900)]:
        probe('R04',name,edit(changes={key:val}),'reject')
    probe('R04','independent_parallel',edit(changes={20:2,22:4}))
    probe('R04','key_mismatch',edit(gpu_profile_id=src('unsupported_peak')['gpu_profile_id']),'reject')
    probe('R04','unknown_version',edit(gpu_profile_id='B200-unregistered-v77'),'reject')
    probe('R04','host_conflict',edit(reuse={F[6]:8}),'reject')
    probe('R04','wrong_units',edit(ctx={'units':{F[7]:'million'}}),'reject')
    probe('R04','future_fact',edit(ctx={'as_of':'2026-01-02T12:00:00+08:00','prediction_time':'2026-01-01T12:00:00+08:00'}),'reject')
    probe('R04','wrong_scope',edit(ctx={'scope':'station'}),'reject')
    for name,x in [('unseen',dict(model_id='Unavailable/new',config_revision='other')),
                     ('version_missing',dict(model_id=src('profile_route')['context']['model_profile']['model_id'])),
                     ('bad_version',dict(src('profile_route')['context']['model_profile'],config_revision='invalid'))]:
        probe('R05',name,edit('profile_route',ctx={'model_profile':x}))
    for ix,((model,rev),data) in enumerate(sorted(registry()[0].items())):
        x=dict(features={},context={'model_profile':{'model_id':model,'config_revision':rev}})
        probe('R05','archive_'+str(ix),x)
    probe('R05','cross_family',edit(ctx=dict(model_type='unsupported')),'reject')
    probe('R05','head_non_integer',edit(changes={34:63}),'reject')
    probe('R05','layer_mismatch',edit(changes={37:93}),'reject')
    probe('R05','config_disagrees',edit('profile_route',changes={29:95}),'reject')
    probe('R05','hybrid_unverified',edit('base_L2',changes={4:'hybrid'},drop=(36,37)))
    probe('R05','attention_unknown',edit('base_L2',changes={4:None}))
    optin=dict(src('profile_route')['context']['model_profile'],adopt_benchmark=True,basis='verified reference scenario')
    probe('R05','explicit_benchmark',edit('profile_route',drop=[2,3,7,16],ctx=dict(model_profile=optin)))
    probe('R05','benchmark_not_assumed',edit('profile_route',drop=[2,3,7,16]))
    for tag,vals in [('empty',[]),('boolean',[True]),('zero',[0]),('negative',[-1]),('fraction',[3.5]),('string',['12'])]:
        probe('R06','length_'+tag,edit('two_lengths',ctx=dict(planned_lengths=vals)),'reject')
    for key,val in [('repeat_count',0),('repeat_count',1.2),('repeat_count',True),('length_unit','characters'),('std_ddof',1)]:
        probe('R06',key+str(val),edit('two_lengths',ctx={key:val}),'reject')
    probe('R06','same_population',edit('two_lengths',changes=dict(enumerate([200,200,280,290,100,300,100,50000,50000**.5,.5],47))))
    probe('R06','retain_duplicate',edit('two_lengths',ctx=dict(planned_lengths=[100,100,300])))
    for label,vals in [('list_disagrees',{49:281}),('quantiles',{49:120}),('upper_variance',{53:1000}),
                       ('constant_conflict',{51:128,52:128,47:128,48:128,49:128,50:128,53:1}),
                       ('median',{47:256,48:128,49:128,50:128,51:50,52:384,53:10,54:65636,55:65636**.5,56:10/256})]:
        probe('R06',label,edit('two_lengths' if label=='list_disagrees' else 'base_L3',changes=vals),'reject')
    for dtype in ('fp8','fp8_e4m3','fp8_e5m2','float32','half','float16','bfloat16','auto','unsupported'):
        probe('R07','kv_'+dtype,edit(ctx=dict(deployment_dtype={'kv-cache-dtype':dtype,'dtype':'bfloat16'})))
    for dtype in ('fp8','auto','unsupported'):
        probe('R07','runtime_'+dtype,edit('profile_route',ctx=dict(deployment_dtype={'kv-cache-dtype':'auto','dtype':dtype})))
    probe('R07','expert_unverified',edit(ctx=dict(shared_absence_basis='absent_field')))
    probe('R07','mla_no_gqa',edit('mla',ctx=dict(deployment_dtype={'dtype':'float16'})))
    probe('R07','raw_evidence_without_kv',edit(remove=('deployment_dtype',)))
    for label,ctx in [('KV_only_conflict',dict(deployment_dtype={'dtype':'fp8'})),
                      ('MoE_only_conflict',dict(src('no_KV')['context'],active_expert_count=7))]:
        probe('R07',label,edit('legacy_ready',ctx=ctx),'reject')
    probe('R07','external_without_experts',edit('legacy_ready',ctx=dict(deployment_dtype={'dtype':'bfloat16'})))
    probe('R07','null_kv_external',edit('legacy_ready',changes={60:None},L='L4',B='B5'))
    probe('R05','dense_qwen_conflict',edit(changes={2:'Dense Transformer',36:94,37:0}),'reject')
    probe('R04','missing_label',edit('base_L0',drop=[1],L='L0',B='B1'))
    probe('R04','unrepresentable_N',edit(changes={6:10**410}),'reject')
    probe('R06','overflow_sigma',edit(changes={53:1e308}),'reject')
    for field in ('paper_row_id','pair_id','throughput','measured_W','power_label','rho_request'):
        x=src('base_L4')
        x['features'][field]=1
        probe('R13','isolate_'+field,x,'reject')
    save(root/'probes.json',records)
    print('sources',len(actual),'supplemental',len(records))
    for k,row in records.items():
        if row['rejected']!=(row['expected']=='reject'): print('investigate',k,row.get('why'))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',required=True,type=Path)
    run(p.parse_args().out.resolve())
