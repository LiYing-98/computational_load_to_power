"""Cross-check without any primary pipeline imports. --write creates receipts once, default rechecks."""
from verify_base import controls,dc_table,emit,sys
from verify_evidence import sources,contrasts,components
from verify_capacity import cross,physics
from verify_plan import plans
from verify_extra import alignment,perturb,provenance
if __name__=='__main__':
    if not __debug__:raise SystemExit('Use Python without -O')
    f=dc_table();w=controls(f)
    sources();contrasts();b=components(f)
    cut=cross(w,b);physics(w)
    plans(f,b,w,cut);alignment();perturb(w);provenance()
    emit('--write'in sys.argv[1:])
