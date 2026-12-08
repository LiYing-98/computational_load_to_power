"""Run this phase with the registered numerical environment."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
STAGES={
    "data":[("prepare_pairs.py",)],
    "curves":[("observed_curves.py",)],
    "model":[("train_ratio.py","--stage","freeze"),("train_ratio.py","--stage","development"),
             ("train_ratio.py","--stage","confirmatory"),("ratio_examples.py",)],
    "evaluation":[("paired_contrasts.py",),("prediction_shapes.py",)],
    "views":[("create_views.py","data"),("create_views.py","predictions"),("study_notebook.py",)],
    "verify":[("verify.py",)],
}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=[*STAGES,"all"],nargs="?",default="verify")
    choice=parser.parse_args().stage
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf-8",
             MPLCONFIGDIR=str(ROOT/".runtime/mpl"))
    phases=STAGES.values() if choice=="all" else [STAGES[choice]]
    for phase in phases:
        for file,*args in phase:
            subprocess.run([sys.executable,"-B",str(ROOT/"scripts"/file),*args],cwd=ROOT,env=env,check=True)


if __name__=="__main__":
    main()
