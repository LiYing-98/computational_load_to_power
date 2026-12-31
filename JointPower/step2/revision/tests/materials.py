from runner import *
import ast,re,csv,io,html
def inventory():
    res={}
    for p in [*K.rglob('*'),*O.glob('contracts/*'),O/'reports/issues.md',O/'README.md',O/'acceptance_matrix.csv',O/'tests/matrix.py']:
        if not p.is_file():continue
        s=p.read_text('utf-8-sig')
        if p.suffix=='.json':
            v=json.loads(s);outline=[len(v),list(v)[:16] if type(v)==dict else 'records']
        elif p.suffix=='.csv':
            data=list(csv.reader(io.StringIO(s)));outline=[len(data),data[0]]
        elif p.suffix=='.py':outline=[v.name for v in ast.walk(ast.parse(s)) if isinstance(v,(ast.ClassDef,ast.FunctionDef))]
        elif p.suffix=='.html':outline=[html.unescape(re.sub('<[^>]*>','',v)) for v in re.findall(r'<h[1-4][^>]*>(.*?)</h[1-4]>',s,flags=re.S)]
        elif p.suffix=='.md':outline=[v for v in s.splitlines() if v.startswith('#')]
        else:outline=len(s.splitlines())
        res[p.relative_to(O).as_posix()]=dict(sha256=sha(p),chars=len(s),outline=outline)
        if p.suffix=='.html':print(outline[:25])
    save(A/'materials.json',res)
if __name__=='__main__':inventory()
