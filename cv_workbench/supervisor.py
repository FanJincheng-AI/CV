"""Read-only device supervision, independent of model processes and mutation grants."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from .contracts import TERMINAL
from .errors import WorkbenchError
from .storage import exclusive_file, load, save


def process_token(pid):
    if os.name=='nt':
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.OpenProcess.restype=wintypes.HANDLE
        kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
        kernel.GetProcessTimes.argtypes=[wintypes.HANDLE,*([ctypes.POINTER(wintypes.FILETIME)]*4)]
        kernel.CloseHandle.argtypes=[wintypes.HANDLE]
        handle=kernel.OpenProcess(0x1000,False,pid)
        if not handle:return None
        try:
            created,exited,kernel_time,user_time=(wintypes.FILETIME() for _ in range(4))
            if not kernel.GetProcessTimes(handle,*[ctypes.byref(v) for v in (created,exited,kernel_time,user_time)]):return None
            if exited.dwHighDateTime or exited.dwLowDateTime:return None
            return str((created.dwHighDateTime<<32)|created.dwLowDateTime)
        finally:kernel.CloseHandle(handle)
    try:return Path('/proc/'+str(pid)+'/stat').read_text().rsplit(')',1)[1].split()[19]
    except (OSError,IndexError):return None


def sync_once(workbench):
    previous=workbench.store.setting('supervisor',{})
    with workbench.store.transaction() as db:
        tasks=[json.loads(row[0]) for row in db.execute('SELECT body FROM tasks')]
    watched=[task for task in tasks if task['state'] not in TERMINAL]
    record={'schema':'cv-supervision/1','heartbeat_unix':time.time(),'process_id':os.getpid(),'process_token':process_token(os.getpid()),
            'controller':workbench.store.setting('operator_control',{}).get('controller','agent'),
            'new_model_turn_started':False,'device_mutations':False,'task_count':len(watched)}
    if not watched:
        record.update(state='idle',last_success_unix=previous.get('last_success_unix'))
    else:
        workbench.store.set_setting('supervisor',{**previous,**record,'state':'checking'})
        try:
            batch=workbench.events(previous.get('cursor',0))
            snapshots=[workbench.task_status(task['task_id']) for task in watched]
            record.update(state='connected',cursor=batch['next_cursor'],last_success_unix=time.time(),
                          tasks=[{k:s.get(k) for k in ('task_id','state','state_version','stale','reason','gui_session_id')} for s in snapshots])
            if any(s.get('stale') or s['state']=='unknown' for s in snapshots):record['state']='needs_reconciliation'
        except (WorkbenchError,OSError) as exc:
            record.update(state='disconnected',last_success_unix=previous.get('last_success_unix'),
                          cursor=previous.get('cursor',0),error=str(exc),tasks=previous.get('tasks',[]))
    workbench.store.set_setting('supervisor',record)
    save(workbench.workspace.root/'supervisor.json',record)
    return record


def status(workbench):
    record=workbench.store.setting('supervisor',{})
    running=bool(record.get('process_token') and process_token(record.get('process_id',0))==record['process_token'])
    fresh=time.time()-record.get('heartbeat_unix',0)<10
    return {**record,'supervisor_alive':running and fresh,'supervisor_process_running':running,'heartbeat_fresh':fresh}


def serve(workbench,*,interval=2,once=False):
    with exclusive_file(workbench.workspace.root/'.supervisor.lock',timeout=.1):
        while not workbench.store.setting('supervisor_stop',False):
            record=sync_once(workbench)
            if once:return record
            time.sleep(interval)


def start(workbench):
    if status(workbench)['supervisor_process_running']:return None
    workbench.store.set_setting('supervisor_stop',False)
    command=[sys.executable,str(Path(__file__).with_name('run.py')),'--workspace',str(workbench.workspace.config_path),'supervisor']
    flags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
    with (workbench.workspace.root/'supervisor.log').open('ab') as log:
        process=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=log,stderr=log,
                                 creationflags=flags,start_new_session=os.name!='nt')
    deadline=time.monotonic()+10
    while time.monotonic()<deadline:
        if status(workbench)['supervisor_alive']:return process
        if process.poll() is not None:break
        time.sleep(.05)
    raise WorkbenchError('SUPERVISOR_NOT_READY','独立监管未就绪，请查看supervisor.log；不会把监管断开报告为正常')
