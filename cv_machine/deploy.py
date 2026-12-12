"""One-command A-to-B r6 first installation using an A-owned machine.json."""
import argparse
import base64
import copy
from hashlib import sha256
import json
import ntpath
import re
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PACKAGE = ROOT/'releases/cv-machine-v16-20261209-r12-3-unified-entry/CV_Machine.zip'
sys.path.insert(0, str(ROOT))
from cv_workbench.adapters.ssh import SSHControl, SSHFiles, windows_path
from cv_workbench.storage import load, save


def ps_literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def new_report_directory():
    return ROOT/'notes/deploy-v6-runs'/uuid4().hex


class Remote:
    def __init__(self, control): self.control = control

    def powershell(self, source):
        encoded = base64.b64encode(source.encode('utf-16le')).decode('ascii')
        args = self.control.arguments('ssh') + ['powershell.exe -NoProfile -NonInteractive -EncodedCommand ' + encoded]
        try:
            reply = subprocess.run(args, input=b'', capture_output=True, timeout=180)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError('SSH部署响应超时，远端结果不确定。保留报告，重跑预检；不会自动重发写入。') from exc
        try:
            data = json.loads(reply.stdout.decode('utf-8-sig'))
        except (ValueError, UnicodeError) as exc:
            raise RuntimeError('SSH未返回部署回执：'+reply.stderr.decode('utf8',errors='replace')[-800:]) from exc
        if reply.returncode or not data.get('ok'):
            raise RuntimeError(data.get('message', '远端部署失败'))
        return data

    def stage(self):
        result = self.powershell("[Console]::OutputEncoding=New-Object Text.UTF8Encoding($false); $ErrorActionPreference='Stop'; $p=Join-Path $env:TEMP ('CVDeploy-'+[guid]::NewGuid().ToString('N')); New-Item -ItemType Directory -Path $p -ErrorAction Stop|Out-Null; @{ok=$true;stage=$p}|ConvertTo-Json -Compress")
        path = windows_path(result['stage'])
        if not ntpath.basename(path).startswith('CVDeploy-'):
            raise RuntimeError('远端暂存目录无效')
        return path

    def upload(self, stage, files):
        remote = '/' + stage.replace('\\', '/')
        lines = []
        for local, name in files:
            if '"' in str(local) or name not in {'Deploy-Remote.ps1','request.json','CV_Machine.zip'}:
                raise ValueError('上传文件名无效')
            lines.append(f'put "{Path(local).resolve().as_posix()}" "{remote}/{name}"')
        reply = self.control.run(self.control.arguments('sftp'), ('\n'.join(lines)+'\n').encode('utf8'))
        if reply.returncode:
            raise RuntimeError('SFTP上传失败：'+reply.stderr.decode('utf8',errors='replace')[-800:])

    def execute(self, stage, mode):
        script = ntpath.join(stage, 'Deploy-Remote.ps1')
        request = ntpath.join(stage, 'request.json')
        return self.powershell("[Console]::OutputEncoding=New-Object Text.UTF8Encoding($false); & ([scriptblock]::Create([IO.File]::ReadAllText("+ps_literal(script)+",[Text.Encoding]::UTF8))) -RequestPath "+ps_literal(request)+" -Mode "+ps_literal(mode))


def package_facts(path):
    with zipfile.ZipFile(path) as stream:
        manifest = json.loads(stream.read('CV_Machine/package-manifest.json'))
        for name, expected in manifest['files'].items():
            if name.startswith(('/', '\\')) or '..' in Path(name).parts or ':' in name:
                raise ValueError('发布清单含非法路径')
            if sha256(stream.read('CV_Machine/'+name)).hexdigest() != expected:
                raise ValueError('发布包文件校验失败：'+name)
        return dict(archive_sha256=sha256(path.read_bytes()).hexdigest(),
                    entry_sha256=manifest['files']['bin/CVEntry.exe'],
                    application_sha256=manifest['files']['application-overlay/自动化CV测试平台_Remote.exe'])


def package_info(path):
    """Resolve and verify one local package without creating any remote transport."""
    path = Path(path).resolve()
    facts = package_facts(path)
    with zipfile.ZipFile(path) as stream:
        release = json.loads(stream.read('CV_Machine/package-manifest.json'))['release']
    return dict(package=str(path), release=release, is_default=path == DEFAULT_PACKAGE.resolve(),
                default_package=str(DEFAULT_PACKAGE.resolve()), **facts)


def prepare_request(connection, package, **options):
    t = connection['transport']
    return dict(config_path=windows_path(t['config']), entry_path=windows_path(t['entry']),
                expected_data_root=windows_path(t['native_data_root']),
                machine_id=connection['machine_id'], **package_facts(package), **options)


def first_install_config(path, connection):
    """Validate B paths as Windows paths; never resolve them on the A filesystem."""
    config = load(path)
    if config.get('schema') != 'cv-machine-config/1' or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',config.get('machine_id','')):
        raise ValueError('请在A端machine.json填写正确schema和machine_id。')
    if config.get('potential_unit') not in {'V','mV'} or config.get('current_unit') not in {'A','mA'}:
        raise ValueError('请先在A端machine.json填写真实CSV的potential_unit和current_unit。')
    if type(config.get('execution_enabled')) is not bool or config.get('expected_source_evidence') != 'v15_source_gui':
        raise ValueError('machine.json需要布尔execution_enabled及v15_source_gui证据类型。')
    app = windows_path(config.get('application',''))
    native = windows_path(config.get('native_root',''))
    if ntpath.normcase(ntpath.dirname(app)) != ntpath.normcase(native) or ntpath.basename(app) != '自动化CV测试平台_Remote.exe':
        raise ValueError('application须是B端原仪器目录中的自动化CV测试平台_Remote.exe，native_root是该目录。')
    effective = copy.deepcopy(connection)
    effective['machine_id'] = config['machine_id']
    base = ntpath.dirname(windows_path(effective['transport']['config']))
    for key in ['data_root','bridge_root']:
        if not isinstance(config.get(key),str) or not config[key].strip():
            raise ValueError('machine.json缺少'+key)
        windows_path(ntpath.normpath(ntpath.join(base,config[key])))
    data = ntpath.normpath(ntpath.join(base,config['data_root']))
    effective['transport'].update(native_data_root=data.replace('\\','/'),sftp_data_root='/'+data.replace('\\','/'))
    fingerprint = sha256(json.dumps(config,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode('utf8')).hexdigest()
    return config,effective,fingerprint


def run_deployment(remote, stage, request, request_file, package, script, save_report, *, inspect_only=False):
    remote.upload(stage, [(request_file,'request.json'),(script,'Deploy-Remote.ps1')])
    before = remote.execute(stage, 'Inspect')
    if not before.get('ok') or before.get('phase') != 'inspect':
        raise RuntimeError('远端没有返回有效预检回执，未继续安装。')
    save_report('inspected', before)
    if inspect_only: return before
    request['expected_store_id'] = before.get('store_id')
    save(request_file, request)
    remote.upload(stage, [(request_file,'request.json'),(package,'CV_Machine.zip')])
    result = remote.execute(stage, 'Apply')
    if (not result.get('ok') or result.get('phase') != 'installed'
            or not isinstance(result.get('result'), dict) or not result['result'].get('store_id')):
        raise RuntimeError('远端没有返回有效安装回执；结果需核对，未继续连接或启动。')
    save_report('installed', result)
    if before.get('store_id') and result['result']['store_id'] != before['store_id']:
        raise RuntimeError('远端返回不同store_id，禁止继续连接或实验。')
    return result


def main():
    parser = argparse.ArgumentParser(description='按A端machine.json从零安装B端v6，不依赖旧部署，不提交实验')
    parser.add_argument('--connection', type=Path, default=ROOT/'cv_workbench/ssh-connection.lab.json')
    parser.add_argument('--machine-config', type=Path, default=ROOT/'cv_machine/deploy-config/machine.json', help='A端填写的B端现场配置，首次安装的配置来源')
    parser.add_argument('--upgrade-existing', action='store_true', help='可选旧版升级模式；读取B端旧配置')
    parser.add_argument('--workspace', type=Path, help='默认首次安装用lab-v6，升级用lab-ssh；不覆盖旧工作区')
    parser.add_argument('--pi-config', type=Path, help='可选旧Pi配置；CV部署本身不需要模型或Pi')
    parser.add_argument('--check-pi', action='store_true', help='显式检查可选旧Pi；默认只验收CV工具接口')
    parser.add_argument('--package', type=Path, default=DEFAULT_PACKAGE, help='配套部署包；省略时使用当前默认包，不自动回退旧版')
    parser.add_argument('--allow-archive-package',action='store_true',help='维护模式：明确允许部署非当前包；日常入口默认拒绝历史包')
    parser.add_argument('--package-info', action='store_true', help='仅显示本机所选包版本、路径与校验值；不读取连接配置、不连接B')
    parser.add_argument('--inspect-only', action='store_true', help='只预检（B端仅新增暂存文件），不更新、不启动GUI')
    parser.add_argument('--configure-only', action='store_true', help='安装并校验，不启动可见CV')
    parser.add_argument('--initialize-new-store', action='store_true', help='仅用于明确的新部署；不冒充原实验恢复')
    parser.add_argument('--application', help='旧配置缺失时必须明确填写B端Remote.exe实际绝对路径')
    parser.add_argument('--potential-unit', choices=['V','mV'])
    parser.add_argument('--current-unit', choices=['A','mA'])
    parser.add_argument('--enable-execution', action='store_true', help='显式开启执行许可；仍不提交实验')
    args = parser.parse_args()
    if args.package_info:
        try:
            print(json.dumps(package_info(args.package), ensure_ascii=False, indent=2))
        except Exception as error:
            print('本机部署包核对失败：'+str(error), file=sys.stderr)
            raise SystemExit(2)
        return
    if args.package.resolve()!=DEFAULT_PACKAGE.resolve() and not args.allow_archive_package:
        raise SystemExit('非当前部署包已拦截；日常请使用默认版本。只读审阅可用 --package-info，历史维护须明确 --allow-archive-package。')
    report_dir = new_report_directory()
    report_dir.mkdir(parents=True)
    report = {'ok':False,'experiment_started':False,'report_directory':str(report_dir)}
    def record(phase, data):
        report.update(phase=phase)
        report[phase] = data
        save(report_dir/'report.json', report)
    try:
        report['package'] = package_info(args.package)
        print('本次部署包（'+('默认' if report['package']['is_default'] else '显式指定，非默认包')+'）：'+report['package']['release']+'；路径：'+report['package']['package'], flush=True)
        connection = load(args.connection)
        machine_config = None
        fingerprint = None
        if not args.upgrade_existing:
            if args.enable_execution or args.application or args.potential_unit or args.current_unit:
                raise ValueError('首次安装以machine.json为准，请直接在其中填写路径、单位和execution_enabled。')
            machine_config,connection,fingerprint = first_install_config(args.machine_config.resolve(),connection)
        workspace_file = (args.workspace or ROOT/('cv_workbench/workspaces/lab-ssh/workspace.json' if args.upgrade_existing else 'cv_workbench/workspaces/lab-v6/workspace.json')).resolve()
        effective_connection = report_dir/'connection.json'
        save(effective_connection,connection)
        if workspace_file.exists():
            from cv_workbench.workspace import Workspace
            workspace = Workspace.open(workspace_file)
            if workspace.machine.get('kind') != 'rpc' or workspace.machine['machine_id'] != connection['machine_id']:
                raise RuntimeError('现有A端工作区不是该真实实验端；不覆盖。')
            old = workspace.machine['transport']
            for key in ['host','user','port','entry','config','native_data_root','sftp_data_root']:
                if old.get(key) != connection['transport'].get(key):
                    raise RuntimeError('工作区与连接文件不一致：'+key+'；先核对目标，不自动改写。')
        if args.application: windows_path(args.application)
        if args.check_pi:
            from cv_workbench.pi.runtime import validate as validate_pi
            pi_source = workspace_file.with_name('pi.json') if workspace_file.exists() else args.pi_config
            if pi_source is None:
                raise ValueError('--check-pi需要显式提供--pi-config；CV部署无需该选项。')
            validate_pi(load(pi_source.resolve()), require_model=True)
        elif args.pi_config is not None:
            load(args.pi_config.resolve())  # Explicit optional input must exist before changing B.
        request = prepare_request(connection,args.package.resolve(),initialize_new_store=not args.upgrade_existing or args.initialize_new_store,
            clean_install=not args.upgrade_existing,machine_config=machine_config,config_fingerprint=fingerprint,
            application=args.application,potential_unit=args.potential_unit,current_unit=args.current_unit,
            enable_execution=args.enable_execution)
        save(report_dir/'request.json', request)
        print('正在用已配置公钥连接B端；不会保存或复用手工SSH窗口中的密码。',flush=True)
        control = SSHControl(connection['transport'], report_dir/'ssh')
        control.timeout = 180
        remote = Remote(control)
        stage = remote.stage()
        record('staged', {'remote_stage':stage})
        run_deployment(remote,stage,request,report_dir/'request.json',args.package.resolve(),
                       ROOT/'cv_machine/scripts/Deploy-Remote.ps1',record,inspect_only=args.inspect_only)
        if args.inspect_only:
            report.update(ok=True,ready_to_experiment=False)
            return
        files = SSHFiles(control)
        files.bind()
        health = files.call('application.status')
        if health['machine_id'] != connection['machine_id'] or health['store_id'] != report['installed']['result']['store_id']:
            raise RuntimeError('SSH/SFTP校验身份与部署回执不同。')
        record('transfer_verified',health)
        if not workspace_file.exists():
            configure_args = [sys.executable,str(ROOT/'cv_workbench/configure_ssh.py'),
                '--connection',str(effective_connection),'--output',str(workspace_file.parent)]
            if args.pi_config is not None:
                configure_args += ['--pi-config',str(args.pi_config.resolve())]
            subprocess.run(configure_args,check=True,timeout=120)
        from cv_workbench.workspace import Workspace
        from cv_workbench.service import Workbench
        workbench = Workbench(Workspace.open(workspace_file))
        if not args.configure_only:
            print('安装完成，正在请求显示B端CV；可能连接设备，不开始实验。',flush=True)
            record('gui_verified',workbench.connect_application())
        subprocess.run([sys.executable,str(ROOT/'cv_workbench/run.py'),'--workspace',str(workspace_file),'check-interface'],check=True,timeout=90)
        if args.check_pi:
            subprocess.run([sys.executable,str(ROOT/'cv_workbench/run.py'),'--workspace',str(workspace_file),'check-codex'],check=True,timeout=90)
        report.update(ok=True,tool_interface_ready=True,pi_checked=args.check_pi,
                      external_host_checked=False,execution_enabled=workbench.connect()['execution_enabled'])
        print('CV部署与工具接口检查完成；外部Pi的接入和模型检查独立进行。')
        print('MCP stdio启动参数：'+json.dumps([sys.executable,str(ROOT/'cv_workbench/run.py'),
              '--workspace',str(workspace_file),'mcp'],ensure_ascii=False))
        if not report['execution_enabled']:
            print('machine.json中的执行许可为关闭。开启方法见一键部署说明；仍不会自动提交实验。')
    except Exception as error:
        report['error'] = str(error)
        print('未完成：'+str(error),file=sys.stderr)
        raise SystemExit(2)
    finally:
        save(report_dir/'report.json',report)
        print('部署记录：'+str(report_dir/'report.json'))


if __name__ == '__main__': main()
