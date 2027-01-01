"""Quick restoration control, separate from full local and summary judge invocations."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from cmd111 import check_cmd
if __name__=='__main__':
    check_cmd()
    print('primary CMD verified')
