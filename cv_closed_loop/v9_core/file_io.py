"""ZIP 解压、测试文件识别、批次归档和 CV CSV 标准化读取。

安全解压会阻止 ZIP 路径穿越；归档后数据库保存永久路径，不依赖 Streamlit
上传产生的临时文件。读取时输出统一的 ``Time/E/I`` 数值列。
"""


from __future__ import annotations


import hashlib, shutil, zipfile, re, os


from datetime import datetime


from pathlib import Path


from typing import Dict, Optional


import pandas as pd


from .config import CV_COLUMNS, FILE_TYPES


from .models import DataFile


def read_cv_csv(path: Path | str) -> pd.DataFrame:
    """读取仪器 CSV 并校验必需列；E 和 I 数值原样保留，界面分别标为 mV、mA。"""
    path = Path(path)
    last = None
    for enc in ["utf-8-sig", "utf-8", "gbk", "gb18030"]:
        try:
            # sep=None lets pandas infer comma, tab, semicolon, or whitespace-like
            # delimiters, which is safer for CSV files exported by different CV
            # instruments or Excel/WPS.
            df = pd.read_csv(path, encoding=enc, sep=None, engine="python")
            df.columns = [str(c).strip() for c in df.columns]
            if not CV_COLUMNS.issubset(df.columns):
                raise ValueError(f"缺少 Time/E/I 列：{list(df.columns)}")
            df = df[["Time", "E", "I"]].copy()
            for c in ["Time", "E", "I"]:
                df[c] = pd.to_numeric(df[c], errors="coerce")
            out = df.dropna(subset=["E", "I"]).reset_index(drop=True)
            if out.empty:
                raise ValueError("Time/E/I 列存在，但有效数值行为空")
            return out
        except Exception as e:
            last = e
    raise RuntimeError(f"无法读取 CV 文件 {path}: {last}")

