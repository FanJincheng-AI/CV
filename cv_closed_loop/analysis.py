"""Deterministic CV analysis of a result manifest and its referenced CSVs."""

import csv
from dataclasses import asdict, dataclass
from hashlib import sha256
from io import StringIO
import math
from pathlib import Path

import numpy as np
from scipy.signal import find_peaks

from .signal_processing import estimate_baseline, reference_pair, smooth_signal


ALGORITHM_VERSION = "offline-cv/1.4"


@dataclass(frozen=True)
class Profile:
    cycle: str | int = "last"
    sample_prominence_mA: float = 0.00001
    reference_prominence_mA: float = 0.00001
    distance_points: int = 20
    smoothing_points: int = 11
    drift_warning_mV: float = 50.0
    reference_smoothing_method: str = "moving_average"
    reference_selection: str = "dominant_pair"
    reference_dominance_ratio: float = 10.0
    baseline_method: str = "stable_linear"
    baseline_stability_fraction: float = 0.05

    def __post_init__(self):
        if self.cycle not in ("last", "all") and (type(self.cycle) is not int or self.cycle < 1):
            raise ValueError("cycle must be last, all, or a positive integer")
        for value in (self.sample_prominence_mA, self.reference_prominence_mA,
                      self.drift_warning_mV):
            if type(value) not in (float, int) or not math.isfinite(value) or value <= 0:
                raise ValueError("prominence and drift threshold must be finite and positive")
        if type(self.distance_points) is not int or self.distance_points < 1:
            raise ValueError("distance_points must be a positive integer")
        if (type(self.smoothing_points) is not int or self.smoothing_points < 0 or
                self.smoothing_points >= 5 and self.smoothing_points % 2 == 0):
            raise ValueError("smoothing_points must be below 5 or an odd integer")
        for value, choices in ((self.reference_smoothing_method, {"savgol", "moving_average"}),
                               (self.reference_selection, {"strict_pair", "dominant_pair"}),
                               (self.baseline_method, {"fixed_window", "stable_linear"})):
            if not isinstance(value, str) or value not in choices:
                raise ValueError("unknown smoothing, reference selection or baseline method")
        if (type(self.reference_dominance_ratio) not in (int, float) or not math.isfinite(self.reference_dominance_ratio)
                or self.reference_dominance_ratio <= 1):
            raise ValueError("reference_dominance_ratio must be finite and greater than 1")
        if (type(self.baseline_stability_fraction) not in (int, float) or not math.isfinite(self.baseline_stability_fraction)
                or not 0 < self.baseline_stability_fraction < 1):
            raise ValueError("baseline_stability_fraction must be between 0 and 1")


@dataclass
class Curve:
    voltage: np.ndarray
    current: np.ndarray
    cycles: list
    evidence: dict


def _legs(voltage):
    direction = np.sign(np.diff(voltage))
    nonzero = np.flatnonzero(direction)
    if not nonzero.size:
        return []
    previous = np.maximum.accumulate(np.where(direction != 0, np.arange(len(direction)), nonzero[0]))
    direction = direction[previous]
    turns = [0, *list(np.flatnonzero(np.diff(direction)) + 1), len(voltage) - 1]
    return [(start, end, direction[start]) for start, end in zip(turns, turns[1:])]


def _infer_cycles(voltage):
    """Recognize triangular scans that close at the recorded starting potential."""
    legs = _legs(voltage)
    if len(legs) < 2:
        raise ValueError("CSV has no complete CV cycle")
    oriented = voltage * legs[0][2]
    initial = oriented[0]
    steps = np.abs(np.diff(oriented))
    tolerance = float(np.median(steps[steps > 0])) * 0.51
    starts = [0]
    for index, (start, end, direction) in enumerate(legs[1:], 1):
        if direction == legs[0][2]:
            if oriented[start] > initial + tolerance or oriented[end] < initial - tolerance:
                continue
            crossing = start + int(np.argmin(np.abs(oriented[start:end + 1] - initial)))
            if abs(oriented[crossing] - initial) > tolerance:
                raise ValueError("cycle boundary is ambiguous; supply the Cycle column")
            starts.append(crossing)
        elif index == len(legs) - 1 and abs(oriented[end] - initial) <= tolerance:
            starts.append(end)
    if starts[-1] != len(voltage) - 1:
        raise ValueError("scan does not end at its start potential; supply the Cycle column")
    return [(i, a, b + 1) for i, (a, b) in enumerate(zip(starts, starts[1:]), 1)]


def _read_curve(root, entry):
    relative = Path(entry["file"])
    path = (root / relative).resolve()
    if relative.is_absolute() or not path.is_relative_to(root) or path.suffix.lower() != ".csv":
        raise ValueError("curve must be a CSV inside the manifest directory")
    if path.stat().st_size > 20_000_000:
        raise ValueError("curve exceeds 20 MB")
    raw = path.read_bytes()
    e_scale = {"V": 1000, "mV": 1}.get(entry.get("potential_unit"))
    i_scale = {"A": 1000, "mA": 1}.get(entry.get("current_unit"))
    if e_scale is None or i_scale is None:
        raise ValueError("declare potential_unit V/mV and current_unit A/mA")
    reader = csv.DictReader(StringIO(raw.decode("utf-8-sig")))
    if not reader.fieldnames or not {"Time", "E", "I"} <= set(reader.fieldnames):
        raise ValueError("CSV must contain Time,E,I")
    values, labels = [], []
    for row in reader:
        values.append([float(row["Time"]), float(row["E"]) * e_scale, float(row["I"]) * i_scale])
        if "Cycle" in row:
            labels.append(int(row["Cycle"]))
    if len(values) < 6:
        raise ValueError("curve has too few points")
    time, voltage, current = np.asarray(values).T
    if not np.isfinite([time, voltage, current]).all() or np.any(np.diff(time) <= 0):
        raise ValueError("curve must have finite values and strictly increasing Time")
    if labels:
        starts = [0, *list(np.flatnonzero(np.diff(labels)) + 1), len(labels)]
        cycles = [(labels[a], a, b) for a, b in zip(starts, starts[1:])]
        if [i for i, _, _ in cycles] != list(range(1, len(cycles) + 1)):
            raise ValueError("Cycle labels must be contiguous, starting at 1")
    else:
        cycles = _infer_cycles(voltage)
    if not cycles or any(len(_legs(voltage[a:b])) < 2 for _, a, b in cycles):
        raise ValueError("every CV cycle must contain both scan directions")
    return Curve(voltage, current, cycles,
                 {"file": path.relative_to(root).as_posix(), "sha256": sha256(raw).hexdigest(),
                  "input_units": {"potential": entry["potential_unit"], "current": entry["current_unit"]},
                  "normalized_units": {"potential": "mV", "current": "mA"},
                  "point_count": len(values), "cycles": [int(c[0]) for c in cycles]})


def _find(curve, cycle_selection, profile, prominence, *, reference=False):
    if cycle_selection == "last":
        cycles = curve.cycles[-1:]
    else:
        cycles = [item for item in curve.cycles if cycle_selection in ("all", item[0])]
    if not cycles:
        raise ValueError("selected cycle is unavailable")
    peaks = []
    for cycle, a, b in cycles:
        for start, end, direction in _legs(curve.voltage[a:b]):
            left, right = a + start, a + end + 1
            current = curve.current[left:right]
            voltage = curve.voltage[left:right]
            smooth, smoothing = smooth_signal(current, profile.smoothing_points,
                                              profile.reference_smoothing_method if reference else "savgol")
            found, props = find_peaks(direction * smooth, prominence=prominence,
                                      distance=profile.distance_points, width=0)
            gap = max(4, profile.distance_points)
            previous_peak = -gap
            for peak, prominence_value, width in zip(found, props["prominences"], props["widths"]):
                height, fit_range, baseline = estimate_baseline(voltage, current, int(peak), previous_peak, gap,
                                                                profile.baseline_method, profile.baseline_stability_fraction,
                                                                float(width))
                previous_peak = int(peak)
                if fit_range is not None:
                    fit_range = [int(left + index) for index in fit_range]
                if baseline and "alternatives" in baseline:
                    for alternative in baseline["alternatives"]:
                        alternative["indices"] = [int(left + index) for index in alternative["indices"]]
                peaks.append({
                    "cycle": cycle, "kind": "oxidation" if direction > 0 else "reduction",
                    "index": int(left + peak), "potential_mV": float(voltage[peak]),
                    "current_mA": float(current[peak]), "height_mA": height,
                    "prominence_mA": float(prominence_value), "baseline_indices": fit_range,
                    "source": "automatic", "baseline": baseline,
                    "smoothing": smoothing,
                })
    return peaks


def _reviewed_peaks(curve, review, selection, *, require_baseline):
    """Replay explicit annotations tied to the exact CSV bytes."""
    if review["curve_sha256"] != curve.evidence["sha256"]:
        raise ValueError("peak review digest does not match the CSV")
    annotations = review["peaks"]
    if not isinstance(annotations, list) or not annotations:
        raise ValueError("peak review requires a nonempty list of annotations")
    cycles = [c for c in curve.cycles if selection == "all" or selection == c[0]]
    if selection == "last":
        cycles = curve.cycles[-1:]
    peaks = []
    for annotation in annotations:
        index, kind = annotation["index"], annotation["kind"]
        if type(index) is not int or kind not in {"oxidation", "reduction"}:
            raise ValueError("reviewed peak needs an integer index and a valid type")
        matches = [(cycle, a + start) for cycle, a, b in cycles
                   for start, end, direction in _legs(curve.voltage[a:b])
                   if a + start < index < a + end
                   and kind == ("oxidation" if direction > 0 else "reduction")]
        if len(matches) != 1 or any(p["index"] == index for p in peaks):
            raise ValueError("reviewed peak must be unique and within the selected scan branch")
        cycle, branch_start = matches[0]
        bounds = annotation.get("baseline_indices")
        height, baseline = None, None
        if bounds is not None:
            if (not isinstance(bounds, list) or len(bounds) != 2 or
                    any(type(point) is not int for point in bounds)):
                raise ValueError("reviewed baseline requires two integer indices")
            start, end = bounds
            if start < branch_start or end - start < 2 or end >= index:
                raise ValueError("reviewed baseline must contain at least three pre-peak points on the same branch")
            voltage = curve.voltage[start:end + 1]
            if np.ptp(voltage) == 0:
                raise ValueError("reviewed baseline needs a nonzero potential span")
            fit = np.polyfit(voltage, curve.current[start:end + 1], 1)
            height = float(curve.current[index] - np.polyval(fit, curve.voltage[index]))
            baseline = {"method": "explicit_annotation", "slope_mA_per_mV": float(fit[0]),
                        "intercept_mA": float(fit[1]),
                        "current_at_peak_mA": float(np.polyval(fit, curve.voltage[index]))}
        elif require_baseline:
            raise ValueError("reviewed sample peaks require a baseline interval")
        peaks.append({"cycle": cycle, "kind": kind, "index": index,
                      "potential_mV": float(curve.voltage[index]), "current_mA": float(curve.current[index]),
                      "height_mA": height, "baseline_indices": bounds, "prominence_mA": None,
                      "source": "reviewed", "baseline": baseline})
    return peaks


def _background(sample, background):
    corrected = sample.current.copy()
    if len(sample.cycles) != len(background.cycles):
        raise ValueError("sample and background have different cycle counts")
    subtracted = np.zeros(len(corrected), dtype=bool)
    for (_, a, b), (_, c, d) in zip(sample.cycles, background.cycles):
        sample_legs = _legs(sample.voltage[a:b])
        background_legs = _legs(background.voltage[c:d])
        if [leg[2] for leg in sample_legs] != [leg[2] for leg in background_legs]:
            raise ValueError("sample and background have different scan branches")
        for (p, q, direction), (r, s, _) in zip(sample_legs, background_legs):
            indices = np.arange(a + p, a + q + 1)
            indices = indices[~subtracted[indices]]
            e = direction * background.voltage[c + r:c + s + 1]
            i = background.current[c + r:c + s + 1]
            target = direction * sample.voltage[indices]
            if len(target) and (min(target) < e[0] - 1e-8 or max(target) > e[-1] + 1e-8):
                raise ValueError("background does not cover the sample potential range")
            corrected[indices] -= np.interp(target, e, i)
            subtracted[indices] = True
    return Curve(sample.voltage, corrected, sample.cycles, sample.evidence)


_INPUT_ERRORS = (OSError, ValueError, KeyError, TypeError, csv.Error)


def _reference(root, entry, channel, profile):
    if entry is None:
        return {"status": "missing", "reason_code": "reference_not_acquired"}
    try:
        if entry["channel"] != channel:
            raise ValueError("reference channel differs from sample")
        if entry.get("status") == "failed":
            return {"status": "acquisition_failed", "reason_code": "reference_acquisition_failed"}
        flag = entry.get("qc_flag", "normal")
        if flag not in {"normal", "warning", "rejected"}:
            raise ValueError("unknown reference QC flag")
        if entry.get("trusted") is not True or flag == "rejected":
            return {"status": "rejected", "file": entry["file"], "reason_code": "reference_not_trusted"}
        curve = _read_curve(root, entry)
        review = entry.get("peak_review")
        peaks = (_find(curve, "last", profile, profile.reference_prominence_mA, reference=True) if review is None
                 else _reviewed_peaks(curve, review, "last", require_baseline=False))
        oxidation = [p for p in peaks if p["kind"] == "oxidation"]
        reduction = [p for p in peaks if p["kind"] == "reduction"]
        if not peaks:
            return {"status": "no_signal", "reason_code": "no_reference_peaks", **curve.evidence}
        selected, selection = reference_pair(peaks, profile.reference_selection, profile.reference_dominance_ratio)
        if selected is None:
            return {"status": "ambiguous", "reason_code": "ambiguous_peaks", **curve.evidence,
                    "reason": "reference requires one unambiguous oxidation/reduction pair",
                    "peaks": peaks, "selection": selection}
        peaks = selected
        oxidation = [p for p in peaks if p["kind"] == "oxidation"]
        reduction = [p for p in peaks if p["kind"] == "reduction"]
        pa, pc = oxidation[0]["potential_mV"], reduction[0]["potential_mV"]
        if pa <= pc:
            return {"status": "invalid", "reason_code": "invalid_peak_order",
                    **curve.evidence, "reason": "Epa must exceed Epc"}
        return {"status": "usable", **curve.evidence, "qc_flag": flag, "E_half_mV": (pa + pc) / 2,
                "delta_Ep_mV": pa - pc, "peaks": peaks, "selection": selection}
    except FileNotFoundError:
        return {"status": "artifact_missing", "reason_code": "reference_file_missing"}
    except _INPUT_ERRORS as exc:
        return {"status": "invalid", "reason_code": "invalid_reference_data", "reason": str(exc)}


def _analyze_measurement(root, item, plan, profile):
    position = item["position"]
    channel = item["channel"]
    result = {"position": position, "channel": channel}
    if item.get("qc_flag", "normal") not in {"normal", "warning", "rejected"}:
        return {**result, "status": "review_required", "reason_code": "invalid_measurement_qc"}
    if item.get("status") != "completed":
        return {**result, "status": "execution_failed", "reason_code": "measurement_acquisition_failed",
                "reason": item.get("reason", "incomplete")}
    before = _reference(root, item.get("before"), channel, profile)
    after = _reference(root, item.get("after"), channel, profile)
    result["references"] = {"before": before, "after": after}
    if before.get("sha256") and before.get("file") == after.get("file"):
        return {**result, "status": "review_required", "reason": "before and after use the same CSV"}
    used = [side for side in (before, after) if side["status"] == "usable"]
    levels = [side["E_half_mV"] for side in used]
    reference = sum(levels) / len(levels) if levels else None
    drift = abs(levels[0] - levels[1]) if len(levels) == 2 else None
    warnings = []
    if any(side["status"] in {"ambiguous", "artifact_missing", "invalid"} for side in (before, after)):
        warnings.append("reference_needs_review")
    if not used and any(side["status"] == "rejected" for side in (before, after)):
        warnings.append("reference_needs_review")
    if item.get("qc_flag") in {"warning", "rejected"}:
        warnings.append("measurement_qc_" + item["qc_flag"])
    if drift is not None and drift > profile.drift_warning_mV:
        warnings.append("reference_drift")
    if any(side["qc_flag"] == "warning" for side in used):
        warnings.append("reference_qc_warning")
    if any(side.get("selection", {}).get("requires_review") for side in used):
        warnings.append("reference_candidates_suppressed")
    result.update(reference_mV=reference, drift_mV=drift, warnings=warnings,
                  reference_mode=("both" if len(used) == 2 else
                                  "before" if before in used else "after" if used else "none"))
    if plan.intent == "repeat_reference":
        status = "review_required" if warnings else "reference_recovered" if used else "reference_failed"
        return {**result, "status": status}
    try:
        if item["sample"]["channel"] != channel:
            raise ValueError("sample CSV channel differs from submitted plan")
        sample = _read_curve(root, item["sample"])
        result["sample"] = sample.evidence
        if any(side.get("file") == sample.evidence["file"] for side in used):
            raise ValueError("sample and reference must use separate CSVs")
        if len(sample.cycles) != plan.batch["分析仪参数"][position]["扫描圈数"]:
            raise ValueError("sample cycle count differs from the submitted plan")
        result["background"] = {"status": "not_requested"}
        if item.get("background") is not None:
            if item["sample"].get("peak_review") is not None:
                raise ValueError("reviewed peaks require the finalized, background-corrected CSV")
            background = item["background"]
            conditions = item.get("conditions")
            if not isinstance(conditions, dict) or not {"scan_rate", "solvent", "electrolyte"} <= conditions.keys():
                raise ValueError("background subtraction requires sample test conditions")
            if (background["channel"] != channel or background["conditions"] != conditions or
                    conditions["scan_rate"] != plan.batch["分析仪参数"][position]["扫描速率"]):
                raise ValueError("background conditions do not match the planned measurement")
            blank = _read_curve(root, background)
            sample = _background(sample, blank)
            result["background"] = {"status": "subtracted", **blank.evidence}
        review = item["sample"].get("peak_review")
        peaks = (_find(sample, profile.cycle, profile, profile.sample_prominence_mA) if review is None
                 else _reviewed_peaks(sample, review, profile.cycle, require_baseline=True))
        for peak in peaks:
            peak["potential_vs_DmFc_mV"] = (peak["potential_mV"] - reference
                                             if reference is not None else None)
        result["peaks"] = peaks
    except FileNotFoundError:
        return {**result, "status": "review_required", "reason_code": "measurement_file_missing"}
    except _INPUT_ERRORS as exc:
        return {**result, "status": "review_required", "reason_code": "invalid_measurement_data", "reason": str(exc)}
    if not peaks:
        warnings.append("no_sample_peaks")
    if any(p["height_mA"] is None for p in peaks):
        warnings.append("baseline_needs_review")
    if any(p.get("baseline", {}).get("status") == "unstable_estimate" for p in peaks):
        warnings.append("baseline_unstable")
    if any(p["height_mA"] is not None and
           p["height_mA"] * (1 if p["kind"] == "oxidation" else -1) <= 0 for p in peaks):
        warnings.append("baseline_sign_mismatch")
    if reference is None:
        if warnings:
            return {**result, "status": "review_required", "reason_code": "reference_needs_review"}
        return {**result, "status": "reference_failed", "reason_code": "no_usable_reference",
                "reason": "no usable DmFc reference"}
    return {**result, "status": "review_required" if warnings else "usable"}


def analyze(plan, manifest, root, profile=None):
    profile = profile or Profile()
    if manifest.get("schema") != "cv-results/1" or manifest.get("plan_sha256") != plan.digest:
        raise ValueError("result manifest does not match the exact plan")
    if manifest.get("evidence") not in {"synthetic", "historical_replay"}:
        raise ValueError("offline results must declare synthetic or historical_replay evidence")
    records = manifest["measurements"]
    if [item["position"] for item in records] != list(plan.positions):
        raise ValueError("result manifest must contain every planned position in order")
    for item, assignment in zip(records, plan.assignments):
        if item.get("group") != assignment["group"] or item.get("channel") != assignment["channel"]:
            raise ValueError("result grouping or channel differs from the submitted plan")
    return {
        "algorithm": ALGORITHM_VERSION, "profile": asdict(profile), "plan_sha256": plan.digest,
        "evidence": manifest["evidence"], "run_id": manifest["run_id"],
        "methods": {"reference_selection": profile.reference_selection, "reference_smoothing": profile.reference_smoothing_method,
                    "automatic_baseline": profile.baseline_method,
                    "website_automatic_parity": "not_qualified", "annotation_replay": "arithmetic_only"},
        "measurements": [_analyze_measurement(Path(root).resolve(), item, plan, profile)
                         for item in records],
    }
