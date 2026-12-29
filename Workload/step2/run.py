"""Workload Step2 CLI. Standalone program or import engine.driver.plan."""
import sys
sys.dont_write_bytecode=True
import argparse
from pathlib import Path
from engine.base import BUNDLE, output_path
from engine.driver import plan
from engine.delivery import export

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    sub=ap.add_subparsers(dest='cmd',required=True)
    p=sub.add_parser('run')
    p.add_argument('config',type=Path)
    p.add_argument('--bundle',type=Path,default=BUNDLE)
    p.add_argument('--out',help='results/<name> relative to step2')
    p.add_argument('--test-hours',type=int,help='short test only, requires purpose=verification_only')
    e=sub.add_parser('export')
    e.add_argument('scenario',help='existing results/<name> relative to step2')
    args=ap.parse_args()
    if args.cmd=='run':
        print(plan(args.config,args.bundle,args.out,test_hours=args.test_hours))
    else:
        dest=output_path(args.scenario)
        print(export(dest))
