"""Real batch launcher checks; inputs reject locally before SSH construction."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

from cv_machine import deploy
from cv_workbench.storage import save


def test_real_batch_help_can_run_from_other_working_directory(tmp_path):
    r=subprocess.run([os.environ['COMSPEC'],'/d','/c',str(deploy.ROOT/'一键部署CV.cmd'),'--help'],
                     cwd=tmp_path,capture_output=True,encoding='utf8',errors='replace',timeout=20)
    assert r.returncode==0,r.stdout+r.stderr
    assert '--machine-config' in r.stdout and '--inspect-only' in r.stdout


def test_real_batch_rejects_unfilled_config_without_connecting(tmp_path):
    invalid=tmp_path/'empty.json';save(invalid,{'schema':'cv-machine-config/1','machine_id':'test'})
    connection=tmp_path/'connection.json'
    save(connection,{'machine_id':'test','transport':{'kind':'ssh','host':'no-network.invalid'}})
    r=subprocess.run([os.environ['COMSPEC'],'/d','/c',str(deploy.ROOT/'一键部署CV.cmd'),'--machine-config',str(invalid),'--connection',str(connection),'--inspect-only'],
                     cwd=tmp_path,capture_output=True,encoding='utf8',errors='replace',timeout=20)
    assert r.returncode!=0
    assert 'potential_unit' in r.stderr or 'current_unit' in r.stderr
    assert '正在用已配置公钥' not in r.stdout


@pytest.mark.parametrize('pi_state',['missing','incomplete'])
def test_bad_local_pi_fails_before_remote_stage(tmp_path,monkeypatch,capsys,pi_state):
    config=tmp_path/'machine.json';connection=tmp_path/'ssh.json';pi=tmp_path/'pi.json'
    save(config,{'schema':'cv-machine-config/1','machine_id':'test','data_root':'../data','bridge_root':'../bridge',
        'application':'C:/V15/自动化CV测试平台_Remote.exe','native_root':'C:/V15','potential_unit':'V','current_unit':'A',
        'execution_enabled':False,'expected_source_evidence':'v15_source_gui'})
    save(connection,{'machine_id':'test','transport':{'config':'C:/CVRemote/CV_Machine/config/machine.json'}})
    if pi_state=='incomplete':save(pi,{'schema':'cv-pi/1'})
    monkeypatch.setattr(deploy,'new_report_directory',lambda:tmp_path/'report')
    def no_ssh(*args,**kwargs):raise AssertionError('SSH must not be created')
    monkeypatch.setattr(deploy,'SSHControl',no_ssh)
    monkeypatch.setattr(sys,'argv',['deploy.py','--machine-config',str(config),'--connection',str(connection),
        '--pi-config',str(pi),'--check-pi','--workspace',str(tmp_path/'workspace/workspace.json')])
    with pytest.raises(SystemExit) as result:deploy.main()
    assert result.value.code==2
    assert 'SSH must not' not in capsys.readouterr().err
