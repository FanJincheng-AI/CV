"""参比峰和样品峰共用的线性基线拟合。

仅在峰所属循环、所属扫描支路中选取峰前数据拟合直线。峰高定义为峰位处原始
电流与拟合基线电流之差；氧化峰应为正向高度，还原峰应为负向高度。
"""


from __future__ import annotations


import json


import numpy as np


import pandas as pd


from .cycle import split_cycles


def fit_peak_baseline(df, potential, peak_type, interval=None, cycle=None):
    """拟合一个峰的扫描前基线，返回峰电流、拟合参数和拟合区间。

    未给 ``interval`` 时会在峰前 65% 范围内比较多个候选窗口；人工给定区间时，
    仍只使用峰前点。返回的 ``I_A`` 满足 ``I_raw_A - I_baseline_A``。
    """
    cycles = split_cycles(df)
    index = int(cycle) - 1 if str(cycle).isdigit() else len(cycles) - 1
    if not 0 <= index < len(cycles):
        raise ValueError("该峰指定的循环不存在")
    direction = "forward" if peak_type == "oxidation" else "reverse"
    branch = cycles[index]
    branch = branch[branch.scan_direction == direction].reset_index(drop=True)
    if branch.empty:
        raise ValueError("未找到对应扫描支路")
    peak_index = int((branch.E - float(potential)).abs().idxmin())
    e_peak = float(branch.iloc[peak_index].E)
    raw = float(branch.iloc[peak_index].I)
    before = branch.iloc[:peak_index].copy()
    if interval is not None:
        lo, hi = sorted(map(float, interval))
        selected = before[before.E.between(lo, hi)]
        method = "manual"
    else:
        # Ignore switching transients and the rising peak. Compare overlapping
        # windows in the first 65% of the pre-peak sweep, with >= 40 mV span.
        n = len(before)
        start = max(3, int(n * .08))
        stop = int(n * .65)
        width = max(12, int(n * .25))
        candidates = []
        sign = 1 if peak_type == "oxidation" else -1
        for left in range(start, max(start, stop - width + 1), max(1, width // 5)):
            part = before.iloc[left:left + width]
            if len(part) < 8 or np.ptp(part.E) < 40:
                continue
            slope, intercept = np.polyfit(part.E, part.I, 1)
            residual = np.asarray(part.I) - (slope * np.asarray(part.E) + intercept)
            height = sign * (raw - (slope * e_peak + intercept))
            if height <= 0:
                continue
            # Penalize extrapolation uncertainty and nonlinearity, not R²:
            # a genuinely flat baseline naturally has a low R².
            uncertainty = np.sqrt(np.mean(residual ** 2)) * (1 + abs(e_peak - part.E.mean()) / np.ptp(part.E))
            candidates.append((uncertainty, part))
        if not candidates:
            raise ValueError("峰前有效基线不足；请手动选择同支路的峰前区间")
        selected = min(candidates, key=lambda item: item[0])[1]
        method = "auto_prepeak_v1"
    if len(selected) < 8 or np.ptp(selected.E) < 1e-6:
        raise ValueError("拟合区间至少需要8个峰前点，且电位不能相同")
    slope, intercept = np.polyfit(selected.E, selected.I, 1)
    prediction = slope * selected.E + intercept
    ss = float(np.sum((selected.I - prediction) ** 2))
    total = float(np.sum((selected.I - selected.I.mean()) ** 2))
    baseline = float(slope * e_peak + intercept)
    height = raw - baseline
    rmse = float(np.sqrt(ss / len(selected)))
    return dict(method=method, cycle=str(index + 1), direction=direction,
                E_peak_mV=e_peak, I_raw_A=raw, I_baseline_A=baseline, I_A=height,
                start_mV=float(selected.E.min()), end_mV=float(selected.E.max()),
                slope_A_per_mV=float(slope), intercept_A=float(intercept),
                r_squared=1 - ss / total if total > 0 else None, rmse_A=rmse,
                n_points=len(selected), warning=("峰高符号异常" if height * (1 if peak_type == "oxidation" else -1) <= 0
                    else "拟合噪声较大，请核对区间" if rmse > abs(height) * .05 else ""))

