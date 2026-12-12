"""参比文件的位置通道分配、峰分析及样品前后参比匹配。"""


from __future__ import annotations


from datetime import datetime


import pandas as pd


from .file_io import read_cv_csv


from .cycle import split_cycles, choose_cycles


from .peaks import extract_peaks, reference_ehalf


from .baseline import fit_peak_baseline


REFERENCE_MIN_PEAK_RATIO = 0.2


def position_order(position: str) -> int | None:
    """返回固定 50 位队列中的 1-based 序号，非标准位置返回 ``None``。

    队列为左1-1..左5-5，随后右1-1..右5-5；文件时间不参与位置判定。
    """
    import re

    match = re.fullmatch(r"\s*(左|右)\s*([1-5])\s*-\s*([1-5])\s*", str(position))
    if match is None:
        return None
    side, row, column = match.groups()
    return (0 if side == "左" else 25) + (int(row) - 1) * 5 + int(column)


def position_channel(position: str) -> int | None:
    """按固定位置序号循环分配 1→2→3 通道。"""
    order = position_order(position)
    return None if order is None else (order - 1) % 3 + 1


def analyze_references(ref_df: pd.DataFrame, prominence: float, distance: int, smoothing_window: int) -> pd.DataFrame:
    """分析每份参比最后一圈的峰，并用线性基线峰高计算半波电位。"""
    rows = []
    for _, r in ref_df.iterrows():
        df = read_cv_csv(r["ref_path"])
        cycles = split_cycles(df)
        chosen = choose_cycles(cycles, "最后一圈")
        peaks = []
        for label, cdf in chosen:
            peaks.extend(
                extract_peaks(
                    cdf,
                    label,
                    prominence,
                    distance,
                    smoothing_window,
                    min_peak_ratio=REFERENCE_MIN_PEAK_RATIO,
                )
            )
        for peak in peaks:
            try:
                fit = fit_peak_baseline(df, peak['E_raw_mV_auto'], peak['peak_type'], cycle=peak['cycle_index'])
                peak['I_auto_A'] = fit['I_A']
                peak['I_baseline_A_auto'] = fit['I_baseline_A']
                peak['baseline_fit'] = fit
            except ValueError as exc:
                peak['I_auto_A'] = None
                peak['baseline_fit'] = {'error': str(exc)}
        e = reference_ehalf([p for p in peaks if p['I_auto_A'] is not None])
        rows.append({**r.to_dict(), **e, "peaks": peaks})
    return pd.DataFrame(rows)

