"""A single strict UTF-8 JSON document on stdin, a single result on stdout."""
import sys
from core import need,parse,output,trial,label
from plan import profile,bias,meter,envelope
from schedule import schedule

def respond(blob):
    synthetic=False
    try:
        x=parse(blob.decode('utf-8-sig'))
        need(type(x)is dict,'请求须为对象')
        op=x.get('op');synthetic=x.get('synthetic')is True
        if op in ('trial','label'):
            need(synthetic,'试题分支须主动标明 synthetic=true')
            if op=='trial':r=trial(x)
            else:r=label({k:v for k,v in x.items()if k not in ('op','synthetic')})
        else:
            need(op=='plan'and 'synthetic'not in x,'需要 plan 或显式合成请求')
            choices={'profile':profile,'schedule':schedule,'bias':bias,'meter':meter,'envelope':envelope}
            kind=x.get('kind','profile');need(kind in choices,'未识别规划用途')
            r=choices[kind](x)
            r.update(kind=kind,measured_W=None,validated_W=None,validated_kWh=None,
                     approved_parameter=None,normal_completion=None)
    except (ValueError,KeyError,OverflowError,TypeError,RecursionError,ArithmeticError)as e:
        r=dict(status='reject',reason=str(e)if isinstance(e,ValueError)and str(e) else '字段、数值、时间或结构不适用')
    except OSError:
        r=dict(status='reject',reason='本地参数或数据文件不全，须核对交付清单')
    r.update(synthetic=synthetic,approved=False,verified=False)
    return r

if __name__=='__main__':
    if sys.argv[1:]!=['-']:raise SystemExit('Usage: python -B run.py -')
    sys.stdout.buffer.write((output(respond(sys.stdin.buffer.read()))+'\n').encode('utf-8','backslashreplace'))
