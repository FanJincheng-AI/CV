"""Execution adapters: synthetic data or the existing, awaited cv_async CV operations."""
import csv
import asyncio
from hashlib import sha256
import math
from pathlib import Path

from .loop_store import save
from .planning import FIELDS
from .audit import utc_now, clean


CV_TYPE = "自动化CV测试平台.控制类.三通道分析服务"
ANALYZER_TYPE = "自动化CV测试平台.控制类.分析仪控制类"
REFERENCE_FIELDS = ("开始电位的参考类型", "顶点电位1参考类型", "顶点电位2参考类型", "最终电位参考类型")


def source_step(operation, owner, method, args=()):
    return {"operation": operation, "arguments": {"steps": [{"type": owner, "method": method, "args": list(args)}]}}


def curve_record(plan, assignment, root, filename, potential_unit, current_unit, confirmation):
    path = root / filename
    raw = path.read_bytes()
    if len(raw) > 20_000_000:
        raise ValueError("CSV exceeds 20 MB")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or not {"Time", "E", "I"} <= set(reader.fieldnames):
            raise ValueError("execution CSV must contain Time,E,I")
        count, previous, monotonic = 0, None, True
        for row in reader:
            values = [float(row[k]) for k in ("Time", "E", "I")]
            if not all(math.isfinite(v) for v in values):
                raise ValueError("CSV requires finite Time/E/I values")
            if previous is not None and values[0] <= previous:
                monotonic = False
            previous, count = values[0], count + 1
    if count == 0:
        raise ValueError("execution CSV has no data rows")
    return {**assignment, "status": "completed", "file": filename, "sha256": sha256(raw).hexdigest(),
            "potential_unit": potential_unit, "current_unit": current_unit, "rows": count,
            "time_strictly_increasing": monotonic, "warnings": [] if monotonic else ["time_not_strictly_increasing"],
            "submitted_cv": plan.batch["分析仪参数"][assignment["position"]],
            "parameter_confirmation": confirmation, "instrument_readback": "not_available"}


async def synthetic_execute(plan, job_id, root):
    rows = []
    for index, assignment in enumerate(plan.assignments, 1):
        params = plan.batch["分析仪参数"][assignment["position"]]
        cycles = params["扫描圈数"]
        if cycles > 50:
            raise ValueError("synthetic executor supports at most 50 cycles")
        low, high = sorted((params["顶点电位1"], params["顶点电位2"]))
        steps = 100
        voltage = [low + (high - low) * i / steps for i in range(steps + 1)]
        voltage += list(reversed(voltage[:-1]))
        filename = f"measurement-{index}.csv"
        with (root / filename).open("w", encoding="utf8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(("Time", "E", "I"))
            n = 0
            for _ in range(cycles):
                for i, e in enumerate(voltage):
                    center = low + (high - low) * (.65 if i <= steps else .45)
                    direction = 1 if i <= steps else -1
                    current = e * 1e-6 + direction * 1e-5 * math.exp(-.5 * ((e - center) / max((high - low) / 20, 1e-6)) ** 2)
                    writer.writerow((n * abs(high - low) / (steps * params["扫描速率"]), e, current))
                    n += 1
        rows.append(curve_record(plan, assignment, root, filename, "V", "A", "synthetic_request_echo"))
    from .planning import experiment_payload
    save(root / "trace.json", {"evidence": "synthetic", "hardware_connected": False,
                              "submitted_experiment": experiment_payload(plan),
                              "note": "合成方案回显，不证明配液、金属浴或机械臂物理执行"})
    return {"schema": "cv-execution/1", "job_id": job_id, "plan_sha256": plan.digest,
            "status": "completed", "evidence": "synthetic", "hardware_verified": False, "measurements": rows}


async def cv_interface_execute(plan, job_id, root, *, call, output_dir, potential_unit, current_unit,
                               reference_labels=None, initialize=True, stop_requested=None):
    """Call existing operations in one persistent source session; collect closed CSVs.

    call(payload) must return a public platform result card. No alternate C#
    algorithm, GUI click automation, scientific analysis or instrument model lives here.
    """
    if plan.source_documents:
        raise ValueError("CV-only adapter cannot execute source recipe changes; use source_workflow")
    if potential_unit not in {"V", "mV"} or current_unit not in {"A", "mA"}:
        raise ValueError("explicitly configure the instrument output units")
    output_dir = Path(output_dir).resolve(strict=True)
    if not output_dir.is_dir():
        raise ValueError("configured CV output directory does not exist")
    if len({a["group"] for a in plan.assignments}) != 1:
        raise ValueError("minimal CV executor measures one prepared three-channel group per round")
    # This adapter performs CV measurement on prepared samples, not material preparation.
    if (plan.batch["金属浴参数"] or any(plan.batch["单工位参数"].values())
            or any(plan.batch["空瓶字典"][p] for p in plan.positions)):
        raise ValueError("CV measurement adapter requires prepared samples; dosing/heating recipes are not executed")
    labels = reference_labels or {"0": "vs Ref", "1": "vs OC"}
    for position in plan.positions:
        params = plan.batch["分析仪参数"][position]
        if set(params) != set(FIELDS):
            raise ValueError("real CV execution requires all 22 original CV fields")
        if any(str(params[f]) not in labels for f in REFERENCE_FIELDS):
            raise ValueError("configure the SDK reference enum mapping")
    trace = []
    async def invoke(payload):
        if stop_requested and stop_requested(): raise asyncio.CancelledError("operator stop")
        row = {"operation": payload["operation"], "arguments": clean(payload["arguments"]),
               "started_at_utc": utc_now(), "before": {"status": "not_sent"},
               "after": {"status": "request_pending"}}
        trace.append(row)
        save(root / "trace.json", trace)
        try:
            card = await call(payload)
            if stop_requested and stop_requested(): raise asyncio.CancelledError("operator stop")
            if not isinstance(card, dict) or not card.get("success"):
                raise RuntimeError("CV interface call did not complete: " + payload["operation"])
            observation = card.get("data", {}).get("result", {})
            if observation.get("ok") is not True:
                raise RuntimeError("CV source refused: " + payload["operation"])
            evidence = str(observation.get("evidence", ""))
            if "simulat" in evidence.lower() or evidence.lower() == "in_process":
                raise RuntimeError("real CV adapter refuses simulated source observations")
            row.update(source_evidence=evidence, result=clean(observation.get("result")),
                       finished_at_utc=utc_now(), after={"status": "source_returned"})
            save(root / "trace.json", trace)
        except BaseException as exc:
            row.update(finished_at_utc=utc_now(), after={"status": "interrupted" if isinstance(exc, asyncio.CancelledError) else "failed"},
                       error_type=type(exc).__name__, error=clean(str(exc)))
            save(root / "trace.json", trace)
            raise
        value = observation.get("result")
        # NativeHost preserves one result per source step; public bridges may return the scalar.
        wrapped = isinstance(value, list) and len(value) == 1 and payload["operation"] != "analyzer.prepare"
        if payload["operation"] == "analyzer.machines": wrapped = wrapped and isinstance(value[0], list)
        return value[0] if wrapped else value
    # DTO checks run before connecting or moving a device.
    for assignment in plan.assignments:
        params = plan.batch["分析仪参数"][assignment["position"]]
        fields = dict(params)
        for name in REFERENCE_FIELDS:
            fields[name] = labels[str(params[name])]
        prepared = await invoke({"operation": "analyzer.prepare", "arguments": {"machine_id": assignment["channel"], "fields": fields}})
        if not isinstance(prepared, dict) or prepared.get("fields") != params:
            raise RuntimeError("CV DTO readback differs from requested parameters")
    if initialize:
        connected = await invoke(source_step("analyzer.connect", ANALYZER_TYPE, "连接设备"))
        if connected is not True:
            raise RuntimeError("analyzer connection returned false")
    machines = await invoke(source_step("analyzer.machines", ANALYZER_TYPE, "获取号机"))
    if not isinstance(machines, list) or any(f"{a['channel']}号机" not in machines for a in plan.assignments):
        raise RuntimeError("requested CV channels are not reported by the analyzer")
    await invoke({"operation": "settings.data_directory", "arguments": {"path": str(output_dir)}})
    suffix = "__agent_" + job_id
    for assignment in plan.assignments:
        if (output_dir / (assignment["position"] + suffix + ".csv")).exists():
            raise RuntimeError("refusing to reuse a preexisting CV output file")
    for group in sorted({a["group"] for a in plan.assignments}):
        slots = ["", "", ""]
        for assignment in plan.assignments:
            if assignment["group"] == group:
                slots[assignment["channel"] - 1] = assignment["position"]
        result = await invoke(source_step("cv.run", CV_TYPE, "执行Async",
            [suffix, slots, plan.batch["分析仪参数"], {}, job_id, group]))
        if result is not True:
            raise RuntimeError("cv.run did not confirm completion")
    rows = []
    for index, assignment in enumerate(plan.assignments, 1):
        path = (output_dir / (assignment["position"] + suffix + ".csv")).resolve(strict=True)
        if path.parent != output_dir or not path.is_file() or path.stat().st_size > 20_000_000:
            raise ValueError("invalid CV result file")
        filename = f"measurement-{index}.csv"
        (root / filename).write_bytes(path.read_bytes())
        rows.append(curve_record(plan, assignment, root, filename, potential_unit, current_unit, "source_dto_readback"))
    return {"schema": "cv-execution/1", "job_id": job_id, "plan_sha256": plan.digest,
            "status": "completed", "evidence": "cv_interface", "hardware_verified": False,
            "measurements": rows, "note": "Source completion and CSV observed; physical behavior requires connection-time acceptance."}
