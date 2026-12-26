"""Plan-scoped identity audit. Canonical disjoint runs avoid expanding large ranges."""
import re

def _fail(location, issue):
    raise ValueError(f'identity group={location[0]} side={location[1]} row={location[2]} reason={issue}')

def _card_number(s, location):
    if type(s) is int and s>0:return s
    if isinstance(s,str) and re.fullmatch('[0-9]+',s.strip()):
        try:
            n=int(s)
            if n>0:return n
        except ValueError:pass
    _fail(location,'invalid_positive_card_count')

def _ranges(text, location):
    if not isinstance(text,str):_fail(location,'card_ids_not_text')
    ranges=[]
    for term in text.split(','):
        match=re.fullmatch(r'([0-9]+)(?:\s*-\s*([0-9]+))?',term.strip())
        if not match:_fail(location,'invalid_card_ids')
        try:a,b=int(match[1]),int(match[2] or match[1])
        except ValueError:_fail(location,'invalid_card_ids')
        if a>b:_fail(location,'reversed_card_range')
        ranges.append((a,b))
    runs=[]
    for a,b in sorted(ranges):
        if runs and a<=runs[-1][1]:_fail(location,'duplicate_or_overlapping_ids')
        if runs and a==runs[-1][1]+1:runs[-1]=(runs[-1][0],b)
        else:runs.append((a,b))
    return tuple(runs)

def audit_identity(pred,actual,key):
    """Rows are indexed in original order, starting at 1 within the chosen group."""
    count=card_set=prediction_count=None
    level=2
    detail={}
    for side,records in (('prediction',pred),('observation',actual)):
        numbered=counted=0
        for index,row in enumerate(records,1):
            loc=key,side,index
            raw=row.get('cards')
            n=None if raw is None or raw=='' else _card_number(raw,loc)
            text=row.get('card_ids')
            if text is not None and text!='':
                ids=_ranges(text,loc)
                size=sum(b-a+1 for a,b in ids)
                if n is not None and n!=size:_fail(loc,'count_vs_ids')
                n=size
                if card_set is not None and ids!=card_set:
                    _fail(loc,'card_ids_conflict' if count==n else 'card_count_conflict')
                card_set=ids
                numbered+=1
            elif n is not None:level=min(1,level)
            else:level=0
            if n is not None:
                if count is not None and n!=count:_fail(loc,'card_count_conflict')
                count=n;counted+=1
                if side=='prediction':prediction_count=n
        detail['identity_'+side+'_rows']=len(records)
        detail['identity_'+side+'_ids']=numbered
        detail['identity_'+side+'_count_only']=counted-numbered
        detail['identity_'+side+'_missing']=len(records)-counted
    return dict(identity=('unverified','count_only','verified')[level],**detail),prediction_count
