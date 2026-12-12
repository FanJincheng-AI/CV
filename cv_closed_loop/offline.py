"""Synthetic results and an explicitly bounded follow-up policy."""

import csv
from copy import deepcopy
from dataclasses import dataclass
import math

import numpy as np

from .planning import Plan


SCENARIOS = ("good", "bad-reference", "channel-failure", "missing-file")


def _trace(path, oxidation, reduction, cycles):
    voltage = np.r_[np.linspace(-100, 650, 376), np.linspace(650, -100, 376)[1:]]
    current = 0.0001 + voltage * 0.0000004
    if oxidation is not None:
        current[:376] += 0.009 * np.exp(-0.5 * ((voltage[:376] - oxidation) / 9) ** 2)
        current[376:] -= 0.008 * np.exp(-0.5 * ((voltage[376:] - reduction) / 9) ** 2)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("Time", "E", "I", "Cycle"))
        for cycle in range(1, cycles + 1):
            writer.writerows(((cycle - 1) * len(voltage) + index, e / 1000, i / 1000, cycle)
                             for index, (e, i) in enumerate(zip(voltage, current)))


def synthetic_results(plan, directory, scenario, run_id):
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown synthetic scenario: {scenario}")
    records = []
    for index, assignment in enumerate(plan.assignments):
        position, channel = assignment["position"], assignment["channel"]
        item = {**assignment, "status": "completed"}
        records.append(item)
        if scenario == "channel-failure" and index == len(plan.positions) - 1:
            item.update(status="failed", reason="synthetic channel timeout")
            continue
        for role, pa, pc in (("before", 240, 160), ("after", 260, 180), ("sample", 480, 400)):
            if role == "sample" and plan.intent == "repeat_reference":
                continue
            file = f"measurement-{index + 1}-{role}.csv"
            item[role] = {"file": file, "channel": channel,
                          "potential_unit": "V", "current_unit": "A"}
            if role == "sample" and scenario == "missing-file":
                continue
            if role == "sample":
                cycles = plan.batch["分析仪参数"][position]["扫描圈数"]
                if cycles > 50:
                    raise ValueError("synthetic execution supports up to 50 cycles per sample")
            else:
                cycles = 1
                item[role].update(trusted=True, qc_flag="normal")
                if scenario == "bad-reference":
                    pa, pc = None, None
            _trace(directory / file, pa, pc, cycles)
    return {"schema": "cv-results/1", "run_id": run_id, "plan_sha256": plan.digest,
            "evidence": "synthetic", "scenario": scenario, "measurements": records}


@dataclass(frozen=True)
class Policy:
    scan_rates: tuple[float, ...] = ()
    max_rounds: int = 3
    repeatability_mV: float | None = None

    def __post_init__(self):
        if type(self.max_rounds) is not int or self.max_rounds < 1:
            raise ValueError("max_rounds must be a positive integer")
        if any(type(rate) not in (float, int) or not math.isfinite(rate) or rate <= 0
               for rate in self.scan_rates):
            raise ValueError("allowed scan rates must be finite and positive")
        if self.repeatability_mV is not None:
            if (type(self.repeatability_mV) not in (int, float)
                    or not math.isfinite(self.repeatability_mV) or self.repeatability_mV <= 0):
                raise ValueError("repeatability tolerance must be finite and positive")
            if self.scan_rates:
                raise ValueError("repeatability requires unchanged scan conditions")


def decide(plan, report, policy, history=()):
    if report.get("evidence") == "historical_replay":
        return {"action": "review", "reason": "历史数据的完整自动分析尚未获得网站对齐资格",
                "reason_code": "website_automatic_analysis_unqualified"}, None
    states = {item["position"]: item["status"] for item in report["measurements"]}
    status = set(states.values())
    if not status or not status <= {"usable", "reference_recovered", "reference_failed"}:
        issues = [{"position": m["position"], "channel": m["channel"], "status": m["status"],
                   "reason_code": m.get("reason_code"), "warnings": m.get("warnings", [])}
                  for m in report["measurements"] if m["status"] not in {"usable", "reference_recovered"}]
        return {"action": "review", "reason": "有失败或需要人工复核的测量",
                "measurement_statuses": states, "issues": issues}, None
    if policy.repeatability_mV is not None and status == {"usable"}:
        return _repeatability(plan, report, policy, states, history)
    if plan.round >= policy.max_rounds:
        return {"action": "stop", "reason": "已达到轮次上限",
                "measurement_statuses": states}, None
    if "reference_failed" in status:
        action = "repeat_reference"
        reason = "至少一项没有可用 DmFc 参比，维持样品参数并补测参比"
        targets = tuple(p for p in plan.positions if states[p] == "reference_failed")
        next_plan = Plan(plan.batch, plan.round + 1, "repeat_reference", targets)
    elif status == {"reference_recovered"}:
        action = "resume_measurement"
        reason = "参比复测通过，按原样品参数重新测量"
        next_plan = Plan(plan.batch, plan.round + 1, targets=plan.targets)
    else:
        batch = deepcopy(plan.batch)
        changes = []
        for position in plan.positions:
            parameters = batch["分析仪参数"][position]
            current = parameters["扫描速率"]
            next_rate = min((rate for rate in policy.scan_rates if rate > current), default=None)
            if next_rate is not None:
                parameters["扫描速率"] = next_rate
                changes.append({"position": position, "field": "扫描速率",
                                "from": current, "to": next_rate})
        if not changes:
            return {"action": "stop", "reason": "没有更高的已允许扫速",
                    "measurement_statuses": states}, None
        return {"action": "advance_scan_rate", "reason": "质控通过，测试下一档已允许的扫速",
                "changes": changes, "measurement_statuses": states}, Plan(batch, plan.round + 1, targets=plan.targets)
    return {"action": action, "reason": reason, "measurement_statuses": states}, next_plan


def _repeatability(plan, report, policy, states, history):
    def qualified_peaks(measurement):
        peaks = {}
        for peak in measurement["peaks"]:
            kind = peak["kind"]
            potential = peak["potential_vs_DmFc_mV"]
            if kind in peaks or potential is None:
                return None
            peaks[kind] = potential
        return peaks or None

    current = {m["position"]: qualified_peaks(m) for m in report["measurements"]}
    if not all(current.values()):
        return {"action": "review", "reason": "同类峰无法唯一对应",
                "measurement_statuses": states}, None
    previous = next((old_report for old_plan, old_report in reversed(history)
                     if old_plan.batch == plan.batch and old_plan.positions == plan.positions
                     and all(m["status"] == "usable" for m in old_report["measurements"])), None)
    if previous is None:
        if plan.round >= policy.max_rounds:
            return {"action": "stop", "reason": "轮次用尽，重复性尚未得到验证",
                    "measurement_statuses": states}, None
        return {"action": "repeat_measurement", "reason": "需要同条件复测以比较峰位",
                "measurement_statuses": states}, Plan(plan.batch, plan.round + 1, targets=plan.targets)
    deltas = []
    for measurement in previous["measurements"]:
        position = measurement["position"]
        first, second = qualified_peaks(measurement), current[position]
        if first is None or first.keys() != second.keys():
            return {"action": "review", "reason": "两轮峰无法一一对应",
                    "measurement_statuses": states}, None
        deltas.extend({"position": position, "kind": kind, "abs_delta_mV": abs(value - first[kind])}
                      for kind, value in second.items())
    passed = all(d["abs_delta_mV"] <= policy.repeatability_mV for d in deltas)
    return {"action": "stop" if passed else "review", "reason": "峰位重复性达标" if passed else "峰位差超出容差",
            "measurement_statuses": states, "objective_met": passed, "deltas": deltas,
            "tolerance_mV": policy.repeatability_mV}, None
