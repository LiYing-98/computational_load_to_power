from common5 import *
import mistune
md=mistune.create_markdown(plugins=['table'],escape=True)
for k in ('report','decision','revision/report'):
 text=(R/(k+'.md')).read_text('utf-8');parts=text.split('\n---\n')
 sections='\n'.join('<article>'+md(p.strip())+'</article>'for p in parts)
 title=text.splitlines()[0].strip('# ')
 save(k+'.html','''<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'''+title+'''</title>
<style>
*{box-sizing:border-box}body{background:#ebf1f4;margin:0;font-family:"Microsoft YaHei","Noto Sans CJK SC",sans-serif;color:#19344c;overflow-wrap:anywhere}article{margin:22px auto;background:white;max-width:935px;padding:3.8%;line-height:1.8;border-top:4px solid #117a76}h1,h2,h3{line-height:1.36;letter-spacing:.01em}h1,h2{color:#103854}h3,strong{color:#116968}h3{font-size:1.14em}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:90%;line-height:1.46}td,th{border-bottom:1px solid #dce5e8;text-align:left;padding:.49em}th{background:#153b55;color:#fff;font-weight:600}tbody tr:nth-of-type(even){background:#eff6f6}a{color:#086564;text-decoration:underline;text-underline-offset:3px}img{width:100%;height:auto;display:block}article a:hover{color:#b54f28}ul{padding-left:1.3em}li{margin:.5em 0}
@media print{body{background:white}article{break-after:page;border:0;margin:0;padding:0}article:last-child{break-after:auto}}
</style><body>'''+sections+'</body></html>')
 print(k,len(parts),mistune.__version__)
