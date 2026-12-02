"""Stage runner. Run with the canonical numerical environment, python -B."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
JOBS={
    "prepare":[("sources.py",),("prepare.py",),("deployment_recipes.py",)],
    "coverage":[("coverage.py",)],
    "curves":[("curves.py","--stage","tables")],
    "model":[("modeling.py","--stage","freeze"),("modeling.py","--stage","development"),("modeling.py","--stage","confirmatory")],
    "views":[("curves.py","--stage","views"),("curve_sheet.py",),("run_ledger.py",),("model_report.py",),
             ("coverage_views.py",),("notebook_b.py",)],
    "verify":[("verify.py",)],
}
def main():
    p=argparse.ArgumentParser()
    p.add_argument("stage",choices=[*JOBS,"render-html","all"],default="verify",nargs="?")
    stage=p.parse_args().stage
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8",MPLCONFIGDIR=str(ROOT/".runtime/mpl"))
    stages=[stage] if stage!="all" else ["prepare","coverage","curves","model","views","render-html","verify"]
    for phase in stages:
        if phase=="render-html":
            subprocess.run([os.environ.get("STEP8_EXP_NODE","node"),str(ROOT/"scripts/preview_html.cjs")],cwd=ROOT,env=env,check=True)
            continue
        for file,*args in JOBS[phase]:
            subprocess.run([sys.executable,"-B",str(ROOT/"scripts"/file),*args],cwd=ROOT,env=env,check=True)

if __name__=="__main__":
    main()

