"""Shared measured-evidence gate. --stage tests the input layer only, never grants overall acceptance."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from semantic import invalidate
def main():
    if sys.flags.optimize:raise ValueError('assertions disabled')
    from stage11 import gate
    verified=gate('--record' in sys.argv,'--stage' in sys.argv)
    if '--stage' in sys.argv:
        print(json.dumps(dict(status='PASS',scope='stage only',checked=verified['cases'])));return
    from final11 import finish
    finish(verified,'--record' in sys.argv)
if __name__=='__main__':
    try:main()
    except Exception as e:
        invalidate()
        print(json.dumps(dict(status='FAIL',reason=str(e).replace(str(Path(__file__).resolve().parents[1]),'NEW')),ensure_ascii=False),file=sys.stderr)
        raise
