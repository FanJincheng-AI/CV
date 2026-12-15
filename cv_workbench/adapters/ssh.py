"""OpenSSH control and SFTP transfer. Authentication never prompts inside MCP."""
from hashlib import sha256
from base64 import b64encode
import json
import ntpath
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4
from ..errors import WorkbenchError
from ..storage import atomic_bytes, native_path, parse_json


def fail(code, message):
    raise WorkbenchError(code, message)


def windows_path(value):
    if not isinstance(value, str) or not re.match(r'^[A-Za-z]:[\\/]', value) or any(c in value for c in '"\'`$%!*?[]&|<>^();\r\n\0'):
        fail('SSH_CONFIG_INVALID', '远端程序/配置需要Windows绝对路径，不能含命令字符')
    return ntpath.normpath(value)


def quote(value):
    if any(c in str(value) for c in '\r\n\0'): fail('INVALID_ARTIFACT', '路径含控制字符')
    return '"'+str(value).replace('\\', '/').replace('"', '\\"')+'"'


class SSHControl:
    def __init__(self, config, scratch, progress=lambda message: None, runner=subprocess.run):
        required={'entry','config','host','user','known_hosts','native_data_root','sftp_data_root'}
        if not isinstance(config,dict) or not required.issubset(config) or any(not isinstance(config[k],str) or not config[k] for k in required):
            fail('SSH_CONFIG_INVALID','SSH配置缺少入口、账号、指纹文件或两种数据目录；请按连接模板填写')
        self.config, self.progress, self.runner = config, progress, runner
        self.scratch = Path(scratch); self.scratch.mkdir(parents=True, exist_ok=True)
        self.entry, self.machine_config = windows_path(config['entry']), windows_path(config['config'])
        self.host, self.user = config['host'], config['user']
        if not re.fullmatch(r'[A-Za-z0-9_.:-]+', self.host) or self.host.startswith('-') or not re.fullmatch(r'[\w.\\-]+', self.user):
            fail('SSH_CONFIG_INVALID', 'SSH主机或账号无效')
        self.port = config.get('port', 22)
        if type(self.port) is not int or not 1<=self.port<=65535: fail('SSH_CONFIG_INVALID', 'SSH端口无效')
        self.known = Path(config['known_hosts'])
        if not self.known.is_absolute() or not self.known.is_file(): fail('SSH_CONFIG_INVALID', '需要已核对指纹的known_hosts绝对路径')
        self.identity = config.get('identity_file')
        if self.identity and (not Path(self.identity).is_absolute() or not Path(self.identity).is_file()): fail('SSH_CONFIG_INVALID', '私钥文件不存在')
        self.shell = config.get('remote_shell', 'cmd')
        if self.shell not in {'cmd','powershell'}: fail('SSH_CONFIG_INVALID', 'remote_shell只接受cmd或powershell')
        self.timeout = config.get('timeout_seconds', 30)
        if type(self.timeout) not in {int,float} or not 1<=self.timeout<=180: fail('SSH_CONFIG_INVALID', '超时须为1—180秒')
        self.ssh_config = self.scratch/'ssh_config'
        if not self.ssh_config.exists(): self.ssh_config.write_text('# CV owned configuration\n', encoding='ascii')

    def arguments(self, tool):
        exe = shutil.which(tool)
        if not exe: fail('SSH_CLIENT_MISSING', '需要当前Agent主机上的OpenSSH客户端（ssh和sftp）')
        args = [exe,'-F',str(self.ssh_config),'-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',
                '-o','UserKnownHostsFile='+quote(self.known.as_posix()),'-o','GlobalKnownHostsFile='+os.devnull,
                '-o','ConnectTimeout=10','-o','ConnectionAttempts=1','-o','ForwardAgent=no',
                '-o','ClearAllForwardings=yes','-o','LogLevel=ERROR']
        if self.identity: args += ['-i',self.identity,'-o','IdentitiesOnly=yes']
        if tool=='ssh': return args+['-T','-p',str(self.port),'-l',self.user,self.host]
        return args+['-P',str(self.port),'-b','-',self.user+'@'+self.host]

    def run(self, args, payload, *, description='SFTP 文件传输'):
        try: return self.runner(args,input=payload,capture_output=True,timeout=self.timeout)
        except subprocess.TimeoutExpired as exc:
            raise WorkbenchError('TRANSPORT_ERROR',f'{description} 超过 {self.timeout} 秒未返回。未重发，请先核对原任务。') from exc
        except OSError as exc:
            raise WorkbenchError('TRANSPORT_ERROR',f'{description} 本机连接进程异常，未重发，请核对连接。') from exc

    def _rpc_command(self, operation, arguments, raw):
        # Do not let CVEntry.Console.Read wait on a lost SSH stdin channel.
        # Only public polling envelopes may be sent on the command line.
        # Buffer and verify all other payloads before starting the RPC process.
        inline = ((operation in ('application.status','application.capabilities') and arguments=={})
                  or (operation=='events.read' and isinstance(arguments,dict)
                      and set(arguments)=={'after'} and type(arguments['after']) is int
                      and 0<=arguments['after']<=2**63-1))
        if inline:
            receive = "$b=[Convert]::FromBase64String('"+b64encode(raw).decode('ascii')+"')"
        else:
            limit = max(500, min(15000, int(self.timeout*600)))
            receive = f"""
$b=New-Object byte[] {len(raw)}
$inputStream=[Console]::OpenStandardInput()
$watch=[Diagnostics.Stopwatch]::StartNew()
$i=0
while($i -lt $b.Length){{
    $left={limit}-[int]$watch.ElapsedMilliseconds
    if($left -le 0){{exit 81}}
    $read=$inputStream.ReadAsync($b,$i,$b.Length-$i)
    if(!$read.Wait($left) -or $read.Result -le 0){{exit 81}}
    $i+=$read.Result
}}
if([BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($b)).Replace('-','') -ne '{sha256(raw).hexdigest()}'){{exit 82}}
"""
        # The paths have passed windows_path(). Pass raw UTF-8 without
        # PowerShell console conversion. Inherit stdout/stderr from SSH.
        script=f"""
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
{receive}
$p=New-Object System.Diagnostics.Process
$p.StartInfo.FileName='{self.entry}'
$p.StartInfo.Arguments='--config "{self.machine_config}" rpc'
$p.StartInfo.UseShellExecute=$false
$p.StartInfo.RedirectStandardInput=$true
if(!$p.Start()){{exit 83}}
try {{
    $pipe=$p.StandardInput.BaseStream
    try {{ $pipe.Write($b,0,$b.Length) }} finally {{ $pipe.Close() }}
    $p.WaitForExit()
    exit $p.ExitCode
}} finally {{ $p.Dispose() }}
"""
        cmd='powershell.exe -NoLogo -NoProfile -NonInteractive -EncodedCommand '+b64encode(script.encode('utf-16le')).decode('ascii')
        if len(cmd)>8000:fail('SSH_CONFIG_INVALID','远端配置路径过长，未发出请求')
        return cmd, b'' if inline else raw

    def exchange(self, operation, arguments):
        allowed={'application.status','application.connect','application.capabilities','application.invoke','input.commit','experiment.start',
                 'experiment.status','experiment.pause','experiment.resume','experiment.cancel','experiment.stop',
                 'events.read','artifact.list','artifact.resolve'}
        if operation not in allowed: fail('OPERATION_UNAVAILABLE','不是已接入的CV操作')
        raw=(json.dumps({'operation':operation,'arguments':arguments},ensure_ascii=False,allow_nan=False)+'\n').encode('utf8')
        if len(raw)>2_000_000: fail('MESSAGE_TOO_LARGE','请求超过2MB')
        cmd,payload=self._rpc_command(operation,arguments,raw)
        r=self.run(self.arguments('ssh')+[cmd],payload,description='SSH '+operation)
        if r.returncode in {81,82}:
            fail('TRANSPORT_ERROR',f'SSH {operation} 输入不完整或校验失败，本次未启动远端 RPC。')
        if r.returncode not in {0,2} or len(r.stdout)>2_000_000: fail('TRANSPORT_ERROR','SSH未返回CV回执；检查密钥、指纹、路径和权限')
        try: reply=parse_json(r.stdout.lstrip(b'\xef\xbb\xbf'))
        except WorkbenchError as exc: raise WorkbenchError('TRANSPORT_ERROR','远端没有返回有效CV协议JSON') from exc
        if not isinstance(reply,dict) or reply.get('protocol')!='cv-machine/1': fail('TRANSPORT_ERROR','远端协议不匹配')
        return reply


class SSHFiles:
    def __init__(self, control):
        self.control,self.binding=control,None
        self.root=control.config['sftp_data_root'].rstrip('/')
        if not self.root.startswith('/') or '\\' in self.root or any(x in self.root for x in ['..','*','?','[',']','"','\n','\r']):
            fail('SSH_CONFIG_INVALID','SFTP根须为实测绝对路径，不接受通配符或上级目录')
        self.expected_native=windows_path(control.config['native_data_root'])

    def call(self, op, **args):
        r=self.control.exchange(op,args)
        if not r.get('ok'): fail(r.get('error',{}).get('code','SOURCE_ERROR'),r.get('error',{}).get('message','远端错误'))
        return r['data']

    def batch(self, commands, tolerate=False):
        r=self.control.run(self.control.arguments('sftp'),('\n'.join(commands)+'\n').encode('utf8'))
        if r.returncode and not tolerate: fail('TRANSPORT_ERROR','SFTP未完成；检查映射/权限/认证，失败只补传文件')
        return r.returncode==0

    def get(self, remote, destination, tolerate=False):
        return self.batch(['get '+quote(remote)+' '+quote(destination)],tolerate)

    def bind(self):
        health=self.call('application.status')
        if ntpath.normcase(ntpath.normpath(health.get('transfer',{}).get('data_root','')))!=ntpath.normcase(self.expected_native):
            fail('EXECUTION_STORE_CHANGED','远端数据目录与配置不一致')
        with TemporaryDirectory(dir=self.control.scratch) as tmp:
            p=Path(tmp)/'identity.json';self.get(self.root+'/transfer-identity.json',p);identity=parse_json(p.read_bytes())
        binding=(health['machine_id'],health['store_id'])
        if identity.get('machine_id')!=binding[0] or identity.get('store_id')!=binding[1]: fail('MACHINE_IDENTITY_MISMATCH','SFTP目录不属于SSH返回的执行库')
        if self.binding and self.binding!=binding: fail('EXECUTION_STORE_CHANGED','文件传输执行库已改变')
        self.binding=binding

    def stage(self, task_id, files):
        if not re.fullmatch('[0-9a-f]{32}',task_id) or set(files)!={'original.json','request.json'}: fail('INVALID_INPUT_FILE','只允许当前任务两个具名输入文件')
        self.bind();self.control.progress('正在上传本轮原JSON和请求；暂存不会开始实验')
        folder=self.root+'/incoming/'+task_id
        self.batch(['-mkdir '+quote(folder)])
        with TemporaryDirectory(dir=self.control.scratch) as tmp:
            for name,source in files.items():
                raw=native_path(source).read_bytes()
                if len(raw)>2_000_000: fail('INPUT_TOO_LARGE','任务文件超过2MB')
                final=folder+'/'+name;check=Path(tmp)/'remote.json'
                if self.get(final,check,True):
                    if check.read_bytes()!=raw: fail('IDEMPOTENCY_CONFLICT','原任务输入已存在且不同')
                    continue
                local=Path(tmp)/name;local.write_bytes(raw);partial=folder+'/'+uuid4().hex+'.part'
                self.batch(['put '+quote(local)+' '+quote(partial)])
                # Force legacy SFTP rename: the default OpenSSH POSIX extension
                # can replace a destination, violating immutable task staging.
                self.batch(['rename -l '+quote(partial)+' '+quote(final)],True)
                self.get(final,check)
                if check.read_bytes()!=raw: fail('IDEMPOTENCY_CONFLICT','任务文件发布冲突')
                self.control.progress('已上传并校验：'+name)
        result=self.call('input.commit',task_id=task_id)
        self.control.progress('远端输入已暂存；下一步提交显式开始请求')
        return result

    def fetch(self, task_id, artifact_id, destination):
        if not re.fullmatch('[0-9a-f]{32}',task_id): fail('INVALID_ARTIFACT','任务号无效')
        self.bind();entry=self.call('artifact.resolve',task_id=task_id,artifact_id=artifact_id)
        relative=entry.get('relative_path','')
        if (entry.get('task_id')!=task_id or entry.get('artifact_id')!=artifact_id or not relative.startswith(f'tasks/{task_id}/output/')
                or '..' in PurePosixPath(relative).parts or any(c in relative for c in '\\:*?[]"\r\n\0')):
            fail('INVALID_ARTIFACT','产物引用越界或不属于本任务')
        if type(entry.get('size')) is not int or not 0<=entry['size']<=64_000_000: fail('ARTIFACT_TOO_LARGE','文件大小无效或超过64MB')
        self.control.progress('正在取回本轮结果：'+artifact_id)
        with TemporaryDirectory(dir=self.control.scratch) as tmp:
            local=Path(tmp)/'result.bin'
            self.get(self.root+'/'+relative,local);raw=local.read_bytes()
        if len(raw)!=entry['size'] or sha256(raw).hexdigest()!=entry['sha256']: fail('ARTIFACT_CHECKSUM_MISMATCH','结果校验失败；只补传，不重做实验')
        atomic_bytes(destination,raw)
        self.control.progress('结果已取回，大小及SHA256通过：'+artifact_id)
