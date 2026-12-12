"""跨模块传递的轻量数据结构。"""
from dataclasses import dataclass
from pathlib import Path

@dataclass
class DataFile:
    """一个按文件名识别出的测试文件及其样品位置、类型和修改时间。"""
    path: Path
    position: str
    kind: str
    mtime: float
