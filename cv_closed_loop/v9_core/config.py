"""项目路径和输入文件约定。

所有默认路径均相对于代码目录计算，因此从不同工作目录启动 Streamlit 时，
数据仍会写入同一位置。
"""
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = APP_DIR / "outputs" / "cv_results.sqlite"
DEFAULT_OUTPUT_DIR = APP_DIR / "outputs"
DEFAULT_ZIP_DIR = APP_DIR / "cv_zip"
DEFAULT_CURATED_DIR = APP_DIR / "curated_data"
DEFAULT_CURATED_DB_PATH = DEFAULT_CURATED_DIR / "curated_results.sqlite"
# CV 原始 CSV 至少必须包含三列：时间、电位和电流。
CV_COLUMNS = {"Time", "E", "I"}
FILE_TYPES = ["固体加粉参数", "参比", "样品", "固体"]
