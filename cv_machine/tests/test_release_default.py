"""Exercise real D launchers using only local inspection/help options; no B connection."""
import json,os,subprocess,sys
from pathlib import Path
from cv_machine import deploy
from cv_workbench.storage import load
import pytest

EXPECTED='cv-machine-v16-20261215-r16-one-round'
ENV=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')

def run(args,cwd):
    return subprocess.run(list(map(str,args)),cwd=cwd,env=ENV,capture_output=True,text=True,encoding='utf-8-sig',errors='replace',timeout=25)

def check(reply):
    assert reply.returncode==0,reply.stdout+reply.stderr
    info=json.loads(reply.stdout)
    assert info['release']==EXPECTED and info['is_default'] is True,info
    assert Path(info['package'])==deploy.ROOT/'releases'/EXPECTED/'CV_Machine.zip'
    assert len(info['archive_sha256'])==len(info['application_sha256'])==64
    return info

def test_default_package_is_checkout_r16():
    assert deploy.ROOT == Path(__file__).resolve().parents[2]
    info=deploy.package_info(deploy.DEFAULT_PACKAGE)
    assert info['release']==EXPECTED
    assert info['archive_sha256']=='36eff4893cdd56ab862128afdb8a6909bad275e7cab866530a3b606d14f251ec'

def test_actual_batch_local_package_info_from_other_cwd(tmp_path):
    check(run([os.environ['COMSPEC'],'/d','/c',deploy.ROOT/'一键部署CV.cmd','--package-info'],tmp_path))

def test_actual_powershell_wrapper_local_package_info_from_other_cwd(tmp_path):
    check(run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',deploy.ROOT/'cv_machine/Deploy-CV.ps1','-PackageInfo'],tmp_path))

def test_local_info_never_loads_connection_or_constructs_ssh(tmp_path,monkeypatch,capsys):
    def prohibited(*args,**kwargs):raise AssertionError('remote or deployment report must not be created')
    monkeypatch.setattr(deploy,'SSHControl',prohibited)
    monkeypatch.setattr(deploy,'new_report_directory',prohibited)
    monkeypatch.setattr(sys,'argv',['deploy.py','--package-info','--connection',str(tmp_path/'missing.json'),'--machine-config',str(tmp_path/'missing-machine.json')])
    deploy.main()
    assert json.loads(capsys.readouterr().out)['release']==EXPECTED

def test_missing_explicit_package_does_not_fall_back_to_default(tmp_path):
    reply=run([sys.executable,deploy.ROOT/'cv_machine/deploy.py','--package-info','--package',tmp_path/'absent.zip'],tmp_path)
    assert reply.returncode==2
    assert 'absent.zip' in reply.stderr
    assert '正在用已配置公钥' not in reply.stdout

@pytest.mark.parametrize('state',['missing','corrupt'])
def test_broken_default_does_not_search_older_packages(tmp_path,monkeypatch,capsys,state):
    package=tmp_path/'default-r16.zip'
    if state=='corrupt':package.write_bytes(b'not a zip')
    monkeypatch.setattr(deploy,'DEFAULT_PACKAGE',package)
    def prohibited(*args,**kwargs):raise AssertionError('must stop locally')
    monkeypatch.setattr(deploy,'SSHControl',prohibited)
    monkeypatch.setattr(deploy,'new_report_directory',prohibited)
    monkeypatch.setattr(sys,'argv',['deploy.py','--package-info'])
    with pytest.raises(SystemExit) as result:deploy.main()
    assert result.value.code==2
    output=capsys.readouterr()
    assert not output.out and '本机部署包核对失败' in output.err

def test_explicit_older_package_is_reported_as_nondefault(tmp_path):
    old=older_package(tmp_path)
    reply=run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',deploy.ROOT/'cv_machine/Deploy-CV.ps1','-PackageInfo','-Package',old],tmp_path)
    assert reply.returncode==0,reply.stdout+reply.stderr
    info=json.loads(reply.stdout)
    assert info['is_default'] is False and info['release']=='cv-machine-v16-local-older-fixture'
    assert Path(info['default_package'])==deploy.DEFAULT_PACKAGE

def test_agent_help_uses_d_launcher_without_model_or_b(tmp_path):
    reply=run([os.environ['COMSPEC'],'/d','/c',deploy.ROOT/'启动Agent.cmd','--help'],tmp_path)
    assert reply.returncode==0,reply.stdout+reply.stderr
    assert '--workspace' in reply.stdout

def test_powershell_scripts_parse_without_execution(tmp_path):
    for name in ('cv_machine/Deploy-CV.ps1','cv_machine/scripts/Deploy-Remote.ps1'):
        script=deploy.ROOT/name
        # Remote.execute explicitly reads UTF-8 before ScriptBlock.Create; match that real call site.
        command="$tokens=$null; $parseErrors=$null; $source=[IO.File]::ReadAllText('"+str(script).replace("'","''")+"',[Text.Encoding]::UTF8); [void][System.Management.Automation.Language.Parser]::ParseInput($source,[ref]$tokens,[ref]$parseErrors); if($parseErrors.Count){$parseErrors | Out-String | Write-Error; exit 1}"
        reply=run(['powershell.exe','-NoProfile','-NonInteractive','-Command',command],tmp_path)
        assert reply.returncode==0,reply.stdout+reply.stderr


def older_package(tmp_path):
    """Same verified payload, different local release metadata; never deploy it."""
    import zipfile
    from cv_machine.deploy import DEFAULT_PACKAGE
    target = tmp_path / 'older-package.zip'
    with zipfile.ZipFile(DEFAULT_PACKAGE) as source, zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as output:
        for info in source.infolist():
            data = source.read(info)
            if info.filename == 'CV_Machine/package-manifest.json':
                manifest = json.loads(data)
                manifest['release'] = 'cv-machine-v16-local-older-fixture'
                data = (json.dumps(manifest, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
            output.writestr(info, data)
    return target
