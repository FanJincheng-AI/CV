"""Synchronize the runtime, publish comparison evidence, and assemble a portable ZIP."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
from zipfile import ZIP_DEFLATED, ZipFile



RUNTIME = ("__init__.py", "__main__.py", "analysis.py", "planning.py", "offline.py", "campaign.py", "qualification.py", "signal_processing.py",
           "agent_loop.py", "loop_store.py", "loop_executor.py", "loop_worker.py", "loop_cli.py", "model_runner.py", "loop_stop.py", "audit.py", "v9_analysis.py", "workflow_bridge.py", "agent_contract.json")


def eligible(path, root):
    relative = path.relative_to(root)
    return (path.is_file() and "__pycache__" not in relative.parts and ".pytest_cache" not in relative.parts
            and not {"work", ".venv"}.intersection(relative.parts) and not path.name.endswith(".agent.jsonl")
            and not any(part.startswith(".env") and part != ".env.example" for part in relative.parts)
            and not any(part.startswith(".cv-") for part in relative.parts)
            and path.suffix not in {".pyc", ".tmp", ".lock"})


def sync(release):
    from .qualification import qualify
    source = Path(__file__).parent
    engine = release / "platforms/cv_async/parts/local_analysis/engine"
    for name in RUNTIME:
        shutil.copyfile(source / name, engine / name)
    shutil.copytree(source / "fixtures", engine / "fixtures", dirs_exist_ok=True)
    shutil.copytree(source / "v9_core", engine / "v9_core", dirs_exist_ok=True)
    report = qualify()
    (release / "reports").mkdir(exist_ok=True)
    (release / "reports/qualification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    lines = ["# CV 数值对照结果", "", "算法：`" + report["algorithm"] + "`。资格范围：`" +
             ", ".join(report["qualified_scopes"]) + "`。", "",
             "合成资格仅用于模拟执行器；标注复算通过不能证明自动选峰/基线对齐。", "",
             "| 对照 | 通过项/总项 | 结论 |", "|---|---:|---|"]
    for case in report["cases"]:
        lines.append(f"| {case['id']} | {sum(c['passed'] for c in case['checks'])}/{len(case['checks'])} | " +
                     ("通过" if case["passed"] else "未通过") + " |")
    lines += ["", "## 自动网站对照的差异", "", "| 阶段 | 字段 | 期望 | 实际 |", "|---|---|---|---|"]
    for case in report["cases"]:
        if case["scope"] != "website" or case["mode"] != "automatic":
            continue
        for check in case["checks"]:
            if not check["passed"]:
                lines.append(f"| {check['stage']} | {check['path']} | {check['expected']} | {check['actual']} |")
    lines += ["", "完整数值、容差、文件指纹和分析轨迹见 [qualification.json](../../reports/qualification.json)。", "",
              "尚缺：" + "、".join(report["website_gaps"]) + "。", "",
              "对照曲线、标注及预处理的来源限制见 [AUTOMATION.md](AUTOMATION.md)。"]
    (release / "docs/history").mkdir(parents=True, exist_ok=True)
    (release / "docs/history/qualification-summary.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    return {"algorithm": report["algorithm"], "qualification_sha256": report["qualification_sha256"],
            "qualified_scopes": report["qualified_scopes"],
            "source_and_release_runtime_identical": all((source / name).read_bytes() == (engine / name).read_bytes()
                                                        for name in RUNTIME)}


def package(release, output):
    unexpected = [p.name for p in release.iterdir() if p.is_file() and p.suffix.lower() not in {".md", ".markdown"}]
    if unexpected: raise ValueError("release root must contain only folders and Markdown: " + ", ".join(unexpected))
    output.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in release.rglob("*") if eligible(p, release) and p.name != "release-manifest.json")
    manifest = {"schema": "cv-release/1", "files": {p.relative_to(release).as_posix(): sha256(p.read_bytes()).hexdigest()
                                                    for p in files}}
    (release / "metadata").mkdir(exist_ok=True)
    manifest_path = release / "metadata/release-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf8")
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for path in [*files, manifest_path]:
            archive.write(path, path.relative_to(release).as_posix())
    return {"archive": str(output), "bytes": output.stat().st_size,
            "sha256": sha256(output.read_bytes()).hexdigest(), "files": len(files) + 1}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("sync", "package"))
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    if args.action == "package" and args.output is None:
        parser.error("package requires an output ZIP")
    result = sync(args.release.resolve()) if args.action == "sync" else package(args.release.resolve(), args.output.resolve())
    print(json.dumps(result, indent=2))
