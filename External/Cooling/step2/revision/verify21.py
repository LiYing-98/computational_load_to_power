"""Read-only release checks. CPython 3.12+, no upstream import or network needed."""
import sys, hashlib, csv, json, re, gzip, math
from pathlib import Path
from collections import Counter

root = Path(__file__).resolve().parent
def take(p):
    return json.loads((root/p).read_text(encoding="utf-8-sig"))
def digest(p, unpack=False):
    with (gzip.open if unpack and p.suffix == ".gz" else open)(p,"rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()
def rows(p):
    with (root/p).open("r",encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))
def check(v, msg):
    if not v:
        raise ValueError(str(msg))

def verify():
    snap=take("preservation.json")
    check(snap["exact"] and snap["before"]==snap["after"],"previous tree")
    for md in root.glob("*.md"):
        for link in re.findall(r"\]\(([^)]+)\)",md.read_text(encoding="utf8")):
            if sys.argv[1:]==["--save"] and link in {"acceptance.json", "SHA256SUMS.txt"}:
                continue
            if not link.startswith(("https:","http:","#")):
                check((root/link.split("#")[0]).exists(),(md,link))
    matrix=rows("验收矩阵.csv")
    check([z["编号"] for z in matrix]==[f"R{i:02d}" for i in range(1,25)],"matrix IDs")
    status=Counter(z["状态"] for z in matrix)
    check(status=={"通过":21,"部分完成":1,"未运行":2},"matrix status")
    for z in matrix:
        check((root/z["证据相对路径"]).exists(),z["编号"])
    check(take("api_check.json")["sha256"]==digest(root/"API.md"),"examples in API.md")
    check(take("runs/01/bootstrap.json")["zip_sha256"]==digest(next(root.glob("*执行包.zip"))),"input zip")
    for d in ("02","03"):
        out=root/"runs"/d
        logs=list((out/"logs").glob("*.json"))
        check(len(logs)>=43 and all(take(x)["exit"]==0 for x in logs),("logs",d))
        build=take(out/"rebuild.json")
        check(build["all_equal"] and build["count"]==build["match"]==242,("comparison",d))
        for k in build["content"]:
            check(digest(root/"runs/01"/k,True)==digest(out/k,True),("comparison",d,k))
    for file,h in take("runs/03/environment.json")["sources"].items():
        check(digest(root/file)==h,("source changed",file))
    year=[]
    for d in ("01","02","03"):
        out=root/"runs"/d
        check(len(take(out/"physics_actual.json")["results"])==18,"physics")
        check(len(take(out/"switch_actual.json"))==17,"switch")
        check(len(take(out/"interfaces_actual.json"))==16,"interfaces")
        check(len(take(out/"edges/rejects.json"))==36,"negative")
        check(take(out/"edges/restart.json")["delta_E"]==0,"7s")
        seasonal=take(out/"seasonal_audit.json")
        check(seasonal["ok"] and seasonal["steps"]==311040,"seasons")
        joint=take(out/"joint/closure/summary.json")
        check(joint["passed"] and not joint["formal"],"joint")
        for f,h in joint["source_sha256"].items():
            check(digest(root/f)==h,f)
        for gap in ("missing_hour","low_domain"):
            v=take(out/f"edges/{gap}/summary.json")
            check(v["valid_s"]==3600 and v["E_cool_kWh"] is None and v["known_cool_kWh"]>0,gap)
        for s in ("fixed","capacity"):
            jp=joint[s]
            check(jp["JP72"]["full_replay_match"] and jp["JP72"]["windows"]==288,"72 h")
            check(sum(jp[k]["batch_state_matches"] for k in ("artifact","mixed","weather_gap"))==206,"206")
            check(jp["weather_gap"]["comparable_s"]==28800 and jp["cold_JP72"]["full_kWh"] is None,s)
            cases=rows(out/f"sensitivity/{s}/cases.csv")
            check(len(cases)==19 and all(float(v["valid_h"])==8760 for v in cases),"sensitivity")
            for g in ("A","B","C"):
                v=take(out/g/s/"summary.json")
                check(v["complete"] and v["valid_s"]==31536000 and v["IT_kWh"]==3942000,(g,s))
                check(math.isclose(v["E_cool_kWh"], v["E_DX_kWh"]+v["E_FC_kWh"],abs_tol=1e-6),(g,s))
                if d=="01":
                    year.append(dict(group=g,strategy=s,kWh=v["E_cool_kWh"],switches=v["switches"]))
                for mode,n in (("daily",364),("monthly",11)):
                    z=take(out/g/"restarts"/s/mode/"comparison.json")
                    check(z["ok"] and z["restarts"]==n,(g,s,mode))
                    if g!="A":
                        check(z["matched"]==35040 and z["max_abs"]==0,(g,s,mode))
                if g!="A":
                    a=take(out/g/(s+"_audit.json"))
                    check(a["ok"] and a["counts"]["steps"]==6307200 and not a["failed_comparisons"],(d,g,s))
    return dict(version="cooling21/2.1.0",formal=False,program_pass=True,annual_scenario_pass=True,
                device_points=0,site_validation="not_run",matrix=status,annual=year,
                rebuild_file_matches=[242,242],physical_cases=18,switch_cases=17,interface_cases=16,
                verified_annual_steps=25228800,seasonal_steps=311040,upstream_preserved=True)

if __name__=="__main__":
    result=verify()
    if sys.argv[1:]==["--save"]:
        with (root/"acceptance.json").open("x",encoding="utf8") as f:
            json.dump(result,f,indent=2,ensure_ascii=False,allow_nan=False)
    else:
        check(result==take("acceptance.json"),"acceptance summary")
        manifest=(root/"SHA256SUMS.txt").read_text(encoding="utf8").splitlines()
        for line in manifest:
            h,p=line.split("  ",1)
            check(digest(root/p)==h,p)
        print("Matched SHA-256 entries:",len(manifest))
    print(json.dumps(result,ensure_ascii=False))
