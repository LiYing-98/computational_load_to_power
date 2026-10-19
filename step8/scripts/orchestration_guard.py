"""Outer-runner protection for surviving workers, without changing frozen engines."""
import os
from pathlib import Path
import psutil


def match_recorded_worker(expected,actual):
    return actual is not None and all(expected.get(k)==actual.get(k) for k in ('pid','create_time','cmdline'))


def writer_identities(processes,repo_root,current_pid=None,ignored_pids=()):
    root=Path(repo_root).resolve();result=[]
    for item in processes:
        if item['pid']==current_pid or item['pid'] in ignored_pids:
            continue
        cmd=item.get('cmdline') or []
        joined=' '.join(cmd).replace('\\','/').lower()
        cwd=item.get('cwd')
        same_cwd=cwd is not None and Path(cwd).resolve() in (root,root/'step8')
        module_writer=same_cwd and ('step8.scripts.' in joined or 'multiprocessing.spawn' in joined)
        node_writer='workbook_export.mjs' in joined and str(root/'step8').replace('\\','/').lower() in joined
        if module_writer or node_writer:
            result.append({key:item.get(key) for key in ('pid','create_time','cmdline','cwd')})
    return result


def assert_no_other_writers(ctx):
    processes=[]
    for process in psutil.process_iter(['pid','create_time','cmdline','cwd','name']):
        if 'python' not in (process.info.get('name') or '').lower() and 'node' not in (process.info.get('name') or '').lower():
            continue
        processes.append(process.info)
    # Windows venv python.exe can be a launcher whose actual Python child has
    # the same command arguments. Ancestors coordinate this invocation; they
    # are not independent writers. Siblings/orphans remain blocking.
    ancestors={p.pid for p in psutil.Process().parents()}
    writers=writer_identities(processes,ctx.repo_root,current_pid=os.getpid(),ignored_pids=ancestors)
    if writers:
        raise RuntimeError('live Step8 driver/orphan worker still exists; no duplicate stage permitted: '+repr(writers))
    return []
