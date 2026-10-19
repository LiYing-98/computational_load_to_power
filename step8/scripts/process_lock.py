"""Kernel-held unique driver lease plus PID/creation/command evidence."""
from datetime import datetime, timezone
import json
import os
import psutil
from .sources import write_json


def identity(pid=None):
    process = psutil.Process(os.getpid() if pid is None else pid)
    return dict(pid=process.pid, create_time=process.create_time(), cmdline=process.cmdline())


def same_process_identity(expected, actual):
    return all(expected.get(key) == actual.get(key) for key in ('pid', 'create_time', 'cmdline'))


def owner_is_active(ctx):
    path = ctx.output_path('reports/process_owner.json')
    if not path.is_file():
        return False
    record = json.loads(path.read_text(encoding='utf-8'))
    if record['status'] != 'active':
        return False
    try:
        return same_process_identity(record['identity'], identity(record['identity']['pid']))
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return False


class ProcessLease:
    def __init__(self, ctx, purpose):
        self.ctx, self.purpose, self.handle = ctx, purpose, None

    def __enter__(self):
        path = self.ctx.output_path('.runtime/driver.lock')
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = path.open('a+b')
        if path.stat().st_size == 0:
            handle.write(b'0')
            handle.flush()
        handle.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (OSError, BlockingIOError) as error:
            handle.close()
            raise RuntimeError('another kernel-held Step8 driver lease is active; do not start a duplicate') from error
        self.handle = handle
        self.record = dict(status='active', purpose=self.purpose, identity=identity(),
                           acquired_at_utc=datetime.now(timezone.utc).isoformat())
        write_json(self.ctx.output_path('reports/process_owner.json'), self.record)
        return self

    def __exit__(self, kind, value, traceback):
        try:
            self.record['status'] = 'released' if kind is None else 'released_after_error'
            self.record['released_at_utc'] = datetime.now(timezone.utc).isoformat()
            write_json(self.ctx.output_path('reports/process_owner.json'), self.record)
        finally:
            self.handle.seek(0)
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
            self.handle.close()
        return False
