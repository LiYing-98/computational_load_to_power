"""Create a first SHA-256 release manifest. Never invoked by review.py or rebuild.py."""
import csv,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import review
if __name__=='__main__':
    if not __debug__:raise RuntimeError('do not use -O')
    items=review.inventory()
    print(review.publication())
    dest=review.D/'manifest.csv'
    with dest.open('x',encoding='utf-8-sig',newline='')as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(['path','bytes','sha256'])
        for name,p in sorted(items.items()):w.writerow([name,p.stat().st_size,review.sha(p)])
    print('Declared files excluding manifest itself',len(items))
