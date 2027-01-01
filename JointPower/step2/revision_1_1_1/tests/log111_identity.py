"""Join an OS worker to the parent-side Popen handle. No model imports."""
import os,sys,time

def process_fields(doc):
    return {k:doc[k] for k in ('pid','ppid','host_os')}

def check_launch(record,spawned,launcher):
    worker=record['pid'];parent=record['ppid'];host=record['host_os']
    if not all(type(k) is int and k>0 for k in (worker,parent,spawned,launcher)) or host not in ('nt','posix'):
        raise ValueError('typed launch identity')
    if worker==launcher or spawned==launcher or worker==parent:
        raise ValueError('inconsistent parent')
    if worker==spawned and parent==launcher:return 'direct'
    if host=='nt' and parent==spawned and len({launcher,spawned,worker})==3:return 'forwarded'
    raise ValueError('worker does not belong to the logged launch')

def exercise(record,spawned,launcher):
    """Counterexamples at the first linkage stage, before any stored verdict."""
    mode=check_launch(record,spawned,launcher)
    for wrong in (True,0,-1,launcher,max(launcher,record['pid'],spawned)+1):
        try:check_launch(record,wrong,launcher)
        except ValueError:pass
        else:raise ValueError('mutated launch PID accepted')
    for key in ('pid','ppid'):
        for wrong in (True,0,-1,launcher if key=='pid' else record['pid']):
            try:check_launch(dict(record,**{key:wrong}),spawned,launcher)
            except ValueError:pass
            else:raise ValueError('mutated process identity accepted')
    return mode

def observe(p):
    # Called only by live research harnesses for run.py (including rejected CLI).
    # On this Windows venv a short launcher starts the actual Python interpreter.
    import psutil
    root=psutil.Process(p.pid)
    if root.ppid()!=os.getpid():raise ValueError('launcher ownership')
    worker=root
    if os.name=='nt' and os.path.normcase(sys.executable)!=os.path.normcase(sys._base_executable):
        deadline=time.monotonic()+8
        while time.monotonic()<deadline and p.poll() is None:
            children=[child for child in root.children() if child.name().lower() in ('python.exe','pythonw.exe')]
            if children:
                if len(children)!=1:raise ValueError('ambiguous Python worker')
                worker=children[0]
                break
            time.sleep(.01)
    info=dict(pid=worker.pid,ppid=worker.ppid(),host_os=os.name)
    check_launch(info,p.pid,os.getpid())
    return info

