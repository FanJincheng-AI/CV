"""根据电位变化方向标记扫描支路并把连续 CV 数据拆分为循环。"""
from __future__ import annotations
from typing import List, Tuple
import numpy as np
import pandas as pd


def annotate_scan_direction(df: pd.DataFrame) -> pd.DataFrame:
    """依据相邻电位差添加 ``scan_direction``：forward 正扫、reverse 反扫。"""
    out = df.copy().reset_index(drop=True)
    e = out["E"].to_numpy()
    de = np.diff(e, prepend=e[0])
    eps = max(np.nanstd(np.diff(e)) * 0.05 if len(e) > 2 else 0, 1e-9)
    direction = np.where(de >= -eps, "forward", "reverse")
    # fill first point with next direction if possible
    if len(direction) > 1:
        direction[0] = direction[1]
    out["scan_direction"] = direction
    return out


def split_cycles(df: pd.DataFrame) -> List[pd.DataFrame]:
    """利用换向点和起止电位识别完整循环；数据不足时安全返回单循环。"""
    if len(df) < 10:
        return [annotate_scan_direction(df)]
    e = df["E"].to_numpy()
    de = np.diff(e)
    eps = max(np.nanstd(de) * 0.05, 1e-9)
    signs = np.sign(np.where(np.abs(de) < eps, 0, de))
    for i in range(1, len(signs)):
        if signs[i] == 0:
            signs[i] = signs[i-1]
    if signs[0] == 0:
        nz = signs[signs != 0]
        signs[0] = nz[0] if len(nz) else 1
    rev = np.where(np.diff(signs) != 0)[0] + 1
    filtered, min_sep = [], max(5, len(df)//200)
    for idx in rev:
        if not filtered or idx - filtered[-1] >= min_sep:
            filtered.append(int(idx))

    def same_potential(a: float, b: float) -> bool:
        nonzero_de = np.abs(de[np.abs(de) > eps])
        step = float(np.nanmedian(nonzero_de)) if len(nonzero_de) else 0.0
        e_range = float(np.nanmax(e) - np.nanmin(e)) if len(e) else 0.0
        return abs(float(a) - float(b)) <= max(step * 3, e_range * 1e-4, 1e-6)

    last_idx = len(df) - 1

    # If the file starts from a switching vertex, a cycle can begin at row 0.
    # If it starts from an intermediate potential, the first partial sweep before
    # the first vertex is a pre-cycle segment and should not define "cycle 1".
    starts_at_vertex = (
        len(filtered) < 2
        or same_potential(e[0], e[filtered[1]])
        or same_potential(e[0], e[filtered[0]])
    )
    points = ([0] if starts_at_vertex else []) + filtered + [last_idx]
    cycles = []
    start = points[0]
    for k in range(2, len(points), 2):
        end = points[k]
        if end - start > 10:
            cycles.append(annotate_scan_direction(df.iloc[start:end+1].copy().reset_index(drop=True)))
        start = end
    return cycles or [annotate_scan_direction(df)]


def choose_cycles(cycles: List[pd.DataFrame], selection: str) -> List[Tuple[str, pd.DataFrame]]:
    """按中文页面选项返回全部、最后一圈或指定编号循环。"""
    if selection == "全部循环":
        return [(str(i+1), c) for i, c in enumerate(cycles)]
    if selection == "最后一圈":
        return [(str(len(cycles)), cycles[-1])]
    if selection.startswith("第") and selection.endswith("圈"):
        try:
            idx = int(selection[1:-1]) - 1
            if 0 <= idx < len(cycles):
                return [(str(idx+1), cycles[idx])]
        except Exception:
            pass
    return [(str(len(cycles)), cycles[-1])]
