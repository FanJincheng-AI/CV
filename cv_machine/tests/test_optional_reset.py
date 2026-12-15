"""Use packaged CVEntry and a local heartbeat fixture, with no actual GUI or devices."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import subprocess
import os
import threading
import time
from zipfile import ZipFile

import pytest
from cv_machine.deploy import DEFAULT_PACKAGE
from cv_workbench.storage import save,load
from cv_workbench.service import Workbench
from cv_workbench.workspace import initialize
from cv_workbench.pi.single_run import execute,Order
from hashlib import sha256
from cv_workbench.errors import WorkbenchError


def identity():
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    module=ctypes.create_unicode_buffer(1024)
    assert kernel.GetModuleFileNameW(None,module,len(module))
    session=wintypes.DWORD()
    assert kernel.ProcessIdToSessionId(os.getpid(),ctypes.byref(session))
    fields=[ctypes.c_ulonglong() for _ in range(4)]
    assert kernel.GetProcessTimes(wintypes.HANDLE(-1),*[ctypes.byref(x) for x in fields])
    return Path(module.value),dict(process_id=os.getpid(),windows_session_id=session.value,
                                  process_start_ticks=fields[0].value+504911232000000000)


@contextmanager
def endpoint(tmp_path):
    exe=tmp_path/'CVEntry.exe'
    with ZipFile(DEFAULT_PACKAGE) as archive:
        exe.write_bytes(archive.read('CV_Machine/bin/CVEntry.exe'))
    cfg=tmp_path/'machine.json'
    app,process=identity()
    save(cfg,dict(schema='cv-machine-config/1',machine_id='fixture',data_root='data',bridge_root='bridge',
                  application=str(app),native_root=str(app.parent),potential_unit='V',current_unit='A',
                  execution_enabled=True,expected_source_evidence='contract_fixture'))
    subprocess.run([str(exe),'--config',str(cfg),'init'],timeout=8,capture_output=True,check=True)
    store=load(tmp_path/'data/ledger.json')['store_id']
    config=initialize(tmp_path/'w')
    opts=load(config)
    opts['machine']=dict(kind='rpc',machine_id='fixture',
                         transport=dict(kind='local_process',entry=str(exe),config=str(cfg)))
    save(config,opts)
    w=Workbench(config)
    bridge=tmp_path/'bridge'
    stop=threading.Event()
    def beat():
        save(bridge/'ready.json',dict(protocol='cv-gui/2',machine_id='fixture',store_id=store,
            gui_session_id='local-only',evidence='contract_fixture',heartbeat_unix=time.time(),
            startup_reset_supported=True,startup_reset=None,potential_unit='V',current_unit='A',
            operator_control=dict(human_control=False,stop_latched=False),**process))
    def serve():
        while not stop.wait(.8):beat()
    beat()
    worker=threading.Thread(target=serve,daemon=True)
    worker.start()
    try:yield w,bridge
    finally:
        stop.set()
        worker.join(4)


def selection(w):
    path=w.workspace.config_path.parent/'inputs/synthetic-first-batch.json'
    return Order(str(path),False,sha256(path.read_bytes()).hexdigest())


def test_r16_can_dispatch_without_reset(tmp_path):
    with endpoint(tmp_path) as (w,bridge):
        assert w.connect()['startup_reset_optional'] is True
        res=execute(w,selection(w))
        assert res['task_id'] in load(tmp_path/'data/ledger.json')['jobs']
        assert not (bridge/'startup-reset-request.json').exists()
        assert (bridge/res['task_id']/'dispatch.json').exists()


@pytest.mark.parametrize('state',['pending','failed'])
def test_durable_reset_still_blocks_before_gui_refresh(tmp_path,state):
    with endpoint(tmp_path) as (w,bridge):
        save(bridge/'startup-reset/local-only.json',dict(gui_session_id='local-only',state=state))
        with pytest.raises(WorkbenchError) as exc:
            execute(w,selection(w))
        assert exc.value.details.get('cause')=='RESET_STATUS_UNKNOWN',exc.value.result()
        assert load(tmp_path/'data/ledger.json')['jobs']=={}
