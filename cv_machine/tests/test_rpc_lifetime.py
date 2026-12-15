"""Offline checks against the packaged EXE and the real deployment process scan."""
import base64
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import tempfile
from zipfile import ZipFile

import pytest

from cv_machine.deploy import ROOT, DEFAULT_PACKAGE, package_facts, ps_literal
from cv_workbench.adapters.ssh import SSHControl
from cv_workbench.errors import WorkbenchError


def local_site(folder):
    root = folder/'CV_Machine'
    entry, config = root/'bin/CVEntry.exe', root/'config/machine.json'
    app = folder/'native/自动化CV测试平台_Remote.exe'
    for path in (entry, config, app):
        path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(DEFAULT_PACKAGE) as package:
        entry.write_bytes(package.read('CV_Machine/bin/CVEntry.exe'))
        values = json.loads(package.read('CV_Machine/config/machine.json').decode('utf-8-sig'))
    values.update(machine_id='offline', execution_enabled=False, application=str(app),
                  native_root=str(app.parent), data_root='../data', bridge_root='../bridge',
                  potential_unit='V', current_unit='A')
    config.write_text(json.dumps(values), encoding='utf8')
    cli = [str(entry), '--config', str(config)]
    init = subprocess.run(cli+['init'], capture_output=True, timeout=8)
    assert init.returncode == 0, init.stdout
    ledger = root/'data/ledger.json'
    request = dict(machine_id='offline', entry_path=str(entry), config_path=str(config),
                   expected_data_root=str(root/'data'), expected_store_id=json.loads(
                       ledger.read_text(encoding='utf-8-sig'))['store_id'], **package_facts(DEFAULT_PACKAGE))
    (folder/'request.json').write_text(json.dumps(request), encoding='utf8')
    return cli+['rpc'], ledger


@contextmanager
def held_input(cli, prefix=b''):
    # The parent deliberately keeps stdin open. Only close our own test subprocess.
    with subprocess.Popen(cli, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as child:
        try:
            child.stdin.write(prefix)
            child.stdin.flush()
            yield child
        finally:
            try:
                child.stdin.close()
                child.wait(timeout=4)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=3)


def powershell(script):
    encoded = base64.b64encode(script.encode('utf-16le')).decode('ascii')
    return ['powershell.exe', '-NoProfile', '-NonInteractive', '-EncodedCommand', encoded]


def inspect(folder):
    real = ROOT/'cv_machine/scripts/Deploy-Remote.ps1'
    script = f"""
    [Console]::OutputEncoding=New-Object Text.UTF8Encoding($false)
    . ([scriptblock]::Create([IO.File]::ReadAllText({ps_literal(real)})))
    function Assert-CVDesktop {{ }}
    function Get-ScheduledTask {{ param($TaskName,$ErrorAction) }}
    try {{ Start-CVDeployment {ps_literal(folder/'request.json')} 'Inspect' | ConvertTo-Json -Compress }}
    catch {{ @{{ok=$false;message=$_.Exception.Message}} | ConvertTo-Json -Compress }}
    """
    out = subprocess.run(powershell(script), capture_output=True, timeout=10, check=True)
    return json.loads(out.stdout.decode('utf-8-sig'))


def test_preflight_sees_entry_pid_without_killing_it(tmp_path):
    cli, ledger = local_site(tmp_path)
    before = ledger.read_bytes()
    with held_input(cli, b'{"operation":') as child:
        result = inspect(tmp_path)
        assert child.poll() is None
        assert not result['ok'], 'Inspect incorrectly passed while target CVEntry.exe was active'
        assert 'CVEntry' in result['message'] and str(child.pid) in result['message'], result
    assert ledger.read_bytes() == before
    assert inspect(tmp_path)['ok']


@pytest.mark.parametrize('prefix', [b'', b'{"operation":"experiment.start","arguments":'])
def test_idle_rpc_exits_before_dispatch(tmp_path, prefix):
    cli, ledger = local_site(tmp_path)
    before = ledger.read_bytes()
    with held_input(cli, prefix) as child:
        try:
            child.wait(timeout=11)
        except subprocess.TimeoutExpired:
            pytest.fail('CVEntry still waiting after 11 s with SSH input held open')
        reply = json.loads(child.stdout.read().decode('utf-8-sig'))
        assert child.returncode == 2 and not reply['ok']
        assert reply['error']['code'] == 'RPC_INPUT_TIMEOUT', reply
    assert ledger.read_bytes() == before


def test_ignore_independent_installation(tmp_path):
    cli, _ = local_site(tmp_path/'other')
    local_site(tmp_path)
    with held_input(cli) as other:
        assert inspect(tmp_path)['ok']
        assert other.poll() is None


def test_non_process_file_lock_blocks_upgrade(tmp_path):
    cli, _ = local_site(tmp_path)
    entry = Path(cli[0])
    before = entry.read_bytes()
    with entry.open('rb'):
        result = inspect(tmp_path)
        assert not result['ok'] and 'CVEntry.exe' in result['message'], result
    assert entry.read_bytes() == before
    assert inspect(tmp_path)['ok']


def test_new_lock_after_inspection_is_caught_before_replacement(tmp_path):
    cli, ledger = local_site(tmp_path)
    entry, config = Path(cli[0]), Path(cli[2])
    entry.write_bytes(b'old entry')
    before = {p:p.read_bytes() for p in (ledger, entry, config)}
    (tmp_path/'CV_Machine.zip').write_bytes(DEFAULT_PACKAGE.read_bytes())
    host = (ROOT/'cv_machine/tests/LocalDeploymentHost.ps1').read_text(encoding='utf-8-sig')
    # Simulate a new file owner precisely after the last state check, during
    # fake scheduler registration. No Windows scheduler or desktop is touched.
    hook = 'Write-CVJson $TaskFile $InputObject'
    assert host.count(hook) == 1
    host = host.replace(hook, hook+'; $script:owner = [IO.File]::OpenRead('+ps_literal(entry)+')')
    host = host.replace('function Get-CVProcesses { }', '')
    script = tmp_path/'LateOwner.ps1'
    script.write_text(host, encoding='utf-8-sig')
    assert inspect(tmp_path)['ok']
    task = tmp_path/'task.json'
    args = powershell(f"""
        & ([scriptblock]::Create([IO.File]::ReadAllText({ps_literal(script)}))) `
          -Installer {ps_literal(ROOT/'cv_machine/scripts/Deploy-Remote.ps1')} `
          -Request {ps_literal(tmp_path/'request.json')} -Mode Apply -TaskFile {ps_literal(task)}
    """)
    proc = subprocess.run(args, capture_output=True, timeout=20)
    result = json.loads(proc.stdout.decode('utf-8-sig'))
    assert proc.returncode == 2 and 'CVEntry.exe 文件被占用' in result['message'], result
    assert not task.exists()
    assert all(p.read_bytes()==data for p,data in before.items())
    assert not (tmp_path/'native/自动化CV测试平台_Remote.exe').exists()


def test_package_and_upload_use_same_preflight():
    script = (ROOT/'cv_machine/scripts/Deploy-Remote.ps1').read_bytes()
    assert (ROOT/'cv_machine/b-side/scripts/Deploy-Remote.ps1').read_bytes() == script
    with ZipFile(DEFAULT_PACKAGE) as z:
        assert z.read('CV_Machine/scripts/Deploy-Remote.ps1') == script
        assert z.read('CV_Machine/source/Entry.cs') == (ROOT/'cv_machine/native/Entry.cs').read_bytes()


@pytest.mark.parametrize('end', [b'\n', b''])
def test_normal_line_or_eof_is_accepted(tmp_path, end):
    cli, _ = local_site(tmp_path)
    raw = b'{"operation":"application.status","arguments":{}}' + end
    with held_input(cli, raw) as child:
        if not end:
            child.stdin.close()
        assert child.wait(timeout=4) == 0
        assert json.loads(child.stdout.read().decode('utf-8-sig'))['ok']


@pytest.fixture
def link():
    # A sandbox temp directory may contain forbidden shell characters.
    with tempfile.TemporaryDirectory(dir=ROOT, prefix='rpc-local-') as name:
        root = Path(name)
        cli, ledger = local_site(root)
        known = root/'known_hosts'
        known.touch()
        cfg = dict(entry=cli[0], config=cli[2], known_hosts=str(known), timeout_seconds=3,
                   host='fixture.invalid', user='offline', native_data_root=str(ledger.parent),
                   sftp_data_root='/fixture')
        calls = []

        def local_only(args, **kwargs):
            # Never execute SSH. Run the exact generated remote PowerShell invocation locally.
            assert args[0] == 'offline'
            calls.append(kwargs['input'])
            return subprocess.run(args[-1].split(), **kwargs)

        control = SSHControl(cfg, root/'scratch', runner=local_only)
        control.arguments = lambda tool: ['offline']
        yield control, ledger, calls


def test_interrupted_forwarder_exits_before_entry(link):
    control, ledger, _ = link
    raw = b'{"operation":"application.capabilities","arguments":{"tag":1}}\n'
    cmd, buf = control._rpc_command('application.capabilities', {'tag':1}, raw)
    assert buf == raw
    before = ledger.read_bytes()
    with held_input(cmd.split(), raw[:8]) as proc:
        assert proc.wait(timeout=5) == 81
        assert not proc.stdout.read()
    assert ledger.read_bytes() == before


def test_buffer_checksum_and_empty_input(link):
    control, ledger, _ = link
    before = ledger.read_bytes()
    raw = b'{"operation":"application.capabilities","arguments":{"tag":1}}\n'
    cmd, _ = control._rpc_command('application.capabilities', {'tag':1}, raw)
    for data, code in [(b'', 81), (raw.replace(b'application', b'APplication'), 82)]:
        result = subprocess.run(cmd.split(), input=data, capture_output=True, timeout=5)
        assert result.returncode == code and not result.stdout
    assert ledger.read_bytes() == before


def test_inline_poll_and_buffered_utf8(link):
    control, _, calls = link
    assert control.exchange('application.status', {})['ok']
    assert control.exchange('application.capabilities', {'tag':'离线'})['ok']
    assert calls[0] == b'' and '离线'.encode() in calls[1]


def test_lost_response_never_replays_start(link):
    control, _, calls = link
    def disconnected(args, **kwargs):
        calls.append(None)
        raise subprocess.TimeoutExpired('offline', 3)
    control.runner = disconnected
    with pytest.raises(WorkbenchError, match='未重发'):
        control.exchange('experiment.start', {'request':{'id':'offline'}})
    assert calls == [None]
