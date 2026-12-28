"""Step7 portable entry point. A single input document, optional calendar export."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
from core import BASE, Q, need, output, parse, table
from flow import duration, Series
from ledger import series
from gpu_limits import check_gpu_tables
from plan import fixed, warning
import legacy

PROGRAM_VERSION = 'Step7/revision-1'

def version():
    path=BASE/'parameters'
    info=json.loads((path/'version.json').read_text(encoding='utf-8-sig'))
    for name in ('frozen','lora','profiles','rails','registry','scale_windows','templates'):
        file=name+'.csv'
        need(hashlib.sha256((path/file).read_bytes()).hexdigest()==info['tables'][file],
             '请核对参数版本 '+file)
    return info['version']

def annotate(r,x):
    for row in r.get('candidate_profiles',[]):
        row['history_warnings']=warning(fixed(row['configuration'])[0])
    if r.get('history') and (x.get('scenario') or {}).get('model')=='M3':
        for row in r['history']:
            delta=[Q(x['scenario']['B_W'])-Q(item['Cp_W']) for item in table('scale_windows.csv')
                   if item['scale']==row['scale']]
            row['min_Rp_W']=min(delta)
            row['negative_Rp_windows']=sum(v<0 for v in delta)
            row['warning_codes']=['B_BELOW_CPU_PROXY'] if row['negative_Rp_windows'] else []
    return r

def respond(blob,out=None,case='case'):
    try:
        x=parse(blob.decode('utf-8-sig'))
        need(type(x) is dict,'请求须为对象')
        op=x.get('op')
        ver=version()
        need(out is None or op=='series','仅 series 支持导出')
        if op=='series':
            check_gpu_tables()
            r=series(Series(x),out,case)
        elif op=='duration':r=duration(x)
        elif op in ('plan','trial','label'):return annotate(legacy.respond(blob),x)
        else:raise ValueError('需要 duration、series 或原有规划请求')
        r.update(approved=False,verified=False,parameter_version=ver,program_version=PROGRAM_VERSION)
        return r
    except (ValueError,TypeError,ArithmeticError,KeyError,RecursionError,IndexError,OSError) as exc:
        msg=str(exc) if isinstance(exc,ValueError) and str(exc) else '字段、数值、时间或结构不适用'
        if isinstance(exc,OSError):msg='请核对本地参数和导出路径，须使用全新目录'
        flags=['HARDWARE_CONFLICT'] if msg.startswith('HARDWARE_CONFLICT') else []
        if msg.startswith('GPU_DATA_INVALID'):flags.append('GPU_DATA_INVALID')
        return dict(status='reject',reason=msg,synthetic=False,approved=False,verified=False,
                    summary={},warning_codes=flags)

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('stdin',choices=['-'])
    cli.add_argument('--out',type=Path)
    cli.add_argument('--case-id',default='case')
    args=cli.parse_args()
    reply=respond(sys.stdin.buffer.read(),args.out,args.case_id)
    sys.stdout.buffer.write((output(reply)+'\n').encode('utf-8','backslashreplace'))
