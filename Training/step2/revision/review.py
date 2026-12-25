"""Public Training/step2/revision integrity and aggregate checks. Python 3.9+, offline."""
from pathlib import Path
import hashlib, csv, json, itertools
from collections import Counter
from statistics import mean, median

ROOT = Path(__file__).resolve().parent
def rows(name):
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))
def check(test, name):
    if not test:
        raise ValueError(name)
def approx(x, ref, tol=0.01):
    check(abs(x-ref)<=tol, (x,ref))
def pick(table, **conds):
    return [r for r in table if all(r[k]==str(v) for k,v in conds.items())]
def col(table,key):
    return [float(r[key]) for r in table]

m=rows("PUBLIC_MANIFEST.csv")
manifest={r["path"]:r for r in m}
check(len(m)==len(manifest),"manifest duplicate")
for name,r in manifest.items():
    check(not Path(name).is_absolute() and ".." not in Path(name).parts,name)
    data=(ROOT/name).read_bytes()
    check(len(data)==int(r["bytes"]) and hashlib.sha256(data).hexdigest()==r["sha256"],name)
scope=rows("PUBLIC_SCOPE.csv")
local={r["path"]:r["local_sha256"] for r in scope}
check(len(local)==len(scope)==116,"scope")
for r in scope:
    check(r["public_sha256"]==manifest[r["path"]]["sha256"],r["path"])
history=rows("reproducibility/outputs.csv")
check(len(history)==113 and all(local[r["path"]]==r["sha256"] for r in history),"history")
rebuild=rows("reproducibility/rebuild.csv")
check(len(rebuild)==82 and all(r["identical"]=="True" and r["sha256"]==r["rebuild_sha256"]==local[r["path"]] for r in rebuild),"historical rebuild")
check(sum(not r["sha256"] for r in rows("audit/inputs.csv"))==8,"withheld digests")
parts=rows("web/parts.csv")
tallies={}
check({r["file"] for r in parts}=={k for k in manifest if k.startswith("web/") and k.endswith(".csv") and k!="web/parts.csv"},"part coverage")
for table,group in itertools.groupby(parts, key=lambda r:r["table"]):
    check(table not in tallies,"order")
    n=0
    with (ROOT/table).open(encoding="utf-8-sig",newline="") as fp:
        whole=csv.reader(fp)
        header=next(whole)
        for r in group:
            name=r["file"]
            check(n+1==int(r["first"]),name)
            with (ROOT/name).open(encoding="utf-8-sig",newline="") as chunk:
                reader=csv.reader(chunk)
                check(next(reader)==header,name)
                for line in reader:
                    n+=1
                    check(line==next(whole,None),(name,n))
            check(n==int(r["last"]) and n+1-int(r["first"])==int(r["rows"]),name)
        check(next(whole,None) is None,table)
    tallies[table]=n
check(len(tallies)==5,"large tables")

checks=rows("audit/rechecks.csv")
check(len(checks)==967 and all(abs(float(r["delta"]))<=float(r["tolerance"]) for r in checks),"recheck tolerance")
check({r["check_id"]:r["status"] for r in rows("audit/acceptance.csv")}=={"Z%02d"%n:"PASS" for n in range(9)},"Z00 to Z08")
blocked=sorted(r["check_id"] for r in rows("audit/original_acceptance.csv") if r["status"]=="BLOCKED")
check(blocked==["H02","H03"],"historical holds")
check({r["question_id"] for r in rows("reports/changes.csv")}=={"Q%d"%n for n in range(1,7)},"Q1 to Q6")
inputs=rows("results/inputs.csv")
ids={r["input_id"] for r in inputs}
links=rows("results/input_map.csv")
check(len(inputs)==len(ids)==203 and {int(r["source_row"]) for r in links}==set(range(2,57)) and all(r["input_id"] in ids for r in links),"inputs")
for i in range(1,6):
    for fmt in ("csv","svg","png"):
        check("figures/F%02d.%s"%(i,fmt) in manifest,"figure")

filters=dict(task="LoRA",rule="relative",split="absolute")
loc=pick(rows("results/z12/locations.csv"),**filters)
check(len(loc)==21,"LoRA")
head=mean(float(r["head_s"])/float(r["deep_s"]) for r in loc)
pooled=sum(col(loc,"head_s"))/sum(col(loc,"deep_s"))
approx(head,0.929910368564704,1e-9)
approx(pooled,0.92921703049043,1e-9)
ev=pick(rows("results/z12/event_jobs.csv"),**filters)
longest={}
for join,vals in [("strict",(149.57,64.26)),("gap050",(252.54,257.71))]:
    longest[join]=[]
    for count,val in zip([8,64],vals):
        x=mean(col(pick(ev,join=join,gpu_count=count),"longest_s"))
        approx(x,val)
        longest[join].append(round(x,3))
for r in rows("results/z12/conservation.csv"):
    approx(float(r["delta_s"]),0,1e-7)
    approx(float(r["delta_kWh"]),0,1e-7)
c,=pick(rows("results/z12/closure.csv"),task="LoRA",rule="relative",bands=2,weighting="job",left_n=2,right_n=16)
for key,v in zip(["delta_W","sum_power_effect_W","sum_time_effect_W"],[-221.5592,-51.46,-170.10]):
    approx(float(c[key]),v)
runs=rows("results/z35/runs.csv")
outcomes={}
for source,quality,scale,size,ref in [("S01","full",60,5010,[45,0,1]),("S01","full",900,334,[36,0,10]),("X04","PASS_MAIN",60,None,[85,37,0]),("X04","PASS_MAIN",900,None,[2,115,5])]:
    group=pick(runs,source=source,quality=quality,scale_s=scale)
    if size:
        check(sum(col(group,"bins"))==size,"bin count")
    d=[float(r["dips_W"])-float(r["position_W"]) for r in group]
    hist=[sum(x < -1e-5 for x in d),sum(abs(x)<=1e-5 for x in d),sum(x>1e-5 for x in d)]
    check(hist==ref,(source,scale,hist))
    outcomes[source+"_"+str(scale)]=hist
subset=[r for r in pick(runs,source="S01",task="LoRA",scale_s=900) if int(r["qtr_n"])>=3]
check(len(subset)==10 and sum(col(subset,"bins"))==42,"quarter-hour subset")
approx(median(col(subset,"position_W")),11.24)
approx(median(col(subset,"dips_W")),10.85)
settings=pick(rows("results/z35/settings.csv"),quality_status="PASS_MAIN",gpu_type="H200")
check(Counter((r["microbatch_size"],r["grad_accum_steps"],r["save"]) for r in settings if r["save"])=={("8","4","4"):80,("1","32","20"):9},"joint settings")
pairs=rows("results/z04/pairs.csv")
diff=[]
for final,size,ref in [(0,170,5.628),(1,10,-74.5858)]:
    g=pick(pairs,is_final=final)
    check(len(g)==size,"pair count")
    for r in g:
        approx(float(r["eval_W"])-float(r["block_W"]),float(r["delta_W"]),1e-7)
    diff.append(mean(col(g,"delta_W")))
    approx(diff[-1],ref)
diff.append(mean(float(r["trimmed_eval_W"])-float(r["block_W"]) for r in g))
approx(diff[-1],7.223)
check(len(pick(rows("results/z04/bins.csv"),scale_s=900,full=1))==804,"full bins")
check(col(pick(rows("results/z04/terminal.csv"),scale_s=900),"last15_kept_s")==[0]*10,"terminal")
dc=pick(rows("prior/hardware_windows.csv"),port="dc")
counts=[len(dc),len(pick(dc,old_link=1)),len(pick(dc,old_eligible=1)),len(pick(dc,old_link=1,old_eligible=1)),len(pick(dc,new_link=1)),len(pick(dc,new_eligible=1))]
check(counts==[891,822,764,702,891,764] and all(r["old_W"]==r["new_W"] for r in dc),counts)
prior=rows("prior/row_checks.csv")
check(len(prior)==17819 and sum(not r["prior_source"] for r in prior)==12549 and all(r["proven_source"] for r in prior),"lineage")
print(json.dumps(dict(status="PASS",manifest_entries=len(m),local_files=len(local),rechecks=len(checks),historic_blocked=blocked,parts=len(parts),table_rows=tallies,head_shares=[head,pooled],longest_s_8_64=longest,better_tie_worse=outcomes,eval_minus_block_W=diff,dc_counts=counts),indent=2))
