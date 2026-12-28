"""Independent controls on the pinned scope. No imports from the program or official checkers."""
from pathlib import Path
import json, hashlib, csv, argparse
from decimal import Decimal as D,getcontext,ROUND_FLOOR
from collections import defaultdict,Counter
getcontext().prec=65
R=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def check(x,msg):
    if not x:raise ValueError(msg)
def save(dest,name,items):
    with (dest/name).open('x',encoding='utf-8-sig',newline='')as f:
        w=csv.DictWriter(f,fieldnames=list(items[0]),lineterminator='\n')
        w.writeheader();w.writerows(items)
def floor2(q):return None if q<0 else q.quantize(D('0.01'),rounding=ROUND_FLOOR)
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--base',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();b=a.base.resolve();dest=a.out.resolve()
    check(not dest.is_relative_to(b.parent) and not dest.is_relative_to(R),'fresh directory away from inputs')
    dest.mkdir(parents=True)
    saved={}
    for k in ('frozen','scale_windows','registry','rails'):
        rel='results/'+k+'.csv'
        check((b/rel).read_bytes()==(R/rel).read_bytes(),rel)
        saved[k]=sha(b/rel)
    # Historical requests are hashed as bytes, including malformed documents.
    fixtures=rows(b/'examples/index.csv')
    history={x['case_id']:x for x in fixtures}
    check(len(history)==len(fixtures)==145,'145 requests')
    status={}
    for phase in ['before','after']:
        log=R/'tests'/phase
        expected=b if phase=='before' else R
        meta=json.loads((log/'summary.json').read_bytes())
        check(meta['program']=={'prototype/'+f.name:sha(f) for f in (expected/'prototype').glob('*.py')},phase)
        check(all(sha(log/n)==h for n,h in meta['receipts'].items()),'receipt')
        replay=rows(log/'replay145.csv')
        check(len(replay)==len({q['case_id'] for q in replay})==145,'no duplicate ids')
        for q in replay:
            row=history[q['case_id']]
            for field in ['request','response']:
                link=b/row[field].replace('/aux.json','/aux_case.json')
                check(sha(link)==row[field+'_sha256'],row['case_id'])
            check(row['request_sha256']==q['request_sha256'] and q['status']=='same' and not q['error']
                  and row['response_sha256']==q['old_sha256']==q['new_sha256'],q['case_id'])
        status[phase]=dict(Counter(q['status'] for q in replay))
    # Verify only the original 216 pathway records. No fitting or extra parameter search.
    axes=defaultdict(list);windows=defaultdict(list)
    for r in rows(b/'results/rails.csv'):
        family='HPE' if r['source']=='H665' else 'Delta'
        axes[family,r['rail_V']].append((D(r['observed_dc_W'] or r['declared_dc_W']),D(r['eff_pct'])/100))
    def ac(family,line,power):
        pts=sorted(axes[family,line])
        check(len(pts)==4 and power<=3000,'outside declared support')
        for (x,y),(u,v) in zip(pts,pts[1:]):
            if x<=power<=u:
                return power*(u-x)/(y*(u-power)+v*(power-x))
        raise ArithmeticError('outside measured points')
    for row in rows(b/'results/scale_windows.csv'):
        windows[row['scale']].append((D(row['G_W']),D(row['Cp_W'])))
    totals=defaultdict(list);err=D(0);seen=set()
    for row in rows(b/'results/pathways.csv'):
        scale=row['scale'];family=row['family'];u=D(row['U_W']);reserve=D(row['reserve_W'])
        key=(scale,family,u,reserve);check(key not in seen,'duplicate');seen.add(key)
        vals=[ac(family,'12',c+u)+2*ac(family,'54',g/2) for g,c in windows[scale]]
        check(len(vals)==int(row['supported'])==int(row['windows']) and int(row['skipped'])==0,key)
        peak=max(vals);over=sum(v+reserve>3000 for v in vals)
        err=max(err,abs(peak-D(row['peak_W'])))
        check(over==int(row['over']) and int(30000//(peak+reserve))==int(row['max_jobs']),key)
        totals[scale,reserve].append(peak+reserve)
    check(len(seen)==216 and err<D('1e-18'),'archived peak changed')
    recalc=[]
    for row in rows(b/'results/grid_summary.csv'):
        scale=row['scale'];h=D(row['reserve_W']);n=int(row['hosts'])
        margins=[30000-n*v for v in totals[scale,h]]
        passed=sum(q>=0 for q in margins)
        check(len(margins)==int(row['scenarios'])==18 and passed==int(row['permitted']),'pass count')
        check(abs(min(margins)-D(row['min_batch_margin_W']))<D('1e-18') and
              abs(max(margins)-D(row['max_batch_margin_W']))<D('1e-18'),'margin')
        recalc.append(dict(scale=scale,reserve_W=h,hosts=n,points=len(margins),permitted=passed,
                       min_margin_W=min(margins),max_margin_W=max(margins)))
    check(len(recalc)==len({(r['scale'],r['reserve_W'],r['hosts'])for r in recalc})==36,'grid')
    save(dest,'grid.csv',recalc)
    allow=rows(b/'results/allowance.csv')
    for row in allow:
        items=windows[row['scale']]
        limit=30000/D(row['hosts'])-D(row['reserve_W'])
        for col,peak in [('B',max(g for g,c in items)),('Rp',max(g+c for g,c in items))]:
            val=row[col+'_fill_W']
            check(abs(limit-peak-D(row[col+'_cap_W']))<D('1e-18'),'absolute bound')
            check((D(val) if val else None)==floor2(limit-peak),'returnable bound')
    check(len(allow)==36,'limits')
    # Labels are compared field by field. Spreadsheet row numbers include the header.
    prev=rows(b/'results/labels.csv');now=rows(R/'results/labels.csv');changed=[]
    check(len(now)==len(prev)==len({(i['source_id'],i['observation']) for i in now})==112,'keys')
    for ix,(old,new) in enumerate(zip(prev,now),2):
        keys=[k for k in old if old[k]!=new[k]]
        check(keys==(['quality'] if old['source_id']=='VIN' else []) and new['eligible_label']=='false',ix)
        if keys:changed.append(ix)
    check(len(changed)==7,'label changes')
    counts=Counter(i['source_id'] for i in now);check(counts['NR312']==46,'label support')
    evidence=dict(status='PASS',inherited_sha256=saved,byte_replay=status,label_rows_by_source=counts,
                   eligible_labels=0,updated_quality_rows=changed,archived_pathways=len(seen),max_abs_peak_error_W=str(err),
                   grid_rows=len(recalc),allowance_rows=len(allow),archived_domain='HPE/Delta, 1+2, 230 V, unshifted, 9 supplied U per family')
    (dest/'recheck.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
    print('ARCHIVE_RECHECK',len(seen),len(recalc),len(allow),err)
if __name__=='__main__':main()
