"""Keep target and comparison files out of candidate processes."""
import sys,os
from pathlib import Path
def protect():
    def audit(event,args):
        if event!='open' or not args or not isinstance(args[0],(str,bytes,os.PathLike)):return
        path='/'+os.fsdecode(args[0]).replace(chr(92),'/').lower()
        if any(t in path for t in ('/task/check/','/task/checks/','/task13/check/','/task13/reference/','/revision_1_3/results/','/revision_1_3_1/results/','/task131/reference/','/task/reference/','/revision_1_2/results/',
            '/history_diff.csv','/paper_master_all_features','_expected.','/expectations.json','/replay/new/')):
            raise PermissionError('comparison material in candidate process: '+Path(path).name)
    sys.addaudithook(audit)
