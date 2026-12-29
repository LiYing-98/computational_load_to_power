"""Independent, bounded-memory JP-annual-1.0 checker for Step2 fixed-binding exports.

Only the small external probes import a JointPower reader (in an isolated process).
The validation algorithm reads persisted files without the scheduler or generator.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal, localcontext
from functools import lru_cache
from itertools import groupby
from operator import itemgetter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JP = ROOT.parents[1] / "JointPower/step1/revision"
SCHEMA = {
    "hosts": "host_id,hardware_id,gpu_model,installed_gpus,cpu_model,sockets,cooling,power_profile_id",
    "host_states": "host_id,start,end,state,source",
    "training_jobs": "job_id,template_id,template_source,submit,start,end,allocated_gpus,source_nodes,source_gpus_per_node,sampled_duration_s",
    "training_slots": "job_id,host_id,slot,start,end",
    "inference_groups": "group_id,deployment_id,service_id,pool_mode,model_path,ref_id,features_key,instances,cards_per_instance,start,end",
    "inference_slots": "group_id,instance_id,host_id,slot",
    "inference_load": "group_id,start,duration_s,rho_online_exec,rho_batch_exec,rho_exec",
    "card_states": "host_id,slot,start,end,state,power_key",
}
RHO = re.compile(r"(?:0|1)(?:\.[0-9]+)?|\.[0-9]+")
IDLE = {"off", "idle", "standby"}
ACTIVE = {"training", "inference"}
TZ = timedelta(hours=8)


def require(ok, *where):
    if not ok:
        raise ValueError(" ".join(map(str, where)))


def identifier(s):
    return isinstance(s, str) and s and s == s.strip()


def positive(s):
    require(s.isascii() and s.isdecimal() and int(s) > 0, "expected positive integer", repr(s))
    return int(s)


@lru_cache(maxsize=150000)
def time_s(s):
    t = datetime.fromisoformat(s)
    require(t.utcoffset() == TZ and not t.microsecond and t.isoformat(timespec="seconds") == s, "clock", s)
    return 86400 * t.toordinal() + 3600 * t.hour + 60 * t.minute + t.second


def no_duplicates(items):
    d = dict(items)
    require(len(d) == len(items), "duplicate JSON key")
    return d


def read_manifest(folder):
    m = json.loads((folder / "manifest.json").read_text("utf-8-sig"), object_pairs_hook=no_duplicates)
    for k, v in {"schema_version":"JP-annual-1.0", "timezone":"Asia/Shanghai", "window_s":900,
                 "mode":"planning", "policy_version":"JP-rho-1"}.items():
        require(m.get(k) == v and type(m[k]) is type(v), "manifest", k)
    for k in ("scenario_id", "site_id", "layout_version", "facility_id", "business_version", "source", "resolution_note"):
        require(identifier(m.get(k)), "manifest", k)
    a, b = time_s(m["start"]), time_s(m["end"])
    require(a < b and a % 900 == b % 900 == 0 and "duration_s" not in m, "manifest clock")
    return m, a, b


def rows(folder, name, counts):
    with (folder / (name+".csv")).open(encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f, strict=True)
        schema = SCHEMA[name].split(",")
        require(next(rd, None) == schema, name, "header mismatch or order")
        n, width = 0, len(schema)
        for row in rd:
            if len(row) != width:
                raise ValueError(f"{name}:{rd.line_num} wrong row width")
            n += 1
            yield row
        counts[name] = n


class HostBlocks:
    """Small files may arrive unsorted. Large exports are contiguous in host order."""
    def __init__(self, folder, name, counts):
        position = 1 if name == "training_slots" else 0
        stream = rows(folder, name, counts)
        key = itemgetter(position)
        if (folder / (name + ".csv")).stat().st_size < 4_000_000:
            stream = sorted(stream, key=key)
        self.name = name
        self.blocks = groupby(stream, key)
        self.block = next(self.blocks, None)

    def take(self, h):
        if self.block and self.block[0] == h:
            yield from self.block[1]
            self.block = next(self.blocks, None)

    def finish(self):
        if self.block is not None:
            raise ValueError(f"{self.name} unexpected host or non-contiguous ordering: {self.block[0]}")


class Intersections:
    """Exact overlap on integer seconds. Full middle windows use prefix differences."""
    def __init__(self, end, width):
        self.width = width
        n = (end + width - 1) // width
        self.edge, self.delta = [0]*n, [0]*(n+1)

    def add(self, l, u, factor=1):
        w = self.width
        left, right = l//w, (u-1)//w
        if left == right:
            self.edge[left] += (u-l)*factor
        else:
            self.edge[left] += ((left+1)*w-l)*factor
            self.edge[right] += (u-right*w)*factor
            self.delta[left+1] += factor
            self.delta[right] -= factor

    def values(self):
        total = 0
        for i, value in enumerate(self.edge):
            total += self.delta[i]
            yield value + self.width*total


def bit(slot, limit, h):
    if not slot.isascii() or not slot.isdecimal() or (k := int(slot)) >= limit:
        raise ValueError(f"slot outside inventory: host={h} slot={slot}")
    return 1 << k


def inference(folder, counts, hosts, a, b):
    groups = {}
    assignments = defaultdict(list)
    instances = defaultdict(dict)
    models = defaultdict(set)
    for r in rows(folder, "inference_groups", counts):
        g, dep, service, mode, path, ref, features, n, cards, start, end = r
        require(g not in groups and g != "__all__" and all(map(identifier,(g,dep,service,ref))), "group IDs", g)
        require(mode in ("shared", "online_only", "batch_only"), "pool_mode", g)
        require((path=="frozen" and not features) or (path=="artifact" and identifier(features)), "model path", g)
        l, u = time_s(start), time_s(end)
        require(max(a,l) < min(b,u), "group outside report", g)
        groups[g] = (l,u,positive(n),positive(cards),mode,dep,service,path,ref,features)
    for g,i,h,k in rows(folder,"inference_slots",counts):
        require(g in groups and h in hosts and identifier(i), "instance membership",g,i,h)
        mask = bit(k, hosts[h][0], h)
        owner, used = instances[g].get(i, (h,0))
        require(owner == h and not used & mask, "instance slot conflict",g,i,h,k)
        instances[g][i] = h, used|mask
        models[g].add(hosts[h][1])
    deps, refs = {}, {}
    for g,(l,u,n,c,mode,dep,service,path,ref,features) in groups.items():
        require(len(instances[g]) == n and len(models[g]) == 1, "instance count or GPU model", g)
        ident = service,mode,path,ref,features,c,next(iter(models[g]))
        require(deps.setdefault(dep,ident)==ident and refs.setdefault(ref,ident[2:])==ident[2:], "deployment/ref conflict",g)
        for i,(h,mask) in instances[g].items():
            require(mask.bit_count()==c, "cards per instance",g,i)
            assignments[h].append((max(l,a)-a, min(u,b)-a, mask))
    loads = defaultdict(list)
    endpoints = [0,0]
    for g,start,duration,x,y,z in rows(folder, "inference_load",counts):
        require(g in groups, "unknown group",g)
        lo = time_s(start)
        hi = lo + positive(duration)
        l,u,_,_,mode,*_ = groups[g]
        require(l<=lo<hi<=u and max(lo,a)<min(hi,b), "load outside deployment",g,start)
        loads[g].append((max(lo,a), min(hi,b)))
        require(all(RHO.fullmatch(t) for t in (x,y,z)), "rho ordinary decimal",g,start)
        with localcontext() as ctx:
            ctx.prec = max(64,len(x)+len(y)+len(z)+2)
            on, batch, total = map(Decimal, (x,y,z))
            s = on+batch
            require(s<=1 and total<=1 and abs(s-total)<=Decimal("1e-12"), "rho range/sum",g,start)
            require((s==0)==(total==0)==(float(total)==0) and (s==1)==(total==1)==(float(total)==1), "rho endpoint",g,start)
            require((mode!="online_only" or batch==0) and (mode!="batch_only" or on==0), "dedicated pool",g)
            endpoints[0] += total==0
            endpoints[1] += total==1
    for g,(l,u,*_) in groups.items():
        cursor = max(l,a)
        for left,right in sorted(loads[g]):
            require(cursor==left, "load gap/overlap",g,cursor,left)
            cursor = right
        require(cursor==min(b,u), "load incomplete",g)
    return assignments, groups, endpoints

def validate(folder: Path, audit: Path) -> dict:
    folder, audit = Path(folder), Path(audit)
    audit.mkdir(exist_ok=True, parents=True)
    m,a,b = read_manifest(folder)
    start = datetime.fromisoformat(m["start"])
    counts = {}
    horizon = b-a
    hosts = {}
    for h,hardware,model,cards,cpu,sockets,cooling,profile in rows(folder,"hosts",counts):
        require(h not in hosts and all(map(identifier,(h,hardware,model,cpu,cooling,profile))), "host identity",h)
        positive(sockets)
        hosts[h] = positive(cards), model
    require(hosts, "empty inventory")
    assigned,groups,endpoints = inference(folder, counts, hosts, a,b)
    jobs = {}
    jcounts = defaultdict(int)
    templates = set()
    for j,template,source,submitted,start_s,end_s,cards,src_nodes,src_cards,dur in rows(folder,"training_jobs",counts):
        require(j not in jobs and all(map(identifier,(j,template,source))), "job identity",j)
        l,u = time_s(start_s),time_s(end_s)
        require(time_s(submitted)<=l and max(l,a)<min(u,b), "job times",j)
        expected = positive(cards)
        if src_nodes:
            positive(src_nodes)
        if src_cards:
            positive(src_cards)
        if dur:
            require(positive(dur)==u-l, "sampled duration mismatch",j)
        if src_nodes and src_cards:
            require(int(src_nodes)*int(src_cards)==expected, "changed source GPU count",j)
        templates.add((template,source))
        jobs[j] = (start_s,end_s,max(a,l)-a,min(b,u)-a,expected)
    quarter_host = Intersections(horizon,900)
    quarter_gpu = Intersections(horizon,900)
    hour_host = Intersections(horizon,3600)
    hour_gpu = Intersections(horizon,3600)
    states = HostBlocks(folder,"host_states",counts)
    slots = HostBlocks(folder,"training_slots",counts)
    cards = HostBlocks(folder,"card_states",counts)
    inventory = []
    all_unused,all_inference = 0,0
    for h in sorted(hosts):
        limit, model = hosts[h]
        full = (1<<limit)-1
        timeline = []
        for _,x,y,state,source in states.take(h):
            l,u = max(time_s(x),a)-a,min(time_s(y),b)-a
            require(l<u and state in (IDLE|ACTIVE) and source.strip(), "host state",h,state)
            timeline.append((l,u,state))
        timeline.sort()
        cursor = 0
        hours = defaultdict(int)
        for l,u,state in timeline:
            require(l==cursor, "host state gap/overlap",h,l,cursor)
            if state=="training":
                hour_host.add(l,u)
            hours[state] += u-l
            cursor = u
        require(cursor==horizon, "incomplete host state",h,cursor)
        # Each job keeps its original, fixed interval in every physical binding.
        train = {}
        for j,_,slot,x,y in slots.take(h):
            info = jobs.get(j)
            if info is None or info[0] != x or info[1] != y:
                raise ValueError(f"training slot with wrong job or interval: {h} {j} {x} {y}")
            mask = bit(slot,limit,h)
            old = train.get(j,0)
            if old & mask:
                raise ValueError(f"duplicate training slot {h} {j} {slot}")
            train[j] = old | mask
        events = []
        for j,mask in train.items():
            _,_,l,u,_ = jobs[j]
            jcounts[j] += mask.bit_count()
            events.append((l,1,0,mask))
            events.append((u,0,0,mask))
        for l,u,mask in assigned[h]:
            events.append((l,1,1,mask))
            events.append((u,0,1,mask))
        for _,slot,x,y,state,key in cards.take(h):
            l,u = max(time_s(x),a)-a,min(time_s(y),b)-a
            require(l<u and state in ("bare","resident","inactive") and key.strip(), "card state",h,slot)
            mask = bit(slot,limit,h)
            events.append((l,1,2,mask))
            events.append((u,0,2,mask))
        # End events (0) precede starts (1). No GPU mask is reused at the same instant.
        events.sort()
        idx = 0
        masks = [0,0,0]
        active_gpu = unused_gpu = inference_gpu = 0
        for left,right,state in timeline:
            t = left
            while t<right:
                while idx<len(events) and events[idx][0]==t:
                    _,add,kind,mask = events[idx]
                    if add:
                        if masks[0] and kind==0:
                            raise ValueError(f"two training jobs on one host {h} at {t}")
                        if (masks[0]|masks[1]|masks[2]) & mask:
                            raise ValueError(f"slot conflict {h} at {t}")
                        masks[kind] |= mask
                    else:
                        require(masks[kind] & mask == mask, "invalid release",h,t)
                        masks[kind] ^= mask
                    idx += 1
                u = min(right,events[idx][0]) if idx<len(events) else right
                training, inference_mask, other = masks
                if state in IDLE:
                    require(not (training|inference_mask|other), "whole-host state with card",h,t)
                else:
                    require((training|inference_mask|other)==full, "uncovered slot",h,t)
                    require((state=="training")==bool(training) and (state=="inference")==bool(inference_mask),
                            "host ownership",h,t,state)
                    if training:
                        quarter_host.add(t,u)
                        quarter_gpu.add(t,u,training.bit_count())
                        active_gpu += training.bit_count()*(u-t)
                    unused_gpu += other.bit_count()*(u-t)
                    inference_gpu += inference_mask.bit_count()*(u-t)
                t = u
        for t,add,kind,mask in events[idx:]:
            require(t==horizon and not add and masks[kind]&mask==mask, "bad final release",h)
            masks[kind] ^= mask
        require(not any(masks), "slots beyond report",h)
        require(active_gpu + inference_gpu + unused_gpu == limit*(hours["training"]+hours["inference"]), "card balance",h)
        all_unused += unused_gpu
        all_inference += inference_gpu
        inventory.append([h,limit,hours["training"],hours["inference"],hours["off"],hours["idle"],hours["standby"],
                          active_gpu,inference_gpu,unused_gpu])
    for stream in (states, slots, cards):
        stream.finish()
    for j,(_,_,l,u,expected) in jobs.items():
        require(jcounts[j]==expected, "allocated GPU count",j,expected,jcounts[j])
        hour_gpu.add(l,u,expected)
    def save(name,header,data):
        with (audit/(name+".csv")).open("w",encoding="utf-8-sig",newline="") as f:
            w = csv.writer(f)
            w.writerow(header.split(","))
            w.writerows(data)
    save("physical_hosts","host_id,installed_gpus,training_node_s,inference_node_s,off_node_s,idle_node_s,standby_node_s,active_gpu_s,inference_gpu_s,unused_gpu_s",inventory)
    q = list(zip(quarter_host.values(),quarter_gpu.values()))
    hr = list(zip(hour_host.values(),hour_gpu.values()))
    for i,(nodes,gpus) in enumerate(hr):
        require((nodes,gpus)==tuple(map(sum,zip(*q[4*i:4*i+4]))),"hour/quarter mismatch",i)
    save("physical_quarters","window_index,active_node_s,active_gpu_s,start",
         ((i,n,g,(start+timedelta(seconds=900*i)).isoformat()) for i,(n,g) in enumerate(q)))
    save("physical_hourly","hour_index,active_node_s,active_gpu_s",((i,n,g) for i,(n,g) in enumerate(hr)))
    node_s,gpu_s = map(sum,zip(*hr))
    result = dict(scenario_id=m["scenario_id"], business_version=m["business_version"], hosts=len(hosts),jobs=len(jobs),
                  groups=len(groups),rho_rows=counts["inference_load"],windows=len(q), hours=len(hr), rows=counts,
                  executed_node_s=node_s, executed_gpu_s=gpu_s,unused_gpu_s=all_unused,inference_gpu_s=all_inference,
                  inference_slot_count=counts["inference_slots"],zero_rows=endpoints[0],full_rows=endpoints[1],
                  scope="structure_and_physical_time_only",physical_ok=True,
                  training_templates=sorted(templates),ref_ids=sorted({r[8] for r in groups.values()}))
    (audit/"physical.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    time_s.cache_clear()
    return result


def probe(folder: Path,bundle: Path) -> dict:
    """Original checker plus jp_io.read(branch=True), without model execution."""
    folder = Path(folder).resolve()
    kit = Path(bundle).resolve()/"context/check_business.py"
    reader = JP/"jp_io.py"
    result = dict(source_ok=False,reader_ok=False,power_called=False,scope="branch_reader_only",
                  checker_sha256=hashlib.sha256(kit.read_bytes()).hexdigest(),
                  jp_io_sha256=hashlib.sha256(reader.read_bytes()).hexdigest())
    def call(*args):
        p = subprocess.run([sys.executable,"-B","-X","utf8",*map(str,args)],
                           encoding="utf-8",capture_output=True)
        if p.returncode:
            msg=(p.stderr or p.stdout).strip().splitlines()
            return None,msg[-1] if msg else f"exit={p.returncode}"
        return json.loads(p.stdout),""
    summary,reason = call(kit,folder)
    result.update(source_ok=summary is not None,original=summary,source_reason=reason)
    # Copy the sample site unchanged. No ID, policy or catalogue substitution for unsupported scenarios.
    scratch=ROOT/"scratch/physical"
    scratch.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as td:
        base=Path(td)
        shutil.copytree(folder,base/"business")
        shutil.copytree(JP/"cases/mixed/site",base/"site")
        program="""from pathlib import Path
import csv,json,sys
sys.path.insert(0,sys.argv[1])
import jp_io
p=Path(sys.argv[2])
biz,c,site,weather,summary=jp_io.read(p, branch=True)
with (p/'business/inference_load.csv').open(encoding='utf-8-sig',newline='') as f:
    if list(csv.DictReader(f))!=biz['inference_load']:
        raise ValueError('JointPower did not preserve original inference row text')
print(json.dumps(summary))
"""
        got,why = call("-c",program,JP,base)
    result.update(reader_ok=got is not None, reader=got, reader_reason=why,reason=reason or why,
                  site_basis="JointPower/step1/revision/cases/mixed/site",
                  catalogue_status="未验证功率适用性" if got is not None else "演示站点读取未通过，需确认站点或目录配置")
    return result


def fixtures(out: Path,bundle: Path) -> dict:
    """Compatibility tests on untouched fixtures, plus negative cases in temporary copies."""
    out = Path(out)
    out.mkdir(exist_ok=True,parents=True)
    inp = Path(bundle)/"context"
    result = dict(samples={},negative={})
    for name,hours in (("mini_2h",2),("day_24h",24),("continuous_72h",72)):
        source = inp/name/"business"
        v = validate(source,out/name)
        info = probe(source,bundle)
        require(info["source_ok"] and info["reader_ok"],"fixture read",name,info)
        for k in ("scenario_id","hosts","groups","rho_rows","windows","jobs"):
            require(v[k]==info["original"][k]==info["reader"][k], "inconsistent fixture",name,k)
        require((v["executed_node_s"],v["executed_gpu_s"],v["windows"])==(4800,19200,4*hours), "fixture totals",name)
        with (out/name/"physical_quarters.csv").open(encoding="utf-8-sig") as stream:
            active=[r for r in csv.DictReader(stream) if int(r["active_node_s"])]
        require(len(active)==2 and all((int(r["active_node_s"]),int(r["active_gpu_s"]))==(2400,9600) for r in active),
                "window split",name)
        if hours!=24:
            require(active[0]["start"][:10]!=active[1]["start"][:10], "midnight overlap",name)
        result["samples"][name] = {**v,**info}
    for case,file in [("slot_conflict","training_slots"),("missing_load","inference_load"),
                      ("host_gap","host_states"),("bad_rho","inference_load")]:
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            f = Path(tmp)/"business"
            shutil.copytree(inp/"mini_2h/business",f)
            p = f/(file+".csv")
            with p.open(encoding="utf-8-sig",newline="") as r:
                data = list(csv.reader(r))
            if case=="slot_conflict":
                data[2][2]=data[1][2]
            elif case=="bad_rho":
                data[1][3:]=["1.01","0","1.01"]
            else:
                del data[1]
            with p.open("w",encoding="utf-8-sig",newline="") as dest:
                csv.writer(dest).writerows(data)
            reason = ""
            try:
                validate(f,Path(tmp)/"physical")
            except ValueError as ex:
                reason = str(ex)
            external = probe(f,bundle)
            require(reason and not external["source_ok"] and not external["reader_ok"],"invalid fixture accepted",case)
            result["negative"][case] = dict(independent_reason=reason,**external)
    result["passed"]=True
    (out/"fixtures.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    return result


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("business",type=Path)
    parser.add_argument("audit",type=Path)
    args=parser.parse_args()
    print(json.dumps(validate(args.business,args.audit),ensure_ascii=False))
