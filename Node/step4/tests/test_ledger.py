"""Run kit assertions and separate boundary, withdrawal and leakage probes."""
import csv,json,sys,math
from pathlib import Path
R=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(R),str(R/'src')]
import ledger4 as L
from lookup import write
def same(a,b,eps):
    if isinstance(b,dict):return isinstance(a,dict) and all(k in a and same(a[k],v,eps)for k,v in b.items())
    if isinstance(b,list):return isinstance(a,list) and len(a)==len(b)and all(same(x,y,eps)for x,y in zip(a,b))
    if b is None or isinstance(b,bool):return a is b
    if isinstance(b,(float,int)):return type(a)in (float,int)and math.isclose(a,b,abs_tol=eps,rel_tol=0.)
    return a==b
def record(rows,k,inputs,expected,fn,eps=1e-6):
    try:actual=fn(dict(inputs))
    except ValueError:actual='ValueError'
    except Exception as e:actual=type(e).__name__+' '+str(e)
    dump=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,allow_nan=False)
    rows.append(dict(id=k,inputs=dump(inputs),expected=dump(expected),actual=dump(actual),tolerance=eps,passed=same(actual,expected,eps)))
def finish(name,rows):
    assert len({x['id']for x in rows})==len(rows)
    write(R/'tests'/name,rows)
    fail=[r['id']for r in rows if not r['passed']]
    print(name,len(rows),'failed',fail)
    if fail:raise AssertionError(fail)
def main():
    pack=json.loads((R/'examples/acceptance.json').read_text(encoding='utf8'))
    rows=[]
    assert pack['synthetic_only'] and len(pack['tests'])==25
    for r in pack['tests']:
        kind=r['kind']
        record(rows,r['id'],r['inputs'],r['expected'],lambda d:L.fixture(kind,d),pack['absolute_tolerance'])
    kit={r['id']:r['inputs']for r in pack['tests']}
    base=kit['ACCOUNT']
    def add(k,d,want,fn):record(rows,'extra_'+k,d,want,fn)
    def node(k,updates,want):add(k,dict(base,**updates),want,lambda x:L.fixture('node',x))
    node('both',{},dict(via_N0_W=2795,via_N1_W=2795,via_B0_W=2795,via_B1_W=2795,cross_anchor_gap_W=0))
    node('missing_G0',dict(G0_W=None),dict(B0_W=None,via_N0_W=None,via_B1_W=2795,N2_W=2795))
    node('no_anchor',dict(G0_W=None,G1_W=None),dict(N2_W=None,dC12_W=55))
    node('cards',dict(all_gpu=False),dict(N2_W=None))
    node('domain',dict(boundary12=False,boundary02=False),dict(N2_W=None))
    node('different_anchors',dict(dR02_W=45),dict(N2_W=None,cross_anchor_gap_W=-5))
    node('one_total',dict(dB02_W=175,dR02_W=None,C0_W=None,N1_W=None),dict(N2_W=2795,dC02_W=None))
    node('double',dict(dB02_W=175),'ValueError')
    node('double_cpu',dict(add_abs_cpu=True),'ValueError')
    node('double_dram',dict(dram_twice=True),'ValueError')
    node('withdraw0',dict(complete0=False),dict(dC01_W=None,dC02_W=None,dC12_W=55))
    node('withdraw1',dict(complete1=False),dict(dC01_W=None,dC12_W=None,dC02_W=135))
    node('withdraw2',dict(complete2=False),dict(dC01_W=80,dC12_W=None,dC02_W=None))
    add('no_defaults',kit['STATE1'],dict(dC01_W=None,dC12_W=None,dC02_W=None),L.states)
    add('no_deploy',dict(kit['CHANGE1'],same_deployment=False),dict(dC22_W=None,cut_W=None),lambda d:L.fixture('change',d))
    add('neg_change',dict(C0_W=225,C1_W=180,C2_W=100),dict(dC01_W=-45,dC12_W=-80,dC02_W=-125,cut21_W=-80),lambda d:L.fixture('state',d))
    for i in ['parent','window','baseline','derivation']:add('leak_'+i,{'train_'+i:['A','B'],'test_'+i:['B']},False,L.guard)
    for s in ['predicted_gpu_W','actual_gpu_W','cpu_W','actual_rate','queue_depth']:add('leak_'+s,dict(mode='P',feature=s),False,L.guard)
    add('disjoint_windows',dict(train_window=['A'],test_window=['B']),True,L.guard)
    add('repeat_host',dict(tasks=['a','a'],host_ids=['H','H'],base_by_host_W={'H':100}),'ValueError',L.shared)
    add('unknown_base',dict(tasks=['a'],host_ids=['H'],base_by_host_W={}),dict(base_total_W=None),L.shared)
    add('no_hours',dict(nodes=100,bias_W=-10),dict(bias_kW=-1,bias_MWh=None),L.scale)
    for k,q,w in [('complete',dict(per_card={'0':100,'1':50}),150),('missing',dict(per_card={'0':100}),None),('both',dict(per_card={'0':100,'1':50},total=150),'ValueError'),('whole',dict(total=150),150)]:
        add('gpu_'+k,dict(installed=['0','1'],**q),w,lambda x:L.gpu_total(**x))
    # The five original synthetic timing fixtures explicitly use independent
    # channels. No implicit mapping of a/b is available in the production API.
    trace_context=dict(host_id='fixture',domain='package',topology=dict(
        verified=True,host_id='fixture',domain='package',installed_ids=[0,1],aliases={'a':0,'b':1}))
    for key,a,b,want in [
        ('common',[(0,0,None),(100,5000,'valid')],[(1,0,None),(101,6000,'valid')],dict(cpu_W=110,seconds=99)),
        ('reset',[(0,80,None),(1,20,'bad')],[(0,0,None),(1,60,'valid')],dict(cpu_W=None,seconds=0)),
        ('wrap',[(0,80,None),(1,20,'wrap_once')],[(0,0,None),(1,70,'valid')],dict(cpu_W=110)),
        ('disjoint',[(0,0,None),(1,20,'valid')],[(2,0,None),(3,70,'valid')],dict(cpu_W=None)),
        ('clock',[(0,0,None),(0,10,'valid')],[(0,0,None),(1,70,'valid')],None)]:
        add(key,dict(series={'a':a,'b':b},installed=2,max_gap=120,wrap={'a':100}),want,lambda d:L.common_energy(**d,**trace_context))
    node('negative_R0',dict(N0_W=300,N1_W=None),dict(B0_W=None,via_N0_W=None,N2_W=None,dC02_W=135))
    node('negative_R0_cross',dict(N0_W=300),dict(via_N0_W=None,via_N1_W=2795,N2_W=None))
    node('negative_R2',dict(dR02_W=-521,N1_W=None),dict(via_N0_W=None,N2_W=None,dC02_W=135))
    node('zero_R2',dict(dR02_W=-520,N1_W=None),dict(N2_W=2235))
    node('negative_R2_total',dict(dB02_W=-400,dR02_W=None,N1_W=None),dict(N2_W=None))
    node('unknown_total_host',dict(dB02_W=175,dR02_W=None,N1_W=None,host_id='unknown'),dict(N2_W=None))
    node('unknown_host',dict(host_id='unknown'),dict(dC01_W=None,dC02_W=None,dC12_W=None,N2_W=None))
    node('conflict_host',dict(host_id='A',host_by_state=['B','B','B']),dict(dC01_W=None,dC02_W=None,dC12_W=None,N2_W=None))
    node('unknown_deployment',dict(deployment_1='unknown',deployment_2='unknown'),dict(dC01_W=80,dC02_W=135,dC12_W=None,via_N1_W=None))
    node('unknown_blank',dict(host_id='  '),dict(dC01_W=None,dC02_W=None,dC12_W=None,N2_W=None))
    node('unknown_mixed',dict(host_by_state=['n/A','h','h']),dict(dC01_W=None,dC02_W=None,dC12_W=55))
    for j,ids in enumerate([['01',1],['0 ','0'],['unknown',1],[None,1],['<NA>',1],[False,1],['１',1],['socket01','socket1'],['0.0',0],'01']):
        add('socket_ids_'+str(j),dict(kit['METER'],socket_ids=ids),dict(cpu_W=None),lambda d:L.fixture('energy',d))
    track=[(0,0,None),(1,55,'valid')]
    for j,ids in enumerate([['01',1],['0 ','0'],['unknown',1],[None,1]]):
        # JSON object keys cannot represent a Python None. Rebuild from id list.
        add('trace_ids_'+str(j),dict(ids=ids,track=track),None,lambda d:L.common_energy({k:d['track']for k in d['ids']},2,1))
    add('gpu_alias',dict(installed=['01','1'],total=120),'ValueError',lambda d:L.gpu_total(**d))
    add('bad_host_base',dict(tasks=['j'],host_ids=[' UNKNOWN '],base_by_host_W={' UNKNOWN ':100}),'ValueError',L.shared)
    for a,b in [('parent','derivation'),('baseline','window'),('window','parent'),('derivation','baseline')]:
        add('cross_'+a+'_'+b,{'train_'+a:['a'],'test_'+b:['a']},False,L.guard)
    add('leak_space',dict(train_parent=['a '],test_derivation=['A']),False,L.guard)
    add('leak_unknown',dict(train_parent=['unknown'],test_derivation=['b']),False,L.guard)
    add('leak_donor_space',dict(donor=' B ',test_host='B'),False,L.guard)
    add('bad_num',dict(nodes='0_1',bias_W=10,hours=8760),'ValueError',L.scale)
    finish('ledger_results.csv',rows)
if __name__=='__main__':main()
