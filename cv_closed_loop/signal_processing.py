"""Auditable signal choices; no dataset-specific potentials or expected fit intervals."""

import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.signal import savgol_filter


def smooth_signal(current, points, method):
    window = min(points, len(current) - (len(current) % 2 == 0))
    if window < 5:
        return current, {"method": "none", "points": int(window), "order": None, "mode": None}
    if method == "moving_average":
        return uniform_filter1d(current, window, mode="reflect"), {
            "method": method, "points": int(window), "order": None, "mode": "reflect"}
    return savgol_filter(current, window, 2), {
        "method": "savgol", "points": int(window), "order": 2, "mode": "interp"}


def estimate_baseline(voltage, current, peak, previous_peak, gap, method, stability_fraction, peak_width=0):
    exclusion = gap if method == "fixed_window" else max(gap, int(np.ceil(2 * peak_width)))
    end_limit = peak - exclusion
    first = max(gap, previous_peak + gap)
    if method == "fixed_window":
        bounds = (max(2, previous_peak + gap, end_limit - 2 * gap), end_limit)
        candidates = []
    else:
        # Prefix sums evaluate windows and independent half-window extrapolations.
        x = np.asarray(voltage - voltage[0], dtype=np.longdouble)
        y = np.asarray(current, dtype=np.longdouble)
        sums = [np.r_[np.longdouble(0), np.cumsum(value)] for value in (x, y, x * x, x * y, y * y)]
        def fit(start, stop):
            n = stop - start
            sx, sy, sxx, sxy, syy = (s[stop] - s[start] for s in sums)
            denominator = sxx - sx * sx / n
            if denominator <= 0:
                return None
            slope = (sxy - sx * sy / n) / denominator
            intercept = (sy - slope * sx) / n
            residual2 = syy - 2 * slope * sxy - 2 * intercept * sy + slope * slope * sxx + 2 * slope * intercept * sx + n * intercept * intercept
            return float(slope * x[peak] + intercept), float(np.sqrt(max(0, residual2) / n))
        candidates = []
        step = max(1, gap // 4)
        for length in sorted({max(6, round(gap * scale)) for scale in (1.5, 2.5, 4)}):
            for start in range(first, end_limit - length + 1, step):
                stop, middle = start + length, start + length // 2
                whole, a, b = fit(start, stop), fit(start, middle), fit(middle, stop)
                if whole is None or a is None or b is None:
                    continue
                prediction, residual = whole
                disagreement = abs(a[0] - b[0])
                candidates.append({"indices": [start, stop - 1], "prediction_mA": prediction,
                                   "residual_mA": residual, "split_disagreement_mA": disagreement,
                                   "score_mA": residual + disagreement})
        if not candidates:
            return None, None, {"method": method, "status": "insufficient_pre_peak_region"}
        candidates.sort(key=lambda c: (c["score_mA"], -len(range(c["indices"][0], c["indices"][1] + 1))))
        bounds = (candidates[0]["indices"][0], candidates[0]["indices"][1] + 1)
    start, stop = bounds
    if stop - start < 3 or np.ptp(voltage[start:stop]) == 0:
        return None, None, {"method": method, "status": "insufficient_pre_peak_region"}
    slope, intercept = np.polyfit(voltage[start:stop], current[start:stop], 1)
    predicted = float(slope * voltage[peak] + intercept)
    height = float(current[peak] - predicted)
    baseline = {"method": method, "pre_peak_exclusion_points": exclusion,
                "slope_mA_per_mV": float(slope), "intercept_mA": float(intercept),
                "current_at_peak_mA": predicted, "status": "unqualified_heuristic"}
    if candidates:
        best = candidates[0]
        # Do not let a numerically perfect but distant plateau hide other
        # plausible linear regions. Their disagreement is model uncertainty.
        tolerance = max(best["score_mA"] * 2, stability_fraction * abs(height),
                        np.finfo(float).eps * max(float(np.max(np.abs(current))), 1e-12) * 100)
        plausible = [c for c in candidates if c["score_mA"] <= tolerance]
        heights = [float(current[peak] - c["prediction_mA"]) for c in plausible]
        spread = max(heights) - min(heights)
        uncertainty = max(spread, best["split_disagreement_mA"])
        stable = uncertainty <= stability_fraction * max(abs(height), 1e-15)
        baseline.update(status="stable_estimate" if stable else "unstable_estimate",
                        candidate_count=len(candidates), plausible_count=len(plausible),
                        split_disagreement_mA=best["split_disagreement_mA"], residual_mA=best["residual_mA"],
                        height_range_mA=[min(heights), max(heights)], uncertainty_mA=uncertainty,
                        stability_fraction=stability_fraction,
                        alternatives=plausible[:10])
    return height, [int(start), int(stop - 1)], baseline


def reference_pair(peaks, method, minimum_ratio):
    selected, discarded, ratios = [], [], {}
    for kind in ("oxidation", "reduction"):
        candidates = [p for p in peaks if p["kind"] == kind]
        if not candidates:
            return None, {"method": method, "reason": "missing_peak_type"}
        candidates.sort(key=lambda p: -(p["prominence_mA"] or 0))
        if len(candidates) > 1:
            if method != "dominant_pair" or any(p["prominence_mA"] is None for p in candidates):
                return None, {"method": method, "reason": "competing_peaks", "minimum_ratio": minimum_ratio}
            ratio = candidates[0]["prominence_mA"] / candidates[1]["prominence_mA"]
            ratios[kind] = ratio
            if ratio < minimum_ratio:
                return None, {"method": method, "reason": "competing_peaks", "dominance_ratios": ratios,
                              "minimum_ratio": minimum_ratio}
        selected.append(candidates[0])
        discarded.extend(candidates[1:])
    return selected, {"method": method, "dominance_ratios": ratios, "minimum_ratio": minimum_ratio,
                      "discarded_candidates": discarded, "requires_review": bool(discarded)}
