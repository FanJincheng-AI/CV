"""Deployment tests: local temporary trees, fake SSH/task scheduler, no instruments."""
from hashlib import sha256
import json
import base64
from pathlib import Path
import subprocess
import zipfile

import pytest

from cv_machine.deploy import ROOT, DEFAULT_PACKAGE, package_facts, run_deployment
from cv_workbench.storage import save

PACKAGE = DEFAULT_PACKAGE


class FakeRemote:
    def __init__(self, *, fail=False, changed=False):
        self.calls = []
        self.fail, self.changed = fail, changed

    def upload(self, stage, files):
        self.calls.append(('upload', [name for _, name in files]))

    def execute(self, stage, mode):
        self.calls.append(('execute',mode))
        if mode == 'Inspect': return {'ok':True,'phase':'inspect','store_id':'original'}
        if self.fail: raise RuntimeError('remote failed')
        return {'ok':True,'phase':'installed','result':{'store_id':'changed' if self.changed else 'original'}}


@pytest.mark.parametrize('mode',['normal','inspect','fail','changed'])
def test_orchestrator_never_retries_write_or_submits_experiments(tmp_path, mode):
    remote = FakeRemote(fail=mode=='fail', changed=mode=='changed')
    request = {}
    path=tmp_path/'request.json';save(path,request)
    def run():
        return run_deployment(remote,'stage',request,path,PACKAGE,Path('script.ps1'),lambda *args:None,inspect_only=mode=='inspect')
    if mode in {'fail','changed'}:
        with pytest.raises(RuntimeError): run()
    else: run()
    operations=[value for kind,value in remote.calls if kind=='execute']
    assert operations == (['Inspect'] if mode=='inspect' else ['Inspect','Apply'])
    assert ('upload',['request.json','CV_Machine.zip']) in remote.calls or mode=='inspect'
    if mode!='inspect': assert json.loads(path.read_text())['expected_store_id']=='original'


def test_corrupted_archive_is_rejected_before_ssh(tmp_path):
    broken=tmp_path/'bad.zip'
    with zipfile.ZipFile(PACKAGE) as source, zipfile.ZipFile(broken,'w') as target:
        for name in source.namelist():
            target.writestr(name,b'broken' if name=='CV_Machine/bin/CVEntry.exe' else source.read(name))
    with pytest.raises(ValueError,match='校验失败'):package_facts(broken)


@pytest.mark.parametrize('bad_result',[{'ok':True,'phase':'inspect'}, {'ok':True,'phase':'installed'},
                                     {'ok':True,'phase':'installed','result':{}}])
def test_invalid_install_receipt_never_reports_success(tmp_path,bad_result):
    class BadReceipt(FakeRemote):
        def execute(self,stage,mode):
            if mode=='Apply':return bad_result
            return super().execute(stage,mode)
    path=tmp_path/'request.json';save(path,{})
    phases=[]
    with pytest.raises(RuntimeError,match='安装回执'):
        run_deployment(BadReceipt(),'stage',{},path,PACKAGE,Path('script.ps1'),lambda phase,*_:phases.append(phase))
    assert phases==['inspected']


def test_first_install_takes_all_parameters_from_local_config(tmp_path):
    from cv_machine.deploy import first_install_config
    config={'schema':'cv-machine-config/1','machine_id':'new-machine','data_root':'D:/CVData',
            'bridge_root':'D:/CVBridge','application':'D:/V15/自动化CV测试平台_Remote.exe',
            'native_root':'D:/V15','potential_unit':'V','current_unit':'A','execution_enabled':True,
            'expected_source_evidence':'v15_source_gui'}
    path=tmp_path/'machine.json';save(path,config)
    connection={'machine_id':'old','transport':{'config':'C:/CVRemote/CV_Machine/config/machine.json','host':'example','native_data_root':'old','sftp_data_root':'old'}}
    supplied,effective,fingerprint=first_install_config(path,connection)
    assert supplied==config and len(fingerprint)==64
    assert effective['machine_id']=='new-machine'
    assert effective['transport']['native_data_root']=='D:/CVData'
    assert effective['transport']['sftp_data_root']=='/D:/CVData'
    assert connection['machine_id']=='old'


def test_unfilled_first_install_template_is_rejected_locally(tmp_path):
    from cv_machine.deploy import first_install_config
    # Site configuration is editable; use a frozen unfilled fixture instead.
    fixture=json.loads((ROOT/'cv_machine/deploy-config/machine.json').read_text(encoding='utf8'))
    fixture.update(application='',native_root='',potential_unit='',current_unit='')
    path=tmp_path/'unfilled-machine.json';path.write_text(json.dumps(fixture),encoding='utf8')
    with pytest.raises(ValueError,match='CSV'):
        first_install_config(path,{})


@pytest.mark.parametrize('scenario',['normal','running','unresolved','wrong-machine','missing-store','missing-config','task-denied','rollback','binding-conflict','repeat','fresh','enable','desktop-missing','clean','clean-repeat','clean-conflict'])
def test_remote_installer_preserves_or_restores_site_state(tmp_path, scenario):
    base=tmp_path/'CVRemote';root=base/'CV_Machine';native=tmp_path/'native'
    for p in [root/'config',root/'bin',root/'data',root/'bridge',native]:p.mkdir(parents=True,exist_ok=True)
    config=root/'config/machine.json';entry=root/'bin/CVEntry.exe';app=native/'自动化CV测试平台_Remote.exe'
    values={'schema':'cv-machine-config/1','machine_id':'lab-cv-01','data_root':'../data','bridge_root':'../bridge',
            'application':str(app),'native_root':str(native),'potential_unit':'mV','current_unit':'mA',
            'execution_enabled':True,'expected_source_evidence':'v15_source_gui'}
    save(config,values);entry.write_bytes(b'old-entry');app.write_bytes(b'old-gui')
    Path(str(app)+'.config').write_bytes(b'old-config')
    ledger={'schema':'cv-machine-store/1','machine_id':'lab-cv-01','store_id':'original-store','sequence':0,'events':[],
            'jobs':{'abc':{'state':'unknown'}} if scenario=='unresolved' else {}}
    ledger_path=root/'data/ledger.json';save(ledger_path,ledger)
    (root/'data/keep.txt').write_text('historical data');(root/'bridge/keep.txt').write_text('bridge history')
    request={'config_path':str(config),'entry_path':str(entry),'expected_data_root':str(root/'data'),'machine_id':'wrong' if scenario=='wrong-machine' else 'lab-cv-01',
             'initialize_new_store':False,'expected_store_id':'original-store',**package_facts(PACKAGE)}
    save(tmp_path/'request.json',request)
    if scenario=='enable':
        values['execution_enabled']=False;save(config,values)
        request['enable_execution']=True;save(tmp_path/'request.json',request)
    if scenario=='fresh':
        config.unlink();ledger_path.unlink()
        (root/'data/keep.txt').unlink();(root/'bridge/keep.txt').unlink()
        request.update(initialize_new_store=True,expected_store_id=None,application=str(app),potential_unit='mV',current_unit='mA')
        save(tmp_path/'request.json',request)
    if scenario=='missing-store':ledger_path.unlink()
    if scenario=='missing-config':config.unlink()
    if scenario=='binding-conflict':save(Path(str(app)+'.remote.json'),{'schema':'cv-desktop-binding/1','machine_config':str(tmp_path/'other.json')})
    if scenario.startswith('clean'):
        import copy
        supplied=copy.deepcopy(values);supplied.update(potential_unit='V',current_unit='A')
        request.update(clean_install=True,machine_config=supplied,config_fingerprint='a'*64,initialize_new_store=True)
        if scenario!='clean-conflict':
            for p in [config,entry,app,Path(str(app)+'.config'),ledger_path,root/'data/keep.txt',root/'bridge/keep.txt']:p.unlink()
            request['expected_store_id']=None
        save(tmp_path/'request.json',request)
    original_config=config.read_bytes() if config.exists() else None
    import shutil
    shutil.copyfile(PACKAGE,tmp_path/'CV_Machine.zip')
    program=tmp_path/'test.ps1'
    program.write_text(r'''
param([string]$Installer,[string]$Request,[string]$Scenario)
$ErrorActionPreference='Stop'
. ([scriptblock]::Create([IO.File]::ReadAllText($Installer,[Text.Encoding]::UTF8)))
function Assert-CVDesktop { if($Scenario -eq 'desktop-missing'){throw 'fake desktop missing'} }
function Get-CVProcesses { if ($Scenario -eq 'running') { return [pscustomobject]@{Id=123} } }
$script:task=$null
function Set-CVEntryShortcuts { param($State,$Save) @() }
function Get-ScheduledTask { param($TaskName,$ErrorAction) $script:task }
function New-ScheduledTaskAction { param($Execute,$WorkingDirectory,$Argument) [pscustomobject]@{Execute=$Execute;WorkingDirectory=$WorkingDirectory;Arguments=$Argument} }
function New-ScheduledTaskPrincipal { param($UserId,$LogonType,$RunLevel) [pscustomobject]@{UserId=$UserId;LogonType=$LogonType} }
function New-ScheduledTaskSettingsSet { param($MultipleInstances,$ExecutionTimeLimit,[switch]$AllowStartIfOnBatteries,[switch]$DontStopIfGoingOnBatteries) @{} }
function New-ScheduledTask { param($Action,$Principal,$Settings) [pscustomobject]@{Actions=@($Action);Principal=$Principal;State='Ready'} }
function Register-ScheduledTask { param($TaskName,$InputObject,$Xml,[switch]$Force,$ErrorAction) if($Scenario -eq 'task-denied'){throw 'fake denied'};$script:task=$InputObject }
function Unregister-ScheduledTask { param($TaskName,$Confirm,$ErrorAction) $script:task=$null }
if($Scenario -eq 'rollback'){ function Invoke-CVEntry { throw 'injected check failure' } }
try {
 $before=Start-CVDeployment $Request 'Inspect'
 $result=Start-CVDeployment $Request 'Apply'
 if($Scenario -eq 'repeat'){$again=Start-CVDeployment $Request 'Apply';if(-not $again.result.already_installed){throw 'not idempotent'}}
 if($Scenario -eq 'clean-repeat'){
   $next=Read-CVJson $Request;$preview=Start-CVDeployment $Request 'Inspect';$next.expected_store_id=$preview.store_id;Write-CVJson $Request $next
   $again=Start-CVDeployment $Request 'Apply';if(-not $again.result.already_installed){throw 'not idempotent'}
 }
 @{ok=$true;store=$result.result.store_id;backup=$result.result.backup}|ConvertTo-Json -Compress
} catch { @{ok=$false;message=$_.Exception.Message;task_left=($null -ne $script:task)}|ConvertTo-Json -Compress }
''',encoding='utf-8-sig')
    from cv_machine.deploy import ps_literal
    invocation="[Console]::OutputEncoding=New-Object Text.UTF8Encoding($false); & ([scriptblock]::Create([IO.File]::ReadAllText("+ps_literal(program)+",[Text.Encoding]::UTF8))) -Installer "+ps_literal(ROOT/'cv_machine/scripts/Deploy-Remote.ps1')+" -Request "+ps_literal(tmp_path/'request.json')+" -Scenario "+ps_literal(scenario)
    encoded=base64.b64encode(invocation.encode('utf-16le')).decode('ascii')
    result=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-EncodedCommand',encoded],capture_output=True,encoding='utf-8-sig',timeout=45)
    assert result.returncode==0,result.stdout+result.stderr
    data=json.loads(result.stdout.splitlines()[-1])
    clean_new=scenario in {'clean','clean-repeat'}
    if not clean_new:assert Path(str(app)+'.config').read_bytes()==b'old-config'
    assert data['ok'] is (scenario in {'normal','repeat','fresh','enable','clean','clean-repeat'}),data
    if data['ok']:
        assert data['store'] and (data['store']=='original-store' or scenario=='fresh' or clean_new)
        assert sha256(entry.read_bytes()).hexdigest()==request['entry_sha256']
        assert sha256(app.read_bytes()).hexdigest()==request['application_sha256']
        updated=json.loads(config.read_text(encoding='utf-8-sig'))
        assert updated['execution_enabled'] is (scenario!='fresh') and updated['application']==str(app)
        assert updated['desktop_launch_task']=='CV-Desktop-lab-cv-01'
        if clean_new:
            assert updated['potential_unit']=='V' and updated['current_unit']=='A'
            assert json.loads((root/'installation-v6.json').read_text(encoding='utf-8-sig'))['store_id']==data['store']
    else:
        marker={'running':'发现正在运行','unresolved':'未完成','wrong-machine':'机器身份','missing-store':'旧执行库','missing-config':'旧配置缺失','task-denied':'fake denied','rollback':'injected check failure','binding-conflict':'绑定另一','desktop-missing':'fake desktop missing','clean-conflict':'首次安装目标已有'}[scenario]
        assert marker in data['message'],data
        assert entry.read_bytes()==b'old-entry' and app.read_bytes()==b'old-gui',data
        assert (config.read_bytes() if config.exists() else None)==original_config
        assert not data['task_left']
    if scenario!='fresh' and not clean_new:
        if ledger_path.exists(): assert json.loads(ledger_path.read_text())==ledger
        assert (root/'data/keep.txt').read_text()=='historical data'
        assert (root/'bridge/keep.txt').read_text()=='bridge history'
    else:
        assert json.loads(ledger_path.read_text(encoding='utf-8-sig'))['store_id']==data['store']
