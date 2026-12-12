"""CV 峰识别及指定峰位电流读取。

自动识峰先按正扫/反扫分支处理，经平滑和候选峰过滤后，再调用线性基线算法计算
真实峰高。数据库中的 ``I_auto_A``/``I_curated_A`` 是基线校正峰高；原始峰位电流
和峰位基线分别保存在 ``I_raw_A_*`` 与 ``I_baseline_A_*`` 中。
"""
from __future__ import annotations
from typing import Dict, Iterable, List, Tuple
import json
import numpy as np
import pandas as pd
from scipy.interpolate import CubicSpline
from scipy.signal import find_peaks


def smooth(y: np.ndarray, window: int) -> np.ndarray:
    """用局部均值锚点和自然三次样条平滑电流，短数据或小窗口保持原值。"""
    y = np.asarray(y, dtype=float)
    window = int(window)
    n = len(y)
    if window < 5 or n < window:
        return y

    half = max(1, window // 2)
    step = max(2, half)
    x = np.arange(n, dtype=float)

    anchors_x: list[float] = [0.0]
    anchors_y: list[float] = [float(np.nanmean(y[: min(n, window)]))]

    for center in range(step, n - 1, step):
        start = max(0, center - half)
        stop = min(n, center + half + 1)
        segment = y[start:stop]
        if len(segment) == 0:
            continue
        anchors_x.append(float(center))
        anchors_y.append(float(np.nanmean(segment)))

    if anchors_x[-1] != float(n - 1):
        anchors_x.append(float(n - 1))
        anchors_y.append(float(np.nanmean(y[max(0, n - window): n])))

    unique_x, unique_idx = np.unique(np.asarray(anchors_x, dtype=float), return_index=True)
    unique_y = np.asarray(anchors_y, dtype=float)[unique_idx]
    if len(unique_x) < 3 or not np.isfinite(unique_y).all():
        return y

    if len(unique_x) == 3:
        return np.interp(x, unique_x, unique_y)

    spline = CubicSpline(unique_x, unique_y, bc_type="natural")
    return spline(x)


def _direction_segments(df: pd.DataFrame, direction: str) -> Iterable[pd.DataFrame]:
    """按指定扫描方向返回连续数据段，避免跨换向点寻找同一个峰。"""
    if "scan_direction" not in df.columns:
        yield df.reset_index(drop=True)
        return
    d = df[df["scan_direction"] == direction].copy()
    if d.empty:
        return
    breaks = d.index.to_series().diff().fillna(1).ne(1).cumsum()
    for _, g in d.groupby(breaks):
        if len(g) > 2:
            yield g.reset_index(drop=True)


def _edge_span(n: int) -> int:
    return max(1, min(max(3, n // 20), max(1, n // 3)))


def _linear_baseline(df: pd.DataFrame, y_values: np.ndarray | None = None) -> np.ndarray:
    """利用支路两端拟合粗略直线基线，主要用于自动候选峰检测。"""
    e = pd.to_numeric(df["E"], errors="coerce").to_numpy(dtype=float)
    y = pd.to_numeric(df["I"], errors="coerce").to_numpy(dtype=float) if y_values is None else np.asarray(y_values, dtype=float)
    if len(df) == 0:
        return np.array([], dtype=float)
    span = _edge_span(len(df))
    e0 = float(np.nanmedian(e[:span]))
    e1 = float(np.nanmedian(e[-span:]))
    y0 = float(np.nanmedian(y[:span]))
    y1 = float(np.nanmedian(y[-span:]))
    if not all(np.isfinite(v) for v in [e0, e1, y0, y1]) or abs(e1 - e0) < 1e-12:
        x = np.arange(len(df), dtype=float)
        return np.interp(x, [0.0, float(len(df) - 1)], [y0 if np.isfinite(y0) else 0.0, y1 if np.isfinite(y1) else 0.0])
    return y0 + (e - e0) * (y1 - y0) / (e1 - e0)


def _baseline_at_point(branch: pd.DataFrame, E_mV: float) -> float:
    baseline = _linear_baseline(branch)
    if len(branch) == 0 or len(baseline) == 0:
        return np.nan
    e = pd.to_numeric(branch["E"], errors="coerce").to_numpy(dtype=float)
    idx = int(np.nanargmin(np.abs(e - float(E_mV))))
    return float(baseline[idx])


def _candidate_signal(branch: pd.DataFrame, peak_type: str, smoothing_window: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """生成原始、平滑及粗基线校正信号；还原峰翻转符号后统一找极大值。"""
    raw = branch["I"].to_numpy(dtype=float)
    y = smooth(raw, smoothing_window)
    baseline = np.full(len(y), np.nan, dtype=float)
    return y, y, baseline


def _is_local_extremum(signal: np.ndarray, idx: int, peak_type: str) -> bool:
    if idx <= 0 or idx >= len(signal) - 1:
        return False
    center = signal[idx]
    left = signal[idx - 1]
    right = signal[idx + 1]
    if not np.isfinite(center) or not np.isfinite(left) or not np.isfinite(right):
        return False
    if peak_type == "oxidation":
        return bool(center >= left and center >= right and (center > left or center > right))
    return bool(center <= left and center <= right and (center < left or center < right))


def _find_peak_candidates(signal: np.ndarray, peak_type: str, edge_points: int, distance: int, prominence: float) -> List[Tuple[int, float]]:
    """调用 scipy.find_peaks 寻找候选，并排除换向点附近的不稳定点。"""
    target = signal if peak_type == "oxidation" else -signal
    # Direct mapping to scipy.signal.find_peaks:
    # - prominence: minimum vertical prominence of a peak
    # - distance: minimum horizontal spacing in sample points
    find_peaks_kwargs = {
        "prominence": float(abs(prominence)),
        "distance": max(1, int(distance)),
    }
    indices, props = find_peaks(target, **find_peaks_kwargs)
    if len(indices) == 0:
        return []
    keep = (indices >= int(edge_points)) & (indices < len(signal) - int(edge_points))
    prominences = props.get("prominences", np.zeros(len(indices), dtype=float))
    return [
        (int(idx), float(prom))
        for idx, prom, keep_flag in zip(indices, prominences, keep)
        if bool(keep_flag)
    ]


def _refine_peak_index(corrected_raw: np.ndarray, approx_idx: int, peak_type: str, radius: int) -> int | None:
    """在平滑峰附近回到原始信号，确定更准确的局部极值下标。"""
    start = max(1, int(approx_idx) - int(radius))
    stop = min(len(corrected_raw) - 1, int(approx_idx) + int(radius) + 1)
    extrema = [j for j in range(start, stop) if _is_local_extremum(corrected_raw, j, peak_type)]
    if not extrema:
        return None
    if peak_type == "oxidation":
        extrema.sort(key=lambda j: (abs(j - approx_idx), -corrected_raw[j]))
    else:
        extrema.sort(key=lambda j: (abs(j - approx_idx), corrected_raw[j]))
    return int(extrema[0])


def _local_peak_baseline(signal: np.ndarray, idx: int, peak_type: str, radius: int) -> float | None:
    start = max(0, int(idx) - int(radius))
    stop = min(len(signal), int(idx) + int(radius) + 1)
    left = signal[start:int(idx)]
    right = signal[int(idx) + 1:stop]
    if len(left) == 0 or len(right) == 0:
        return None
    if peak_type == "oxidation":
        left_ref = float(np.nanmin(left))
        right_ref = float(np.nanmin(right))
        return max(left_ref, right_ref)
    left_ref = float(np.nanmax(left))
    right_ref = float(np.nanmax(right))
    return min(left_ref, right_ref)


def _enforce_min_distance(candidates: List[Dict], distance: int) -> List[Dict]:
    """相邻候选过近时仅保留显著性更高者。"""
    if not candidates:
        return []
    ranked = sorted(candidates, key=lambda item: abs(float(item["I_auto_A"])), reverse=True)
    kept: list[dict] = []
    kept_indices: list[int] = []
    for item in ranked:
        idx = int(item["_branch_index"])
        if all(abs(idx - prev_idx) >= int(distance) for prev_idx in kept_indices):
            kept.append(item)
            kept_indices.append(idx)
    kept.sort(key=lambda item: int(item["_branch_index"]))
    return kept


def _filter_candidates_by_relative_height(
    candidates: List[Dict],
    min_peak_ratio: float,
    min_abs_peak_current: float,
) -> List[Dict]:
    if not candidates:
        return []
    min_peak_ratio = float(min_peak_ratio)
    min_abs_peak_current = float(min_abs_peak_current)
    if min_peak_ratio <= 0 and min_abs_peak_current <= 0:
        return candidates
    max_abs_peak = max(abs(float(item["I_auto_A"])) for item in candidates)
    keep = []
    for item in candidates:
        peak_abs = abs(float(item["I_auto_A"]))
        ratio_ok = (min_peak_ratio <= 0) or (max_abs_peak > 0 and peak_abs / max_abs_peak >= min_peak_ratio)
        abs_ok = (min_abs_peak_current <= 0) or (peak_abs >= min_abs_peak_current)
        if ratio_ok and abs_ok:
            keep.append(item)
    return keep


def _filter_candidates_by_relative_prominence(
    candidates: List[Dict],
    min_prominence_ratio: float,
) -> List[Dict]:
    if not candidates:
        return []
    min_prominence_ratio = float(min_prominence_ratio)
    if min_prominence_ratio <= 0:
        return candidates
    max_prominence = max(float(item.get("_peak_prominence", 0.0)) for item in candidates)
    if max_prominence <= 0:
        return candidates
    keep: list[dict] = []
    for item in candidates:
        prominence = float(item.get("_peak_prominence", 0.0))
        if prominence / max_prominence >= min_prominence_ratio:
            keep.append(item)
    return keep


def _filter_candidates_by_branch_peak_ratio(
    candidates: List[Dict],
    min_branch_peak_ratio: float,
) -> List[Dict]:
    if not candidates:
        return []
    min_branch_peak_ratio = float(min_branch_peak_ratio)
    if min_branch_peak_ratio <= 0:
        return candidates
    keep: list[dict] = []
    for item in candidates:
        branch_abs_max = float(item.get("_branch_abs_max", 0.0) or 0.0)
        if branch_abs_max <= 0:
            keep.append(item)
            continue
        peak_abs = abs(float(item["I_auto_A"]))
        if peak_abs / branch_abs_max >= min_branch_peak_ratio:
            keep.append(item)
    return keep


def extract_peaks(
    df: pd.DataFrame,
    cycle_label: str,
    prominence: float,
    distance: int,
    smoothing_window: int,
    min_branch_peak_ratio: float = 0.08,
    min_peak_ratio: float = 0.0,
    min_abs_peak_current: float = 0.0,
    min_prominence_ratio: float = 0.0,
) -> List[Dict]:
    """从一个循环中提取氧化峰和还原峰，并计算每个峰的线性基线峰高。

    无法得到可靠基线的候选不会作为有效自动峰写入。``cycle_label`` 仅描述当前
    循环；界面将电位标为 mV、电流及 prominence 标为 mA，数值不在此换算。
    """
    distance = max(1, int(distance))
    rows = []
    branch_by_type = {"oxidation": "forward", "reduction": "reverse"}
    edge_points = max(3, min(max(int(smoothing_window), distance // 2), max(3, len(df) // 20)))
    refine_radius = max(2, int(smoothing_window) // 2, distance // 4)
    for typ, direction in branch_by_type.items():
        candidates: list[dict] = []
        for branch in _direction_segments(df, direction):
            if len(branch) <= edge_points * 2 + 3:
                continue
            signal, candidate_signal, baseline = _candidate_signal(branch, typ, smoothing_window)
            raw_signal = branch["I"].to_numpy(dtype=float)
            branch_abs_max = float(np.nanmax(np.abs(raw_signal))) if len(raw_signal) else 0.0
            approx_candidates = _find_peak_candidates(candidate_signal, typ, edge_points, distance, prominence)
            for approx_i, peak_prominence in approx_candidates:
                i = _refine_peak_index(candidate_signal, approx_i, typ, refine_radius)
                if i is None or i < edge_points or i >= len(branch) - edge_points:
                    continue
                r = branch.iloc[i]
                # Peak current is the signed vertical distance from the fitted
                # pre-peak baseline at the peak potential. Candidates without
                # enough preceding baseline are left for manual review.
                from .baseline import fit_peak_baseline
                try:
                    fit = fit_peak_baseline(df, float(r["E"]), typ, cycle=1)
                except ValueError:
                    continue
                fit["cycle"] = str(cycle_label)
                candidates.append({
                    "peak_type": typ,
                    "cycle_index": cycle_label,
                    "scan_direction": r.get("scan_direction", direction),
                    "E_raw_mV_auto": fit["E_peak_mV"],
                    "I_auto_A": fit["I_A"],
                    "I_raw_A_auto": fit["I_raw_A"],
                    "I_baseline_A_auto": fit["I_baseline_A"],
                    "baseline_fit_json": json.dumps(fit),
                    "_peak_prominence": float(peak_prominence),
                    "_branch_abs_max": branch_abs_max,
                    "_branch_index": int(i),
                })
        candidates = _enforce_min_distance(candidates, distance)
        candidates = _filter_candidates_by_branch_peak_ratio(candidates, min_branch_peak_ratio)
        candidates = _filter_candidates_by_relative_prominence(candidates, min_prominence_ratio)
        candidates = _filter_candidates_by_relative_height(candidates, min_peak_ratio, min_abs_peak_current)
        # sort by potential, not by index, for stable peak_order
        candidates = sorted(candidates, key=lambda p: p["E_raw_mV_auto"])
        for order, item in enumerate(candidates, start=1):
            item.pop("_branch_abs_max", None)
            item.pop("_branch_index", None)
            item.pop("_peak_prominence", None)
            item["peak_order"] = order
            rows.append(item)
    return rows


def reference_ehalf(peaks: List[Dict]) -> Dict:
    """取首个氧化/还原峰，计算参比半波电位及峰间距。"""
    ox = [p for p in peaks if p["peak_type"] == "oxidation"]
    red = [p for p in peaks if p["peak_type"] == "reduction"]
    if not ox or not red:
        return {"Epa_mV": None, "Ipa_A": None, "Epc_mV": None, "Ipc_A": None, "E_half_mV": None}
    # use most intense oxidation and reduction peaks
    pa = max(ox, key=lambda p: abs(p["I_auto_A"]))
    pc = max(red, key=lambda p: abs(p["I_auto_A"]))
    ehalf = (pa["E_raw_mV_auto"] + pc["E_raw_mV_auto"]) / 2.0
    return {"Epa_mV": pa["E_raw_mV_auto"], "Ipa_A": pa["I_auto_A"], "Epc_mV": pc["E_raw_mV_auto"], "Ipc_A": pc["I_auto_A"], "E_half_mV": ehalf}


def nearest_current(df: pd.DataFrame, E_mV: float, peak_type: str, direction: str = "auto") -> Dict:
    """在指定扫描支路找到最接近目标电位的原始数据点。"""
    d = df.copy()
    if direction == "auto":
        direction = "forward" if peak_type == "oxidation" else "reverse"
    if direction in ["forward", "reverse"] and "scan_direction" in d.columns:
        dd = d[d["scan_direction"] == direction]
        if len(dd) > 0:
            d = dd
    idx = (d["E"] - E_mV).abs().idxmin()
    r = d.loc[idx]
    raw_i = float(r["I"])
    return {
        "E_raw_mV": float(r["E"]),
        "I_A": raw_i,
        "I_raw_A": raw_i,
        "I_baseline_A": None,
        "scan_direction": str(r.get("scan_direction", direction)),
    }


def baseline_corrected_current_at_point(df: pd.DataFrame, E_mV: float, I_raw_A: float, peak_type: str, direction: str = "auto") -> Dict:
    """对指定峰点应用统一基线拟合，返回原始、基线和差值电流。"""
    from .baseline import fit_peak_baseline
    fit = fit_peak_baseline(df, E_mV, peak_type)
    return {
        "I_A": fit["I_A"],
        "I_raw_A": fit["I_raw_A"],
        "I_baseline_A": fit["I_baseline_A"],
        "baseline_fit": fit,
    }
