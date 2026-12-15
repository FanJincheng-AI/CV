"""Project-owned provider configuration around the unmodified standalone Codex CLI."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

from ..errors import WorkbenchError
from ..storage import atomic_bytes, digest, exclusive_file, load, save


PINNED_VERSION = "0.153.2"
KEY_ENV = "CV_MODEL_API_KEY"


def standalone_path():
    # Reuse an existing official npm CLI install. Never search desktop/PATH codex.exe.
    package = Path(os.environ.get("APPDATA", "")) / "npm/node_modules/@openai/codex"
    platform = "win32-arm64" if os.environ.get("PROCESSOR_ARCHITECTURE", "").upper() == "ARM64" else "win32-x64"
    triple = "aarch64-pc-windows-msvc" if platform.endswith("arm64") else "x86_64-pc-windows-msvc"
    candidate = package / f"node_modules/@openai/codex-{platform}/vendor/{triple}/bin/codex.exe"
    if os.name == "nt" and candidate.is_file(): return candidate.resolve()
    raise WorkbenchError("STANDALONE_CODEX_MISSING", "未找到独立CLI；请安装锁定版本或用 --runtime 指定独立可执行文件，不会借用桌面版")


def runtime_path(value):
    path = Path(value)
    if not path.is_absolute() or not path.is_file():
        raise WorkbenchError("RUNTIME_PATH_INVALID", "运行时必须是已存在的独立可执行文件绝对路径")
    path = path.resolve()
    if "windowsapps" in str(path).lower() or path.suffix.lower() in {".js", ".cmd", ".ps1", ".bat"}:
        raise WorkbenchError("STANDALONE_RUNTIME_REQUIRED", "请指定独立Codex原生程序，不使用桌面程序或shell启动脚本")
    return path


def initialize(workspace, *, runtime=None, base_url="", model="", key_env=KEY_ENV):
    target = workspace.config_path.parent / "pi.json"
    if target.exists(): raise WorkbenchError("PI_CONFIG_EXISTS", "已有Pi配置，拒绝覆盖；可直接编辑非密钥配置")
    values = {"schema": "cv-pi/1", "runtime": str(runtime_path(runtime) if runtime else standalone_path()),
              "runtime_version": PINNED_VERSION, "base_url": base_url.strip(), "model": model.strip(),
              "key_env": key_env, "wire_api": "responses"}
    validate(values, require_model=False)
    save(target, values)
    return {"config": str(target), "key_env": key_env, "key_written": False,
            "model_configured": bool(base_url and model), "desktop_required": False}


def validate(values, *, require_model):
    if set(values) != {"schema", "runtime", "runtime_version", "base_url", "model", "key_env", "wire_api"} or values["schema"] != "cv-pi/1":
        raise WorkbenchError("PI_CONFIG_INVALID", "Pi配置字段无效；密钥仅从配置的环境变量读取")
    runtime_path(values["runtime"])
    if values["wire_api"] != "responses":
        raise WorkbenchError("PROVIDER_PROTOCOL_UNSUPPORTED", "复用的Codex内核要求Responses协议")
    if not isinstance(values["key_env"], str) or not re.fullmatch(r"CV_[A-Z0-9_]+", values["key_env"]):
        raise WorkbenchError("KEY_ENV_INVALID", "请使用以CV_开头的独立密钥环境变量名")
    if not isinstance(values["runtime_version"], str) or not re.fullmatch(r"\d+\.\d+\.\d+", values["runtime_version"]):
        raise WorkbenchError("RUNTIME_VERSION_INVALID", "请明确锁定独立CLI版本")
    if not isinstance(values["model"], str) or not isinstance(values["base_url"], str):
        raise WorkbenchError("PI_CONFIG_INVALID", "模型与地址必须为字符串")
    if require_model and (not values["model"].strip() or not values["base_url"]):
        raise WorkbenchError("MODEL_NOT_CONFIGURED", "请先在pi.json填写中转站base_url和模型名，密钥放入指定环境变量")
    if values["base_url"]:
        url = urlsplit(values["base_url"])
        if not url.hostname or url.username or url.password or url.query or url.fragment or url.scheme not in {"https", "http"}:
            raise WorkbenchError("PROVIDER_URL_INVALID", "base_url须为不含凭据、查询参数的HTTP(S)接口地址")


@dataclass(frozen=True)
class Runtime:
    command: list
    env: dict
    identity: str
    home: Path
    settings: dict


def prepare(workspace, *, require_key=False, executable=None):
    config = workspace.config_path.parent / "pi.json"
    if not config.is_file():
        raise WorkbenchError("PI_NOT_CONFIGURED", "请先执行pi-init创建独立Pi配置；不沿用桌面账号")
    values = load(config)
    if executable is not None: values = {**values, "runtime": str(runtime_path(executable))}
    validate(values, require_model=require_key)
    # Inherit OS/proxy settings, not desktop authentication, provider overrides or API keys.
    allowed = {"SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
               "PROGRAMDATA", "TEMP", "TMP", "HOMEDRIVE", "HOMEPATH", "USERNAME", "LANG", "LC_ALL",
               "HOME", "TMPDIR", "USER", "LOGNAME", "TERM", "SSH_AUTH_SOCK",
               "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "SSL_CERT_FILE", "SSL_CERT_DIR"}
    env = {key: value for key, value in os.environ.items() if key.upper() in allowed}
    secret = os.environ.get(values["key_env"], "")
    if require_key and not secret.strip():
        raise WorkbenchError("MODEL_KEY_MISSING", f"缺少环境变量 {values['key_env']}；不会尝试账号登录")
    if secret: env[values["key_env"]] = secret
    home = workspace.root / "pi/codex"
    home.mkdir(parents=True, exist_ok=True)
    if (home / "auth.json").exists():
        raise WorkbenchError("PI_AUTH_FILE_PRESENT", "独立Pi目录出现auth.json，请核对来源；不会使用或删除账号凭据")
    env.update(CODEX_HOME=str(home), PYTHONUTF8="1")
    command = [str(runtime_path(values["runtime"]))]
    try:
        version = subprocess.run(command + ["--version"], env=env, capture_output=True, text=True, encoding="utf8", timeout=15)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise WorkbenchError("RUNTIME_CHECK_FAILED", "独立CLI版本检查失败，请检查可执行文件和权限") from exc
    if version.returncode or version.stdout.strip() != "codex-cli " + values["runtime_version"]:
        raise WorkbenchError("RUNTIME_VERSION_MISMATCH", "独立CLI实际版本与pi.json锁定版本不一致")
    from .config import mcp_text
    literal = lambda value: json.dumps(value, ensure_ascii=False)
    native = "\n".join([
        '# Generated from pi.json; credentials are never stored here.',
        'model_provider = "cv_relay"', 'model = ' + literal(values["model"] or "configure-model"),
        'web_search = "disabled"', '[analytics]', 'enabled = false', '[feedback]', 'enabled = false',
        '[agents]', 'enabled = false', '[features]', 'multi_agent_v2 = false', '[model_providers.cv_relay]', 'name = "CV relay"',
        'base_url = ' + literal(values["base_url"] or "https://configure.invalid/v1"),
        'env_key = ' + literal(values["key_env"]), 'wire_api = "responses"',
        'requires_openai_auth = false', 'request_max_retries = 0', 'stream_max_retries = 0',
        'stream_idle_timeout_ms = 180000', mcp_text(workspace, key_env=values["key_env"]), ""])
    with exclusive_file(home / ".config.lock"):
        atomic_bytes(home / "config.toml", native.encode("utf8"))
    return Runtime(command + ["app-server"], env, digest({"runtime": values["runtime"], "version": values["runtime_version"],
                   "model": values["model"], "base_url": values["base_url"], "home": str(home)}), home, values)
