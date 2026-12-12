"""Explicit, reviewable Codex config fragment. Never overwrite the user's global profile."""
import json
from pathlib import Path
import sys

from ..errors import WorkbenchError
from ..storage import atomic_bytes


def mcp_text(workspace, key_env=None):
    entry = Path(__file__).resolve().parents[1] / "run.py"
    literal = lambda value: json.dumps(str(value).replace("\\", "/"), ensure_ascii=False)
    return "\n".join([
        "[mcp_servers.cv]", "command = " + literal(sys.executable),
        "args = [" + ", ".join(literal(v) for v in (entry, "--workspace", workspace.config_path, "mcp")) + "]",
        "startup_timeout_sec = 30", "tool_timeout_sec = 180", "", "[mcp_servers.cv.env]", 'PYTHONUTF8 = "1"',
        *( [literal(key_env) + ' = ""'] if key_env else []), "",
    ])


def export_config(workspace, output):
    output = Path(output).resolve()
    if output.exists():
        raise WorkbenchError("OUTPUT_EXISTS", "配置片段已存在，拒绝覆盖")
    atomic_bytes(output, mcp_text(workspace).encode("utf8"))
    return {"ok": True, "config_fragment": str(output), "global_config_changed": False,
            "note": "仅导出CV工具；Pi使用独立pi.json与环境变量密钥，不沿用桌面登录"}
