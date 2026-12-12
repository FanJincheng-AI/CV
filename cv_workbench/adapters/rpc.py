"""Future execution layer uses this same Machine contract over an injected transport."""
from ..errors import WorkbenchError


class RpcMachine:
    def __init__(self, machine_id, control=None, artifacts=None):
        self.machine_id, self.transport, self.artifacts = machine_id, control, artifacts

    def _call(self, endpoint, **arguments):
        if self.transport is None:
            raise WorkbenchError("TRANSPORT_NOT_CONFIGURED", "远端传输适配器尚未配置；不会回退为模拟执行")
        reply = self.transport.exchange(endpoint, arguments)
        if not isinstance(reply, dict) or reply.get("protocol") != "cv-machine/1" or reply.get("machine_id") != self.machine_id:
            raise WorkbenchError("MACHINE_IDENTITY_MISMATCH", "远端协议或机器身份不匹配")
        if reply.get("ok") is not True:
            error = reply.get("error", {})
            raise WorkbenchError(error.get("code", "SOURCE_ERROR"), error.get("message", "远端操作失败"))
        if not isinstance(reply.get("data"), dict):
            raise WorkbenchError("SOURCE_PROTOCOL_ERROR", "远端成功响应必须包含对象data")
        return reply["data"]

    def health(self): return self._call("application.status")
    def connect_application(self): return self._call("application.connect")
    def capabilities(self): return self._call("application.capabilities")
    def stage(self, task_id, files):
        if self.artifacts is None:
            raise WorkbenchError("TRANSPORT_NOT_CONFIGURED", "输入文件传输适配器尚未配置")
        return self.artifacts.stage(task_id, files)
    def submit(self, request): return self._call("experiment.start", request=request)
    def status(self, task_id): return self._call("experiment.status", task_id=task_id)
    def control(self, task_id, action, expected_version=None,require_safe_recovery=False):
        values=dict(task_id=task_id,expected_version=expected_version)
        if require_safe_recovery:values['require_safe_recovery']=True
        return self._call("experiment." + action,**values)
    def events(self, after): return self._call("events.read", after=after)
    def manifest(self, task_id): return self._call("artifact.list", task_id=task_id)
    def fetch(self, task_id, artifact_id, destination):
        if self.artifacts is None:
            raise WorkbenchError("TRANSPORT_NOT_CONFIGURED", "文件传输适配器尚未配置")
        self.artifacts.fetch(task_id, artifact_id, destination)
    def invoke(self, operation, arguments): return self._call("application.invoke", operation=operation, arguments=arguments)
