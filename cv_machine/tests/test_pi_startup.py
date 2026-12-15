"""Real Pi host and JSONL client with a local server that only saves threads after turn/start."""
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from cv_machine.deploy import ROOT
from cv_workbench import supervisor
from cv_workbench.errors import WorkbenchError
from cv_workbench.pi import host
from cv_workbench.service import Workbench
from cv_workbench.workspace import initialize


SERVER = r"""
import json, sys, uuid
from pathlib import Path
for line in sys.stdin:
    msg = json.loads(line)
    if 'id' not in msg:
        continue
    m = msg['method']
    p = msg['params']
    response = {'id': msg['id'], 'result': {}}
    if m in ('thread/start', 'thread/resume'):
        t = p.get('threadId') or uuid.uuid4().hex
        if m == 'thread/resume' and not Path(t).exists():
            response = {'id': msg['id'], 'error': {'message': 'no rollout found for thread id ' + t}}
        else:
            response['result'] = {'thread': {'id': t}}
    if m == 'turn/start':
        Path(p['threadId']).touch()
        response['result'] = {'turn': {'id': 'local'}}
    if m == 'mcpServerStatus/list':
        response['result'] = {'data': [{'name':'cv', 'tools': {'test': {}}}]}
    print(json.dumps(response), flush=True)
"""


def launch_pair(tmp_path, monkeypatch):
    wb = Workbench(initialize(tmp_path/'work'), machine=object())
    runtime = SimpleNamespace(home=tmp_path, identity='fixture', env=dict(os.environ),
                              command=[sys.executable, '-u', '-c', SERVER])
    monkeypatch.setattr(host, 'prepare', lambda *args, **kw: runtime)
    monkeypatch.setattr(supervisor, 'start', lambda _wb: None)
    def launch(send=False):
        def interact(client, workbench, thread_id, *args, **kw):
            if send:
                client.request('turn/start', {'threadId':thread_id, 'input':[]})
            return thread_id
        monkeypatch.setattr(host, 'interact', interact)
        return host.chat(wb)
    return wb, launch


def test_reopen_empty_pi_then_resume_used_thread(tmp_path, monkeypatch):
    wb, launch = launch_pair(tmp_path, monkeypatch)
    first = launch()
    wb.store.set_setting('pi_event_baseline', 71)
    second = launch(send=True)
    assert first != second
    assert launch() == second
    assert wb.store.setting('pi_event_baseline') == 71


def test_missing_existing_history_does_not_start_new_thread(tmp_path, monkeypatch):
    wb, launch = launch_pair(tmp_path, monkeypatch)
    wb.store.set_setting('pi_session:fixture', {'thread_id':'existing'})
    with pytest.raises(WorkbenchError, match='no rollout found'):
        launch()
    assert wb.store.setting('pi_session:fixture') == {'thread_id':'existing'}


def test_window_launcher_returns_error_for_missing_workspace(tmp_path):
    env = dict(os.environ)
    env.pop('PYTHONUTF8', None)
    result = subprocess.run([os.environ['COMSPEC'], '/d', '/c', str(ROOT/'启动Pi图形工作台.cmd'),
                             '--workspace', str(tmp_path/'missing.json')], cwd=tmp_path,
                            stdin=subprocess.DEVNULL, capture_output=True, env=env, timeout=15)
    assert result.returncode != 0
    assert '一键部署' in result.stderr.decode('utf8')
