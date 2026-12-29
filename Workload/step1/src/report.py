"""Publish the review text for the specified Step1-v1.0 input snapshot only."""
from decimal import Decimal as D
from pathlib import Path
import re
from PIL import Image
from .common import load,save,sha

def table(cols,records):
    return '\n'.join('| '+' | '.join(map(str,row))+' |' for row in [cols,['---']*len(cols),*records])

def publish(b,root):
    a=root/'audit'
    p=root/'results/proposed'
    d=root/'reports'
    s=(root/'src/report_text.md').read_text(encoding='utf8')
    def part(key,value):
        nonlocal s
        assert s.count('@@'+key+'@@')==1,key
        s=s.replace('@@'+key+'@@',value)
    def pct(val):
        return f'{D(val):.4%}'
    def n(val):
        return f'{D(val):,.6f}' if val and D(val) else ('0' if val else '—')
    g=load(root/'results/training/history/by_gpu.csv')
    part('GPU',table(['单项卡数','作业数','作业占比','GPU 卡时','卡时占比','运行中位秒数'],[
        [r['gpu_num'],r['jobs'],pct(r['job_share']),f"{D(r['gpu_h']):,.2f}",pct(r['gpu_share']),f"{D(r['duration_s_median']):,.0f}"]
        for r in g if int(r['gpu_num']) in (40,48,56,64,128,256,512,768,1024)]))
    part('WEEKS',table(['起始相对日','周会话量','峰值','零小时','小时均值','峰均比'],[
        [r['start_day'],r['total'],r['peak'],r['zeros'],f"{D(r['mean']):.2f}",f"{D(r['peak_mean']):.3f}"]
        for r in load(p/'source_weeks.csv')]))
    title={'web':'网站平衡规则','global_b20_n1':'全局 β20%','weekly_b00_n1':'逐周 β0%','weekly_b20_n1':'逐周 β20%','weekly_b90_n1':'逐周 β90%','weekly_b20_n8':'逐周 β20% ×8'}
    part('DIST',table(['路径','序列','年均','最小','最大','零小时','正且低于 10%','100% 小时','中位数','P95'],[
        [title[r['scenario']],'在线需求' if r['series']=='online' else '综合执行',*[pct(r[k]) for k in ('mean','minimum','maximum')],
        r['zero_h'],r['low_h'],r['full_h'],pct(r['p50']),pct(r['p95'])] for r in load(p/'distributions.csv')
        if r['series']=='total' or r['scenario'] in ('web','weekly_b00_n1')]))
    part('Q',table(['方案','批量到达','完成','超期','年末','积压小时','期末积压最大值','平均等待 h','最长 h'],[
        [title[r['scenario']],*[n(r[k]) for k in ('batch_arrivals','batch','expired','end')],r['backlog_h'],
         n(r['max_queue']),n(r['mean_wait_h']),r['max_wait_h'] or '—'] for r in load(p/'summary.csv')]))
    t=load(a/'validation_summary.csv')
    part('CHECK',table(['验收文件','通过','失败','证据不足','计数'],[
        ['['+r['file']+'](../audit/'+r['file']+')',r['passed'],r['failed'],r['insufficient'],r['total']] for r in t]+[
        ['合计',*[sum(int(r[k]) for r in t) for k in ('passed','failed','insufficient','total')]]]))
    part('REPEAT',str(len(load(a/'repeatability.csv'))))
    part('ACCEPT',table(['数值核验','绝对误差','限值','单位','最大差异小时索引'],[
        [r['item'],format(D(r['absolute_error']),'.7g'),r['limit'],r['unit'],r['comparison_at'] or '—']
        for r in load(a/'acceptance.csv') if r['item'].startswith(('逐时 ','训练小时加总','训练剩余工作量','训练执行构成','训练设备总量','online_annual','batch_annual','batch_served','batch_completed','年度期末'))]))
    assert '@@' not in s
    for f in ['history','sampling','interface']:
        assert (d/(f+'.md')).is_file()
    for path in re.findall(r'\]\(([^)]+)\)',s):
        if not (d/path).exists():
            raise FileNotFoundError(path)
    images=sorted((root/'figures').rglob('*.png'))
    grid=Image.new('RGB',(1600,400*((len(images)+1)//2)),'white')
    for j,f in enumerate(images):
        with Image.open(f) as im:
            im.thumbnail((800,400))
            grid.paste(im,(j%2*800,j//2*400))
    grid.save(a/'visual_check.png')
    (d/'final_research_report.md').write_text(s,encoding='utf8',newline='\n')
    paths=sorted(f for z in ('results','figures','reports','src','tests','configs') for f in (root/z).rglob('*') if f.is_file())
    paths += [root/'run_all.py',root/'README.md']
    save(a/'delivery.csv',(dict(file=f.relative_to(root).as_posix(),bytes=f.stat().st_size,sha256=sha(f)) for f in paths))
