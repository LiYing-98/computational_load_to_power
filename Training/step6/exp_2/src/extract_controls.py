"""A second extraction from pinned sources used for comparison and verification only."""
import csv,hashlib,sys
from pathlib import Path
home=Path(__file__).resolve().parents[1]
def load(path):
    with path.open(encoding='utf-8-sig',newline='')as f:return list(csv.DictReader(f))
ref={r['path']:r['sha256']for r in load(home/'audit/pins.csv')}
for name,file,cols,choose in [
 ('psu_cases','Training/step6/exp_1/results/psu.csv','case count_12 count_54 other_dc_W input_W out_of_range',lambda r:True),
 ('g_table','Training/step4/revision/registry/parameters.csv','registry_id model_id tier gpu cards business value n_groups run_ids',
    lambda r:r['model_id']=='F'and r['tier']=='B1'and r['gpu']=='H100'),
 ('c_table','Training/step5/revision/registry/applicability.csv','params_id model business value support_jobs platform cpu_scope',
    lambda r:r['model']=='C1'),
 ('rail_input','Training/step6/exp_1/revision/config/source_points.csv','source rail_V declared_dc_W observed_dc_W eff_pct rated_W',lambda r:True)]:
    p=Path(sys.argv[1])/file
    assert hashlib.sha256(p.read_bytes()).hexdigest()==ref[file]
    data=[r for r in load(p) if choose(r)]
    with (home/'audit'/(name+'.csv')).open('x',encoding='utf-8-sig',newline='')as f:
        w=csv.DictWriter(f,cols.split(),extrasaction='ignore',lineterminator='\n');w.writeheader();w.writerows(data)
    print(name,len(data))
