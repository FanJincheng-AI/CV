"""Run deployment main + real installer + shipped entry with local transport only."""
import base64
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
from uuid import uuid4

from cv_machine import deploy
from cv_workbench.storage import load, save


def test_main_clean_install_and_repeat_with_local_transport(tmp_path,monkeypatch):
    real_run=subprocess.run
    server=tmp_path/'B 电脑';native=server/'V15 运行目录';native.mkdir(parents=True)
    root=server/'CVRemote/CV_Machine';stage=server/'上传暂存';stage.mkdir()
    config=root/'config/machine.json';entry=root/'bin/CVEntry.exe'
    app=native/'自动化CV测试平台_Remote.exe'
    source=tmp_path/'A配置.json'
    save(source,{'schema':'cv-machine-config/1','machine_id':'fixture','data_root':'../data','bridge_root':'../bridge',
        'application':str(app),'native_root':str(native),'potential_unit':'V','current_unit':'A',
        'execution_enabled':False,'expected_source_evidence':'v15_source_gui'})
    connection=tmp_path/'connection.json'
    save(connection,{'machine_id':'fixture','transport':{'kind':'ssh','host':'no-network.invalid','user':'fixture','port':22,
        'entry':str(entry),'config':str(config),'native_data_root':str(root/'data'),'sftp_data_root':'/'+(root/'data').as_posix()}})
    pi=tmp_path/'pi.json';save(pi,{'schema':'cv-pi/1','runtime':sys.executable,'runtime_version':'0.153.2',
        'base_url':'https://fixture.invalid/v1','model':'fixture-only','key_env':'CV_MODEL_API_KEY','wire_api':'responses'})
    workspace=tmp_path/'A工作区/workspace.json'
    checked=[]

    class LocalControl:
        def __init__(self,config,scratch,*args,**kwargs):
            self.config=config;self.scratch=Path(scratch);self.scratch.mkdir(parents=True,exist_ok=True)
        def arguments(self,tool):
            assert tool=='sftp','unexpected network command'
            return ['local-copy-only']
        def run(self,args,payload):
            assert args==['local-copy-only']
            for line in payload.decode('utf8').splitlines():
                parts=shlex.split(line)
                assert parts[0]=='get',line
                remote=parts[1][1:] if parts[1].startswith('/') and parts[1][2:3]==':' else parts[1]
                shutil.copyfile(Path(remote),Path(parts[2]))
            return subprocess.CompletedProcess(args,0,b'',b'')
        def exchange(self,operation,arguments):
            assert operation in {'application.status','application.capabilities'},'unexpected device operation'
            result=real_run([self.config['entry'],'--config',self.config['config'],'rpc'],
                input=json.dumps({'operation':operation,'arguments':arguments}),capture_output=True,encoding='utf-8-sig',timeout=20)
            assert result.returncode==0,result.stdout+result.stderr
            return json.loads(result.stdout)

    class LocalRemote:
        def __init__(self,control):self.control=control
        def stage(self):return str(stage)
        def upload(self,target,files):
            assert target==str(stage)
            for source,name in files:shutil.copyfile(source,stage/name)
        def execute(self,target,mode):
            assert target==str(stage)
            quote=deploy.ps_literal
            helper=deploy.ROOT/'cv_machine/tests/LocalDeploymentHost.ps1'
            command="& ([scriptblock]::Create([IO.File]::ReadAllText("+quote(helper)+",[Text.Encoding]::UTF8))) -Installer "+quote(stage/'Deploy-Remote.ps1')+' -Request '+quote(stage/'request.json')+' -Mode '+quote(mode)+' -TaskFile '+quote(server/'task.json')
            result=real_run(['powershell.exe','-NoProfile','-NonInteractive','-EncodedCommand',base64.b64encode(command.encode('utf-16le')).decode('ascii')],capture_output=True,encoding='utf-8-sig',timeout=45)
            data=json.loads(result.stdout)
            if not data['ok']:raise RuntimeError(data['message'])
            return data

    site_fixture=tmp_path/'site-config';(site_fixture/'cv_workbench').mkdir(parents=True)
    save(site_fixture/'cv_workbench/site-physical-policy.json',
         load(deploy.ROOT/'cv_workbench/site-physical-policy.example.json'))

    def local_subprocess(args,**kwargs):
        args=[str(x) for x in args]
        if len(args)>1 and args[1]==str(deploy.ROOT/'cv_workbench/configure_ssh.py'):
            from cv_workbench import configure_ssh
            with monkeypatch.context() as context:
                context.setattr(sys,'argv',args[1:]);context.setattr(configure_ssh,'SSHControl',LocalControl)
                context.setattr(configure_ssh,'ROOT',site_fixture)
                configure_ssh.main()
            return subprocess.CompletedProcess(args,0)
        if args[-1:] == ['check-interface']:
            # Actual generic MCP handshake is verified separately without Pi/Codex.
            checked.append('check-interface')
            return subprocess.CompletedProcess(args,0)
        raise AssertionError('unexpected subprocess; external SSH/model calls forbidden: '+repr(args))

    monkeypatch.setattr(deploy,'SSHControl',LocalControl)
    monkeypatch.setattr(deploy,'new_report_directory',lambda:tmp_path/'reports'/uuid4().hex)
    monkeypatch.setattr(deploy,'Remote',LocalRemote)
    monkeypatch.setattr('cv_workbench.adapters.ssh.SSHControl',LocalControl)
    monkeypatch.setattr(deploy.subprocess,'run',local_subprocess)
    monkeypatch.setattr(sys,'argv',['deploy.py','--machine-config',str(source),'--connection',str(connection),
        '--workspace',str(workspace),'--configure-only'])
    deploy.main()
    first=load(root/'data/ledger.json')['store_id']
    assert load(config)['potential_unit']=='V' and load(config)['current_unit']=='A'
    assert load(workspace)['machine']['transport']['config']==str(config)
    assert load(root/'data/ledger.json')['jobs']=={}
    assert entry.is_file() and app.is_file()
    assert Path(str(app)+'.remote.json').is_file() and (server/'task.json').is_file()
    deploy.main()
    assert load(root/'data/ledger.json')['store_id']==first
    assert load(root/'data/ledger.json')['jobs']=={}
    assert checked==['check-interface','check-interface']
    assert not workspace.with_name('pi.json').exists()
