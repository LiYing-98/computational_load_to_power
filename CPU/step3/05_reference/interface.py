"""Read-only, fail-closed reference retrieval. There is no predictor in this release."""
from pathlib import Path
import csv
def describe(reference_id):
    with (Path(__file__).with_name('cpu_amplitude_reference.csv')).open(encoding='utf-8-sig',newline='') as fh:
        for row in csv.DictReader(fh):
            if row['reference_id']==reference_id:
                return {'status':'descriptive_only','reference':row,'prediction_W':None}
    return {'status':'unsupported','prediction_W':None}
def predict(cpu_sku=None,service_state=None,**unused):
    return {'status':'calibration_required' if service_state in ('online_active','offline_active') else 'unsupported',
            'prediction_W':None,'engineering_approval':False}
