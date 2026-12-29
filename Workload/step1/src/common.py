"""I/O limited to the selected snapshot and the Step1 tree."""
import csv
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path

def read_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"), parse_float=D)

def load(p):
    with Path(p).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def save(path, rows, fields=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    it = iter(rows)
    first = next(it, None)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields or list(first), lineterminator="\n")
        w.writeheader()
        if first is not None:
            w.writerow(first)
            w.writerows(it)

def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str, allow_nan=False)+"\n", encoding="utf-8")

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1<<20), b''):
            h.update(block)
    return h.hexdigest()

def source_summary(bundle, out):
    rows=[]
    for p in sorted(bundle.rglob('*')):
        if not p.is_file():
            continue
        name=p.relative_to(bundle).as_posix()
        top=name.split('/')[0]
        use={"case_50mw":"网站结果摘录或离线派生，验收对照","context":"接口草案与合成结构样例",
             "checking":"独立验收限定","evidence":"LFS 指针，缺实体","inputs":"来源声明或基准输入"}.get(top,"协议或校验清单")
        period=unit=n=m=''
        if p.suffix=='.csv':
            with p.open(encoding='utf-8-sig',newline='') as f:
                it=csv.reader(f)
                cols=next(it)
                n=sum(1 for row in it)
                m=len(cols)
        if p.suffix=='.json':
            obj=read_json(p)
            m=len(obj)
            n=1
        if top=='case_50mw':
            period='2025 +08:00'
            unit='台时、等效请求、台、小时等，详见 fields.md'
            if p.name=='config.json':
                use='E159-web-3 指定运行输入'
        if top=='inputs':
            if p.name=='seren_jobs.csv':
                period='2023-03-06 至 08-14 前提交，含运行尾段'
                unit='作业、台、卡、秒、卡秒、台时'
                use='筛选后历史观测'
            if p.name=='burst_weeks.csv':
                period='相对日5至53'
                unit='会话提交次数/小时'
                use='历史汇总'
            if p.name=='seren_hour_counts.csv':
                period='23周'
                unit='次/星期小时'
                use='频次独立比对'
            if p.name=='glm53_performance.json':
                unit='等效次、秒，6档配对测试'
            if p.name=='bloom_summary.json':
                unit='分钟、秒'
        if top=='context' and '/business/' in name:
            meta=read_json(p.parent/'manifest.json')
            period=meta['start']+' ~ '+meta['end']
            unit='秒、台、张、实例、无量纲比例，见接口字典'
        rows.append(dict(file=name,bytes=p.stat().st_size,sha256=sha(p),rows=n,columns_or_json_keys=m,period=period,unit=unit,use=use))
    save(out/'audit/input_inventory.csv',rows)
