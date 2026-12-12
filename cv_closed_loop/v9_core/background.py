"""背景文件的识别、登记、兼容性检查与背景扣除。

背景是批次归档资产，不是样品 measurement，因此不会进入审核、统计或优选库。
扣除时按扫描方向和电位插值背景电流，并要求背景覆盖样品电位范围，禁止外推。
"""


from __future__ import annotations


import json


import re


from datetime import datetime


from pathlib import Path


import numpy as np


import pandas as pd


from .file_io import read_cv_csv


from .cycle import annotate_scan_direction, split_cycles, choose_cycles


def subtract_background(sample, background):
    """逐扫描支路执行 ``I_sample - I_background``，返回新的 CV 数据表。"""
    """Interpolate the last background cycle onto every matching sample sweep."""
    s = annotate_scan_direction(sample)
    bcycles = split_cycles(background)
    if not bcycles:
        raise ValueError('背景没有可识别的完整循环')
    # One background acquisition commonly contains one cycle while samples
    # contain several. Its last cycle represents the channel baseline and is
    # applied independently to every sample cycle.
    b = bcycles[-1]
    result = sample.copy()
    baseline = np.full(len(sample), np.nan)
    for direction, left in s.groupby('scan_direction'):
        right = b[b.scan_direction == direction]
        if right.empty:
            raise ValueError(f'背景缺少 {direction} 扫描支路')
        points = right.groupby('E', as_index=False).I.mean().sort_values('E')
        if len(points) < 2:
            raise ValueError('背景支路有效电位点不足')
        # One sampling step accommodates instruments rounding the vertex voltage.
        tolerance = max(1e-6, float(np.median(np.diff(points.E))) * 1.1)
        if left.E.min() < points.E.min()-tolerance or left.E.max() > points.E.max()+tolerance:
            raise ValueError('背景电位范围未覆盖样品，禁止外推；请提供覆盖完整扫描范围的背景')
        baseline[left.index] = np.interp(left.E, points.E, points.I)
    result['I_raw_A'] = result.I
    result['I_background_A'] = baseline
    result['I'] = result.I - baseline
    return result


def compatible_background(measurement, entry):
    """验证通道、扫速、介质和电位范围是否允许安全扣除该背景。"""
    for field in ('electrolyte', 'solvent'):
        a, b = str(measurement.get(field) or '').strip(), str(entry.get(field) or '').strip()
        if a != b:
            raise ValueError(f'背景与样品的{field}不一致')
    try:
        a, b = float(measurement['scan_rate']), float(entry['scan_rate'])
    except (ValueError, TypeError, KeyError):
        raise ValueError('扫速缺失或无法解析，请补全背景和样品的扫速（V/s）')
    if not np.isfinite(a) or not np.isfinite(b) or a <= 0 or not np.isclose(a,b,rtol=1e-5):
        raise ValueError('背景与样品扫速不一致，不进行自动比例换算')
    if int(measurement['channel']) != int(entry['channel']):
        raise ValueError('背景通道与样品不一致')

