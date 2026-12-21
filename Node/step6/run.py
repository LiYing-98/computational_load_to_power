"""Run one request or publish a validated batch via an atomic rename."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'src'))
from engine6 import parse_and_solve


def rows(source):
    for line in source:
        yield json.dumps(parse_and_solve(line),ensure_ascii=False,allow_nan=False,separators=(',',':'))


def main():
    cli=argparse.ArgumentParser(description='Step6 node arithmetic')
    tasks=cli.add_subparsers(dest='task',required=True)
    one=tasks.add_parser('single')
    group=one.add_mutually_exclusive_group(required=True)
    group.add_argument('--json')
    group.add_argument('--input',type=Path)
    batch=tasks.add_parser('batch')
    batch.add_argument('--input',type=Path,required=True)
    batch.add_argument('--output',type=Path,required=True)
    args=cli.parse_args()
    if args.task=='single':
        s=args.input.read_text('utf-8-sig') if args.input else args.json
        print(next(rows([s])))
        return
    dest=args.output.resolve()
    if not dest.is_relative_to(ROOT) or dest.suffix.lower()!='.jsonl' or dest==args.input.resolve():
        cli.error('输出需在 Node/step6 下，使用独立的 .jsonl 文件')
    dest.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        generated=Path(tmp)/'rows.jsonl'
        n=0
        with args.input.open(encoding='utf-8-sig') as source, generated.open('w',encoding='utf8',newline='\n') as out:
            for n,line in enumerate(rows(source),1):
                out.write(line+'\n')
        if not n:
            cli.error('输入为空')
        os.replace(generated,dest)
    print('rows',n)


if __name__=='__main__':
    main()
