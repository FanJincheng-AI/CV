"""Explicit model/tool smoke check. The normal no-cost check never calls this."""
from queue import Empty
import time

from .client import CodexClient
from .runtime import prepare
from ..errors import WorkbenchError


def probe(workspace, *, observer=None):
    runtime = prepare(workspace, require_key=True)
    command = runtime.command[:-1] + ["-c", 'mcp_servers.cv.enabled_tools=["cv_application_status"]', "app-server"]
    with CodexClient(command, str(workspace.config_path.parent), env=runtime.env) as client:
        client.initialize()
        thread = client.request("thread/start", {"cwd": str(workspace.config_path.parent), "ephemeral": True,
                "approvalPolicy": "never", "sandbox": "read-only",
                "developerInstructions": "Compatibility test only. Call cv_application_status exactly once, then say CV_PROBE_OK. Do not use other tools or start any experiment."})["thread"]["id"]
        inventory = client.request("mcpServerStatus/list", {"threadId": thread})
        available = next((row.get("tools", {}) for row in inventory["data"] if row["name"] == "cv"), {})
        if not available:
            raise WorkbenchError("PROBE_MCP_NOT_READY", "兼容测试未发现CV只读工具，请先运行check-codex")
        turn = client.request("turn/start", {"threadId": thread, "input": [{"type": "text", "text": "Run the compatibility test."}]})["turn"]["id"]
        deadline = time.monotonic() + 90
        text, called, succeeded = "", False, False
        while time.monotonic() < deadline:
            try: event = client.events.get(timeout=0.2)
            except Empty: continue
            method, params = event.get("method"), event.get("params", {})
            if params.get("threadId", thread) != thread: continue
            if observer: observer(event)
            if "id" in event:
                client.request("turn/interrupt", {"threadId": thread, "turnId": turn})
                raise WorkbenchError("PROBE_UNEXPECTED_REQUEST", "兼容测试遇到非预期权限/交互请求；已中断模型，不涉及实验")
            if method == "item/agentMessage/delta": text += params.get("delta", "")
            if method in {"item/started", "item/completed"}:
                item = params.get("item", {})
                if item.get("type") == "mcpToolCall" and item.get("server") == "cv" and item.get("tool") == "cv_application_status":
                    called = True
                    if method == "item/completed": succeeded = item.get("status") == "completed" and not item.get("error") and not (item.get("result") or {}).get("isError", False)
            if method == "turn/completed":
                ok = called and succeeded and "CV_PROBE_OK" in text and params["turn"]["status"] == "completed"
                return {"ok": ok, "model_called": True, "responses_stream_verified": bool(text),
                        "cv_tool_called": called, "cv_tool_succeeded": succeeded, "experiment_started": False}
            if method == "client/closed": raise WorkbenchError("PROBE_CONNECTION_CLOSED", "模型兼容测试连接中断")
        client.request("turn/interrupt", {"threadId": thread, "turnId": turn})
        raise WorkbenchError("PROBE_TIMEOUT", "模型兼容测试超时；已请求中断，不自动重试")
