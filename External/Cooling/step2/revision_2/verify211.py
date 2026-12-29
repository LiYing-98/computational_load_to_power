"""Verify a clean extracted review bundle with Python 3.12 standard library."""
from pathlib import Path
import os,sys,json,hashlib,csv,gzip,re
here=Path(__file__).resolve().parent
def check(ok,reason):
    if not ok:raise ValueError(reason)
def read(p):
    return json.loads((here/p).read_text(encoding="utf-8-sig"))
def fp(p,logical=False):
    if not p.resolve().is_relative_to(here):raise ValueError(p)
    with (gzip.open if logical and p.suffix==".gz" else open)(p,"rb")as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def main():
    manifest=(here/"SHA256SUMS.txt").read_text("utf8").splitlines()
    digests={}
    for line in manifest:
        h,k=line.split("  ",1)
        check(k not in digests and fp(here/k)==h,k)
        digests[k]=h
    for k in ("report.pdf","report.md","handoff/API.md","验收矩阵.csv","acceptance.md","src/cooling21.py","rerun.py"):
        check(k in digests,k)
    for p in [*here.glob("*.md"),*(here/"handoff").glob("*.md"),*(here/"reports").glob("*.md")]:
        for dest in re.findall(r"\]\(([^)]+)\)",p.read_text("utf8")):
            if not dest.startswith(("https:","http:","#")):
                check((p.parent/dest).exists(),(p,dest))
    check(read("preservation.json")["matched"] and read("preservation.json")["before"]==read("preservation.json")["after"],"protection")
    check(not read("runs/01/version.json")["different"],"version")
    check(read("runs/02/api_sample.json")["source_sha256"]==fp(here/"handoff/API.md"),"handoff sample")
    with (here/"验收矩阵.csv").open(encoding="utf-8-sig",newline="")as f:matrix=list(csv.DictReader(f))
    check(len(matrix)==len({row["编号"]for row in matrix})==24,"matrix")
    for row in matrix:
        check((here/row["证据相对路径"]).exists(),row["编号"])
        check(row["状态"]==("待上游" if row["编号"]=="J03" else "通过"),row["编号"])
    first=read("runs/02/tables_sha256.json")
    check(first==read("runs/03/tables_sha256.json") and len(first)==286,"repeat")
    for label in ["02","03"]:
        run=here/"runs"/label
        for file,h in first.items():check(fp(run/file,True)==h,file)
        for file,h in read(run/"environment.json")["source"].items():check(fp(here/file)==h,file)
        for f in ("edges/summary.json","audit/summary.json","arithmetic/summary.json"):
            check(read(run/f)["ok"],f)
        check(read(run/"new/checks.json")["passed"]==36 and read(run/"old/checks.json")["passed"]==24,label)
        check(read(run/"year_compare.json")["matched"]==12 and read(run/"joint/summary.json")["passed"],label)
        summary=read(run/"summary.json")
        check(not summary["formal"] and summary["table_rows"]==175248 and summary["numeric_cells"]==5257308,label)
    for key in ("reentry","transient"):
        check(fp(here/f"runs/02/figures/{key}.png")==fp(here/f"runs/03/figures/{key}.png"),key)
    print("SHA256",len(manifest),"files. 286/286 data outputs matched. Matrix: 23 passed, J03 awaiting upstream inputs.")
if __name__=="__main__":main()
