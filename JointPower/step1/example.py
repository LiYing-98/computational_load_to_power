"""A single mixed day through exactly the same API as the batch."""
from pathlib import Path
from study import run,STEP
import argparse, datetime
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--data',type=Path,required=True)
    p.add_argument('--out',type=Path,default=STEP/'audit'/datetime.datetime.now().strftime('example_%Y%m%d_%H%M%S_%f'))
    p.add_argument('--case',default='E3')
    args=p.parse_args()
    t,r=run(args.root,args.data,args.out,[args.case])
    print(t['daily'][0])
    print(args.out.resolve())
