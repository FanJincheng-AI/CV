"""Exercise the future remote protocol locally; SSH/SFTP will replace these two adapters."""
from pathlib import Path
import os
import shutil
import subprocess

from ..errors import WorkbenchError
from ..storage import atomic_bytes, confined, exclusive_file, parse_json


class ProcessControl:
    def __init__(self, entry, config, timeout=30):
        self.entry, self.config = Path(entry), Path(config)
        if not all(path.is_absolute() and path.is_file() for path in (self.entry, self.config)):
            raise WorkbenchError("TRANSPORT_CONFIG_INVALID", "本机协议验证需要现有入口与配置的绝对路径")
        self.timeout = timeout

    def exchange(self, operation, arguments):
        import json
        message = json.dumps({"operation": operation, "arguments": arguments}, ensure_ascii=False, allow_nan=False)
        if len(message.encode('utf8')) > 2_000_000:
            raise WorkbenchError("MESSAGE_TOO_LARGE", "控制请求超过2MB")
        environment = {key: value for key, value in os.environ.items()
                       if not key.startswith(('CV_', 'OPENAI_', 'CODEX_'))}
        try:
            result = subprocess.run([str(self.entry), '--config', str(self.config), 'rpc'], input=message+'\n',
                                    capture_output=True, encoding='utf-8-sig', timeout=self.timeout, env=environment)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise WorkbenchError("TRANSPORT_ERROR", "本机入口连接或回应待确认；请查询原任务，不要另建任务重试") from exc
        if result.returncode not in {0, 2} or len(result.stdout) > 2_000_000:
            raise WorkbenchError("TRANSPORT_ERROR", "入口进程异常；任务状态待确认")
        try:
            reply = parse_json(result.stdout.encode('utf8'))
        except WorkbenchError as exc:
            raise WorkbenchError("TRANSPORT_ERROR", "入口未返回有效JSON协议") from exc
        if not isinstance(reply, dict) or reply.get('protocol') != 'cv-machine/1':
            raise WorkbenchError("TRANSPORT_ERROR", "入口协议不匹配")
        return reply


class ProcessFiles:
    def __init__(self, control):
        self.control, self.binding = control, None

    def _call(self, operation, **arguments):
        reply = self.control.exchange(operation, arguments)
        if reply.get('ok') is not True:
            error = reply.get('error', {})
            raise WorkbenchError(error.get('code', 'SOURCE_ERROR'), error.get('message', '执行端返回错误'))
        return reply['data']

    def _root(self):
        health = self._call('application.status')
        transfer = health.get('transfer', {})
        if transfer.get('namespace_kind') != 'native_filesystem':
            raise WorkbenchError('TRANSPORT_CONFIG_INVALID', '仅支持本机文件验证；SFTP映射后续单独实现')
        root = Path(transfer.get('data_root', ''))
        if not root.is_absolute() or not root.is_dir():
            raise WorkbenchError('TRANSPORT_CONFIG_INVALID', '执行端数据目录无效')
        binding = (health['machine_id'], health['store_id'], str(root.resolve()))
        if self.binding is not None and self.binding != binding:
            raise WorkbenchError('EXECUTION_STORE_CHANGED', '文件传输目标执行库发生变化')
        self.binding = binding
        return root

    def stage(self, task_id, files):
        import re
        if not re.fullmatch('[0-9a-f]{32}', task_id) or set(files) != {'original.json', 'request.json'}:
            raise WorkbenchError('INVALID_INPUT_FILE', '只接受当前任务的两个具名输入文件')
        root = self._root()
        incoming = confined(root, f'incoming/{task_id}')
        incoming.mkdir(parents=True, exist_ok=True)
        with exclusive_file(incoming / '.stage.lock'):
            for name, source in files.items():
                target = confined(root, f'incoming/{task_id}/{name}')
                raw = Path(source).read_bytes()
                if len(raw) > 2_000_000: raise WorkbenchError('INPUT_TOO_LARGE', '输入文件超过2MB')
                if target.exists() and target.read_bytes() != raw:
                    raise WorkbenchError('IDEMPOTENCY_CONFLICT', '该任务暂存输入已经不同')
                if not target.exists(): atomic_bytes(target, raw)
        return self._call('input.commit', task_id=task_id)

    def fetch(self, task_id, artifact_id, destination):
        root = self._root()
        entry = self._call('artifact.resolve', task_id=task_id, artifact_id=artifact_id)
        if entry.get('task_id') != task_id or entry.get('artifact_id') != artifact_id:
            raise WorkbenchError('TASK_IDENTITY_MISMATCH', '文件引用不属于当前任务')
        relative = entry['relative_path']
        if not relative.startswith(f'tasks/{task_id}/output/'):
            raise WorkbenchError('INVALID_ARTIFACT', '文件引用越出当前任务结果目录')
        shutil.copyfile(confined(root, relative), destination)
