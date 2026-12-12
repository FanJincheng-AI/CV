from pathlib import Path
import json,subprocess,sys,os,time,zipfile
import pytest
from cv_workbench.workspace import initialize
from cv_workbench.storage import save
from cv_machine.deploy import DEFAULT_PACKAGE
R=Path(__file__).resolve().parents[2];H=Path(__file__).resolve().parent
ENV=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')

def test_duplicate_agent_stops_before_model_or_cli(tmp_path):
 c=initialize(tmp_path/'workspace');save(c.with_name('pi.json'),{'key_env':'CV_LAUNCH_TEST_KEY'})
 record=tmp_path/'entered.txt';release=tmp_path/'release.flag';env=dict(os.environ,CV_LAUNCH_TEST_KEY='fixture-only',PYTHONDONTWRITEBYTECODE='1');children=[]
 try:
  for index in range(2):
   p=subprocess.Popen([sys.executable,'-B',str(H/'agent_child.py'),str(c),str(record),str(release)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env);children.append(p)
   deadline=time.monotonic()+4
   while time.monotonic()<deadline:
    if record.exists() and (index==0 or p.poll() is not None or len(record.read_text().splitlines())>1):break
    time.sleep(.03)
  assert len(record.read_text().splitlines())==1,'Duplicate click opened a second writable Agent session'
  assert children[1].poll() is not None,'Second launcher should return immediately instead of prompting model credentials'
 finally:
  release.touch()
  for p in children:p.communicate(timeout=18)

def test_canonical_daily_entry_exists_and_info_never_connects(tmp_path):
 launcher=R/'启动工作台.cmd';assert launcher.is_file(),'Daily delivery has no single named entry'
 p=subprocess.run([os.environ['COMSPEC'],'/d','/c',str(launcher),'--info'],capture_output=True,encoding='utf-8-sig',env=ENV,cwd=tmp_path,timeout=15)
 assert p.returncode==0,p.stdout+p.stderr
 v=json.loads(p.stdout);assert v['release'] and v['remote_contacted'] is False

def test_package_has_single_cv_launcher_and_active_binding():
 with zipfile.ZipFile(DEFAULT_PACKAGE) as z:
  assert 'CV_Machine/scripts/Start-CV.ps1' in z.namelist(),'Package exposes direct EXE entries without a shared verified launcher'

def test_archived_package_cannot_deploy_through_daily_entry(tmp_path):
 old=older_package(tmp_path)
 p=subprocess.run([sys.executable,'-B',str(R/'cv_machine/launch.py'),'deploy','--package',str(old),'--connection',str(tmp_path/'absent.json')],capture_output=True,encoding='utf-8-sig',env=ENV,timeout=15)
 assert p.returncode!=0 and '--allow-archive-package' in p.stderr
 assert '正在用已配置公钥' not in p.stdout

@pytest.mark.parametrize('mode',['different_workspace','alias','crash'])
def test_target_wide_agent_lock_and_crash_release(tmp_path,mode):
 from cv_workbench.storage import load
 c=initialize(tmp_path/'w1');c2=initialize(tmp_path/'w2')
 for config in (c,c2):
  values=load(config);values['machine']={'kind':'rpc','machine_id':'same-device','transport':{'kind':'ssh','host':'fixture.invalid','port':22}};save(config,values);save(config.with_name('pi.json'),{'key_env':'CV_LAUNCH_TEST_KEY'})
 if mode=='alias':
  values=load(c2);values['machine']['transport']['host']='same-device-alias.invalid';values['machine']['transport']['port']=2222;save(c2,values)
 record=tmp_path/'entered.txt';release=tmp_path/'release.flag';env=dict(os.environ,CV_LAUNCH_TEST_KEY='fixture-only',PYTHONDONTWRITEBYTECODE='1');children=[]
 def child(config):
  p=subprocess.Popen([sys.executable,'-B',str(H/'agent_child.py'),str(config),str(record),str(release)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env);children.append(p);return p
 try:
  first=child(c);deadline=time.monotonic()+4
  while not record.exists() and time.monotonic()<deadline:time.sleep(.03)
  assert record.exists()
  if mode=='crash':first.terminate();first.wait(timeout=5)
  second=child(c2)
  if mode in {'different_workspace','alias'}:second.wait(timeout=4);assert len(record.read_text().splitlines())==1
  else:
   deadline=time.monotonic()+4
   while len(record.read_text().splitlines())<2 and time.monotonic()<deadline:time.sleep(.03)
   assert len(record.read_text().splitlines())==2
 finally:
  release.touch()
  for p in children:p.communicate(timeout=18)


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
