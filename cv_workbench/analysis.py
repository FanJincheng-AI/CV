"""Adapter for the existing v9 engine; no analysis algorithm is reimplemented here."""
from . import legacy
from .errors import WorkbenchError
from .storage import digest, load, save, native_path


def run_isolated(workspace, task):
    import json
    import os
    from pathlib import Path
    import subprocess
    import sys
    from .task_paths import task_dir
    scratch = task_dir(workspace.root,task) / "analysis-temp"
    scratch.mkdir(exist_ok=True)
    env = {**os.environ, "TEMP": str(scratch), "TMP": str(scratch), "TMPDIR": str(scratch), "PYTHONUTF8": "1"}
    command = [sys.executable, str(Path(__file__).with_name("run.py")), "--workspace", str(workspace.config_path),
               "analysis-worker", "--task", task["task_id"]]
    try:
        # This worker consumes files only. Inheriting the MCP stdio pipe can
        # block Python startup on Windows and must never consume protocol input.
        result = subprocess.run(command, cwd=workspace.config_path.parent, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                                timeout=120, encoding="utf8")
    except subprocess.TimeoutExpired as exc:
        raise WorkbenchError("ANALYSIS_TIMEOUT", "本地分析超时；实验状态保持不变") from exc
    if result.returncode or len(result.stdout) > 2_000_000:
        raise WorkbenchError("ANALYSIS_PROCESS_FAILED", "分析进程失败；请核对本地分析依赖，实验不会重做",
                             stderr=result.stderr[-1500:])
    try:
        summary=json.loads(result.stdout)
        if (not isinstance(summary,dict) or summary.get('task_id')!=task['task_id']
                or summary.get('analysis_status') not in {'completed','needs_review','failed'}
                or not isinstance(summary.get('analysis_id'),str) or len(summary['analysis_id'])!=64):
            raise ValueError('analysis identity/status missing')
        return summary
    except (ValueError,TypeError) as exc:
        raise WorkbenchError('ANALYSIS_OUTPUT_INVALID','分析进程未返回当前任务的有效回执；实验不会重做') from exc


def analyze(workspace, task, cache):
    result = load(cache / "results.json")
    if result.get("job_id") != task["task_id"] or result.get("plan_sha256") != task["request"]["plan_sha256"]:
        raise WorkbenchError("RESULT_IDENTITY_MISMATCH", "分析输入与当前任务或计划不一致")
    if result.get("status") != "completed":
        raise WorkbenchError("EXECUTION_NOT_COMPLETED", "执行未成功完成，不能声称已有有效实验结果")
    policy_path = workspace.config_path.parent / "analysis-policy.json"
    policy = load(policy_path)
    identity = digest({"result": result, "policy": policy})
    directory = native_path(workspace.root / "analysis" / task["task_id"] / identity)
    # v9 validates the complete sealed set as well as individual curve checksums.
    legacy.module(workspace.legacy_root, "loop_store").seal(cache)
    context = {"artifact_directory": str(cache), "result": result, "result_sha256": digest(result),
               "round": task["round"], "parameters": task["request"]["batch"]["分析仪参数"],
               "positions": [{k: row[k] for k in ("position", "channel", "group")} for row in result["measurements"]]}
    try:
        report = legacy.module(workspace.legacy_root, "v9_analysis").analyze_context(context, policy_path)
        summary = {"analysis_status": "needs_review" if report["warnings"] else "completed",
                   "execution_status": "completed", "evidence": result.get("evidence"),
                   "hardware_verified": result.get("hardware_verified", False),
                   "units":report['units'],
                   "warnings": report["warnings"], "measurements": [
                       {"position": row["position"], "channel": row["channel"], "E_ref_used_mV": row["E_ref_used_mV"],
                        "peaks": [{**{k: peak.get(k) for k in ("peak_type", "E_raw_mV_auto", "E_vs_DmFc_mV_auto", "I_auto_A")},
                                   "I_auto_mA":peak.get('I_auto_A'),"current_unit":"mA"}
                                  for peak in row["peaks"]]} for row in report["measurements"]]}
    except Exception as exc:
        report = {"status": "failed", "error_type": type(exc).__name__, "error": str(exc),
                  "input_result_sha256": digest(result)}
        summary = {"execution_status": "completed", "analysis_status": "failed", "evidence": result.get("evidence"),
                   "hardware_verified": result.get("hardware_verified", False), "error": str(exc), "warnings": []}
    report['execution_context']={'revision':task.get('context_revision'),'samples':task.get('sample_context',{}),
                                 'source':'operator_report' if task.get('context_revision') else 'original_plan'}
    save(directory / "report.json", report)
    summary.update(analysis_id=identity, task_id=task["task_id"], report_ref=str(directory / "report.json"),report_sha256=digest(report),
                   policy_sha256=digest(policy), input_result_sha256=digest(result))
    save(directory / "summary.json", summary)
    return summary
