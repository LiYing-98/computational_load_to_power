"""Power in W, energies in kWh. Disjoint physical card sets and one non-GPU path."""
from dataclasses import dataclass
import math
class Unknown(ValueError):pass
class Conflict(ValueError):pass
def number(x,positive=False):
    if x is None or x=='':raise Unknown('输入缺值，不能用零代替')
    if isinstance(x,bool) or not isinstance(x,(float,int)) or not math.isfinite(x):raise Unknown('需要有限数值')
    if positive and x<=0:raise Unknown('绝对功率须大于0，核查停机或坏值')
    return x
def counts(*ns):
    if any(type(n)!=int or n<0 for n in ns):raise Conflict('物理数量必须为非负整数')
def choose_non_gpu(dc=None,dr=None,dng=None):
    if dng is not None:
        if dc is not None or dr is not None:raise Conflict('合并非GPU增量与分项重复')
        return number(dng)
    return number(dc)+number(dr)
def absolute_delta(absolute,base):
    return number(absolute,True)-number(base,True)
def independent_external(servers_W,additions=None,already_covered=()):
    # None means no measurement. Empty list means explicitly no other items.
    number(servers_W,True)
    if additions is None:return None
    ids=set(already_covered);value=servers_W
    for name,w in additions:
        if not name or name in ids:raise Conflict('外部设备已在上一级表内或重复')
        ids.add(name);value+=number(w,True)
    return value
def homogeneous(*,nodes,cards_per_node,N0,bare,ready,active,S0=None,S1=None,work=None,dc=None,dr=None,dng=None,installed=True):
    """Homogeneous one-card-equivalent states. The three counts must be given, no invented allocation."""
    counts(nodes,cards_per_node,bare,ready,active)
    if nodes==0 or not installed:raise Conflict('N0必须为同态实装的开机节点')
    if bare+ready+active!=nodes*cards_per_node:raise Conflict('物理卡数不闭合')
    total=nodes*number(N0,True)
    cpu_rest=choose_non_gpu(dc,dr,dng)
    w=active*absolute_delta(work,S0) if active else 0
    r=ready*absolute_delta(S1,S0) if ready else 0
    if S0 is not None and cards_per_node*number(S0,True)>N0:raise Conflict('组件基准大于整机，请核对计量域')
    W=number(total+w+r+cpu_rest,True)
    return dict(server_W=W,reference_W=total,work_increment_W=w,ready_increment_W=r,non_gpu_increment_W=cpu_rest)
@dataclass(frozen=True)
class Reference:
    node:str
    meter:str
    board_marks:dict # card_id -> (reference state, W)
    N_W:float
    installed:bool
    compatible:bool
@dataclass(frozen=True)
class Assignment:
    node:str
    cards:tuple
    state:str
    total_W:float
    source_state:str
    joint:bool=False
def node(reference,groups,*,dc=None,dr=None,dng=None):
    if not reference.installed or not reference.compatible:raise Conflict('基准未装卡或与当前主机、端口、策略不匹配')
    if not reference.meter or not reference.node or not reference.board_marks:raise Unknown('缺总表或完整设备清单')
    b=reference.board_marks; ids=set()
    value=number(reference.N_W,True)+choose_non_gpu(dc,dr,dng)
    for state,w in b.values():
        if state not in ('S0','S1','M-post','M-engine','Sleep'):raise Unknown('未知参考状态')
        number(w,True)
    if sum(w for s,w in b.values())>reference.N_W:raise Conflict('组件基准超过整机')
    for g in groups:
        if g.node!=reference.node:raise Conflict('不同物理节点')
        if g.state!=g.source_state or g.state not in ('S0','S1','S2','M-post','M-engine','Sleep','C-ctx','M-load','GAP','window'):raise Conflict('功率来源与目标状态不同')
        q=set(g.cards)
        if not q or len(g.cards)!=len(q) or not q<=b.keys() or not q.isdisjoint(ids):raise Conflict('卡重复、越界或空组。共享时只传一次联合功率')
        if len(q)>1 and not g.joint:raise Conflict('多卡需要覆盖整个物理组的合计')
        ids.update(q)
        value+=number(g.total_W,True)-sum(b[key][1] for key in g.cards)
    if ids!=set(b):raise Unknown('缺少实际状态，不能自动按裸空闲补齐')
    return number(value,True)
def inventory(items):
    nodes=set();meters=set();v=0
    for ref,kw in items:
        if ref.node in nodes or ref.meter in meters:raise Conflict('同一节点或总表只能使用一次')
        nodes.add(ref.node);meters.add(ref.meter)
        v+=node(ref,**kw)
    return number(v,True)
def event_power(start_mJ,end_mJ,t_start,t_end,*,same_session=True,same_state=True):
    if not same_session or not same_state:raise Conflict('计量会话变化或跨状态窗口')
    if number(start_mJ)<0 or number(end_mJ)<=start_mJ:raise Unknown('计数回退、复位或无增量')
    if number(t_end)<=number(t_start):raise Unknown('时间戳倒序或时长为零')
    return (end_mJ-start_mJ)/1000/(t_end-t_start)
def time_average(portions,baseline_W=None,already_averaged=False):
    if not portions:raise Unknown('空时间表')
    if already_averaged and len(portions)>1:raise Conflict('整窗均值不再叠加待机')
    seconds=sum(number(t,True) for w,t in portions)
    joules=sum(number(w,True)*t for w,t in portions)
    return dict(seconds=seconds,avg_W=joules/seconds,kWh=joules/3.6e6,increment_kWh=(joules-number(baseline_W,True)*seconds)/3.6e6 if baseline_W is not None else None)
def scaled(error_W,units,h):
    counts(units)
    if number(h)<0:raise Conflict('时长不能为负')
    power=number(error_W)*units/1000
    return power,power*h
def coefficients(n,b,ready,work,linked=False):
    counts(n,b,ready,work)
    if n!=b+ready+work:raise Conflict('卡数不闭合')
    return dict(S0=b if linked else -(work+ready),S1=ready,S2=work)
def error_kW(c,**errors):
    return sum(c[k]*number(v) for k,v in errors.items())/1000
def break_even(advantage_kW,card_sensitivity):
    number(card_sensitivity);number(advantage_kW)
    return abs(advantage_kW*1000/card_sensitivity) if card_sensitivity else None
