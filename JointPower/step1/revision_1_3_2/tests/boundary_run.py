"""Boundary experiment. No expectations, historical predictions, or task/check imports."""
import argparse
from copy import deepcopy
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
from .guard import protect
protect()
from ..src import backend as jp
from ..src.schema import N, ROOT, read, save, digest, stamp, iso
from JointPower.step1.revision_1_2.src import backend as old

def sha(path):
    return sha256(path.read_bytes()).hexdigest()

def store(folder,name,src,*,model=jp,previous=None):
    x=read(src)
    if model is jp:x['config']['emit_host_power']=True
    item=dict(input_sha256=sha(src),model=model.RULES['joint'],process='resume_child' if previous is not None else 'issuer',
              checkpoint_from=previous,phase='validate')
    try:
        model.validate_config(x['config'],x['schedule'])
        if previous is not None:
            item['phase']='resume'
            p=folder/'checkpoints'/(previous+'.json')
            item['checkpoint_sha256']=sha(p)
            y=model.resume_simulation(read(p),**x)
        else:
            item['phase']='simulate'
            y=model.simulate_period(**x)
        if y['checkpoint'] is not None:
            save(folder/'checkpoints'/(name+'.json'),y['checkpoint'])
        item.update(status='accepted',result=y)
    except ValueError as err:
        item.update(status='rejected',error=str(err))
    save(folder/'observed'/(name+'.json'),item)

def extra(src,folder):
    """Emit all supplementary test inputs. No copies of historical results."""
    def test(k): return read(src/(k+'.json'))
    def write(k,x): save(folder/'inputs'/(k+'.json'),x)
    for k,changes in {
        'C08':{'override_job_cpu':True,'override_job_cpu_basis':'Synthetic host AC test for one job, prefer 200 W'},
        'C09':{'override_job_cpu':True},
        'C10':{},
        'C11':{'override_job_cpu_basis':'No explicit authorization'},
        'C12':{'override_job_cpu':True,'override_job_cpu_basis':'   '},
        'C13':{'override_job_cpu':'true','override_job_cpu_basis':'String is not a permission'},
    }.items():
        x=test('C01')
        host=x['config']['hosts']['0']
        host['power'].update(changes)
        if k=='C10': host['override']=True
        write(k,x)
    x=test('C02')
    x['config']['hosts']['0']['power'].update(borrow='extra')
    write('C14',x)
    x=test('C06')
    x['schedule']['jobs'][1]['template']='SD'
    write('C15',x)
    x=test('C02')
    x['config']['hosts']['0']['power'].update(B_W=350)
    write('C16',x)
    x=test('C04')
    x['config']['hosts']['0']['power'].update(B_W=350.2)
    write('C17',x)
    x=test('D01_full')
    x['schedule']['jobs'].append(deepcopy(x['schedule']['jobs'][0]))
    write('J17',x)
    x=test('D01_full')
    x['config']['bindings']['job/task'][0]['slots'][1][1]=0
    write('J18',x)
    x=test('D01_full')
    x['schedule']['jobs'][0]['slots'][0][1]=False
    write('J19',x)
    x=test('D01_full')
    x['config']['bindings']['unknown/ghost']=x['config']['bindings'].pop('job/task')
    write('J20',x)
    x=test('D01_full')
    x['schedule']['jobs'][0]['slots'][0][1]=-1
    write('J21',x)
    x=test('J05')
    x['config']['bindings']={}
    write('J22',x)
    x=test('J05')
    s=x['schedule']
    s['bare']=[dict(host_id='H1',slot=0,start=s['start'],end=s['end'])]
    write('J23',x)
    x=read(old.N/'cases/cross.json')
    x['config']['deployments']['G'].update(slot_weights={'i2':[.1,.2,.3,.4]},weight_source='test ordered physical W fractions')
    x['schedule']['loads'][0]['instances']['i2'].reverse()
    write('J24',x)
    x=test('J05')
    records=x['config']['bindings']['instance/i1']
    z=records.pop()
    t=stamp(z['start'])
    records.extend([dict(z,end=iso(t+317)),dict(z,start=iso(t+318))])
    write('J25',x)
    x=test('J05')
    x['schedule']['states'][0]['state']='idle'
    write('J26',x)
    x=test('J05')
    x['schedule']['loads'][0]['instances']['i1'][0][1]=False
    write('J27',x)
    x=test('J05')
    x['schedule']['loads'].append(deepcopy(x['schedule']['loads'][0]))
    write('J28',x)
    x=test('J05')
    x['config']['site']['n_cards']+=1
    write('J29',x)
    x=test('J05')
    s=x['schedule']
    z=s['loads'].pop()
    s['loads']=[dict(z,end=iso(t+317)),dict(z,start=iso(t+317))]
    write('J30',x)
    x=test('D01_full')
    x['schedule']['jobs'][0]['slots'][1]=['0',0]
    write('J31',x)
    x=test('D01_head')
    j=x['schedule']['jobs'][0]
    j.update(actual_start=j['start'],actual_end=j['end'],end=x['schedule']['end'])
    write('D04',x)
    x=test('D01_tail')
    j=x['schedule']['jobs'][0]
    j.update(actual_start=j['start'],actual_end=j['end'],start=x['schedule']['start'])
    write('D05',x)
    write('D06',test('D01_tail'))
    x=read(old.N/'cases/shared.json')
    t=iso(stamp(x['schedule']['start'])+450)
    x['schedule']['cuts']=[t]
    write('D07_full',x)
    y=deepcopy(x)
    y['schedule']['end']=t
    write('D07_head',y)
    x['schedule']['start']=t
    write('D07_tail',x)
    for k in ('D08','D09','D10'):
        y=deepcopy(x)
        dep=y['config']['deployments']['G']
        if k=='D08': dep['L']='L1'
        if k=='D09': dep['gpu_profile_id']=jp.gpu.HARDWARE['B200']['gpu_profile_id']
        if k=='D10': del dep['features']['x_p5_gqa_ratio']
        write(k,y)
    write('D11',test('D01_tail'))
    x=test('D01_tail')
    x['schedule']['jobs'][0].update(cpu_policy='ratio')
    write('D12',x)
    x=test('D01_tail')
    x['schedule']['jobs'][0]['slots'].reverse()
    write('D13',x)
    x=test('D01_tail')
    x['schedule']['meta']['business_version']='different version'
    write('D14',x)
    x=test('D02_tail')
    x['schedule']['jobs'][1]['cpu_policy']='ratio'
    write('D15',x)
    x=test('D02_tail')
    x['config']['hosts']['T']['gpu_tdp_W']=600
    write('D16',x)

def run(out,resume,parent_pid):
    assert out.is_relative_to(N)
    dst=out/'evidence/boundary'
    src=out/'boundary/inputs'
    if resume:
        if parent_pid is None or parent_pid==os.getpid():
            raise RuntimeError('resume requires a distinct child process')
        # A distinct process with a cold interpreter. Read serialized checkpoints back from disk.
        for k,cp in [('D01_tail','D01_head'),('D02_tail','D02_head'),('D03','D01_head')]:
            store(dst,k,src/(k+'.json'),previous=cp)
        for k,cp in [('D05','D01_head'),('D06','legacy_D01_head'),('D07_tail','D07_head'),
                     ('D08','D07_head'),('D09','D07_head'),('D10','D07_head'),
                     ('D11','D11_modified'),('D12','D01_head'),('D13','D01_head'),('D14','D01_head'),
                     ('D15','D02_head'),('D16','D02_head')]:
            store(dst,k,dst/'inputs'/(k+'.json'),previous=cp)
        return
    dst.mkdir(parents=True,exist_ok=False)
    # Execute genuine old APIs on original and modified copies before loading any acceptance values.
    for k in ('train24x8','shared'):
        x=read(old.N/'cases'/(k+'.json'))
        path=dst/'inputs'/('legacy_'+k+'.json')
        save(path,x)
        store(dst,'legacy_'+k,path,model=old)
    for k in ('J01','J03','C01','D01_head'):
        store(dst,'legacy_'+k,src/(k+'.json'),model=old)
    extra(src,dst)
    for folder in (src,dst/'inputs'):
        for p in sorted(folder.glob('*.json')):
            k=p.stem
            if k[0] in ('J','C') or k.endswith(('_full','_head')) or k=='D04':
                store(dst,k,p)
    altered=read(dst/'checkpoints/D01_head.json')
    altered['thermal']['T_C']+=.5
    altered['checksum']=digest({k:v for k,v in altered.items() if k!='checksum'})
    save(dst/'checkpoints/D11_modified.json',altered)
    subprocess.run([sys.executable,'-B','-X','utf8','-m',__package__+'.boundary_run','--out',
                    str(out),'--resume','--parent-pid',str(os.getpid())],cwd=ROOT,check=True)
    files=sorted((dst/'observed').glob('*.json'))
    save(dst/'sealed.json',{p.name:sha(p) for p in files})
    print('Boundary outputs sealed:',len(files))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--parent-pid',type=int)
    args=parser.parse_args()
    run(args.out.resolve(),args.resume,args.parent_pid)

