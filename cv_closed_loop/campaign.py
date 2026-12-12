"""Run and resume simulated CV batches through a job protocol."""

from base64 import b64decode, b64encode
from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
from uuid import uuid4
from tempfile import TemporaryDirectory
from tempfile import NamedTemporaryFile

from .analysis import ALGORITHM_VERSION, Profile, analyze
from .offline import SCENARIOS, Policy, decide, synthetic_results
from .planning import json_bytes, parse_plan, read_plan
from .qualification import qualify, submission_gate


PROTOCOL = "cv-simulation/1"
MAX_TRANSFER = 16_000_000
JOB_NAME = re.compile(r"[0-9a-f]{32}")
RESULT_NAME = re.compile(r"results\.json|measurement-\d+-(before|after|sample)\.csv")


def _load(path):
    return json.loads(path.read_bytes())


def _save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf8")


class CampaignBusy(OSError):
    """Another controller owns this campaign; do not start a second controller."""


@contextmanager
def _controller_lock(output):
    output.parent.mkdir(parents=True, exist_ok=True)
    path = output.parent / ("." + output.name + ".controller.lock")
    with path.open("a+b") as handle:
        handle.seek(0, 2)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise CampaignBusy("campaign controller is already running; query status") from exc
        try:
            yield
        finally:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _state(output, value):
    if not output.is_dir():
        return
    # Status may be read concurrently, so publish complete JSON with one replace.
    with NamedTemporaryFile(mode="w", encoding="utf8", dir=output, delete=False, suffix=".status.tmp") as handle:
        temp = Path(handle.name)
        json.dump(value, handle, ensure_ascii=False, allow_nan=False, indent=2)
    try:
        temp.replace(output / "status.json")
    finally:
        temp.unlink(missing_ok=True)


def campaign_status(output):
    output = Path(output).resolve()
    if not (output / "campaign.json").is_file():
        return {"status": "not_found", "controller_active": False}
    try:
        with _controller_lock(output):
            active = False
    except CampaignBusy:
        active = True
    path = output / "status.json"
    state = _load(path) if path.is_file() else {"status": "interrupted_needs_resume"}
    if not active and state["status"] == "running":
        state = {**state, "status": "interrupted_needs_resume"}
    return {**state, "controller_active": active, "source": "local_checkpoint"}


def _publish(directory, write):
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".cv-stage-", dir=directory.parent) as temp:
        stage = Path(temp) / "content"
        stage.mkdir()
        write(stage)
        try:
            stage.rename(directory)
        except OSError:
            if not directory.is_dir():
                raise


def worker_request(root, request):
    if request.get("protocol") != PROTOCOL:
        raise ValueError("worker protocol does not match")
    job_id, operation = request.get("job_id"), request.get("operation")
    if not isinstance(job_id, str) or not JOB_NAME.fullmatch(job_id):
        raise ValueError("invalid job id")
    directory = Path(root) / job_id
    claim_path, results = directory / "claim.json", directory / "result"
    if operation == "submit":
        plan = parse_plan(request["plan"])
        scenario = request["scenario"]
        if scenario not in SCENARIOS:
            raise ValueError("unknown worker scenario")
        claim = {"plan_sha256": plan.digest, "scenario": scenario}
        directory.parent.mkdir(parents=True, exist_ok=True)
        try:
            directory.mkdir()
        except FileExistsError:
            if not claim_path.is_file() or _load(claim_path) != claim:
                raise ValueError("job id is already reserved for a different or unconfirmed request")
        else:
            _save(claim_path, claim)

            def generate(stage):
                manifest = synthetic_results(plan, stage, scenario, job_id)
                for row in manifest["measurements"]:
                    row["applied_cv"] = plan.batch["分析仪参数"][row["position"]]
                _save(stage / "results.json", manifest)

            _publish(results, generate)
    elif operation not in {"status", "result"}:
        raise ValueError("unknown worker operation")
    status = "completed" if results.is_dir() else "started" if directory.exists() else "absent"
    response = {"protocol": PROTOCOL, "job_id": job_id, "status": status}
    if status == "completed":
        response.update(_load(claim_path))
        if operation == "result":
            files = sorted(results.iterdir())
            if sum(path.stat().st_size for path in files) > MAX_TRANSFER:
                raise ValueError("simulated result exceeds the transfer limit")
            response["files"] = {}
            for path in files:
                data = path.read_bytes()
                response["files"][path.name] = {"data": b64encode(data).decode("ascii"),
                                                "sha256": sha256(data).hexdigest()}
    return response


def ssh_request(host, request, config=None):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", host):
        raise ValueError("use an SSH host alias from the client configuration")
    command = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
               "-o", "ConnectTimeout=10"]
    if config is not None:
        command += ["-F", str(config)]
    command += [host, "python -m platforms.cv_async.parts.local_analysis.engine worker"]
    try:
        response = subprocess.run(command, input=json_bytes(request), capture_output=True,
                                  timeout=45, check=False)
    except subprocess.TimeoutExpired as exc:
        raise OSError("SSH request timed out. Resume the campaign to query the existing job.") from exc
    if response.returncode:
        raise OSError("SSH worker request failed. Resume the campaign to query the existing job.")
    if len(response.stdout) > MAX_TRANSFER * 2:
        raise ValueError("SSH result exceeds the transfer limit")
    try:
        return json.loads(response.stdout)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise OSError("SSH worker returned an incomplete reply. Resume to query the existing job.") from exc


def worker_main(root):
    import sys

    configured = root or os.environ.get("CV_SIM_WORKER_ROOT")
    if not configured:
        raise ValueError("configure CV_SIM_WORKER_ROOT on the worker")
    raw = sys.stdin.buffer.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("worker request exceeds the limit")
    return worker_request(Path(configured), json.loads(raw))


def _restore_files(response, stage):
    files = response["files"]
    if "results.json" not in files:
        raise ValueError("worker result has no manifest")
    total = 0
    for name, entry in files.items():
        if not RESULT_NAME.fullmatch(name):
            raise ValueError("unexpected worker result file")
        data = b64decode(entry["data"], validate=True)
        total += len(data)
        if total > MAX_TRANSFER or sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError("worker result failed size or checksum validation")
        (stage / name).write_bytes(data)
    return _load(stage / "results.json")


def run_campaign(output, transport, *, initial=None, profile=None, policy=None,
                 scenario=None, transport_id=None, validation_scope="synthetic"):
    output = Path(output).resolve()
    with _controller_lock(output):
        try:
            outcome = _run_campaign(output, transport, initial=initial, profile=profile, policy=policy,
                                    scenario=scenario, transport_id=transport_id, validation_scope=validation_scope)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            _state(output, {"status": "needs_resume" if isinstance(exc, OSError) else "integrity_error",
                            "error": str(exc)})
            raise
        _state(output, outcome)
        return outcome


def _seal_round(stage, config):
    _save(stage / "integrity.json", {"config_sha256": sha256(json_bytes(config)).hexdigest(),
          "files": {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(stage.iterdir()) if p.is_file()}})


def _campaign_decision(plan, report, policy, history, config, gate):
    decision, next_plan = decide(plan, report, policy, history)
    objective_positions = list(parse_plan(config["initial"]).positions)
    if decision.get("objective_met") is True and list(plan.positions) != objective_positions:
        decision = {**decision, "action": "review", "objective_met": False,
                    "reason_code": "objective_scope_incomplete", "reason": "部分通道达标不能代表整批目标完成",
                    "verified_positions": list(plan.positions),
                    "unverified_positions": [p for p in objective_positions if p not in plan.positions]}
        next_plan = None
    decision["objective_positions"] = objective_positions
    decision["submission_gate"] = gate
    return decision, next_plan


def _verify_round(directory, config, plan, job_id, profile, policy, history, gate):
    receipt = _load(directory / "integrity.json")
    if receipt["config_sha256"] != sha256(json_bytes(config)).hexdigest():
        raise ValueError("saved round configuration checksum mismatch")
    actual_files = {p.name for p in directory.iterdir() if p.name != "integrity.json"}
    if actual_files != set(receipt["files"]):
        raise ValueError("saved round artifact set changed")
    for name, expected in receipt["files"].items():
        path = directory / name
        if path.resolve().parent != directory or not path.is_file() or sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("saved round artifact checksum mismatch")
    if read_plan(directory / "plan.json").digest != plan.digest:
        raise ValueError("saved round has a different plan")
    manifest = _load(directory / "results.json")
    if manifest["run_id"] != job_id or manifest["evidence"] != "synthetic":
        raise ValueError("saved result belongs to a different job")
    for row in manifest["measurements"]:
        if row["applied_cv"] != plan.batch["分析仪参数"][row["position"]]:
            raise ValueError("saved execution parameters differ from the plan")
    report = analyze(plan, manifest, directory, profile)
    decision, next_plan = _campaign_decision(plan, report, policy, history, config, gate)
    if (json_bytes(report) != json_bytes(_load(directory / "report.json")) or
            json_bytes(decision) != json_bytes(_load(directory / "decision.json"))):
        raise ValueError("saved analysis or decision differs from deterministic replay")
    path = directory / "next-plan.json"
    if path.is_file() != (next_plan is not None):
        raise ValueError("saved follow-up does not match the recomputed decision")
    if next_plan is not None and json_bytes(read_plan(path).to_record()) != json_bytes(next_plan.to_record()):
        raise ValueError("saved follow-up differs from the recomputed plan")
    return report, decision, next_plan


def _run_campaign(output, transport, *, initial, profile, policy, scenario, transport_id, validation_scope):
    output = Path(output).resolve()
    config_path = output / "campaign.json"
    if initial is not None:
        qualification = qualify(profile)
        campaign_id = _load(config_path).get("campaign_id") if config_path.is_file() else uuid4().hex
        config = {"protocol": PROTOCOL, "algorithm": ALGORITHM_VERSION, "initial": initial.to_record(),
                  "campaign_id": campaign_id,
                  "profile": asdict(profile), "policy": asdict(policy), "scenario": scenario,
                  "transport_id": transport_id, "validation_scope": validation_scope,
                  "qualification_sha256": qualification["qualification_sha256"]}
        def initialize(stage):
            _save(stage / "campaign.json", config)
            _save(stage / "identity.json", {"config_sha256": sha256(json_bytes(config)).hexdigest()})
            _save(stage / "qualification.json", qualification)
        _publish(output, initialize)
        if json_bytes(_load(config_path)) != json_bytes(config):
            raise ValueError("campaign already exists with a different configuration")
    config = _load(config_path)
    if (not isinstance(config.get("campaign_id"), str) or not JOB_NAME.fullmatch(config["campaign_id"])
            or _load(output / "identity.json")["config_sha256"] != sha256(json_bytes(config)).hexdigest()):
        raise ValueError("campaign configuration checksum mismatch")
    if (config["algorithm"] != ALGORITHM_VERSION or config["protocol"] != PROTOCOL
            or config["transport_id"] != transport_id):
        raise ValueError("campaign must resume with its original algorithm and worker")
    plan = parse_plan(config["initial"])
    profile, policy = Profile(**config["profile"]), Policy(**config["policy"])
    qualification = qualify(profile)
    if qualification["qualification_sha256"] != config["qualification_sha256"]:
        raise ValueError("analysis engine, profile or scientific fixtures changed; use a new campaign")
    gate = submission_gate(qualification, config["validation_scope"])
    if not gate["allowed"]:
        return {"status": "blocked_by_validation", "rounds": 0, "submission_gate": gate}
    _state(output, {"status": "running", "submission_gate": gate})
    history = []
    while True:
        job_id = sha256(json_bytes([config["campaign_id"], plan.digest])).hexdigest()[:32]
        round_dir = output / f"round-{plan.round:04d}"
        if not round_dir.is_dir():
            _state(output, {"status": "running", "round": plan.round, "job_id": job_id, "submission_gate": gate})
            def request(operation, **args):
                result = transport({"protocol": PROTOCOL, "job_id": job_id, "operation": operation, **args})
                if result.get("job_id") != job_id or result.get("protocol") != PROTOCOL:
                    raise ValueError("worker response does not match the request")
                return result

            response = request("status")
            if response["status"] == "absent":
                response = request("submit", plan=plan.to_record(), scenario=config["scenario"])
            if response["status"] == "started":
                return {"status": "awaiting_worker", "job_id": job_id, "round": plan.round}
            if response["status"] != "completed":
                raise ValueError("unexpected worker status")
            response = request("result")
            if response.get("plan_sha256") != plan.digest or response.get("scenario") != config["scenario"]:
                raise ValueError("worker returned a different plan or scenario")

            def accept(stage):
                manifest = _restore_files(response, stage)
                if manifest["run_id"] != job_id or manifest["evidence"] != "synthetic":
                    raise ValueError("unexpected worker result identity or evidence")
                for row in manifest["measurements"]:
                    if row["applied_cv"] != plan.batch["分析仪参数"][row["position"]]:
                        raise ValueError("worker reported different applied CV parameters")
                report = analyze(plan, manifest, stage, profile)
                decision, next_plan = _campaign_decision(plan, report, policy, history, config, gate)
                _save(stage / "plan.json", plan.to_record())
                _save(stage / "report.json", report)
                _save(stage / "decision.json", decision)
                if next_plan is not None:
                    _save(stage / "next-plan.json", next_plan.to_record())
                _seal_round(stage, config)

            _publish(round_dir, accept)
        report, decision, next_plan = _verify_round(round_dir, config, plan, job_id, profile, policy, history, gate)
        history.append((plan, report))
        if next_plan is None:
            return {"status": "review_required" if decision["action"] == "review" else "completed",
                    "rounds": len(history), "job_id": job_id, "decision": decision}
        if next_plan.round != plan.round + 1 or next_plan.round > policy.max_rounds:
            raise ValueError("saved next plan has an invalid round")
        plan = next_plan
