"""Configuration is rooted at one explicit file, never process cwd or a release folder."""
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from .errors import WorkbenchError
from .storage import load, native_path, save


def _workspace_path(path):
    # Leave short paths readable in operator output. Deep working directories
    # need Windows extended paths before appending task IDs and filenames.
    return native_path(path) if len(str(path)) >= 170 else path


SCHEMA = "cv-workbench/1"
REPO = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Workspace:
    config_path: Path
    root: Path
    workspace_id: str
    machine: dict
    allowed_inputs: tuple
    policy: dict
    legacy_root: Path
    max_artifact_bytes: int

    @classmethod
    def open(cls, config_path):
        path = Path(config_path)
        if not path.is_absolute():
            raise WorkbenchError("CONFIG_PATH_REQUIRED", "运行时必须提供工作区配置的绝对路径")
        try:
            values = load(path)
            if values.get("schema") != SCHEMA:
                raise ValueError("schema")
            path = _workspace_path(path)
            root = _workspace_path((path.parent / values["data_root"]).resolve(strict=True))
            identity = load(root / "workspace-id.json")
            if identity["workspace_id"] != values["workspace_id"]:
                raise ValueError("workspace identity")
            for name in ("plans", "tasks", "analysis", "machine"):
                if not (root / name).is_dir():
                    raise ValueError(name)
            inputs = tuple(_workspace_path((path.parent / p).resolve(strict=True)) for p in values["allowed_input_roots"])
            legacy = (path.parent / values["legacy_root"]).resolve(strict=True)
            policy = values["policy"]
            if type(policy["max_tasks"]) is not int or not 1 <= policy["max_tasks"] <= 100:
                raise ValueError("max_tasks")
            if type(policy["allow_agent_plans"]) is not bool:
                raise ValueError("allow_agent_plans")
            machine = values["machine"]
            if machine["kind"] not in {"simulated", "rpc"} or not isinstance(machine["machine_id"], str):
                raise ValueError("machine")
            limit = values.get("max_artifact_bytes", 64_000_000)
            if type(limit) is not int or not 1 <= limit <= 1_000_000_000:
                raise ValueError("max_artifact_bytes")
            return cls(path.resolve(), root, identity["workspace_id"], machine, inputs, policy, legacy, limit)
        except (OSError, KeyError, ValueError, TypeError) as exc:
            raise WorkbenchError("WORKSPACE_INVALID", "工作区不存在、配置无效或身份不一致；请检查而非重新初始化", reason=str(exc)) from exc

    def input_file(self, value):
        path = Path(value)
        if not path.is_absolute():
            raise WorkbenchError("INPUT_PATH_REQUIRED", "请选择输入文件的绝对路径")
        try:
            path = path.resolve(strict=True)
        except OSError as exc:
            raise WorkbenchError("INPUT_MISSING", "输入文件不存在") from exc
        if not any(native_path(path).is_relative_to(native_path(root)) for root in self.allowed_inputs):
            raise WorkbenchError("INPUT_NOT_AUTHORIZED", "文件不在工作区允许的输入目录中")
        path = _workspace_path(path)
        if not path.is_file() or path.suffix.lower() != ".json" or path.stat().st_size > 2_000_000:
            raise WorkbenchError("INPUT_FORMAT", "请选择不超过 2MB 的原软件 JSON")
        return path


def initialize(directory, *, legacy_root=REPO / "cv_closed_loop"):
    directory = _workspace_path(Path(directory).resolve())
    if directory.exists():
        raise WorkbenchError("WORKSPACE_EXISTS", "初始化只接受新目录；已有工作区请直接使用或检查")
    original = Path(legacy_root) / "fixtures/synthetic-linear/input/batch.json"
    original_bytes = original.read_bytes()
    identity = uuid4().hex
    for name in ("inputs", "data/plans", "data/tasks", "data/analysis", "data/machine"):
        (directory / name).mkdir(parents=True)
    save(directory / "data/workspace-id.json", {"workspace_id": identity})
    save(directory / "workspace.json", {
        "schema": SCHEMA, "workspace_id": identity, "data_root": "data",
        "allowed_input_roots": ["inputs"], "legacy_root": str(Path(legacy_root).resolve()),
        "machine": {"kind": "simulated", "machine_id": "simulated-cv", "step_seconds": 0.15},
        "policy": {"max_tasks": 3, "allow_agent_plans": True, "require_campaign_authorization": True},
        "max_artifact_bytes": 64_000_000,
    })
    # Copy an existing fixture verbatim. It is visibly synthetic and never site configuration.
    (directory / "inputs/synthetic-first-batch.json").write_bytes(original_bytes)
    skill = Path(__file__).parent / "skills/cv-workbench/SKILL.md"
    skill_target = directory / ".agents/skills/cv-workbench/SKILL.md"
    skill_target.parent.mkdir(parents=True)
    skill_target.write_bytes(skill.read_bytes())
    save(directory / "analysis-policy.json", {"schema": "cv-v9-policy/1", "reference_source": "execution"})
    return directory / "workspace.json"
