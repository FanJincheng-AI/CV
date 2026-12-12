"""Agent-directed rounds. This module imports no scientific analysis or policy."""
from base64 import b64decode
from copy import deepcopy
from hashlib import sha256
import math
from pathlib import Path
import re
from uuid import uuid4

from .loop_store import digest, load, lock, publish, save, seal, verify
from .planning import FIELDS, Plan, json_bytes, parse_plan, read_plan, experiment_payload, experiment_from_payload

VERSION = "cv-agent-loop/1"
PROTOCOL = "cv-agent-worker/1"
MAX_TRANSFER = 64_000_000
ARTIFACT = re.compile(r"results\.json|measurement-\d+\.csv|trace\.json")


def _bounds(plan, config):
    for position in plan.positions:
        for field, limits in config["bounds"].items():
            value = plan.batch["分析仪参数"][position].get(field)
            if type(value) not in (int, float) or not limits["min"] <= value <= limits["max"]:
                raise ValueError(f"{position}: {field} is outside configured bounds")


def _validate_options(goal, max_rounds, allowed_fields, bounds):
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 4000:
        raise ValueError("provide a nonempty experiment goal up to 4000 characters")
    if type(max_rounds) is not int or not 1 <= max_rounds <= 100:
        raise ValueError("max_rounds must be 1..100")
    if (not isinstance(allowed_fields, list) or not allowed_fields or
            any(not isinstance(f, str) or f not in FIELDS for f in allowed_fields) or
            len(set(allowed_fields)) != len(allowed_fields)):
        raise ValueError("allowed_fields must name unique CV parameter fields")
    if not isinstance(bounds, dict):
        raise ValueError("bounds must be an object")
    for field, limits in bounds.items():
        if field not in FIELDS or not isinstance(limits, dict) or set(limits) != {"min", "max"}:
            raise ValueError("bounds require a CV field and min/max")
        if (any(type(v) not in (int, float) or not math.isfinite(v) for v in limits.values())
                or limits["min"] > limits["max"]):
            raise ValueError("bounds must be finite and ordered")


def create_loop(output, plan, *, goal, worker_id, max_rounds=3, allowed_fields=None, bounds=None):
    output = Path(output).resolve()
    plan = parse_plan(plan.to_record())
    if plan.round != 1 or plan.intent != "measure":
        raise ValueError("a new Agent loop starts at measure round 1")
    fields = list(FIELDS) if allowed_fields is None else allowed_fields
    limits = {} if bounds is None else bounds
    _validate_options(goal, max_rounds, fields, limits)
    with lock(output.parent / ("." + output.name + ".lock")):
        existing = load(output / "config.json") if (output / "config.json").is_file() else None
        config = {"schema": VERSION, "loop_id": existing["loop_id"] if existing else uuid4().hex,
                  "goal": goal, "worker_id": worker_id, "max_rounds": max_rounds,
                  "allowed_fields": fields, "bounds": limits, "initial": plan.to_record()}
        config["plan_authority"] = "full_experiment" if allowed_fields is None and bounds is None else "cv_parameters"
        _bounds(plan, config)
        if existing is not None and config != existing:
            raise ValueError("loop already exists with different input; use resume")
        def initialize(stage):
            save(stage / "config.json", config)
            save(stage / "identity.json", {"config_sha256": digest(config)})
        publish(output, initialize)
    return loop_context(output)


def _config(output):
    config = load(output / "config.json")
    if config.get("schema") != VERSION or digest(config) != load(output / "identity.json")["config_sha256"]:
        raise ValueError("loop configuration checksum mismatch")
    return config


def _inspect(output):
    config = _config(output)
    plan, history = parse_plan(config["initial"]), []
    while True:
        directory = output / f"round-{plan.round:04d}"
        execution = directory / "execution"
        result = None
        if execution.is_dir():
            verify(execution)
            result = load(execution / "results.json")
            expected_job = digest([config["loop_id"], plan.digest])[:32]
            if (result.get("plan_sha256") != plan.digest or result.get("job_id") != expected_job
                    or result.get("schema") != "cv-execution/1"):
                raise ValueError("execution belongs to a different plan/job")
            if result.get("status") == "completed":
                _validate_result(plan, result, execution)
        decision_dir = directory / "decision"
        if not decision_dir.is_dir():
            return config, plan, history, directory, result
        verify(decision_dir)
        decision = load(decision_dir / "decision.json")
        if result is None or decision["input_result_sha256"] != digest(result) or decision["round"] != plan.round:
            raise ValueError("decision is not bound to the current execution")
        feedback = load(decision_dir / "feedback.json")
        history.append({"round": plan.round, "plan_sha256": plan.digest, "parameters": plan.batch["分析仪参数"],
                        "result_sha256": digest(result), "feedback": feedback, "decision": decision,
                        "experiment_plan": experiment_payload(plan)})
        if decision["action"] == "stop":
            return config, plan, history, directory, result
        following = read_plan(decision_dir / "next-plan.json")
        expected = _next_plan(plan, config, decision["parameter_updates"], decision.get("experiment_plan"))
        if following.to_record() != expected.to_record():
            raise ValueError("saved follow-up differs from the recorded Agent decision")
        plan = following


def loop_context(output):
    output = Path(output).resolve()
    config, plan, history, directory, result = _inspect(output)
    stopped = history and history[-1]["round"] == plan.round and history[-1]["decision"]["action"] == "stop"
    if stopped:
        status = "completed"
    elif result is not None:
        status = "awaiting_decision" if result["status"] == "completed" else "execution_failed"
        if status == "awaiting_decision" and list(directory.glob("review-*.json")):
            status = "review_required"
    else:
        status = "awaiting_execution" if (directory / "submitted.json").is_file() else "ready_to_execute"
    review = load(output / "initial-review.json") if (output / "initial-review.json").exists() else None
    if review:
        if review.get("plan_sha256") != config["initial"]["plan_sha256"]:
            raise ValueError("first-round review does not match the human input plan")
        if result is None and review.get("approved") is not True: status = "review_required"
    return {"schema": VERSION, "campaign_id": config["loop_id"], "status": status, "goal": config["goal"],
            "round": plan.round, "max_rounds": config["max_rounds"], "parameters": plan.batch["分析仪参数"],
            "positions": plan.assignments, "plan_sha256": plan.digest,
            "experiment_plan": experiment_payload(plan),
            "plan_authority": config.get("plan_authority", "cv_parameters"),
            "first_round_locked": True, "initial_review": review,
            "job_id": digest([config["loop_id"], plan.digest])[:32], "history": history,
            "result": result, "result_sha256": digest(result) if result else None,
            "artifact_directory": str(directory / "execution") if result else None,
            "next_operation": None if review and review.get("approved") is not True and result is None else
                              "cv.loop.advance" if status in {"awaiting_decision", "review_required", "execution_failed"} else
                              "cv.loop.resume" if status in {"ready_to_execute", "awaiting_execution"} else None,
            "objective_met": history[-1]["decision"].get("objective_met", False) if stopped else False,
            "business_ok": bool(stopped and history[-1]["decision"].get("objective_met", False)),
            "objective_assessment": "externally_reported", "scientific_validation": "not_performed"}


def _validate_result(plan, result, root):
    measurements = result.get("measurements", [])
    if [m.get("position") for m in measurements] != list(plan.positions):
        raise ValueError("execution must return all planned positions in order")
    for row, assignment in zip(measurements, plan.assignments):
        if any(row.get(k) != v for k, v in assignment.items()) or row.get("status") != "completed":
            raise ValueError("execution channel/group/status mismatch")
        if row.get("submitted_cv") != plan.batch["分析仪参数"][row["position"]]:
            raise ValueError("execution parameters differ from the plan")
        path = (root / row["file"]).resolve(strict=True)
        if (not ARTIFACT.fullmatch(row["file"]) or path.parent != root.resolve()
                or sha256(path.read_bytes()).hexdigest() != row["sha256"]):
            raise ValueError("curve artifact checksum mismatch")


async def resume_loop(output, transport, *, worker_id):
    output = Path(output).resolve()
    with lock(output.parent / ("." + output.name + ".lock")):
        config, plan, _, directory, result = _inspect(output)
        context = loop_context(output)
        if context["status"] == "review_required" and result is None:
            return context
        if config["worker_id"] != worker_id:
            raise ValueError("resume requires the original execution worker")
        if result is not None:
            return context
        job_id = context["job_id"]
        async def request(operation, **extra):
            response = await transport({"protocol": PROTOCOL, "job_id": job_id, "operation": operation, **extra})
            if response.get("protocol") != PROTOCOL or response.get("job_id") != job_id:
                raise ValueError("worker reply identity mismatch")
            identity = response.get("worker_identity")
            if not isinstance(identity, str) or not re.fullmatch(r"[0-9a-f]{64}", identity):
                raise ValueError("worker did not identify its configured execution environment")
            binding = output / "worker-binding.json"
            record = {"worker_identity": identity, "config_sha256": digest(config)}
            if binding.is_file() and load(binding) != record:
                raise ValueError("worker execution environment changed; refusing a new submission")
            if not binding.exists():
                save(binding, record)
            return response
        response = await request("status")
        if response["status"] == "absent":
            directory.mkdir(parents=True, exist_ok=True)
            save(directory / "submitted.json", {"job_id": job_id, "plan_sha256": plan.digest})
            response = await request("submit", plan=plan.to_record())
        if response["status"] in {"started", "running"}:
            directory.mkdir(parents=True, exist_ok=True)
            save(directory / "submitted.json", {"job_id": job_id, "plan_sha256": plan.digest})
            return {**loop_context(output), "poll_after_seconds": 2}
        if response["status"] != "completed":
            raise ValueError("unexpected worker status")
        response = await request("result")
        def accept(stage):
            total = 0
            for name, entry in response["files"].items():
                if not ARTIFACT.fullmatch(name):
                    raise ValueError("unexpected execution artifact name")
                raw = b64decode(entry["data"], validate=True)
                total += len(raw)
                if total > MAX_TRANSFER or sha256(raw).hexdigest() != entry["sha256"]:
                    raise ValueError("execution transfer checksum/size mismatch")
                (stage / name).write_bytes(raw)
            payload = load(stage / "results.json")
            if payload.get("job_id") != job_id or payload.get("plan_sha256") != plan.digest:
                raise ValueError("execution returned a different plan")
            if payload["status"] == "completed":
                _validate_result(plan, payload, stage)
            seal(stage)
        publish(directory / "execution", accept)
        return loop_context(output)


def _next_plan(plan, config, updates, experiment=None):
    if plan.round >= config["max_rounds"]:
        raise ValueError("round limit reached; submit a stop decision")
    if experiment is not None:
        if updates:
            raise ValueError("use experiment_plan or parameter_updates, not both")
        if config.get("plan_authority") != "full_experiment":
            raise ValueError("this campaign was created with explicit CV-only constraints")
        return experiment_from_payload(experiment, plan.round + 1)
    if not isinstance(updates, dict) or not updates or set(updates) - set(plan.positions):
        raise ValueError("parameter_updates must name existing planned positions")
    batch = deepcopy(plan.batch)
    for position, fields in updates.items():
        if not isinstance(fields, dict) or not fields or set(fields) - set(config["allowed_fields"]):
            raise ValueError("update contains an unapproved CV parameter field")
        batch["分析仪参数"][position].update(fields)
    following = parse_plan(Plan(batch, plan.round + 1, targets=plan.targets, source_documents=plan.source_documents).to_record())
    if following.batch == plan.batch:
        # Unchanged conditions are allowed, but must be explicitly present in updates.
        pass
    _bounds(following, config)
    return following


def advance_loop(output, *, expected_round, result_sha256, feedback, action, reason,
                 parameter_updates=None, objective_met=False, experiment_plan=None):
    output = Path(output).resolve()
    with lock(output.parent / ("." + output.name + ".lock")):
        config, plan, history, directory, result = _inspect(output)
        # An acknowledgement can be lost after a decision advanced the round.
        # Replay an identical committed decision without interpreting it again.
        if type(expected_round) is int and expected_round < plan.round:
            previous = output / f"round-{expected_round:04d}" / "decision"
            verify(previous)
            recorded = {"round": expected_round, "input_result_sha256": result_sha256, "action": action,
                        "reason": reason, "parameter_updates": parameter_updates or {}, "objective_met": objective_met}
            if experiment_plan is not None: recorded["experiment_plan"] = experiment_plan
            if load(previous / "decision.json") != recorded or load(previous / "feedback.json") != feedback:
                raise ValueError("stale decision differs from the already committed decision")
            return loop_context(output)
        if type(expected_round) is not int or expected_round != plan.round or result is None or result_sha256 != digest(result):
            raise ValueError("stale decision: supply the current round and result_sha256")
        if action not in {"continue", "stop"} or not isinstance(reason, str) or not reason.strip():
            raise ValueError("decision requires continue/stop and a reason")
        if type(objective_met) is not bool or (objective_met and action != "stop"):
            raise ValueError("objective_met must be boolean and only accompanies stop")
        if (not isinstance(feedback, dict) or set(feedback) - {"provider", "status", "summary", "metrics", "provenance"}
                or feedback.get("provider") not in {"manual", "offline", "test_stub"}
                or feedback.get("status") not in {"usable", "review_required", "failed"}
                or not isinstance(feedback.get("summary"), str) or not feedback["summary"].strip()
                or len(json_bytes(feedback)) > 100_000):
            raise ValueError("feedback requires provider, status and summary (up to 100 KB)")
        if objective_met and (feedback["status"] != "usable" or result["status"] != "completed"):
            raise ValueError("an unsuccessful round cannot establish the objective")
        if feedback["provider"] == "test_stub" and result.get("evidence") != "synthetic":
            raise ValueError("test feedback cannot drive a real CV execution")
        updates = {} if parameter_updates is None else parameter_updates
        if action == "stop" and (updates or experiment_plan is not None):
            raise ValueError("stop does not accept parameter updates")
        decision = {"round": plan.round, "input_result_sha256": result_sha256, "action": action,
                    "reason": reason, "parameter_updates": updates, "objective_met": objective_met}
        if experiment_plan is not None: decision["experiment_plan"] = experiment_plan
        decision_dir = directory / "decision"
        if decision_dir.is_dir():
            if load(decision_dir / "decision.json") == decision and load(decision_dir / "feedback.json") == feedback:
                return loop_context(output)
            raise ValueError("this round already has a different decision")
        if action == "continue" and (result["status"] != "completed" or feedback["status"] != "usable"):
            save(directory / ("review-" + digest(feedback) + ".json"), feedback)
            return loop_context(output)
        following = _next_plan(plan, config, updates, experiment_plan) if action == "continue" else None
        def accept(stage):
            save(stage / "feedback.json", feedback)
            save(stage / "decision.json", decision)
            if following:
                save(stage / "next-plan.json", following.to_record())
            seal(stage)
        publish(decision_dir, accept)
        return loop_context(output)
